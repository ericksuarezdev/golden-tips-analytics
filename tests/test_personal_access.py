"""Unit tests for the common, dependency-free WSGI privacy boundary."""
import base64
import os
import unittest
from unittest.mock import patch
from wsgiref.util import setup_testing_defaults

from personal_access import protect_personal, personal_mode_enabled


# Synthetic fixture only; never use this in production.
PASSWORD = "example-test:pass"


def authorization(username="admin", password=PASSWORD):
    return "Basic " + base64.b64encode(f"{username}:{password}".encode()).decode()


class PersonalAccessTests(unittest.TestCase):
    def setUp(self):
        self.calls = []

        def downstream(environ, start_response):
            self.calls.append(environ["PATH_INFO"])
            start_response("200 OK", [("Content-Type", "text/plain"),
                                      ("Cache-Control", "public, max-age=60"),
                                      ("Vary", "Accept-Encoding")])
            return [b"content"]

        self.downstream = downstream
        with patch.dict(os.environ, {"GOLDEN_PERSONAL_MODE": "1", "APP_PASSWORD": PASSWORD}):
            self.app = protect_personal(self.downstream)

    def request(self, path="/", method="GET", auth=None, app=None):
        env = {}
        setup_testing_defaults(env)
        env.update(PATH_INFO=path, REQUEST_METHOD=method)
        if auth is not None:
            env["HTTP_AUTHORIZATION"] = auth
        response = {}

        def start(status, headers, exc_info=None):
            response.update(status=status, headers=dict(headers))

        body = b"".join((app or self.app)(env, start))
        return response["status"], response["headers"], body

    def test_denies_every_sensitive_path_before_dispatch(self):
        for path in ("/", "/jornada/", "/datos/", "/archivo/",
                     "/archivo/golden-data/seasons", "/radar/", "/beta/",
                     "/api/events", "/api/v4/players", "/static/app.js",
                     "/registro", "/comercial", "/api/partner/v1/events",
                     "/api/health/", "/api/HEALTH", "/unknown"):
            with self.subTest(path=path):
                status, headers, body = self.request(path)
                self.assertEqual(status, "401 Unauthorized")
                self.assertEqual(headers["Cache-Control"], "private, no-store")
                self.assertIn("WWW-Authenticate", headers)
                self.assertNotIn(b"content", body)
        self.assertEqual(self.calls, [])

    def test_health_exact_path_and_read_only_methods(self):
        for method in ("GET", "HEAD"):
            self.assertEqual(self.request("/api/health", method)[0], "200 OK")
        for method in ("POST", "DELETE", "OPTIONS"):
            self.assertEqual(self.request("/api/health", method)[0], "401 Unauthorized")
        self.assertEqual(self.calls, ["/api/health", "/api/health"])

    def test_admin_password_with_colon(self):
        status, headers, body = self.request(auth=authorization())
        self.assertEqual(status, "200 OK")
        self.assertEqual(headers["Cache-Control"], "private, no-store")
        self.assertEqual(headers["Vary"], "Accept-Encoding, Authorization")
        self.assertEqual(body, b"content")

    def test_rejects_wrong_user_and_password(self):
        for auth in (authorization("guest"), authorization(password="incorrect"),
                     authorization(""), authorization("ADMIN")):
            self.assertEqual(self.request(auth=auth)[0], "401 Unauthorized")
        self.assertEqual(self.calls, [])

    def test_rejects_malformed_auth(self):
        for auth in ("Bearer test", "Basic", "Basic !!!", "Basic Zm9v",
                     "Basic " + "a" * 3000, "Basic YTpi\n", "Basic ☃"):
            self.assertEqual(self.request(auth=auth)[0], "401 Unauthorized")
        self.assertEqual(self.calls, [])

    def test_head_unauthorized_has_no_body(self):
        self.assertEqual(self.request(method="HEAD")[2], b"")

    def test_mutations_require_authentication_too(self):
        for method in ("POST", "PATCH", "PUT", "DELETE"):
            self.assertEqual(self.request("/api/events", method)[0], "401 Unauthorized")
        self.assertEqual(self.calls, [])

    def test_fails_closed_on_invalid_startup_config(self):
        for password in ("", "short", " " * 12, "x" * 257):
            with patch.dict(os.environ, {"GOLDEN_PERSONAL_MODE": "1", "APP_PASSWORD": password}):
                with self.assertRaises(RuntimeError):
                    protect_personal(self.downstream)
        with patch.dict(os.environ, {"GOLDEN_PERSONAL_MODE": "true"}):
            with self.assertRaises(RuntimeError):
                personal_mode_enabled()

    def test_disabled_mode_preserves_existing_behavior(self):
        with patch.dict(os.environ, {"GOLDEN_PERSONAL_MODE": "0"}):
            self.assertIs(protect_personal(self.downstream), self.downstream)
        self.assertEqual(self.request(app=self.downstream)[1]["Cache-Control"],
                         "public, max-age=60")

    def test_double_wrapping_preserves_encoding_and_one_vary_token(self):
        with patch.dict(os.environ, {"GOLDEN_PERSONAL_MODE": "1", "APP_PASSWORD": PASSWORD}):
            double = protect_personal(self.app)
        status, headers, _ = self.request(auth=authorization(), app=double)
        self.assertEqual(status, "200 OK")
        self.assertEqual(headers["Vary"], "Accept-Encoding, Authorization")


if __name__ == "__main__":
    unittest.main()
