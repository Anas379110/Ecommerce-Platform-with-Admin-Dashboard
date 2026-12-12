from collections.abc import Mapping

from django.db import transaction
from django.db.models import F

from .models import Order, OrderLine, Product, ReservationRelease


class StockUnavailable(Exception):
    pass


@transaction.atomic
def reserve_order(quantities: Mapping[str, int], *, customer=None) -> Order:
    """Create an unpaid order and reserve stock; never accept prices from the client."""
    if not quantities or len(quantities) > 50 or any(
        not isinstance(sku, str) or not sku or len(sku) > 48
        or type(qty) is not int or not 1 <= qty <= 99
        for sku, qty in quantities.items()
    ):
        raise ValueError('Invalid order quantities')
    order = Order.objects.create(customer=customer)
    subtotal = 0
    for sku, quantity in sorted(quantities.items()):
        affected = Product.objects.filter(sku=sku, stock__gte=quantity).update(stock=F('stock') - quantity)
        if affected != 1:
            raise StockUnavailable(sku)
        product = Product.objects.get(sku=sku)
        OrderLine.objects.create(order=order, product=product, quantity=quantity,
                                 unit_price_minor=product.unit_price_minor)
        subtotal += quantity * product.unit_price_minor
    order.subtotal_minor = subtotal
    order.save(update_fields=['subtotal_minor'])
    return order


@transaction.atomic
def release_reservation(order_id: int) -> bool:
    """Restore an existing unpaid reservation once. This is not a public endpoint."""
    order = Order.objects.select_for_update().get(pk=order_id)
    _, first = ReservationRelease.objects.get_or_create(order=order)
    if not first:
        return False
    for line in order.lines.select_related('product').order_by('product__sku'):
        Product.objects.filter(pk=line.product_id).update(stock=F('stock') + line.quantity)
    return True


def reserve_customer_order(customer, quantities: Mapping[str, int]) -> Order:
    if not getattr(customer, 'is_authenticated', False) or customer.pk is None:
        raise PermissionError('Authentication required')
    return reserve_order(quantities, customer=customer)


def get_customer_order(customer, order_id: int) -> Order:
    if not getattr(customer, 'is_authenticated', False) or customer.pk is None:
        raise PermissionError('Authentication required')
    return Order.objects.get(pk=order_id, customer_id=customer.pk)
