"""Owner-only historical evaluation in the standalone Render service."""
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, abort, jsonify, request, send_from_directory
from werkzeug.exceptions import BadRequest, RequestEntityTooLarge

from app.engine.signal_lab import evaluate_signal_history
from personal_access import personal_mode_enabled, protect_personal

ROOT = Path(__file__).resolve().parent / "public"
MAX_BYTES = 2 * 1024 * 1024
portal = Flask(__name__, static_folder=None)
portal.config["MAX_CONTENT_LENGTH"] = MAX_BYTES
portal.wsgi_app = protect_personal(portal.wsgi_app)


@portal.before_request
def private_only():
    if not personal_mode_enabled():
        abort(404)


@portal.after_request
def headers(response):
    response.headers["Content-Security-Policy"] = (
        "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; "
        "connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "private, no-store"
    return response


@portal.get("/signals/")
def page():
    return send_from_directory(ROOT, "signals.html", conditional=False)


@portal.get("/signals/panel.js")
def script():
    return send_from_directory(ROOT, "signals.js", conditional=False)


@portal.errorhandler(RequestEntityTooLarge)
def oversized(_):
    return jsonify(error="Archivo superior a 2 MiB."), 413


@portal.post("/api/analytics/signals/evaluate-history")
def evaluate():
    if request.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none"):
        return jsonify(error="Origen no autorizado."), 403
    origin = request.headers.get("Origin")
    if origin is not None:
        try:
            source = urlsplit(origin)
        except ValueError:
            return jsonify(error="Origen no autorizado."), 403
        # Render terminates TLS before forwarding to the WSGI service.
        if (source.scheme not in ("https", request.scheme) or source.netloc != request.host
                or source.path or source.query or source.fragment):
            return jsonify(error="Origen no autorizado."), 403
    if request.headers.get("X-Data-Mode") == "demo":
        return jsonify(error="Usa exclusivamente registros históricos autorizados."), 400
    if not request.is_json:
        return jsonify(error="Envía un archivo JSON."), 415
    if request.content_length is None:
        return jsonify(error="Tamaño de archivo requerido."), 411
    if request.content_length > MAX_BYTES:
        return jsonify(error="Archivo superior a 2 MiB."), 413
    try:
        data = request.get_json()
        if not isinstance(data, dict):
            raise ValueError("Se requiere un objeto JSON.")
        result = evaluate_signal_history(
            data.get("records"), sport=data.get("sport"), market=data.get("market"),
            model_version=data.get("model_version"), as_of=datetime.now(timezone.utc).isoformat())
    except (BadRequest, RecursionError, OverflowError):
        return jsonify(error="JSON inválido o estructura demasiado compleja."), 400
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    return jsonify(result)
