from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless

from django.db import connection, connections
from django.test import TestCase, TransactionTestCase
from .models import Order, Product
from .services import StockUnavailable, reserve_order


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
