"""Opt-in owner-only WSGI boundary shared by the standalone and Flask apps.

Enable GOLDEN_PERSONAL_MODE=1 and set a strong APP_PASSWORD on the server.
Use HTTPS in production. This initial boundary deliberately admits only admin;
guest accounts and MFA require a separately reviewed access-control flow.
"""
import base64
import binascii
import hmac
import os
from collections import deque
from math import ceil
from threading import Lock
from time import monotonic


# Process-local sliding windows. Do not trust caller-controlled forwarding headers.
# Limits apply before password verification once exceeded.
MAX_FAILURES_PER_PEER = 10
MAX_FAILURES_GLOBAL = 60
FAILURE_WINDOW_SECONDS = 60


class _AttemptLimiter:
    def __init__(self, clock=monotonic):
        self.clock = clock
        self.lock = Lock()
        self.failures = deque()
        self.by_peer = {}

    def authenticate(self, header, expected, peer):
        # An ordinary unauthenticated browser request gets a challenge, not a
        # counted failure. It never reaches the password verifier.
        if header is None or header == "":
            return False, 0
        # REMOTE_ADDR may identify a proxy rather than an end user. A global
        # cap handles rotated addresses; never consume X-Forwarded-For.
        peer = peer if isinstance(peer, str) and 0 < len(peer) <= 128 else "unknown"
        with self.lock:
            now = self.clock()
            cutoff = now - FAILURE_WINDOW_SECONDS
            while self.failures and self.failures[0] <= cutoff:
                self.failures.popleft()
            for key in list(self.by_peer):
                history = self.by_peer[key]
                while history and history[0] <= cutoff:
                    history.popleft()
                if not history:
                    del self.by_peer[key]
            local = self.by_peer.get(peer, ())
            waits = []
            if len(local) >= MAX_FAILURES_PER_PEER:
                waits.append(local[0] + FAILURE_WINDOW_SECONDS - now)
            if len(self.failures) >= MAX_FAILURES_GLOBAL:
                waits.append(self.failures[0] + FAILURE_WINDOW_SECONDS - now)
            if waits:
                return False, max(1, ceil(max(waits)))
            if _matches(header, expected):
                return True, 0
            self.failures.append(now)
            self.by_peer.setdefault(peer, deque()).append(now)
            return False, 0


def personal_mode_enabled():
    value = os.environ.get("GOLDEN_PERSONAL_MODE", "0")
    if value not in {"0", "1"}:
        raise RuntimeError("GOLDEN_PERSONAL_MODE must be 0 or 1.")
    # The deployed Golden Personal beta must never fall back to the archive
    # when its mode is omitted or explicitly disabled. Render supplies RENDER
    # automatically; local archive development remains available.
    if os.environ.get("RENDER") == "true" and value != "1":
        raise RuntimeError("Render requires GOLDEN_PERSONAL_MODE=1 for Golden Personal.")
    return value == "1"


def _matches(header, expected):
    # Reject malformed/oversized inputs before decoding.
    if not isinstance(header, str) or len(header) > 2048:
        return False
    scheme, sep, token = header.partition(" ")
    if not sep or scheme.lower() != "basic" or not token:
        return False
    try:
        decoded = base64.b64decode(token, validate=True)
    except (ValueError, binascii.Error):
        return False
    username, sep, password = decoded.partition(b":")
    if not sep:
        return False
    user_ok = hmac.compare_digest(username, b"admin")
    password_ok = hmac.compare_digest(password, expected)
    return user_ok and password_ok


def _private_headers(headers):
    clean = []
    vary = []
    for name, value in headers:
        if name.lower() == "cache-control":
            continue
        if name.lower() == "vary":
            for item in value.split(","):
                token = item.strip()
                if token and token.lower() not in {v.lower() for v in vary}:
                    vary.append(token)
        else:
            clean.append((name, value))
    if "*" not in vary and "authorization" not in {v.lower() for v in vary}:
        vary.append("Authorization")
    clean.extend([("Cache-Control", "private, no-store"), ("Vary", ", ".join(vary))])
    return clean


def protect_personal(app, *, clock=monotonic, landing_page=None):
    """Fail closed; optionally serve an explicitly supplied static public landing."""
    if not personal_mode_enabled():
        return app
    password = os.environ.get("APP_PASSWORD", "")
    if not 12 <= len(password) <= 256 or not password.strip():
        raise RuntimeError("Personal mode requires APP_PASSWORD with 12–256 characters.")
    if landing_page is not None and not isinstance(landing_page, bytes):
        raise TypeError("landing_page must contain static HTML bytes.")
    expected = password.encode("utf-8")
    limiter = _AttemptLimiter(clock)

    def guarded(environ, start_response):
        method = environ.get("REQUEST_METHOD", "")
        # Exact, queryless root serves only the static opt-in welcome.
        # No downstream application dispatch or user/provider history.
        if (landing_page is not None and environ.get("PATH_INFO") == "/"
                and not environ.get("SCRIPT_NAME") and not environ.get("QUERY_STRING")
                and method in {"GET", "HEAD"}):
            start_response("200 OK", [
                ("Content-Type", "text/html; charset=utf-8"),
                ("Content-Length", str(len(landing_page))),
                ("Cache-Control", "no-store"),
                ("Content-Security-Policy", "default-src 'none'; img-src data:; style-src 'unsafe-inline'; "
                 "base-uri 'none'; frame-ancestors 'none'; form-action 'none'"),
                ("Referrer-Policy", "no-referrer"),
                ("X-Content-Type-Options", "nosniff"),
                ("X-Frame-Options", "DENY"),
            ])
            return [] if method == "HEAD" else [landing_page]
        # Only the established health URL is otherwise exempt.
        is_health = (environ.get("PATH_INFO") == "/api/health"
                     and method in {"GET", "HEAD"})
        if not is_health:
            authenticated, retry_after = limiter.authenticate(
                environ.get("HTTP_AUTHORIZATION"), expected, environ.get("REMOTE_ADDR"))
            if not authenticated:
                if retry_after:
                    status = "429 Too Many Requests"
                    body = b"Too many authentication attempts. Try again later."
                    specific = [("Retry-After", str(retry_after))]
                else:
                    status = "401 Unauthorized"
                    body = b"Authentication required."
                    specific = [("WWW-Authenticate", 'Basic realm="Golden Personal", charset="UTF-8"')]
                start_response(status, _private_headers(specific + [
                    ("Content-Type", "text/plain; charset=utf-8"),
                    ("Content-Length", str(len(body))),
                    ("X-Content-Type-Options", "nosniff"),
                ]))
                return [] if method == "HEAD" else [body]

        def start_private(status, headers, exc_info=None):
            return start_response(status, _private_headers(headers), exc_info)

        return app(environ, start_private)

    return guarded
