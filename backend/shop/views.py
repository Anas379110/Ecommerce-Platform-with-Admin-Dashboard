from django.http import JsonResponse
from django.views.decorators.http import require_GET

from .models import Product


@require_GET
def product_list(request):
    """Public read-only catalog; order placement stays behind authentication."""
    items = [
        {'sku': p.sku, 'unit_price_minor': p.unit_price_minor, 'in_stock': p.stock > 0}
        for p in Product.objects.order_by('sku')
    ]
    return JsonResponse({'products': items})
