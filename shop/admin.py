from django.contrib import admin
from django.utils.html import format_html

from .models import Order, OrderItem, Product, ProductImage, StoreSettings


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 3
    fields = ("preview", "image", "position")
    readonly_fields = ("preview",)

    @admin.display(description="Preview")
    def preview(self, obj):
        if obj.pk and obj.image:
            return format_html('<img src="{}" style="height:80px;border-radius:6px">', obj.image.url)
        return "—"


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("thumb", "name", "category", "price", "old_price", "stock", "is_active")
    list_display_links = ("thumb", "name")
    list_editable = ("price", "old_price", "stock", "is_active")  # set prices right from the list
    list_filter = ("category", "is_active")
    search_fields = ("name", "description")
    inlines = [ProductImageInline]
    fields = ("name", "category", "price", "old_price", "stock", "sizes", "description", "is_active")

    @admin.display(description="Photo")
    def thumb(self, obj):
        img = obj.cover
        if img:
            return format_html('<img src="{}" style="height:48px;width:40px;object-fit:cover;border-radius:4px">', img.image.url)
        return "—"


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ("product", "name", "size", "price", "quantity")
    can_delete = False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("tran_id", "created_at", "name", "phone", "total", "payment_method", "is_paid", "status")
    list_editable = ("status",)
    list_filter = ("status", "payment_method", "is_paid", "zone")
    search_fields = ("tran_id", "name", "phone", "ssl_bank_tran_id")
    readonly_fields = ("tran_id", "token", "subtotal", "delivery_fee", "total", "is_paid", "paid_at",
                       "ssl_val_id", "ssl_bank_tran_id", "ssl_card_type", "ssl_risk_level", "created_at")
    inlines = [OrderItemInline]
    fieldsets = (
        ("Customer", {"fields": ("name", "phone", "email", "address", "city", "zone", "note")}),
        ("Order", {"fields": ("tran_id", "status", "payment_method", "subtotal", "delivery_fee", "total", "created_at")}),
        ("Payment (from SSLCommerz)", {"fields": ("is_paid", "paid_at", "ssl_val_id", "ssl_bank_tran_id",
                                                  "ssl_card_type", "ssl_risk_level")}),
    )


@admin.register(StoreSettings)
class StoreSettingsAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return not StoreSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False
