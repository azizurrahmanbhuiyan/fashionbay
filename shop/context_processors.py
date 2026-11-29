from .cart import Cart
from .models import StoreSettings


def store(request):
    return {"cart_count": Cart(request).count, "store": StoreSettings.get()}
