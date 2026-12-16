from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless

from django.db import connection, connections
from django.test import Client, TestCase, TransactionTestCase
from .models import Order, Product
from .services import StockUnavailable, release_reservation, reserve_order


class CatalogDisplayTests(TestCase):
    def setUp(self):
        Product.objects.create(
            sku='KB-104', stock=5, unit_price_minor=2500,
            name_en='Wireless Keyboard', name_ar='لوحة مفاتيح لاسلكية',
            spec_en='2.4 GHz, EN/AR layout', spec_ar='تردد 2.4 غيغاهرتز، تخطيط عربي وإنجليزي',
        )
        Product.objects.create(sku='MS-2', stock=0, unit_price_minor=900)

    def test_english_catalog_shows_names_specs_and_explicit_currency(self):
        body = self.client.get('/').content.decode()
        self.assertIn('Wireless Keyboard', body)
        self.assertIn('2.4 GHz, EN/AR layout', body)
        self.assertIn('25.00', body)
        self.assertIn('USD', body)
        self.assertNotIn('$</span>', body)
        self.assertIn('aria-label="Wireless Keyboard"', body)

    def test_arabic_catalog_uses_arabic_name_and_spec(self):
        response = self.client.get('/?lang=ar')
        body = response.content.decode()
        self.assertIn('لوحة مفاتيح لاسلكية', body)
        self.assertIn('تردد 2.4 غيغاهرتز', body)
        self.assertIn('dir="rtl"', body)

    def test_rows_without_names_fall_back_to_sku(self):
        body = self.client.get('/').content.decode()
        self.assertIn('aria-label="MS-2"', body)
        self.assertIn('9.00', body)

    def test_api_shape_stays_minimal(self):
        data = self.client.get('/api/products').json()['products']
        for item in data:
            self.assertEqual(set(item), {'sku', 'unit_price_minor', 'in_stock'})

    def test_order_placement_still_uses_sku_keys(self):
        client = Client()
        client.post('/accounts/register/submit', {'username': 'buyer1', 'password': 'correct-horse-9'})
        response = client.post('/orders', {'qty_KB-104': '2'})
        self.assertEqual(response.status_code, 302)
        order = Order.objects.get()
        self.assertEqual(order.subtotal_minor, 5000)
        self.assertEqual(Product.objects.get(sku='KB-104').stock, 3)


class ReserveOrderTests(TestCase):
    def setUp(self):
        self.a = Product.objects.create(sku='A', stock=3, unit_price_minor=659)
        self.b = Product.objects.create(sku='B', stock=1, unit_price_minor=1310)

    def test_subtotal_and_inventory(self):
        order = reserve_order({'B': 1, 'A': 2})
        self.a.refresh_from_db()
        self.b.refresh_from_db()
        self.assertEqual((self.a.stock, self.b.stock, order.subtotal_minor), (1, 0, 2628))
        self.assertEqual(order.lines.count(), 2)

    def test_all_lines_roll_back_if_one_is_unavailable(self):
        with self.assertRaises(StockUnavailable):
            reserve_order({'A': 2, 'B': 2})
        self.a.refresh_from_db()
        self.assertEqual(self.a.stock, 3)
        self.assertEqual(Order.objects.count(), 0)

    def test_subsequent_order_cannot_oversell(self):
        reserve_order({'A': 3})
        with self.assertRaises(StockUnavailable):
            reserve_order({'A': 1})
        self.assertEqual(Order.objects.count(), 1)

    def test_invalid_input_leaves_no_order(self):
        for value in ({}, {'A': True}, {'A': 0}, {'A': 100}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                reserve_order(value)
        self.assertFalse(Order.objects.exists())


@skipUnless(connection.vendor == 'postgresql', 'requires isolated PostgreSQL')
class PostgreSQLReservationTests(TransactionTestCase):
    def test_two_concurrent_orders_do_not_oversell_last_unit(self):
        product = Product.objects.create(sku='LAST', stock=1, unit_price_minor=499)
        barrier = Barrier(2)

        def try_reserve():
            try:
                barrier.wait(timeout=5)
                reserve_order({'LAST': 1})
                return 'reserved'
            except StockUnavailable:
                return 'unavailable'
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            attempts = [executor.submit(try_reserve) for _ in range(2)]
            self.assertCountEqual([job.result(timeout=10) for job in attempts], ['reserved', 'unavailable'])
        product.refresh_from_db()
        self.assertEqual(product.stock, 0)
        self.assertEqual(Order.objects.get().subtotal_minor, 499)


    def test_concurrent_release_retries_restore_stock_once(self):
        product = Product.objects.create(sku='RETURN', stock=3, unit_price_minor=999)
        order = reserve_order({'RETURN': 2})
        barrier = Barrier(2)

        def try_release():
            try:
                barrier.wait(timeout=5)
                return release_reservation(order.pk)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            attempts = [executor.submit(try_release) for _ in range(2)]
            self.assertCountEqual([job.result(timeout=10) for job in attempts], [True, False])
        product.refresh_from_db()
        self.assertEqual(product.stock, 3)
        self.assertEqual(order.lines.count(), 1)


class ReleaseReservationTests(TestCase):
    def test_releasing_twice_restores_inventory_only_once(self):
        item = Product.objects.create(sku='RESTOCK', stock=3, unit_price_minor=200)
        order = reserve_order({'RESTOCK': 2})
        self.assertTrue(release_reservation(order.pk))
        self.assertFalse(release_reservation(order.pk))
        item.refresh_from_db()
        self.assertEqual(item.stock, 3)
        self.assertEqual(order.lines.count(), 1)

    def test_missing_order_does_not_change_inventory(self):
        item = Product.objects.create(sku='RESTOCK', stock=3, unit_price_minor=200)
        with self.assertRaises(Order.DoesNotExist):
            release_reservation(999)
        item.refresh_from_db()
        self.assertEqual(item.stock, 3)


class CustomerOrderOwnershipTests(TestCase):
    def test_owner_can_read_but_other_customer_cannot(self):
        from django.contrib.auth import get_user_model
        from .services import get_customer_order, reserve_customer_order

        a = get_user_model().objects.create_user(username='owner')
        b = get_user_model().objects.create_user(username='other')
        Product.objects.create(sku='OWNED', stock=2, unit_price_minor=570)
        order = reserve_customer_order(a, {'OWNED': 1})
        self.assertEqual(get_customer_order(a, order.pk).customer_id, a.pk)
        with self.assertRaises(Order.DoesNotExist):
            get_customer_order(b, order.pk)

    def test_anonymous_cannot_create_or_read_orders(self):
        from django.contrib.auth.models import AnonymousUser
        from .services import get_customer_order, reserve_customer_order

        item = Product.objects.create(sku='PRIVATE', stock=2, unit_price_minor=570)
        with self.assertRaises(PermissionError):
            reserve_customer_order(AnonymousUser(), {'PRIVATE': 1})
        with self.assertRaises(PermissionError):
            get_customer_order(AnonymousUser(), 1)
        item.refresh_from_db()
        self.assertEqual(item.stock, 2)
        self.assertFalse(Order.objects.exists())


class ReservationExpiryTests(TestCase):
    def setUp(self):
        self.item = Product.objects.create(sku='STALE', stock=5, unit_price_minor=450)

    def test_stale_unpaid_released_but_fresh_kept(self):
        from django.utils import timezone
        from .services import release_stale_reservations

        old = reserve_order({'STALE': 2})
        fresh = reserve_order({'STALE': 1})
        past = timezone.now() - timezone.timedelta(minutes=45)
        Order.objects.filter(pk=old.pk).update(created_at=past)
        released = release_stale_reservations(timezone.now() - timezone.timedelta(minutes=30))
        self.assertEqual(released, 1)
        self.item.refresh_from_db()
        self.assertEqual(self.item.stock, 4)

    def test_paid_order_never_released_by_sweep(self):
        from django.utils import timezone
        from .services import mark_order_paid, release_stale_reservations

        order = reserve_order({'STALE': 2})
        self.assertTrue(mark_order_paid(order.pk))
        past = timezone.now() - timezone.timedelta(hours=2)
        Order.objects.filter(pk=order.pk).update(created_at=past)
        released = release_stale_reservations(timezone.now() - timezone.timedelta(minutes=30))
        self.assertEqual(released, 0)
        self.item.refresh_from_db()
        self.assertEqual(self.item.stock, 3)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PAID)
        self.assertIsNotNone(order.paid_at)

    def test_paid_order_cannot_be_released_directly(self):
        from .services import mark_order_paid

        order = reserve_order({'STALE': 1})
        mark_order_paid(order.pk)
        with self.assertRaises(ValueError):
            release_reservation(order.pk)
        self.item.refresh_from_db()
        self.assertEqual(self.item.stock, 4)

    def test_released_reservation_cannot_be_paid(self):
        from .services import mark_order_paid

        order = reserve_order({'STALE': 1})
        release_reservation(order.pk)
        with self.assertRaises(ValueError):
            mark_order_paid(order.pk)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.UNPAID)

    def test_mark_paid_twice_is_idempotent(self):
        from .services import mark_order_paid

        order = reserve_order({'STALE': 1})
        self.assertTrue(mark_order_paid(order.pk))
        self.assertFalse(mark_order_paid(order.pk))


@skipUnless(connection.vendor == 'postgresql', 'requires isolated PostgreSQL')
class PostgreSQLExpiryRaceTests(TransactionTestCase):
    def test_concurrent_sweep_and_manual_release_restore_stock_once(self):
        from django.utils import timezone
        from .services import release_stale_reservations

        product = Product.objects.create(sku='RACE', stock=2, unit_price_minor=700)
        order = reserve_order({'RACE': 2})
        past = timezone.now() - timezone.timedelta(hours=1)
        Order.objects.filter(pk=order.pk).update(created_at=past)
        cutoff = timezone.now() - timezone.timedelta(minutes=30)
        barrier = Barrier(2)

        def try_sweep():
            try:
                barrier.wait(timeout=5)
                return release_stale_reservations(cutoff)
            finally:
                connections.close_all()

        def try_manual():
            try:
                barrier.wait(timeout=5)
                return int(release_reservation(order.pk))
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            sweep = executor.submit(try_sweep)
            manual = executor.submit(try_manual)
            self.assertEqual(sweep.result(timeout=10) + manual.result(timeout=10), 1)
        product.refresh_from_db()
        self.assertEqual(product.stock, 2)


class CatalogEndpointTests(TestCase):
    def setUp(self):
        Product.objects.all().delete()

    def test_lists_products_ordered_by_sku(self):
        Product.objects.create(sku='B2', stock=0, unit_price_minor=300)
        Product.objects.create(sku='A1', stock=4, unit_price_minor=150)
        response = self.client.get('/api/products')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'products': [
            {'sku': 'A1', 'unit_price_minor': 150, 'in_stock': True},
            {'sku': 'B2', 'unit_price_minor': 300, 'in_stock': False},
        ]})

    def test_write_methods_are_rejected(self):
        for method in (self.client.post, self.client.put, self.client.patch, self.client.delete):
            with self.subTest(method=method):
                self.assertEqual(method('/api/products').status_code, 405)

    def test_catalog_never_exposes_orders_or_stock_counts(self):
        Product.objects.create(sku='A1', stock=7, unit_price_minor=150)
        reserve_order({'A1': 2})
        response = self.client.get('/api/products')
        self.assertEqual(response.status_code, 200)
        for item in response.json()['products']:
            self.assertEqual(set(item), {'sku', 'unit_price_minor', 'in_stock'})


class OrderEndpointTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from django.test import Client

        self.user = get_user_model().objects.create_user(username='buyer', password='pw')
        Product.objects.create(sku='P1', stock=3, unit_price_minor=800)
        self.client = Client(enforce_csrf_checks=True)

    def _csrf(self):
        response = self.client.get('/api/auth/csrf')
        return response.cookies['csrftoken'].value

    def test_anonymous_cannot_place_order(self):
        response = self.client.post('/api/orders', {'quantities': {'P1': 1}},
                                    content_type='application/json')
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Order.objects.exists())

    def test_missing_csrf_token_is_rejected(self):
        self.client.force_login(self.user)
        response = self.client.post('/api/orders', {'quantities': {'P1': 1}},
                                    content_type='application/json')
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Order.objects.exists())

    def test_authenticated_order_reserves_stock(self):
        self.client.force_login(self.user)
        token = self._csrf()
        response = self.client.post('/api/orders', {'quantities': {'P1': 2}},
                                    content_type='application/json',
                                    HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 201)
        body = response.json()
        order = Order.objects.get(pk=body['order_id'])
        self.assertEqual((order.customer_id, body['subtotal_minor']), (self.user.pk, 1600))
        self.assertEqual(Product.objects.get(sku='P1').stock, 1)

    def test_oversell_returns_409_and_invalid_input_400(self):
        self.client.force_login(self.user)
        token = self._csrf()
        response = self.client.post('/api/orders', {'quantities': {'P1': 9}},
                                    content_type='application/json',
                                    HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 409)
        for payload in ({'quantities': {'P1': 0}}, {'quantities': ['P1']}, 'not-json'):
            with self.subTest(payload=payload):
                response = self.client.post('/api/orders', payload,
                                            content_type='application/json',
                                            HTTP_X_CSRFTOKEN=token)
                self.assertEqual(response.status_code, 400)
        self.assertEqual(Product.objects.get(sku='P1').stock, 3)

    def test_order_detail_owner_only(self):
        from django.contrib.auth import get_user_model

        from .services import reserve_customer_order

        order = reserve_customer_order(self.user, {'P1': 1})
        other = get_user_model().objects.create_user(username='intruder', password='pw')
        self.assertEqual(self.client.get(f'/api/orders/{order.pk}').status_code, 403)
        self.client.force_login(other)
        self.assertEqual(self.client.get(f'/api/orders/{order.pk}').status_code, 404)
        self.client.force_login(self.user)
        response = self.client.get(f'/api/orders/{order.pk}')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['status'], 'unpaid')


class AuthEndpointTests(TestCase):
    def setUp(self):
        from django.test import Client

        Product.objects.create(sku='P1', stock=2, unit_price_minor=800)
        self.client = Client(enforce_csrf_checks=True)

    def _csrf(self):
        return self.client.get('/api/auth/csrf').cookies['csrftoken'].value

    def _post(self, url, payload, token):
        return self.client.post(url, payload, content_type='application/json',
                                HTTP_X_CSRFTOKEN=token)

    def test_register_then_place_order_in_same_session(self):
        token = self._csrf()
        response = self._post('/api/auth/register', {'username': 'sam', 'password': 'topsecret1'}, token)
        self.assertEqual(response.status_code, 201)
        token = self._csrf()  # login rotates the CSRF token
        response = self._post('/api/orders', {'quantities': {'P1': 1}}, token)
        self.assertEqual(response.status_code, 201)

    def test_duplicate_username_and_weak_password_rejected(self):
        token = self._csrf()
        self._post('/api/auth/register', {'username': 'sam', 'password': 'topsecret1'}, token)
        token = self._csrf()  # login rotates the CSRF token
        response = self._post('/api/auth/register', {'username': 'sam', 'password': 'anotherpw9'}, token)
        self.assertEqual(response.status_code, 409)
        for payload in ({'username': 'jo', 'password': 'short'},
                        {'username': 'samepw', 'password': 'samepw'},
                        {'username': 'x'*31, 'password': 'longenough1'},
                        {'username': 5, 'password': 'longenough1'}):
            with self.subTest(payload=payload):
                self.assertEqual(self._post('/api/auth/register', payload, token).status_code, 400)

    def test_login_logout_cycle(self):
        from django.contrib.auth import get_user_model

        get_user_model().objects.create_user(username='lee', password='correctpw9')
        token = self._csrf()
        response = self._post('/api/auth/login', {'username': 'lee', 'password': 'wrongpw99'}, token)
        self.assertEqual(response.status_code, 403)
        response = self._post('/api/auth/login', {'username': 'lee', 'password': 'correctpw9'}, token)
        self.assertEqual(response.status_code, 200)
        token = self._csrf()  # login rotates the CSRF token
        self.assertEqual(self._post('/api/orders', {'quantities': {'P1': 1}}, token).status_code, 201)
        token = self._csrf()
        self.assertEqual(self._post('/api/auth/logout', {}, token).status_code, 200)
        token = self._csrf()  # logout rotates it again
        self.assertEqual(self._post('/api/orders', {'quantities': {'P1': 1}}, token).status_code, 403)

    def test_auth_posts_still_require_csrf(self):
        response = self.client.post('/api/auth/register', {'username': 'nc', 'password': 'nocookiepw1'},
                                    content_type='application/json')
        self.assertEqual(response.status_code, 403)


class StorefrontPageTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from django.test import Client

        self.user = get_user_model().objects.create_user(username='page-buyer', password='pagepw123')
        Product.objects.create(sku='PAGE1', stock=2, unit_price_minor=640)
        self.client = Client(enforce_csrf_checks=True)

    def _csrf(self):
        return self.client.get('/api/auth/csrf').cookies['csrftoken'].value

    def test_catalog_page_lists_products(self):
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'PAGE1')

    def test_anonymous_form_post_rejected(self):
        response = self.client.post('/orders', {'qty_PAGE1': 1})
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Order.objects.exists())

    def test_authenticated_form_post_creates_order_and_redirects(self):
        self.client.force_login(self.user)
        response = self.client.post('/orders', {'qty_PAGE1': 2, 'csrfmiddlewaretoken': self._csrf()})
        self.assertEqual(response.status_code, 302)
        order = Order.objects.get()
        self.assertEqual(order.customer_id, self.user.pk)
        self.assertEqual(Product.objects.get(sku='PAGE1').stock, 0)
        detail = self.client.get(f'/orders/{order.pk}')
        self.assertContains(detail, 'unpaid')

    def test_form_oversell_shows_error_and_keeps_stock(self):
        self.client.force_login(self.user)
        response = self.client.post('/orders', {'qty_PAGE1': 9, 'csrfmiddlewaretoken': self._csrf()})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(Product.objects.get(sku='PAGE1').stock, 2)


class AuthPageTests(TestCase):
    def setUp(self):
        from django.test import Client

        self.client = Client(enforce_csrf_checks=True)

    def _csrf(self):
        return self.client.get('/api/auth/csrf').cookies['csrftoken'].value

    def test_register_page_flow_lands_authenticated(self):
        token = self._csrf()
        response = self.client.post('/accounts/register/submit',
                                    {'username': 'web-user', 'password': 'webpw1234',
                                     'csrfmiddlewaretoken': token})
        self.assertEqual(response.status_code, 302)
        self.assertContains(self.client.get('/'), 'Log out (web-user)')

    def test_login_page_rejects_bad_password_then_accepts(self):
        from django.contrib.auth import get_user_model

        get_user_model().objects.create_user(username='ret', password='rightpw12')
        token = self._csrf()
        response = self.client.post('/accounts/login/submit',
                                    {'username': 'ret', 'password': 'wrongpw12',
                                     'csrfmiddlewaretoken': token})
        self.assertEqual(response.status_code, 403)
        token = self._csrf()
        response = self.client.post('/accounts/login/submit',
                                    {'username': 'ret', 'password': 'rightpw12',
                                     'csrfmiddlewaretoken': token})
        self.assertEqual(response.status_code, 302)
        self.assertContains(self.client.get('/'), 'Log out (ret)')

    def test_logout_page_returns_to_anonymous_catalog(self):
        from django.contrib.auth import get_user_model

        user = get_user_model().objects.create_user(username='out', password='outpw1234')
        self.client.force_login(user)
        token = self._csrf()
        response = self.client.post('/accounts/logout', {'csrfmiddlewaretoken': token})
        self.assertEqual(response.status_code, 302)
        self.assertContains(self.client.get('/'), 'Log in')


class BilingualPageTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model

        self.user = get_user_model().objects.create_user(username='bi', password='bipass123')
        Product.objects.create(sku='BI1', stock=1, unit_price_minor=500)

    def test_catalog_arabic_rtl_and_english_ltr(self):
        ar = self.client.get('/?lang=ar')
        self.assertContains(ar, 'dir="rtl"')
        self.assertContains(ar, 'الكتالوج')
        self.assertContains(ar, 'متوفر')
        en = self.client.get('/?lang=en')
        self.assertContains(en, 'dir="ltr"')
        self.assertContains(en, 'Catalog')

    def test_login_and_register_pages_arabic(self):
        self.assertContains(self.client.get('/accounts/login?lang=ar'), 'تسجيل الدخول')
        self.assertContains(self.client.get('/accounts/register?lang=ar'), 'إنشاء حساب')
        self.assertContains(self.client.get('/accounts/login?lang=ar'), 'dir="rtl"')

    def test_order_page_arabic_for_owner(self):
        from .services import reserve_customer_order

        order = reserve_customer_order(self.user, {'BI1': 1})
        self.client.force_login(self.user)
        response = self.client.get(f'/orders/{order.pk}?lang=ar')
        self.assertContains(response, 'dir="rtl"')
        self.assertContains(response, 'الطلب')

    def test_default_language_is_english(self):
        response = self.client.get('/')
        self.assertContains(response, 'dir="ltr"')


class PolishTests(TestCase):
    def setUp(self):
        Product.objects.all().delete()
        Product.objects.create(sku='POL1', stock=3, unit_price_minor=18900)

    def test_catalog_uses_major_price_and_cards(self):
        response = self.client.get('/')
        self.assertContains(response, '189.00')
        self.assertContains(response, 'class="card"')
        self.assertNotContains(response, 'minor units')

    def test_major_price_filter(self):
        from backend.shop.templatetags.shop_extras import major_price

        self.assertEqual(major_price(18900), '189.00')
        self.assertEqual(major_price(5), '0.05')
        self.assertEqual(major_price(None), '')

    def test_arabic_keeps_rtl_and_translation(self):
        response = self.client.get('/?lang=ar')
        self.assertContains(response, 'dir="rtl"')
        self.assertContains(response, 'الكتالوج')
        self.assertContains(response, 'متوفر')


class OpenGraphTests(TestCase):
    def test_og_image_served_as_png(self):
        response = self.client.get('/og.png')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'image/png')
        self.assertTrue(response.content.startswith(b'\x89PNG'))

    def test_catalog_carries_absolute_og_tags(self):
        response = self.client.get('/')
        for needle in ('property="og:title"', 'property="og:description"',
                       'property="og:image" content="http://testserver/og.png"',
                       'summary_large_image'):
            self.assertContains(response, needle)
