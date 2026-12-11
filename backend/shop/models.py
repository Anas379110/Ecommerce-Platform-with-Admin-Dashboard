from django.db import models


class Product(models.Model):
    sku = models.CharField(max_length=48, unique=True)
    stock = models.PositiveIntegerField()
    unit_price_minor = models.PositiveIntegerField()


class Order(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    subtotal_minor = models.PositiveBigIntegerField(default=0)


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
