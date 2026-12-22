import json
import tempfile
from pathlib import Path

from django.core.management import call_command
from django.test import SimpleTestCase, override_settings
from django.urls import reverse


TEST_STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}


@override_settings(STORAGES=TEST_STORAGES)
class PWAEndpointTests(SimpleTestCase):
    def test_manifest_returns_valid_json_and_required_fields(self):
        response = self.client.get(reverse("manifest"), secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response["Content-Type"],
            "application/manifest+json; charset=utf-8",
        )
        self.assertEqual(response["Cache-Control"], "no-cache")

        data = json.loads(response.content.decode("utf-8"))
        self.assertEqual(data["id"], "/")
        self.assertEqual(data["name"], "Awesome Electronics")
        self.assertEqual(data["short_name"], "Awesome")
        self.assertEqual(data["start_url"], "/")
        self.assertEqual(data["scope"], "/")
        self.assertEqual(data["display"], "standalone")
        self.assertEqual(data["theme_color"], "#2563eb")
        self.assertEqual(data["background_color"], "#ffffff")

        icons = data["icons"]
        self.assertGreaterEqual(len(icons), 4)
        purposes = {(icon["sizes"], icon["purpose"]) for icon in icons}
        self.assertIn(("192x192", "any"), purposes)
        self.assertIn(("512x512", "any"), purposes)
        self.assertIn(("192x192", "maskable"), purposes)
        self.assertIn(("512x512", "maskable"), purposes)
        for icon in icons:
            self.assertEqual(icon["type"], "image/png")
            self.assertTrue(icon["src"].startswith("/static/images/icons/"))

    def test_service_worker_endpoint_and_headers(self):
        response = self.client.get(reverse("sw.js"), secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/javascript; charset=utf-8")
        self.assertEqual(response["Cache-Control"], "no-cache")
        self.assertEqual(response["Service-Worker-Allowed"], "/")

        body = response.content.decode("utf-8")
        self.assertIn("skipWaiting()", body)
        self.assertIn("clients.claim()", body)
        self.assertIn("const OFFLINE_URL = '/offline/';", body)
        self.assertIn("const MANIFEST_URL = '/manifest.json';", body)
        self.assertIn("event.request.method !== 'GET'", body)
        self.assertIn("url.origin !== self.location.origin", body)
        self.assertNotIn("/static/manifest.json", body)

    def test_offline_page_is_self_contained(self):
        response = self.client.get(reverse("offline"), secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/html; charset=utf-8")
        self.assertEqual(response["Cache-Control"], "no-cache")

        body = response.content.decode("utf-8")
        self.assertIn("You're offline", body)
        self.assertIn("#2563eb", body)
        self.assertNotIn("cdn.tailwindcss.com", body)

    def test_pwa_endpoints_reject_post(self):
        for name in ("manifest", "sw.js", "offline"):
            with self.subTest(endpoint=name):
                response = self.client.post(reverse(name), secure=True)
                self.assertEqual(response.status_code, 405)

    def test_manifest_and_sw_share_hashed_static_urls_in_production(self):
        with tempfile.TemporaryDirectory() as static_root:
            with override_settings(
                DEBUG=False,
                STATIC_ROOT=Path(static_root),
                STORAGES={
                    "default": {
                        "BACKEND": "django.core.files.storage.FileSystemStorage",
                    },
                    "staticfiles": {
                        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
                    },
                },
            ):
                call_command("collectstatic", interactive=False, verbosity=0)

                manifest_resp = self.client.get(reverse("manifest"), secure=True)
                sw_resp = self.client.get(reverse("sw.js"), secure=True)

                manifest_data = json.loads(manifest_resp.content.decode("utf-8"))
                sw_body = sw_resp.content.decode("utf-8")

                icon_srcs = {icon["src"] for icon in manifest_data["icons"]}
                self.assertEqual(len(icon_srcs), 2)
                for src in icon_srcs:
                    self.assertRegex(
                        src,
                        r"^/static/images/icons/icon-(192x192|512x512)\.[0-9a-f]+\.png$",
                    )
                    self.assertIn(src, sw_body)
                    collected_file = Path(static_root) / src.removeprefix("/static/")
                    self.assertTrue(collected_file.exists(), f"Missing {collected_file}")

    def test_static_manifest_file_removed(self):
        static_manifest = Path(__file__).resolve().parent.parent / "static" / "manifest.json"
        self.assertFalse(static_manifest.exists())
