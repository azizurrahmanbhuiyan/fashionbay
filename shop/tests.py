from decimal import Decimal
from unittest import mock

from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Order, Product, StoreSettings

SSL = {"STORE_ID": "test", "STORE_PASSWORD": "secret", "SANDBOX": True}


def fake_response(data):
    r = mock.Mock()
    r.json.return_value = data
    return r


@override_settings(SSLCOMMERZ=SSL, SITE_URL="https://fashionbay.biz")
class CheckoutTests(TestCase):
    def setUp(self):
        StoreSettings.get()
        self.p = Product.objects.create(name="Leather belt", category="leather", price=Decimal("950"), stock=5)

    def checkout(self, method):
        self.client.post(reverse("shop:cart_add", args=[self.p.pk]), {"qty": 2})
        return self.client.post(reverse("shop:checkout"), {
            "name": "Rahim", "phone": "01711000000", "address": "House 1, Road 2", "city": "Dhaka",
            "zone": "inside", "payment_method": method,
        })

    def test_cod_order_deducts_stock(self):
        r = self.checkout("cod")
        o = Order.objects.get()
        self.assertRedirects(r, reverse("shop:order", args=[o.token]))
        self.assertEqual(o.total, Decimal("1960"))  # 2 × 950 + 60 delivery
        self.p.refresh_from_db()
        self.assertEqual(self.p.stock, 3)

    @mock.patch("shop.sslcommerz.requests.post")
    def test_online_redirects_to_gateway(self, post):
        post.return_value = fake_response({"status": "SUCCESS", "GatewayPageURL": "https://sandbox.sslcommerz.com/pay/x", "sessionkey": "K"})
        r = self.checkout("sslcommerz")
        o = Order.objects.get()
        r = self.client.get(r["Location"])
        self.assertEqual(r["Location"], "https://sandbox.sslcommerz.com/pay/x")
        sent = post.call_args.kwargs["data"]
        self.assertEqual(sent["total_amount"], "1960.00")
        self.assertEqual(sent["tran_id"], o.tran_id)
        self.assertEqual(sent["ipn_url"], "https://fashionbay.biz/payment/sslcommerz/ipn/")
        self.assertFalse(Order.objects.get().is_paid)

    @mock.patch("shop.sslcommerz.requests.get")
    @mock.patch("shop.sslcommerz.requests.post")
    def test_success_is_validated_and_idempotent(self, post, get):
        post.return_value = fake_response({"status": "SUCCESS", "GatewayPageURL": "https://x/pay", "sessionkey": "K"})
        self.client.get(self.checkout("sslcommerz")["Location"])
        o = Order.objects.get()
        get.return_value = fake_response({"status": "VALID", "tran_id": o.tran_id, "amount": "1960.00",
                                          "currency_type": "BDT", "currency_amount": "1960.00",
                                          "bank_tran_id": "B1", "card_type": "BKASH-BKash", "risk_level": "0"})
        r = self.client.post(reverse("shop:ssl_success"), {"tran_id": o.tran_id, "val_id": "V1", "status": "VALID"})
        self.assertRedirects(r, reverse("shop:order", args=[o.token]), fetch_redirect_response=False)
        o.refresh_from_db()
        self.assertTrue(o.is_paid)
        self.assertEqual(o.status, Order.Status.NEW)
        # IPN arrives too: no double stock deduction
        self.client.post(reverse("shop:ssl_ipn"), {"tran_id": o.tran_id, "val_id": "V1", "status": "VALID"})
        self.p.refresh_from_db()
        self.assertEqual(self.p.stock, 3)

    @mock.patch("shop.sslcommerz.requests.get")
    @mock.patch("shop.sslcommerz.requests.post")
    def test_wrong_amount_is_rejected(self, post, get):
        post.return_value = fake_response({"status": "SUCCESS", "GatewayPageURL": "https://x/pay", "sessionkey": "K"})
        self.client.get(self.checkout("sslcommerz")["Location"])
        o = Order.objects.get()
        get.return_value = fake_response({"status": "VALID", "tran_id": o.tran_id, "amount": "10.00",
                                          "currency_type": "BDT", "currency_amount": "10.00"})
        self.client.post(reverse("shop:ssl_ipn"), {"tran_id": o.tran_id, "val_id": "V1", "status": "VALID"})
        o.refresh_from_db()
        self.assertFalse(o.is_paid)
        self.p.refresh_from_db()
        self.assertEqual(self.p.stock, 5)

    def test_forged_success_without_validation_fails(self):
        self.checkout("cod")  # create something unrelated
        r = self.client.post(reverse("shop:ssl_success"), {"tran_id": "FBNOPE", "val_id": "X"})
        self.assertEqual(r.status_code, 400)

    @mock.patch("shop.sslcommerz.requests.post")
    def test_fail_marks_order(self, post):
        post.return_value = fake_response({"status": "SUCCESS", "GatewayPageURL": "https://x/pay", "sessionkey": "K"})
        self.client.get(self.checkout("sslcommerz")["Location"])
        o = Order.objects.get()
        self.client.post(reverse("shop:ssl_fail"), {"tran_id": o.tran_id, "status": "FAILED"})
        o.refresh_from_db()
        self.assertEqual(o.status, Order.Status.PAYMENT_FAILED)
        r = self.client.get(reverse("shop:order", args=[o.token]))
        self.assertContains(r, "with SSLCommerz")

    def test_pages_render(self):
        for url in [reverse("shop:home"), self.p.get_absolute_url(), reverse("shop:cart")]:
            self.assertEqual(self.client.get(url).status_code, 200)
