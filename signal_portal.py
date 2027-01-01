"""Owner-only historical evaluation in the standalone Render service."""
from datetime import datetime, timezone
import os
import sqlite3
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, abort, jsonify, request, send_from_directory
from werkzeug.exceptions import BadRequest, RequestEntityTooLarge

from app.engine.signal_lab import evaluate_signal_history
from app.db import is_postgres
from app.engine.signal_journal import (
    JournalConflict, available_events, journal_summary, journal_metrics,
    record_forecast, settle_forecast,
)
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
        "connect-src 'self'; img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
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


def private_json():
    if request.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none"):
        return None, (jsonify(error="Origen no autorizado."), 403)
    origin = request.headers.get("Origin")
    if origin is not None:
        try:
            source = urlsplit(origin)
        except ValueError:
            return None, (jsonify(error="Origen no autorizado."), 403)
        # Render terminates TLS before forwarding to the WSGI service.
        if (source.scheme not in ("https", request.scheme) or source.netloc != request.host
                or source.path or source.query or source.fragment):
            return None, (jsonify(error="Origen no autorizado."), 403)
    if request.headers.get("X-Data-Mode") == "demo":
        return None, (jsonify(error="Usa exclusivamente registros autorizados."), 400)
    if not request.is_json:
        return None, (jsonify(error="Envía un archivo JSON."), 415)
    if request.content_length is None:
        return None, (jsonify(error="Tamaño de archivo requerido."), 411)
    if request.content_length > MAX_BYTES:
        return None, (jsonify(error="Archivo superior a 2 MiB."), 413)
    try:
        data = request.get_json()
        if not isinstance(data, dict):
            raise ValueError("Se requiere un objeto JSON.")
    except (BadRequest, RecursionError, OverflowError, ValueError):
        return None, (jsonify(error="JSON inválido o estructura demasiado compleja."), 400)
    return data, None


@portal.post("/api/analytics/signals/evaluate-history")
def evaluate():
    data, error = private_json()
    if error:
        return error
    try:
        result = evaluate_signal_history(
            data.get("records"), sport=data.get("sport"), market=data.get("market"),
            model_version=data.get("model_version"), as_of=datetime.now(timezone.utc).isoformat())
    except (BadRequest, RecursionError, OverflowError):
        return jsonify(error="JSON inválido o estructura demasiado compleja."), 400
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    return jsonify(result)


def _journal_target():
    target = os.environ.get("DATABASE_URL", "")
    # Never silently write a transient or demonstration database in Render.
    if not is_postgres(target):
        raise RuntimeError("Diario no disponible: PostgreSQL persistente requerido.")
    return target


def _journal_action(action, *, created=False):
    if request.headers.get("X-Data-Mode") == "demo":
        return jsonify(error="El diario no admite datos de demostración."), 400
    try:
        result = action(_journal_target())
    except JournalConflict as exc:
        return jsonify(error=str(exc)), 409
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    except RuntimeError:
        return jsonify(error="Diario no disponible. Verifica PostgreSQL persistente."), 503
    except Exception as exc:
        # psycopg is a deployment dependency; keep exceptions/DSNs out of responses.
        if isinstance(exc, sqlite3.Error) or type(exc).__module__.startswith("psycopg"):
            return jsonify(error="Diario temporalmente no disponible."), 503
        raise
    return jsonify(result), 201 if created else 200


@portal.get("/signals/journal/")
def journal_page():
    return send_from_directory(ROOT, "signals-journal.html", conditional=False)


@portal.get("/signals/journal.js")
def journal_script():
    return send_from_directory(ROOT, "signals-journal.js", conditional=False)


@portal.get("/api/analytics/signals/journal/events")
def journal_events():
    return _journal_action(available_events)


@portal.get("/api/analytics/signals/journal")
def journal_list():
    return _journal_action(journal_summary)


@portal.post("/api/analytics/signals/journal")
def journal_record():
    data, error = private_json()
    if error:
        return error
    return _journal_action(lambda target: record_forecast(target, data), created=True)


@portal.post("/api/analytics/signals/journal/settle")
def journal_settle():
    data, error = private_json()
    if error:
        return error
    if set(data) != {"forecast_id"}:
        return jsonify(error="Solo se admite el identificador del pronóstico."), 400
    return _journal_action(lambda target: settle_forecast(target, data["forecast_id"]))


@portal.get("/api/analytics/signals/journal/metrics")
def journal_evaluate():
    return _journal_action(lambda target: journal_metrics(
        target, sport=request.args.get("sport"), model_version=request.args.get("model_version")))


@portal.get("/signals/training/")
def training_page():
    return send_from_directory(ROOT, "bot-training.html", conditional=False)


@portal.get("/signals/training.js")
def training_script():
    return send_from_directory(ROOT, "bot-training.js", conditional=False)


@portal.get("/signals/training/status")
def training_status():
    from golden_data.bot_training import read_report
    target = os.getenv("GOLDEN_DAY_DATABASE_URL") or os.getenv("DATABASE_URL","")
    if not is_postgres(target):
        return jsonify(error="Entrenamiento persistente no disponible."), 503
    try:
        result = read_report(target)
    except Exception:
        return jsonify(error="No se pudo consultar el entrenamiento."), 503
    if result is None:
        return jsonify(status="pending")
    return jsonify(result)


@portal.get("/signals/training/nba-market-audit")
def nba_market_audit():
    """Owner-only aggregate; no odds, game identities or scores returned."""
    from golden_data.nba_market_audit import read_report, read_owner_snapshot
    target = os.getenv("DATABASE_URL","")
    cache_target = os.getenv("GOLDEN_DAY_DATABASE_URL","")
    if is_postgres(target):
        try:
            result = read_report(target)
            return jsonify({**result,"source_mode":"direct_ledger"})
        except Exception as exc:
            # Only missing ledger/insufficient SELECT permits a fallback.
            # Network, malformed query and other failures stay visible.
            if getattr(exc,"sqlstate",None) not in ("42P01","42501"):
                return jsonify(error="Auditoría NBA temporalmente no disponible."),503
    if not is_postgres(cache_target):
        return jsonify(error="Auditoría NBA persistente no disponible."),503
    try:
        result = read_owner_snapshot(cache_target)
    except Exception:
        return jsonify(error="Auditoría NBA temporalmente no disponible."),503
    if result is None:
        return jsonify(status="pending", source_mode="owner_aggregate_cache")
    return jsonify(result)


@portal.get("/signals/home/")
def home_page():
    return send_from_directory(ROOT, "home.html", conditional=False)


@portal.get("/signals/home.js")
def home_script():
    return send_from_directory(ROOT, "home.js", conditional=False)


@portal.get("/signals/trends/")
def trends_page():
    return send_from_directory(ROOT, "trends.html", conditional=False)


@portal.get("/signals/trends.js")
def trends_script():
    return send_from_directory(ROOT, "trends.js", conditional=False)


def _trends_action(action):
    target = os.getenv("GOLDEN_DAY_DATABASE_URL") or os.getenv("DATABASE_URL", "")
    if not is_postgres(target):
        return jsonify(error="Historial persistente no disponible."), 503
    try:
        return jsonify(action(target, datetime.now(timezone.utc)))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    except Exception:
        return jsonify(error="Datos temporalmente no disponibles."), 503


@portal.get("/signals/trends/options")
def trends_options():
    from golden_data.trends import options
    return jsonify(sources=options())


@portal.get("/signals/trends/catalog")
def trends_catalog():
    from golden_data.trends import SOURCES, catalog
    scope=request.args.get("scope","nba-recent")
    mode=request.args.get("mode","team")
    if scope not in SOURCES or mode not in ("team","player","match","against"):
        return jsonify(error="Fuente o vista desconocida."),400
    return _trends_action(lambda target, now: catalog(target,scope,mode,now))


@portal.get("/signals/trends/series")
def trends_series():
    from golden_data.trends import analyze
    args=request.args
    return _trends_action(lambda target, now: analyze(
        target,args.get("scope","nba-recent"),args.get("mode","team"),args.get("entity",""),
        args.get("metric","score"),args.get("period","game"),args.get("window","10"),
        args.get("venue","all"),args.get("opponent",""),args.get("season",""),
        float(args.get("line","0.5")),args.get("direction","over"),now))


@portal.get("/signals/trends/props")
def trends_props():
    from golden_data.trends import current_props
    fixture=tuple(request.args.get(k,"") for k in ("home","away","start"))
    return _trends_action(lambda target, now: {"rows":current_props(target,now,fixture if any(fixture) else None),
                  "credit":"The Odds API · cuotas agregadas autorizadas, no feed bruto."})


@portal.get("/signals/trends/board")
def trends_board():
    from golden_data.trends import day_board
    args=request.args
    return _trends_action(lambda target, now: day_board(
        target,args.get("scope","nba-recent"),args.get("mode","team"),
        args.get("metric","score"),args.get("period","game"),
        float(args.get("line","0.5")),args.get("direction","over"),now,
        int(args.get("day_offset","0")),args.get("venue","all"),args.get("season",""),args.get("pattern","all")))


@portal.get("/signals/portraits/<filename>")
def player_portrait(filename):
    from golden_data.player_profiles import PORTRAITS_BY_SPORT, ARTWORK
    allowed={entry[0] for catalog in PORTRAITS_BY_SPORT.values() for entry in catalog.values()} | set(ARTWORK.values())
    if filename not in allowed: abort(404)
    return send_from_directory(ROOT / "portraits", filename, conditional=False)


@portal.get("/signals/trends/player-profile")
def trends_player_profile():
    from golden_data.player_profiles import profile
    args=request.args
    return _trends_action(lambda target, now: profile(
        target,args.get("scope","nba-recent"),args.get("entity",""),args.get("metric","pts"),
        args.get("window","10"),args.get("venue","all"),args.get("opponent",""),args.get("season",""),
        float(args.get("min_minutes","0")),args.get("teammate",""),float(args.get("line","0.5")),
        args.get("direction","over"),now,args.get("teammate2","")))



@portal.post("/signals/nba/live")
def nba_live():
    from golden_data.nba_live import LiveLimit, read
    data, error = private_json()
    if error:
        return error
    gid = data.get("game_id")
    if set(data) - {"game_id"} or ("game_id" in data and
            (not isinstance(gid, str) or not gid.isascii() or not gid.isdecimal() or len(gid)>18)):
        return jsonify(error="Partido no válido."), 400
    target = os.getenv("GOLDEN_DAY_DATABASE_URL")
    if not target or not is_postgres(target):
        return jsonify(error="Seguimiento automático sin conexión a Golden Data."), 503
    try:
        return jsonify(games=read(target,gid))
    except LiveLimit:
        return jsonify(error="Límite de consultas en vivo alcanzado. Puedes continuar en modo manual."), 429
    except PermissionError:
        return jsonify(error="DunkAPI gratuito no habilitado."), 503
    except Exception:
        return jsonify(error="No se pudo verificar el marcador. Sigue disponible el registro manual."), 502
