"""Minimal SSLCommerz v4 client: start a payment session and validate a payment.

Docs: https://developer.sslcommerz.com/doc/v4/
"""
import logging
from decimal import Decimal

import requests
from django.conf import settings

log = logging.getLogger("shop")

SANDBOX = "https://sandbox.sslcommerz.com"
LIVE = "https://securepay.sslcommerz.com"


class SSLCommerzError(Exception):
    pass


def _cfg():
    c = settings.SSLCOMMERZ
    if not c["STORE_ID"] or not c["STORE_PASSWORD"]:
        raise SSLCommerzError("SSLCommerz store ID / password are not configured.")
    return c, (SANDBOX if c["SANDBOX"] else LIVE)


def is_configured():
    c = settings.SSLCOMMERZ
    return bool(c["STORE_ID"] and c["STORE_PASSWORD"])


def init_payment(order, success_url, fail_url, cancel_url, ipn_url):
    """Create a payment session. Returns (GatewayPageURL, sessionkey)."""
    c, base = _cfg()
    items = list(order.items.all())
    payload = {
        "store_id": c["STORE_ID"],
        "store_passwd": c["STORE_PASSWORD"],
        "total_amount": f"{order.total:.2f}",
        "currency": "BDT",
        "tran_id": order.tran_id,
        "success_url": success_url,
        "fail_url": fail_url,
        "cancel_url": cancel_url,
        "ipn_url": ipn_url,
        # customer
        "cus_name": order.name,
        "cus_email": order.email or "customer@fashionbay.biz",
        "cus_add1": order.address[:200],
        "cus_city": order.city,
        "cus_postcode": "1000",
        "cus_country": "Bangladesh",
        "cus_phone": order.phone,
        # shipping (we deliver ourselves)
        "shipping_method": "YES",
        "num_of_item": sum(i.quantity for i in items),
        "ship_name": order.name,
        "ship_add1": order.address[:200],
        "ship_area": order.city,
        "ship_city": order.city,
        "ship_sub_city": order.city,
        "ship_postcode": "1000",
        "ship_country": "Bangladesh",
        # product
        "product_name": ", ".join(i.name for i in items)[:250] or "FashionBay order",
        "product_category": "Fashion",
        "product_profile": "physical-goods",
        "value_a": str(order.token),
    }
    try:
        r = requests.post(f"{base}/gwprocess/v4/api.php", data=payload, timeout=30)
        data = r.json()
    except (requests.RequestException, ValueError) as e:
        raise SSLCommerzError(f"Could not reach SSLCommerz: {e}") from e
    if data.get("status") != "SUCCESS" or not data.get("GatewayPageURL"):
        raise SSLCommerzError(data.get("failedreason") or "SSLCommerz refused the session.")
    return data["GatewayPageURL"], data.get("sessionkey", "")


def validate(val_id):
    """Ask SSLCommerz whether val_id is a real, successful payment. Returns the JSON dict."""
    c, base = _cfg()
    try:
        r = requests.get(
            f"{base}/validator/api/validationserverAPI.php",
            params={"val_id": val_id, "store_id": c["STORE_ID"], "store_passwd": c["STORE_PASSWORD"], "format": "json"},
            timeout=30,
        )
        return r.json()
    except (requests.RequestException, ValueError) as e:
        raise SSLCommerzError(f"Validation request failed: {e}") from e


def payment_matches(order, data):
    """True only if SSLCommerz's validation answer agrees with our order record."""
    if data.get("status") not in ("VALID", "VALIDATED"):
        return False
    if data.get("tran_id") != order.tran_id:
        return False
    if (data.get("currency_type") or data.get("currency")) != "BDT":
        return False
    try:
        amount = Decimal(str(data.get("currency_amount") or data.get("amount")))
    except Exception:
        return False
    return abs(amount - order.total) < Decimal("0.01")
