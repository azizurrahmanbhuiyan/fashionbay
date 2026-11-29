import logging
from decimal import Decimal

from django import forms
from django.conf import settings
from django.contrib import messages
from django.db.models import Q
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from . import services, sslcommerz
from .cart import Cart
from .models import Order, OrderItem, Product, StoreSettings

log = logging.getLogger("shop")


def home(request):
    qs = Product.objects.filter(is_active=True).prefetch_related("images")
    cat = request.GET.get("cat", "")
    q = request.GET.get("q", "").strip()
    sort = request.GET.get("sort", "new")
    if cat in Product.Category.values:
        qs = qs.filter(category=cat)
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(description__icontains=q))
    qs = qs.order_by({"lo": "price", "hi": "-price"}.get(sort, "-created_at"))
    return render(request, "shop/home.html", {
        "products": qs, "cat": cat, "q": q, "sort": sort, "categories": Product.Category.choices,
    })


def product_detail(request, slug):
    product = get_object_or_404(Product.objects.prefetch_related("images"), slug=slug, is_active=True)
    return render(request, "shop/product.html", {"product": product})


@require_POST
def cart_add(request, pk):
    product = get_object_or_404(Product, pk=pk, is_active=True)
    size = request.POST.get("size", "")
    if product.size_list and size not in product.size_list:
        messages.error(request, "Please choose a size.")
        return redirect(product)
    try:
        qty = max(1, int(request.POST.get("qty", 1)))
    except ValueError:
        qty = 1
    if product.stock <= 0:
        messages.error(request, "Sorry, this item is sold out.")
        return redirect(product)
    Cart(request).add(product, size, qty)
    messages.success(request, f"Added {product.name} to your cart.")
    return redirect("shop:cart")


def cart_view(request):
    cart = Cart(request)
    if request.method == "POST":
        key = request.POST.get("key", "")
        try:
            qty = int(request.POST.get("qty", 0))
        except ValueError:
            qty = 0
        cart.set(key, qty)
        return redirect("shop:cart")
    lines = cart.lines()
    return render(request, "shop/cart.html", {"lines": lines, "subtotal": cart.subtotal(lines)})


class CheckoutForm(forms.Form):
    name = forms.CharField(max_length=80, label="Full name")
    phone = forms.RegexField(regex=r"^\+?[0-9 ]{11,15}$", max_length=20, label="Mobile number",
                             error_messages={"invalid": "Enter a valid mobile number, e.g. 01XXXXXXXXX"})
    email = forms.EmailField(required=False, label="Email (optional, for the payment receipt)")
    address = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), max_length=300, label="Full address")
    city = forms.CharField(max_length=60, initial="Dhaka", label="City / district")
    zone = forms.ChoiceField(choices=Order.Zone.choices, label="Delivery area")
    payment_method = forms.ChoiceField(choices=Order.Payment.choices, widget=forms.RadioSelect, label="Payment")
    note = forms.CharField(max_length=255, required=False, label="Note (optional)")


def checkout(request):
    cart = Cart(request)
    lines = cart.lines()
    if not lines:
        messages.info(request, "Your cart is empty.")
        return redirect("shop:home")
    store = StoreSettings.get()
    online_ok = store.online_payment_enabled and sslcommerz.is_configured()
    choices = [c for c in Order.Payment.choices
               if (c[0] == Order.Payment.COD and store.cod_enabled) or (c[0] == Order.Payment.SSLCOMMERZ and online_ok)]
    form = CheckoutForm(request.POST or None)
    form.fields["payment_method"].choices = choices
    if choices:
        form.fields["payment_method"].initial = choices[0][0]
    subtotal = cart.subtotal(lines)

    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        fee = store.delivery_inside_dhaka if d["zone"] == Order.Zone.INSIDE else store.delivery_outside_dhaka
        online = d["payment_method"] == Order.Payment.SSLCOMMERZ
        order = Order.objects.create(
            name=d["name"], phone=d["phone"], email=d["email"], address=d["address"], city=d["city"],
            zone=d["zone"], note=d["note"], payment_method=d["payment_method"],
            status=Order.Status.PENDING_PAYMENT if online else Order.Status.NEW,
            subtotal=subtotal, delivery_fee=fee, total=subtotal + fee,
        )
        OrderItem.objects.bulk_create([
            OrderItem(order=order, product=l["product"], name=l["product"].name, size=l["size"],
                      price=l["product"].price, quantity=l["qty"]) for l in lines
        ])
        request.session["last_order"] = str(order.token)
        if not online:
            services.deduct_stock(order)
            cart.clear()
            return redirect("shop:order", token=order.token)
        return redirect("shop:pay", token=order.token)

    fees = {"inside": store.delivery_inside_dhaka, "outside": store.delivery_outside_dhaka}
    return render(request, "shop/checkout.html", {"form": form, "lines": lines, "subtotal": subtotal, "fees": fees})


def pay(request, token):
    """Start (or restart) an SSLCommerz session for an unpaid online order."""
    order = get_object_or_404(Order, token=token, payment_method=Order.Payment.SSLCOMMERZ)
    if order.is_paid:
        return redirect("shop:order", token=order.token)
    base = settings.SITE_URL
    try:
        url, session_key = sslcommerz.init_payment(
            order,
            success_url=base + reverse("shop:ssl_success"),
            fail_url=base + reverse("shop:ssl_fail"),
            cancel_url=base + reverse("shop:ssl_cancel"),
            ipn_url=base + reverse("shop:ssl_ipn"),
        )
    except sslcommerz.SSLCommerzError as e:
        log.error("SSLCommerz init failed for %s: %s", order.tran_id, e)
        messages.error(request, "Online payment is not available right now. Please try again or choose cash on delivery.")
        return redirect("shop:order", token=order.token)
    order.ssl_session_key = session_key[:100]
    order.status = Order.Status.PENDING_PAYMENT
    order.save(update_fields=["ssl_session_key", "status"])
    return redirect(url)


def _order_from_post(request):
    tran_id = request.POST.get("tran_id", "")
    return Order.objects.filter(tran_id=tran_id).first()


@csrf_exempt
@require_POST
def ssl_success(request):
    order = _order_from_post(request)
    if not order:
        return HttpResponseBadRequest("Unknown transaction")
    try:
        paid = services.confirm_payment(order, request.POST.get("val_id", ""))
    except sslcommerz.SSLCommerzError as e:
        log.error("Validation error for %s: %s", order.tran_id, e)
        paid = False
    if not paid:
        messages.error(request, "We couldn't confirm your payment yet. If money was taken, we'll confirm it shortly.")
    return redirect("shop:order", token=order.token)


@csrf_exempt
@require_POST
def ssl_fail(request):
    order = _order_from_post(request)
    if not order:
        return HttpResponseBadRequest("Unknown transaction")
    services.mark_failed(order)
    messages.error(request, "Payment failed. You can try again below.")
    return redirect("shop:order", token=order.token)


@csrf_exempt
@require_POST
def ssl_cancel(request):
    order = _order_from_post(request)
    if not order:
        return HttpResponseBadRequest("Unknown transaction")
    services.mark_failed(order, cancelled=True)
    messages.info(request, "Payment was cancelled. You can pay again below.")
    return redirect("shop:order", token=order.token)


@csrf_exempt
@require_POST
def ssl_ipn(request):
    """Server-to-server notice from SSLCommerz. Always re-validated, never trusted as is."""
    order = _order_from_post(request)
    if not order:
        return HttpResponse("unknown tran_id", status=404)
    status = request.POST.get("status", "")
    if status == "VALID":
        try:
            services.confirm_payment(order, request.POST.get("val_id", ""))
        except sslcommerz.SSLCommerzError as e:
            log.error("IPN validation error for %s: %s", order.tran_id, e)
            return HttpResponse("validation error", status=502)
    elif status in ("FAILED", "CANCELLED", "EXPIRED"):
        services.mark_failed(order, cancelled=status == "CANCELLED")
    return HttpResponse("OK")


def order_detail(request, token):
    order = get_object_or_404(Order.objects.prefetch_related("items"), token=token)
    done = order.is_paid or order.payment_method == Order.Payment.COD
    if done and request.session.get("last_order") == str(order.token):
        Cart(request).clear()
    can_retry = (order.payment_method == Order.Payment.SSLCOMMERZ and not order.is_paid
                 and order.status in (Order.Status.PENDING_PAYMENT, Order.Status.PAYMENT_FAILED, Order.Status.CANCELLED))
    return render(request, "shop/order.html", {"order": order, "can_retry": can_retry})
