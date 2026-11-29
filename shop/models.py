import uuid
from decimal import Decimal

from django.db import models
from django.urls import reverse
from django.utils.text import slugify


class StoreSettings(models.Model):
    """One row of shop-wide settings, edited in the admin."""
    shop_phone = models.CharField(max_length=30, blank=True)
    shop_email = models.EmailField(blank=True)
    shop_address = models.CharField(max_length=255, blank=True)
    delivery_inside_dhaka = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("60"))
    delivery_outside_dhaka = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("120"))
    cod_enabled = models.BooleanField("Cash on delivery enabled", default=True)
    online_payment_enabled = models.BooleanField("SSLCommerz enabled", default=True)

    class Meta:
        verbose_name = verbose_name_plural = "Store settings"

    def __str__(self):
        return "Store settings"

    @classmethod
    def get(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class Product(models.Model):
    class Category(models.TextChoices):
        GARMENTS = "garments", "Garments"
        SHOES = "shoes", "Shoes"
        LEATHER = "leather", "Leather goods"

    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True, blank=True)
    category = models.CharField(max_length=20, choices=Category.choices)
    price = models.DecimalField("Price (৳)", max_digits=10, decimal_places=2)
    old_price = models.DecimalField("Old price (৳)", max_digits=10, decimal_places=2, null=True, blank=True,
                                    help_text="Optional. Shown crossed out to mark a discount.")
    stock = models.PositiveIntegerField(default=10)
    sizes = models.CharField(max_length=120, blank=True, help_text="Comma separated, e.g. S, M, L or 40, 41, 42")
    description = models.TextField(blank=True)
    is_active = models.BooleanField("Show in shop", default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name) or "product"
            slug, n = base, 2
            while Product.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug, n = f"{base}-{n}", n + 1
            self.slug = slug
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("shop:product", args=[self.slug])

    @property
    def size_list(self):
        return [s.strip() for s in self.sizes.split(",") if s.strip()]

    @property
    def cover(self):
        return self.images.first()

    @property
    def discount_percent(self):
        if self.old_price and self.old_price > self.price:
            return round(100 - self.price / self.old_price * 100)
        return 0


class ProductImage(models.Model):
    product = models.ForeignKey(Product, related_name="images", on_delete=models.CASCADE)
    image = models.ImageField(upload_to="products/%Y/%m/")
    position = models.PositiveSmallIntegerField(default=0, help_text="Lowest number is the cover photo")

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return f"Photo of {self.product}"


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING_PAYMENT = "pending_payment", "Awaiting payment"
        NEW = "new", "New"
        CONFIRMED = "confirmed", "Confirmed"
        SHIPPED = "shipped", "Shipped"
        DELIVERED = "delivered", "Delivered"
        CANCELLED = "cancelled", "Cancelled"
        PAYMENT_FAILED = "payment_failed", "Payment failed"

    class Payment(models.TextChoices):
        COD = "cod", "Cash on delivery"
        SSLCOMMERZ = "sslcommerz", "Online (SSLCommerz)"

    class Zone(models.TextChoices):
        INSIDE = "inside", "Inside Dhaka"
        OUTSIDE = "outside", "Outside Dhaka"

    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    tran_id = models.CharField(max_length=40, unique=True, editable=False)
    name = models.CharField(max_length=80)
    phone = models.CharField(max_length=20)
    email = models.EmailField(blank=True)
    address = models.TextField()
    city = models.CharField(max_length=60, default="Dhaka")
    zone = models.CharField(max_length=10, choices=Zone.choices, default=Zone.INSIDE)
    note = models.CharField(max_length=255, blank=True)
    payment_method = models.CharField(max_length=20, choices=Payment.choices)
    status = models.CharField(max_length=20, choices=Status.choices)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)
    delivery_fee = models.DecimalField(max_digits=8, decimal_places=2)
    total = models.DecimalField(max_digits=12, decimal_places=2)
    is_paid = models.BooleanField(default=False)
    stock_deducted = models.BooleanField(default=False, editable=False)
    # SSLCommerz details
    ssl_session_key = models.CharField(max_length=100, blank=True, editable=False)
    ssl_val_id = models.CharField(max_length=100, blank=True, editable=False)
    ssl_bank_tran_id = models.CharField(max_length=100, blank=True, editable=False)
    ssl_card_type = models.CharField(max_length=60, blank=True, editable=False)
    ssl_risk_level = models.CharField(max_length=5, blank=True, editable=False)
    paid_at = models.DateTimeField(null=True, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Order {self.number}"

    @property
    def number(self):
        return self.tran_id

    def save(self, *args, **kwargs):
        if not self.tran_id:
            self.tran_id = "FB" + uuid.uuid4().hex[:10].upper()
        super().save(*args, **kwargs)


class OrderItem(models.Model):
    order = models.ForeignKey(Order, related_name="items", on_delete=models.CASCADE)
    product = models.ForeignKey(Product, null=True, on_delete=models.SET_NULL)
    name = models.CharField(max_length=120)
    size = models.CharField(max_length=20, blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField()

    @property
    def line_total(self):
        return self.price * self.quantity

    def __str__(self):
        return f"{self.name} × {self.quantity}"
