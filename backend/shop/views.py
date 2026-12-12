import json

from django.contrib.auth import authenticate, get_user_model, login, logout
from django.http import JsonResponse
from django.shortcuts import redirect, render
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


def _credentials(request):
    try:
        payload = json.loads(request.body or '{}')
    except json.JSONDecodeError:
        return None, None
    username = payload.get('username')
    password = payload.get('password')
    if type(username) is not str or type(password) is not str:
        return None, None
    return username, password


@require_POST
def register(request):
    username, password = _credentials(request)
    if username is None or not 1 <= len(username) <= 30:
        return JsonResponse({'detail': 'invalid credentials'}, status=400)
    if len(password) < 8 or password == username:
        return JsonResponse({'detail': 'password must be 8+ characters and differ from username'}, status=400)
    users = get_user_model()
    if users.objects.filter(username=username).exists():
        return JsonResponse({'detail': 'username taken'}, status=409)
    user = users.objects.create_user(username=username, password=password)
    login(request, user)
    return JsonResponse({'detail': 'registered'}, status=201)


@require_POST
def login_view(request):
    username, password = _credentials(request)
    user = authenticate(request, username=username, password=password) if username else None
    if user is None:
        return JsonResponse({'detail': 'invalid credentials'}, status=403)
    login(request, user)
    return JsonResponse({'detail': 'logged in'})


@require_POST
def logout_view(request):
    logout(request)
    return JsonResponse({'detail': 'logged out'})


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


@require_GET
def catalog_page(request):
    return render(request, 'shop/catalog.html', {'products': Product.objects.order_by('sku')})


@require_POST
def place_order_page(request):
    if not request.user.is_authenticated:
        return JsonResponse({'detail': 'authentication required'}, status=403)
    quantities = {}
    for key, raw in request.POST.items():
        if not key.startswith('qty_'):
            continue
        try:
            qty = int(raw)
        except ValueError:
            qty = 0
        if qty > 0:
            quantities[key[4:]] = qty
    try:
        order = reserve_customer_order(request.user, quantities)
    except (ValueError, StockUnavailable):
        return render(request, 'shop/catalog.html', {
            'products': Product.objects.order_by('sku'),
            'error': 'order_failed',
        }, status=409)
    return redirect('order-page', order_id=order.pk)


@require_GET
def order_page(request, order_id: int):
    try:
        order = get_customer_order(request.user, order_id)
    except PermissionError:
        return JsonResponse({'detail': 'authentication required'}, status=403)
    except Order.DoesNotExist:
        return JsonResponse({'detail': 'not found'}, status=404)
    return render(request, 'shop/order.html', {'order': order})


@require_GET
def login_page(request):
    return render(request, 'shop/login.html')


@require_POST
def login_submit(request):
    username = request.POST.get('username', '')
    password = request.POST.get('password', '')
    user = authenticate(request, username=username, password=password)
    if user is None:
        return render(request, 'shop/login.html', {'error': True}, status=403)
    login(request, user)
    return redirect('catalog-page')


@require_GET
def register_page(request):
    return render(request, 'shop/register.html')


@require_POST
def register_submit(request):
    username = request.POST.get('username', '')
    password = request.POST.get('password', '')
    users = get_user_model()
    if not 1 <= len(username) <= 30 or len(password) < 8 or password == username:
        return render(request, 'shop/register.html', {'error': 'weak'}, status=400)
    if users.objects.filter(username=username).exists():
        return render(request, 'shop/register.html', {'error': 'taken'}, status=409)
    login(request, users.objects.create_user(username=username, password=password))
    return redirect('catalog-page')


@require_POST
def logout_submit(request):
    logout(request)
    return redirect('catalog-page')
