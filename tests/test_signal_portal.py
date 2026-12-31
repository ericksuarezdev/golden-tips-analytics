"""Tests of the production standalone entrypoint, with synthetic data only."""
import os
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch
from werkzeug.test import Client
from werkzeug.wrappers import Response
from test_personal_access import PASSWORD, authorization
from test_signal_lab import row

ROOT = Path(__file__).resolve().parents[1]
ENDPOINT = "/api/analytics/signals/evaluate-history"


class SignalPortalTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"GOLDEN_PERSONAL_MODE": "1", "APP_PASSWORD": PASSWORD})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.client = Client(runpy.run_path(str(ROOT / "run.py"))["app"], Response)
        self.headers = {"Authorization": authorization()}
        self.payload = {"sport": "nba", "market": "synthetic", "model_version": "test",
                        "records": [row()]}

    def post(self, **kwargs):
        return self.client.post(ENDPOINT, headers=self.headers, **kwargs)

    def test_private_routes(self):
        for path in ("/signals/", "/signals/panel.js", ENDPOINT):
            self.assertEqual(self.client.get(path).status_code, 401)
        self.assertEqual(self.client.post(ENDPOINT, json=self.payload).status_code, 401)
        for path in ("/signals/", "/signals/panel.js"):
            response = self.client.get(path, headers=self.headers)
            self.assertEqual(response.status_code, 200)
            self.assertIn("no-store", response.headers["Cache-Control"])
            self.assertIn("frame-ancestors 'none'", response.headers["Content-Security-Policy"])
            self.assertNotIn("Access-Control-Allow-Origin", response.headers)
        self.assertEqual(self.client.head("/signals/", headers=self.headers).data, b"")

    def test_valid_evaluation_without_certification(self):
        response = self.post(json=self.payload)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["samples"], 1)
        self.assertEqual(response.json["status"], "insufficient_sample")
        self.assertEqual(response.json["qualification"], "not_certified")
        self.assertNotIn("records", response.json)

    def test_malformed_duplicate_and_non_json(self):
        self.assertEqual(self.post(data="{", content_type="application/json").status_code, 400)
        self.assertEqual(self.post(data="plain", content_type="text/plain").status_code, 415)
        self.assertEqual(self.post(json={}).status_code, 400)
        self.payload["records"].append(row())
        self.assertEqual(self.post(json=self.payload).status_code, 400)

    def test_oversized(self):
        self.assertEqual(self.post(data=b" " * (2 * 1024 * 1024 + 1),
                                  content_type="application/json").status_code, 413)

    def test_cross_origin_and_demo_rejected(self):
        for extra in ({"Origin": "https://unrelated.example"},
                      {"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"}):
            response = self.client.post(ENDPOINT, json=self.payload, headers={**self.headers, **extra})
            self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.post(ENDPOINT, json=self.payload,
            headers={**self.headers, "X-Data-Mode": "demo"}).status_code, 400)
        self.assertEqual(self.client.post(ENDPOINT, json=self.payload,
            headers={**self.headers, "Origin": "http://localhost", "Sec-Fetch-Site": "same-origin"}).status_code, 200)

    def test_personal_navigation_marker(self):
        home = self.client.get("/", headers=self.headers)
        self.assertEqual(home.status_code, 200)
        self.assertIn(b'href="/signals/home/"', home.data)
        self.assertEqual(self.client.get("/signals/home/").status_code, 401)
        self.assertEqual(self.client.get("/signals/home.js").status_code, 401)
        landing = self.client.get("/signals/home/", headers=self.headers)
        self.assertEqual(landing.status_code, 200)
        self.assertIn(b"<h1>Inicio</h1>", landing.data)
        self.assertIn(b'id="home-dashboard"', landing.data)
        self.assertIn(b"data:image/png;base64,", landing.data)
        self.assertEqual(self.client.get("/signals/trends/").status_code, 401)
        workspace = self.client.get("/signals/trends/", headers=self.headers)
        self.assertEqual(workspace.status_code, 200)
        self.assertIn(b'Centro de an', workspace.data)
        response = self.client.get("/archivo/", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'data-personal-mode="1"', response.data)
        dashboard = self.client.get("/archivo/dashboard-live.js", headers=self.headers)
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn(b'/signals/', dashboard.data)

    def test_legacy_mode_does_not_serve_panel(self):
        with patch.dict(os.environ, {"GOLDEN_PERSONAL_MODE": "0"}):
            legacy = Client(runpy.run_path(str(ROOT / "run.py"))["app"], Response)
            self.assertEqual(legacy.get("/signals/").status_code, 404)
            self.assertNotEqual(legacy.post(ENDPOINT, json=self.payload).status_code, 200)
            self.assertNotIn(b'data-personal-mode="1"', legacy.get("/").data)


if __name__ == "__main__":
    unittest.main()

