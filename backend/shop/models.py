from django.conf import settings
from django.db import models


class Product(models.Model):
    sku = models.CharField(max_length=48, unique=True)
    stock = models.PositiveIntegerField()
    unit_price_minor = models.PositiveIntegerField()


class Order(models.Model):
    class Status(models.TextChoices):
        UNPAID = 'unpaid'
        PAID = 'paid'

    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="shop_orders")
    created_at = models.DateTimeField(auto_now_add=True)
    subtotal_minor = models.PositiveBigIntegerField(default=0)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.UNPAID)
    paid_at = models.DateTimeField(null=True, blank=True)


class OrderLine(models.Model):
    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name='lines')
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField()
    unit_price_minor = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['order', 'product'], name='unique_product_per_order'),
            models.CheckConstraint(condition=models.Q(quantity__gt=0), name='line_quantity_positive'),
        ]


class ReservationRelease(models.Model):
    order = models.OneToOneField(Order, on_delete=models.PROTECT, primary_key=True)
    released_at = models.DateTimeField(auto_now_add=True)
