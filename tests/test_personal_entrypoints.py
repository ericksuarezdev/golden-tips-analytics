"""Integration checks with the actual service entrypoints (no provider traffic)."""
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

from werkzeug.test import Client
from werkzeug.wrappers import Response
from app import create_app
from test_personal_access import PASSWORD, authorization

ROOT = Path(__file__).resolve().parents[1]


class PersonalEntrypointTests(unittest.TestCase):
    def test_hosted_entrypoints_fail_closed_without_explicit_personal_mode(self):
        for value in (None, "0", "", "true"):
            with self.subTest(value=value), patch.dict(os.environ, {
                "RENDER": "true", "APP_PASSWORD": PASSWORD,
            }, clear=True):
                if value is not None:
                    os.environ["GOLDEN_PERSONAL_MODE"] = value
                with self.assertRaises(RuntimeError):
                    runpy.run_path(str(ROOT / "run.py"))
                with self.assertRaises(RuntimeError):
                    create_app({"TESTING": True})

    def test_standalone_server_denies_anonymous_routes(self):
        with patch.dict(os.environ, {"GOLDEN_PERSONAL_MODE": "1", "APP_PASSWORD": PASSWORD}):
            # Fresh namespace, without changing the imported run module in other tests.
            standalone = runpy.run_path(str(ROOT / "run.py"))["app"]
        client = Client(standalone, Response)
        for path in ("/?sport=nba", "/index.html", "/signals/home/", "/signals/home.js", "/signals/trends/", "/jornada/", "/datos/", "/archivo/golden-data/seasons",
                     "/radar/", "/beta/"):
            with self.subTest(path=path):
                response = client.get(path)
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.headers["Cache-Control"], "private, no-store")
        self.assertEqual(client.get("/api/health").status_code, 200)
        home = client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertIn("Iniciar sesión", home.get_data(as_text=True))
        self.assertIn('href="/signals/home/"', home.get_data(as_text=True))
        self.assertNotIn("WWW-Authenticate", home.headers)
        self.assertEqual(home.headers["Cache-Control"], "no-store")
        self.assertEqual(client.head("/").data, b"")
        self.assertEqual(client.post("/").status_code, 401)
        owner_home = client.get("/", headers={"Authorization": authorization()})
        self.assertEqual(owner_home.data, home.data)
        with patch.dict(os.environ, {"GOLDEN_PERSONAL_MODE": "1", "APP_PASSWORD": PASSWORD}):
            self.assertEqual(client.get("/signals/trends/", headers={"Authorization": authorization()}).status_code, 200)
            new_home=client.get("/signals/home/", headers={"Authorization": authorization()})
            self.assertEqual(new_home.status_code, 200)
            self.assertIn("<h1>Inicio</h1>", new_home.get_data(as_text=True))
            self.assertIn('id="home-dashboard"', new_home.get_data(as_text=True))
            self.assertIn("data:image/png;base64,", new_home.get_data(as_text=True))
        response = client.get("/radar/", headers={"Authorization": authorization()})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "private, no-store")

    def test_flask_factory_disables_commercial_routes_and_requires_admin(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {
            "GOLDEN_PERSONAL_MODE": "1", "APP_PASSWORD": PASSWORD,
            "COMMERCIAL_ENABLED": "1", "PUBLIC_ARCHIVE": "1", "PUBLIC_REAL_DATA": "1",
            "COMMERCIAL_API_REAL": "1", "DI_DSN": "",
            "GOLDEN_DATA_PRODUCTION_DB": "", "GOLDEN_DATA_LAB_DB": "",
            "AUTO_SYNC": "0", "GOLDEN_SYNC": "0",
        }):
            app = create_app({"TESTING": True,
                              "DATABASE_TARGET": str(Path(directory) / "real.db"),
                              "DEMO_TARGET": str(Path(directory) / "demo.db")})
            self.assertFalse(app.config["COMMERCIAL_ENABLED"])
            self.assertFalse(app.config["PUBLIC_ARCHIVE"])
            self.assertFalse(app.config["PUBLIC_REAL_DATA"])
            self.assertFalse(app.config["COMMERCIAL_API_REAL"])
            client = app.test_client()
            self.assertEqual(client.get("/api/health").status_code, 200)
            for path in ("/", "/registro", "/api/events", "/api/v4/players"):
                self.assertEqual(client.get(path).status_code, 401)
            headers = {"Authorization": authorization()}
            self.assertEqual(client.get("/api/sports", headers=headers).status_code, 200)
            for path in ("/registro", "/comercial", "/api/partner/v1/events"):
                self.assertEqual(client.get(path, headers=headers).status_code, 404)


if __name__ == "__main__":
    unittest.main()

