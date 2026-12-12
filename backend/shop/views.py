import json

from django.http import JsonResponse
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from .models import Order, Product
from .services import StockUnavailable, get_customer_order, reserve_customer_order


@require_GET
def product_list(request):
    """Public read-only catalog; order placement stays behind authentication."""
    items = [
        {'sku': p.sku, 'unit_price_minor': p.unit_price_minor, 'in_stock': p.stock > 0}
        for p in Product.objects.order_by('sku')
    ]
    return JsonResponse({'products': items})


@ensure_csrf_cookie
@require_GET
def csrf_token(request):
    """Sets the CSRF cookie the session client sends back on writes."""
    return JsonResponse({'detail': 'ok'})


@require_POST
def place_order(request):
    if not request.user.is_authenticated:
        return JsonResponse({'detail': 'authentication required'}, status=403)
    try:
        payload = json.loads(request.body or '{}')
        quantities = payload.get('quantities')
        if not isinstance(quantities, dict):
            raise ValueError
        order = reserve_customer_order(request.user, quantities)
    except (ValueError, json.JSONDecodeError):
        return JsonResponse({'detail': 'invalid quantities'}, status=400)
    except StockUnavailable as exc:
        return JsonResponse({'detail': 'out of stock', 'sku': str(exc)}, status=409)
    return JsonResponse({'order_id': order.pk, 'subtotal_minor': order.subtotal_minor}, status=201)


@require_GET
def order_detail(request, order_id: int):
    try:
        order = get_customer_order(request.user, order_id)
    except PermissionError:
        return JsonResponse({'detail': 'authentication required'}, status=403)
    except Order.DoesNotExist:
        return JsonResponse({'detail': 'not found'}, status=404)
    return JsonResponse({
        'order_id': order.pk,
        'subtotal_minor': order.subtotal_minor,
        'status': order.status,
    })
