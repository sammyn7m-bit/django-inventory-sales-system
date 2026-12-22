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
        self.supplier = Supplier.objects.create(
            name="Alpha Electronics",
            phone="0700000001",
            email="alpha@example.com",
        )

        # In stock (above threshold)
        self.laptop = self._create_product(
            name="Pro Laptop 14",
            sku="LAP-1400",
            stock=10,
            threshold=5,
        )
        # Low stock (at threshold)
        self.mouse = self._create_product(
            name="Wireless Mouse",
            sku="MSE-200",
            stock=5,
            threshold=5,
        )
        # Low stock (below threshold)
        self.cable = self._create_product(
            name="USB-C Cable",
            sku="CBL-050",
            stock=2,
            threshold=5,
        )
        # Out of stock (no movements)
        self.monitor = self._create_product(
            name="UltraWide Monitor",
            sku="MON-900",
            stock=0,
            threshold=5,
        )
        # Inactive product (must never appear in public catalog)
        self.hidden = self._create_product(
            name="Discontinued Laptop",
            sku="LAP-OLD",
            stock=20,
            threshold=5,
            is_active=False,
        )

        self.url = reverse("product_catalog")

    def _create_product(
        self,
        name,
        sku,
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
            supplier=self.supplier,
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
        self.assertContains(response, "Awesome Electronics")
        self.assertContains(response, "Space Grotesk")
        self.assertContains(response, "Plus Jakarta Sans")
        self.assertContains(response, 'enterkeyhint="search"')
        self.assertContains(response, "<svg")
        self.assertNotContains(response, 'type="submit"')
        self.assertNotContains(response, 'name="stock"')
        self.assertNotContains(response, 'name="supplier"')
        names = [p.name for p in response.context["products"]]
        self.assertEqual(
            names,
            ["Pro Laptop 14", "USB-C Cable", "UltraWide Monitor", "Wireless Mouse"],
        )
        self.assertNotIn(self.hidden, response.context["products"])

    def test_search_by_name_is_case_insensitive(self):
        response = self.client.get(self.url, {"q": "  laptop  "}, secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["products"]), [self.laptop])
        self.assertEqual(response.context["search_query"], "laptop")
        self.assertTrue(response.context["has_active_search"])

    def test_search_by_sku_is_case_insensitive(self):
        response = self.client.get(self.url, {"q": "mse-20"}, secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["products"]), [self.mouse])

    def test_stock_badges_render_correctly(self):
        response = self.client.get(self.url, secure=True)
        self.assertContains(response, "In Stock")
        self.assertContains(response, "Low Stock")
        self.assertContains(response, "Out of Stock")

    def test_empty_search_results_show_clear_option(self):
        response = self.client.get(self.url, {"q": "nonexistent-item"}, secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No Matching Products")
        self.assertContains(response, "Clear search")

    def test_truly_empty_catalog_message(self):
        StockMovement.objects.all().delete()
        Product.objects.all().delete()
        response = self.client.get(self.url, secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No Products Available")

    def test_pagination_and_search_persistence(self):
        for i in range(1, 16):
            self._create_product(
                name=f"Widget {i:02d}",
                sku=f"WDG-{i:02d}",
                stock=10,
                threshold=3,
            )

        page_1 = self.client.get(self.url, {"q": "Widget"}, secure=True)
        self.assertEqual(page_1.status_code, 200)
        self.assertTrue(page_1.context["is_paginated"])
        self.assertEqual(len(page_1.context["products"]), 12)
        self.assertEqual(page_1.context["paginator"].num_pages, 2)
        self.assertContains(page_1, "Page 1 of 2")
        self.assertContains(page_1, "Showing 1–12 of 15 products")

        parsed = parse_qs(urlparse("?" + page_1.context["filter_query"]).query)
        self.assertEqual(parsed["q"], ["Widget"])
        expected_query = escape(f'?{page_1.context["filter_query"]}&page=2')
        self.assertContains(page_1, expected_query)

        page_2 = self.client.get(self.url, {"q": "Widget", "page": "2"}, secure=True)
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
                stock=7,
            )

        # Expect exactly 2 queries: paginator COUNT and page SELECT with Sum annotation.
        with self.assertNumQueries(2):
            response = self.client.get(self.url, secure=True)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(len(response.context["products"]), 12)
