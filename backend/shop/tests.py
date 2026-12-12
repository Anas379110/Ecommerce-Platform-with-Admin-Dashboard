from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless

from django.db import connection, connections
from django.test import TestCase, TransactionTestCase
from .models import Order, Product
from .services import StockUnavailable, release_reservation, reserve_order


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
