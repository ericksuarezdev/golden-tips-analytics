"""Unit tests for the common, dependency-free WSGI privacy boundary."""
import base64
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from wsgiref.util import setup_testing_defaults

from personal_access import (protect_personal, personal_mode_enabled,
                             MAX_FAILURES_PER_PEER, MAX_FAILURES_GLOBAL,
                             FAILURE_WINDOW_SECONDS)


# Synthetic fixture only; never use this in production.
PASSWORD = "example-test:pass"


def authorization(username="admin", password=PASSWORD):
    return "Basic " + base64.b64encode(f"{username}:{password}".encode()).decode()


class PersonalAccessTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.now = 1000.0

        def downstream(environ, start_response):
            self.calls.append(environ["PATH_INFO"])
            start_response("200 OK", [("Content-Type", "text/plain"),
                                      ("Cache-Control", "public, max-age=60"),
                                      ("Vary", "Accept-Encoding")])
            return [b"content"]

        self.downstream = downstream
        with patch.dict(os.environ, {"GOLDEN_PERSONAL_MODE": "1", "APP_PASSWORD": PASSWORD}):
            self.app = protect_personal(self.downstream, clock=lambda: self.now)

    def request(self, path="/", method="GET", auth=None, app=None,
                peer="192.0.2.1", forwarded=None, query="", script_name=""):
        env = {}
        setup_testing_defaults(env)
        env.update(PATH_INFO=path, REQUEST_METHOD=method, REMOTE_ADDR=peer,
                   QUERY_STRING=query, SCRIPT_NAME=script_name)
        if forwarded is not None:
            env['HTTP_X_FORWARDED_FOR'] = forwarded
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

    def test_static_welcome_only_exempts_exact_queryless_root(self):
        from pathlib import Path
        page = (Path(__file__).resolve().parents[1] / "public" / "welcome.html").read_bytes()
        with patch.dict(os.environ, {"GOLDEN_PERSONAL_MODE": "1", "APP_PASSWORD": PASSWORD}):
            guarded = protect_personal(self.downstream, landing_page=page)
        status, headers, body = self.request(app=guarded)
        self.assertEqual(status, "200 OK")
        self.assertEqual(body, page)
        self.assertIn(b'Iniciar sesi', body)
        self.assertIn(b'href="/signals/home/"', body)
        self.assertNotIn("WWW-Authenticate", headers)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertIn("default-src 'none'", headers["Content-Security-Policy"])
        self.assertEqual(self.request(method="HEAD", app=guarded)[2], b"")
        for path, method, query, script in (
            ("/", "POST", "", ""), ("/", "GET", "sport=nba", ""),
            ("/", "GET", "", "/beta"), ("/index.html", "GET", "", ""),
            ("/signals/home/", "GET", "", ""), ("/signals/home.js", "GET", "", ""),
            ("/signals/trends/", "GET", "", ""), ("/signals/trends.js", "GET", "", ""),
            ("/signals/trends/series", "GET", "", ""), ("/datos/", "GET", "", ""),
            ("/public/welcome.html", "GET", "", ""), ("//", "GET", "", ""),
        ):
            with self.subTest(path=path, method=method, query=query, script=script):
                self.assertEqual(self.request(path, method, app=guarded, query=query,
                                              script_name=script)[0], "401 Unauthorized")
        self.assertEqual(self.calls, [])
        self.assertEqual(self.request("/signals/trends/", auth=authorization(),
                                      app=guarded)[0], "200 OK")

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

    def test_render_requires_explicit_personal_mode(self):
        for value in (None, "0", "", "true"):
            with self.subTest(value=value), patch.dict(os.environ, {
                "RENDER": "true", "APP_PASSWORD": PASSWORD,
            }, clear=True):
                if value is not None:
                    os.environ["GOLDEN_PERSONAL_MODE"] = value
                with self.assertRaises(RuntimeError):
                    personal_mode_enabled()
                with self.assertRaises(RuntimeError):
                    protect_personal(self.downstream)

        with patch.dict(os.environ, {
            "RENDER": "true", "GOLDEN_PERSONAL_MODE": "1", "APP_PASSWORD": PASSWORD,
        }, clear=True):
            self.assertTrue(personal_mode_enabled())
            guarded = protect_personal(self.downstream)
        self.assertEqual(self.request(app=guarded)[0], "401 Unauthorized")

    def test_local_archive_default_remains_available(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(personal_mode_enabled())
            self.assertIs(protect_personal(self.downstream), self.downstream)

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


    def test_peer_limit_blocks_verification_until_window_expires(self):
        wrong = authorization(password="incorrect")
        for _ in range(MAX_FAILURES_PER_PEER):
            self.assertEqual(self.request(auth=wrong)[0], "401 Unauthorized")
        with patch("personal_access._matches") as verifier:
            status, headers, body = self.request(auth=authorization())
            self.assertEqual(status, "429 Too Many Requests")
            self.assertEqual(headers["Retry-After"], str(FAILURE_WINDOW_SECONDS))
            self.assertEqual(headers["Cache-Control"], "private, no-store")
            self.assertEqual(headers["Vary"], "Authorization")
            self.assertNotIn("WWW-Authenticate", headers)
            self.assertNotIn(b"content", body)
            verifier.assert_not_called()
        self.assertEqual(self.calls, [])
        self.now += FAILURE_WINDOW_SECONDS
        self.assertEqual(self.request(auth=authorization())[0], "200 OK")

    def test_peer_isolation_and_untrusted_forwarded_for(self):
        wrong = authorization(password="incorrect")
        for attempt in range(MAX_FAILURES_PER_PEER):
            self.assertEqual(self.request(auth=wrong, forwarded=f"198.51.100.{attempt}")[0],
                             "401 Unauthorized")
        self.assertEqual(self.request(auth=wrong, forwarded="203.0.113.99")[0],
                         "429 Too Many Requests")
        self.assertEqual(self.request(auth=authorization(), peer="192.0.2.2")[0],
                         "200 OK")

    def test_global_limit_blocks_rotating_source_addresses(self):
        for attempt in range(MAX_FAILURES_GLOBAL):
            self.assertEqual(self.request(auth=authorization(password="wrong"),
                                          peer=f"192.0.2.{attempt+1}")[0],
                             "401 Unauthorized")
        self.assertEqual(self.request(auth=authorization(), peer="198.51.100.1")[0],
                         "429 Too Many Requests")
        # Render health checks must remain available even under attack.
        self.assertEqual(self.request("/api/health")[0], "200 OK")
        self.now += FAILURE_WINDOW_SECONDS
        self.assertEqual(self.request(auth=authorization(), peer="198.51.100.1")[0],
                         "200 OK")

    def test_anonymous_challenges_do_not_consume_attempt_budget(self):
        for _ in range(MAX_FAILURES_GLOBAL + 5):
            self.assertEqual(self.request()[0], "401 Unauthorized")
        self.assertEqual(self.request(auth=authorization())[0], "200 OK")

    def test_concurrent_failures_are_bounded(self):
        with ThreadPoolExecutor(max_workers=12) as pool:
            results = list(pool.map(lambda _: self.request(auth=authorization(password="wrong"))[0],
                                    range(MAX_FAILURES_PER_PEER * 3)))
        self.assertEqual(results.count("401 Unauthorized"), MAX_FAILURES_PER_PEER)
        self.assertEqual(results.count("429 Too Many Requests"), MAX_FAILURES_PER_PEER * 2)
        self.assertEqual(self.calls, [])

    def test_head_rate_limited_response_is_empty(self):
        for _ in range(MAX_FAILURES_PER_PEER):
            self.request(auth=authorization(password="wrong"))
        status, headers, body = self.request(method="HEAD", auth=authorization())
        self.assertEqual(status, "429 Too Many Requests")
        self.assertEqual(body, b"")
        self.assertIn("Retry-After", headers)


if __name__ == "__main__":
    unittest.main()
