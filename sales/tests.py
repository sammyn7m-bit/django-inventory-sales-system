from decimal import Decimal
from html import escape
from urllib.parse import parse_qs, urlparse

from django.test import TestCase, override_settings
from django.urls import reverse

from inventory.models import Product, StockMovement, Supplier

TEST_STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}


@override_settings(STORAGES=TEST_STORAGES)
class ProductCatalogViewTests(TestCase):
    def setUp(self):
        self.supplier_a = Supplier.objects.create(
            name="Alpha Electronics",
            phone="0700000001",
            email="alpha@example.com",
        )
        self.supplier_b = Supplier.objects.create(
            name="Beta Distributors",
            phone="0700000002",
            email="beta@example.com",
        )
        self.inactive_supplier = Supplier.objects.create(
            name="Inactive Supplier",
            phone="0700000003",
            email="inactive@example.com",
        )

        # In stock (above threshold)
        self.laptop = self._create_product(
            name="Pro Laptop 14",
            sku="LAP-1400",
            supplier=self.supplier_a,
            stock=10,
            threshold=5,
        )
        # Low stock (at threshold)
        self.mouse = self._create_product(
            name="Wireless Mouse",
            sku="MSE-200",
            supplier=self.supplier_a,
            stock=5,
            threshold=5,
        )
        # Low stock (below threshold)
        self.cable = self._create_product(
            name="USB-C Cable",
            sku="CBL-050",
            supplier=self.supplier_b,
            stock=2,
            threshold=5,
        )
        # Out of stock (no movements)
        self.monitor = self._create_product(
            name="UltraWide Monitor",
            sku="MON-900",
            supplier=self.supplier_b,
            stock=0,
            threshold=5,
        )
        # Inactive product (must never appear in public catalog)
        self.hidden = self._create_product(
            name="Discontinued Laptop",
            sku="LAP-OLD",
            supplier=self.inactive_supplier,
            stock=20,
            threshold=5,
            is_active=False,
        )

        self.url = reverse("product_catalog")

    def _create_product(
        self,
        name,
        sku,
        supplier,
        stock=0,
        threshold=5,
        is_active=True,
    ):
        product = Product.objects.create(
            name=name,
            sku=sku,
            cost_price=Decimal("100.00"),
            selling_price=Decimal("150.00"),
            low_stock_threshold=threshold,
            supplier=supplier,
            is_active=is_active,
        )
        if stock > 0:
            StockMovement.objects.create(
                product=product,
                movement_type=StockMovement.RECEIPT,
                qty_change=stock,
                note="Initial stock",
            )
        return product

    def test_catalog_shows_only_active_products_and_preserves_branding(self):
        response = self.client.get(self.url, secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "<title>Home | Stock&Sales Co.</title>", html=False)
        self.assertContains(response, "Shop Products")
        names = [p.name for p in response.context["products"]]
        self.assertEqual(
            names,
            ["Pro Laptop 14", "USB-C Cable", "UltraWide Monitor", "Wireless Mouse"],
        )
        self.assertNotIn(self.hidden, response.context["products"])
        # Suppliers dropdown includes only suppliers with active products
        self.assertEqual(
            list(response.context["suppliers"]),
            [self.supplier_a, self.supplier_b],
        )

    def test_search_by_name_is_case_insensitive(self):
        response = self.client.get(self.url, {"q": "  laptop  "}, secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["products"]), [self.laptop])
        self.assertEqual(response.context["search_query"], "laptop")
        self.assertTrue(response.context["has_active_filters"])

    def test_search_by_sku_is_case_insensitive(self):
        response = self.client.get(self.url, {"q": "mse-20"}, secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["products"]), [self.mouse])

    def test_stock_availability_filters_individually(self):
        in_stock = self.client.get(self.url, {"stock": "in_stock"}, secure=True)
        self.assertEqual(
            {p.pk for p in in_stock.context["products"]},
            {self.laptop.pk, self.mouse.pk, self.cable.pk},
        )

        low_stock = self.client.get(self.url, {"stock": "low_stock"}, secure=True)
        self.assertEqual(
            {p.pk for p in low_stock.context["products"]},
            {self.mouse.pk, self.cable.pk},
        )
        self.assertContains(low_stock, "Low Stock")

        out_of_stock = self.client.get(self.url, {"stock": "out_of_stock"}, secure=True)
        self.assertEqual(
            {p.pk for p in out_of_stock.context["products"]},
            {self.monitor.pk},
        )

    def test_supplier_filter_individually(self):
        response = self.client.get(
            self.url,
            {"supplier": str(self.supplier_b.pk)},
            secure=True,
        )
        self.assertEqual(
            {p.pk for p in response.context["products"]},
            {self.cable.pk, self.monitor.pk},
        )

    def test_search_and_multiple_filters_combine(self):
        response = self.client.get(
            self.url,
            {
                "q": "u",
                "stock": "low_stock",
                "supplier": str(self.supplier_b.pk),
            },
            secure=True,
        )
        self.assertEqual(list(response.context["products"]), [self.cable])

    def test_invalid_filter_values_are_safely_ignored(self):
        response = self.client.get(
            self.url,
            {"stock": "bogus", "supplier": "not-a-number"},
            secure=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["products"]), 4)
        self.assertFalse(response.context["has_active_filters"])

    def test_empty_search_results_show_clear_option(self):
        response = self.client.get(self.url, {"q": "nonexistent-item"}, secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No Matching Products")
        self.assertContains(response, "Clear search and filters")

    def test_truly_empty_catalog_message(self):
        StockMovement.objects.all().delete()
        Product.objects.all().delete()
        response = self.client.get(self.url, secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No Products Available")

    def test_pagination_and_parameter_persistence(self):
        # Create 15 additional matching products (total 15 matching "Widget")
        for i in range(1, 16):
            self._create_product(
                name=f"Widget {i:02d}",
                sku=f"WDG-{i:02d}",
                supplier=self.supplier_a,
                stock=10,
                threshold=3,
            )

        page_1 = self.client.get(
            self.url,
            {"q": "Widget", "stock": "in_stock", "supplier": str(self.supplier_a.pk)},
            secure=True,
        )
        self.assertEqual(page_1.status_code, 200)
        self.assertTrue(page_1.context["is_paginated"])
        self.assertEqual(len(page_1.context["products"]), 12)
        self.assertEqual(page_1.context["paginator"].num_pages, 2)
        self.assertContains(page_1, "Page 1 of 2")
        self.assertContains(page_1, "Showing 1–12 of 15 products")

        parsed = parse_qs(urlparse("?" + page_1.context["filter_query"]).query)
        self.assertEqual(parsed["q"], ["Widget"])
        self.assertEqual(parsed["stock"], ["in_stock"])
        self.assertEqual(parsed["supplier"], [str(self.supplier_a.pk)])
        expected_query = escape(f'?{page_1.context["filter_query"]}&page=2')
        self.assertContains(page_1, expected_query)

        page_2 = self.client.get(
            self.url,
            {
                "q": "Widget",
                "stock": "in_stock",
                "supplier": str(self.supplier_a.pk),
                "page": "2",
            },
            secure=True,
        )
        self.assertEqual(page_2.status_code, 200)
        self.assertEqual(len(page_2.context["products"]), 3)
        self.assertContains(page_2, "Page 2 of 2")
        self.assertContains(page_2, "Showing 13–15 of 15 products")

        page_1_ids = {p.pk for p in page_1.context["products"]}
        page_2_ids = {p.pk for p in page_2.context["products"]}
        self.assertEqual(page_1_ids.intersection(page_2_ids), set())

    def test_invalid_and_out_of_range_page_numbers_handled_gracefully(self):
        for i in range(1, 16):
            self._create_product(
                name=f"Gadget {i:02d}",
                sku=f"GDG-{i:02d}",
                supplier=self.supplier_a,
                stock=8,
            )

        for bad_page in ("abc", "0", "-3", ""):
            with self.subTest(page=bad_page):
                resp = self.client.get(self.url, {"page": bad_page}, secure=True)
                self.assertEqual(resp.status_code, 200)
                self.assertEqual(resp.context["page_obj"].number, 1)

        out_of_range = self.client.get(self.url, {"page": "999"}, secure=True)
        self.assertEqual(out_of_range.status_code, 200)
        self.assertEqual(out_of_range.context["page_obj"].number, 2)

    def test_catalog_avoids_n_plus_one_queries(self):
        for i in range(1, 13):
            self._create_product(
                name=f"Item {i:02d}",
                sku=f"ITM-{i:02d}",
                supplier=self.supplier_a,
                stock=7,
            )

        # Expect exactly 3 queries: paginator COUNT, page SELECT with Sum annotation, suppliers dropdown.
        with self.assertNumQueries(3):
            response = self.client.get(self.url, secure=True)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(len(response.context["products"]), 12)
