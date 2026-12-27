"""Opt-in owner-only WSGI boundary shared by the standalone and Flask apps.

Enable GOLDEN_PERSONAL_MODE=1 and set a strong APP_PASSWORD on the server.
Use HTTPS in production. This initial boundary deliberately admits only admin;
guest accounts and MFA require a separately reviewed access-control flow.
"""
import base64
import binascii
import hmac
import os


def personal_mode_enabled():
    value = os.environ.get("GOLDEN_PERSONAL_MODE", "0")
    if value not in {"0", "1"}:
        raise RuntimeError("GOLDEN_PERSONAL_MODE must be 0 or 1.")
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


def protect_personal(app):
    """Return the original app if disabled; fail at startup on unsafe config."""
    if not personal_mode_enabled():
        return app
    password = os.environ.get("APP_PASSWORD", "")
    if not 12 <= len(password) <= 256 or not password.strip():
        raise RuntimeError("Personal mode requires APP_PASSWORD with 12–256 characters.")
    expected = password.encode("utf-8")

    def guarded(environ, start_response):
        method = environ.get("REQUEST_METHOD", "")
        # Only the established health URL, and only read-only requests, is exempt.
        is_health = (environ.get("PATH_INFO") == "/api/health"
                     and method in {"GET", "HEAD"})
        if not is_health and not _matches(environ.get("HTTP_AUTHORIZATION"), expected):
            body = b"Authentication required."
            start_response("401 Unauthorized", _private_headers([
                ("WWW-Authenticate", 'Basic realm="Golden Personal", charset="UTF-8"'),
                ("Content-Type", "text/plain; charset=utf-8"),
                ("Content-Length", str(len(body))),
                ("X-Content-Type-Options", "nosniff"),
            ]))
            return [] if method == "HEAD" else [body]

        def start_private(status, headers, exc_info=None):
            return start_response(status, _private_headers(headers), exc_info)

        return app(environ, start_private)

    return guarded
