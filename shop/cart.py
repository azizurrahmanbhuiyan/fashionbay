"""Session cart: {"<product_id>|<size>": quantity}."""
from decimal import Decimal

from .models import Product

SESSION_KEY = "cart"


class Cart:
    def __init__(self, request):
        self.session = request.session
        self.data = self.session.get(SESSION_KEY, {})

    def _save(self):
        self.session[SESSION_KEY] = self.data
        self.session.modified = True

    def add(self, product, size="", qty=1):
        key = f"{product.id}|{size}"
        new_qty = min(self.data.get(key, 0) + qty, product.stock)
        if new_qty > 0:
            self.data[key] = new_qty
        self._save()

    def set(self, key, qty):
        if qty <= 0:
            self.data.pop(key, None)
        else:
            self.data[key] = qty
        self._save()

    def clear(self):
        self.data = {}
        self._save()

    def lines(self):
        ids = {int(k.split("|")[0]) for k in self.data}
        products = Product.objects.filter(id__in=ids, is_active=True).prefetch_related("images")
        by_id = {p.id: p for p in products}
        out = []
        for key, qty in self.data.items():
            pid, size = key.split("|", 1)
            p = by_id.get(int(pid))
            if not p:
                continue
            qty = min(qty, p.stock)
            if qty <= 0:
                continue
            out.append({"key": key, "product": p, "size": size, "qty": qty, "total": p.price * qty})
        return out

    @property
    def count(self):
        return sum(self.data.values())

    def subtotal(self, lines=None):
        return sum((line["total"] for line in (lines or self.lines())), Decimal("0"))
