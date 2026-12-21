
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from inventory.models import Supplier, Product, StockMovement


class ProductModelTests(TestCase):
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

    def test_product_string_representation(self):
        self.assertEqual(
            str(self.product),
            "Keyboard (KB001)",
        )

    def test_stock_starts_at_zero(self):
        self.assertEqual(
            self.product.stock_on_hand,
            0,
        )

    def test_receipt_increases_stock(self):
        StockMovement.objects.create(
            product=self.product,
            movement_type=StockMovement.RECEIPT,
            qty_change=10,
        )

        self.assertEqual(
            self.product.stock_on_hand,
            10,
        )

    def test_sale_reduces_stock(self):
        StockMovement.objects.create(
            product=self.product,
            movement_type=StockMovement.RECEIPT,
            qty_change=10,
        )

        StockMovement.objects.create(
            product=self.product,
            movement_type=StockMovement.SALE,
            qty_change=-3,
        )

        self.assertEqual(
            self.product.stock_on_hand,
            7,
        )

    def test_zero_movement_is_rejected_by_database(self):
        # Database constraints must reject invalid ledger entries.
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                StockMovement.objects.create(
                    product=self.product,
                    movement_type=StockMovement.RECEIPT,
                    qty_change=0,
                )

    def test_product_with_movements_cannot_be_deleted(self):
        StockMovement.objects.create(
            product=self.product,
            movement_type=StockMovement.RECEIPT,
            qty_change=10,
        )

        with self.assertRaises(Exception):
            self.product.delete()

