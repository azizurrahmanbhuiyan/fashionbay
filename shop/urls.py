from django.urls import path

from . import views

app_name = "shop"

urlpatterns = [
    path("", views.home, name="home"),
    path("product/<slug:slug>/", views.product_detail, name="product"),
    path("cart/", views.cart_view, name="cart"),
    path("cart/add/<int:pk>/", views.cart_add, name="cart_add"),
    path("checkout/", views.checkout, name="checkout"),
    path("order/<uuid:token>/", views.order_detail, name="order"),
    path("order/<uuid:token>/pay/", views.pay, name="pay"),
    path("payment/sslcommerz/success/", views.ssl_success, name="ssl_success"),
    path("payment/sslcommerz/fail/", views.ssl_fail, name="ssl_fail"),
    path("payment/sslcommerz/cancel/", views.ssl_cancel, name="ssl_cancel"),
    path("payment/sslcommerz/ipn/", views.ssl_ipn, name="ssl_ipn"),
]
