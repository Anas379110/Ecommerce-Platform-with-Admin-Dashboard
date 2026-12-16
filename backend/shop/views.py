import json

from django.contrib.auth import authenticate, get_user_model, login, logout
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from .models import Order, Product
from .services import StockUnavailable, get_customer_order, reserve_customer_order


@require_GET
def og_image(request):
    """Branded social card for link previews; rendered from catalog data."""
    from io import BytesIO

    from PIL import Image, ImageDraw

    img = Image.new('RGB', (1200, 630), '#0b6e4f')
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 470, 1200, 630], fill='#084c37')
    draw.text((70, 90), 'Shop Foundation', fill='#ffffff', font_size=88)
    draw.text((70, 210), 'Bilingual storefront with concurrency-safe ordering', fill='#d9f2e8', font_size=40)
    x = 70
    for product in Product.objects.order_by('sku')[:3]:
        draw.rounded_rectangle([x, 300, x + 320, 440], radius=18, fill='#ffffff')
        draw.text((x + 24, 322), product.sku, fill='#1a2332', font_size=30)
        draw.text((x + 24, 372), f'{product.unit_price_minor / 100:.2f} $', fill='#0b6e4f', font_size=36)
        x += 360
    draw.text((70, 520), 'shop-foundation.onrender.com', fill='#d9f2e8', font_size=36)
    buffer = BytesIO()
    img.save(buffer, format='PNG')
    from django.http import HttpResponse

    response = HttpResponse(buffer.getvalue(), content_type='image/png')
    response['Cache-Control'] = 'public, max-age=3600'
    return response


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


def _catalog_products(lang: str):
    return [
        {
            'sku': p.sku,
            'name': p.display_name(lang),
            'spec': p.display_spec(lang),
            'price_major': f'{p.unit_price_minor / 100:.2f}',
            'currency': p.currency,
            'stock': p.stock,
        }
        for p in Product.objects.order_by('sku')
    ]


@require_GET
def catalog_page(request):
    lang = 'ar' if request.GET.get('lang') == 'ar' else 'en'
    context = {'products': _catalog_products(lang), **_i18n(request)}
    return render(request, 'shop/catalog.html', context)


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
        lang = 'ar' if request.GET.get('lang') == 'ar' else 'en'
        return render(request, 'shop/catalog.html', {
            'products': _catalog_products(lang),
            'error': 'order_failed',
            **_i18n(request),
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
    return render(request, 'shop/order.html', {'order': order, **_i18n(request)})


@require_GET
def login_page(request):
    return render(request, 'shop/login.html', _i18n(request))


@require_POST
def login_submit(request):
    username = request.POST.get('username', '')
    password = request.POST.get('password', '')
    user = authenticate(request, username=username, password=password)
    if user is None:
        return render(request, 'shop/login.html', {'error': True, **_i18n(request)}, status=403)
    login(request, user)
    return redirect('catalog-page')


@require_GET
def register_page(request):
    return render(request, 'shop/register.html', _i18n(request))


@require_POST
def register_submit(request):
    username = request.POST.get('username', '')
    password = request.POST.get('password', '')
    users = get_user_model()
    if not 1 <= len(username) <= 30 or len(password) < 8 or password == username:
        return render(request, 'shop/register.html', {'error': 'weak', **_i18n(request)}, status=400)
    if users.objects.filter(username=username).exists():
        return render(request, 'shop/register.html', {'error': 'taken', **_i18n(request)}, status=409)
    login(request, users.objects.create_user(username=username, password=password))
    return redirect('catalog-page')


@require_POST
def logout_submit(request):
    logout(request)
    return redirect('catalog-page')

STRINGS = {
    'en': {
        'catalog': 'Catalog', 'place_order': 'Place order', 'in_stock': 'in stock',
        'out_of_stock': 'out of stock', 'minor_units': 'minor units',
        'order_failed': 'Order could not be placed. Check availability.',
        'log_in': 'Log in', 'log_out': 'Log out', 'register': 'Register',
        'username': 'Username', 'password': 'Password',
        'have_account': 'Have an account?', 'no_account': 'No account?',
        'invalid_login': 'Invalid username or password.',
        'username_taken': 'That username is taken.',
        'weak_password': 'Password must be 8+ characters and differ from the username.',
        'order': 'Order', 'status': 'Status', 'subtotal': 'Subtotal',
    },
    'ar': {
        'catalog': 'الكتالوج', 'place_order': 'أرسل الطلب', 'in_stock': 'متوفر',
        'out_of_stock': 'غير متوفر', 'minor_units': 'وحدة سعرية',
        'order_failed': 'تعذر تنفيذ الطلب. تحقق من التوفر.',
        'log_in': 'تسجيل الدخول', 'log_out': 'تسجيل الخروج', 'register': 'إنشاء حساب',
        'username': 'اسم المستخدم', 'password': 'كلمة المرور',
        'have_account': 'لديك حساب؟', 'no_account': 'لا تملك حساباً؟',
        'invalid_login': 'اسم المستخدم أو كلمة المرور غير صحيحة.',
        'username_taken': 'اسم المستخدم هذا محجوز.',
        'weak_password': 'كلمة المرور يجب أن تكون 8 أحرف فأكثر وتختلف عن اسم المستخدم.',
        'order': 'الطلب', 'status': 'الحالة', 'subtotal': 'المجموع الفرعي',
    },
}


def _i18n(request):
    lang = 'ar' if request.GET.get('lang') == 'ar' else 'en'
    return {'t': STRINGS[lang], 'lang': lang, 'dir': 'rtl' if lang == 'ar' else 'ltr'}
