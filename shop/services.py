"""Order logic shared by checkout, payment callbacks and IPN."""
import logging

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from . import sslcommerz
from .models import Order, Product

log = logging.getLogger("shop")


def deduct_stock(order):
    """Take ordered quantities out of stock once per order."""
    with transaction.atomic():
        o = Order.objects.select_for_update().get(pk=order.pk)
        if o.stock_deducted:
            return
        for item in o.items.all():
            if item.product_id:
                Product.objects.filter(pk=item.product_id).update(stock=F("stock") - item.quantity)
                Product.objects.filter(pk=item.product_id, stock__lt=0).update(stock=0)
        o.stock_deducted = True
        o.save(update_fields=["stock_deducted"])


def confirm_payment(order, val_id):
    """Validate val_id with SSLCommerz and mark the order paid. Safe to call twice
    (success redirect and IPN can both arrive). Returns True when the order is paid."""
    if order.is_paid:
        return True
    if not val_id:
        return False
    data = sslcommerz.validate(val_id)
    if not sslcommerz.payment_matches(order, data):
        log.warning("Payment for %s did not validate: %s", order.tran_id, data.get("status"))
        return False
    with transaction.atomic():
        o = Order.objects.select_for_update().get(pk=order.pk)
        if not o.is_paid:
            o.is_paid = True
            o.paid_at = timezone.now()
            o.status = Order.Status.NEW
            o.ssl_val_id = val_id
            o.ssl_bank_tran_id = data.get("bank_tran_id", "")[:100]
            o.ssl_card_type = data.get("card_type", "")[:60]
            o.ssl_risk_level = str(data.get("risk_level", ""))[:5]
            o.save()
    deduct_stock(order)
    order.refresh_from_db()
    if order.ssl_risk_level == "1":
        log.warning("Order %s paid but flagged high risk by SSLCommerz — verify before shipping.", order.tran_id)
    return True


def mark_failed(order, cancelled=False):
    if order.is_paid:
        return
    order.status = Order.Status.CANCELLED if cancelled else Order.Status.PAYMENT_FAILED
    order.save(update_fields=["status"])
