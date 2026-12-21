
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase

from inventory.models import Supplier, Product
from inventory.services import (
    add_stock,
    sell_stock,
    adjust_stock,
)


class StockServiceTests(TestCase):
    def setUp(self):
        self.supplier = Supplier.objects.create(
            name="Test Supplier",
            phone="0700000000",
        )

        self.product = Product.objects.create(
            name="Keyboard",
            sku="KB001",
            cost_price=Decimal("500.00"),
            selling_price=Decimal("800.00"),
            supplier=self.supplier,
        )

    def test_add_stock(self):
        add_stock(self.product, 10)

        self.assertEqual(
            self.product.stock_on_hand,
            10,
        )

    def test_sell_stock(self):
        add_stock(self.product, 10)
        sell_stock(self.product, 3)

        self.assertEqual(
            self.product.stock_on_hand,
            7,
        )

    def test_insufficient_stock_is_rejected(self):
        add_stock(self.product, 5)

        with self.assertRaises(ValidationError):
            sell_stock(self.product, 6)

        self.assertEqual(
            self.product.stock_on_hand,
            5,
        )

    def test_zero_quantity_is_rejected(self):
        with self.assertRaises(ValidationError):
            add_stock(self.product, 0)

    def test_negative_quantity_is_rejected(self):
        with self.assertRaises(ValidationError):
            sell_stock(self.product, -3)

    def test_decimal_quantity_is_rejected(self):
        with self.assertRaises(ValidationError):
            add_stock(self.product, 2.5)

    def test_adjust_stock(self):
        add_stock(self.product, 10)

        adjust_stock(
            self.product,
            7,
            note="Physical stock count",
        )

        self.assertEqual(
            self.product.stock_on_hand,
            7,
        )

