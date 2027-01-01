"""Read-only public archive. No private Flask routes or provider databases."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from flask import Flask, Response, abort, request, send_from_directory
from personal_access import personal_mode_enabled, protect_personal
from golden_brand import MARK
from golden_data.bootstrap import seed
from golden_data.matchday import matchday
from golden_data.matchday_reference import reference_finals
from golden_data.cups import cups
from golden_data.public_update import schedule
from golden_data.public_api import season, seasons
from golden_data.multi_source import page as supplemental_page
from golden_data.open_history import page as history_page
from golden_data.nba_catalog import page as nba_catalog_page

ROOT = Path(__file__).resolve().parent
archive = Flask(__name__, static_folder=None, template_folder="public")
archive.wsgi_app = protect_personal(archive.wsgi_app)
archive.add_url_rule("/copas/", view_func=cups)
archive.add_url_rule("/jornada/", view_func=matchday)
archive.add_url_rule("/datos/", endpoint="supplemental", view_func=supplemental_page)
archive.add_url_rule("/archivo/historial/", endpoint="open_history", view_func=history_page)
archive.add_url_rule("/archivo/jugadores/nba/", endpoint="nba_catalog", view_func=nba_catalog_page)
_lock = Lock()
_cache = TemporaryDirectory(prefix="golden-public-")


def snapshot_target():
    """Initialize the temporary archive once, independently of HTTP."""
    with _lock:
        if not archive.config.get("SNAPSHOT_DB"):
            with TemporaryDirectory(dir=_cache.name) as temp:
                path = Path(temp) / "snapshot.db"
                seed(str(path))
                target = Path(_cache.name) / "archive.db"
                path.replace(target)
                archive.config["SNAPSHOT_DB"] = str(target)
        return archive.config["SNAPSHOT_DB"]


@archive.context_processor
def golden_identity():
    # This selects only a navigation URL; the startup WSGI boundary still
    # validates personal mode and protects all real routes independently.
    # Synthetic legacy rendering can temporarily set RENDER without personal mode.
    return {"golden_mark": MARK, "golden_home": "/signals/home/" if os.getenv("GOLDEN_PERSONAL_MODE") == "1" else "/"}


@archive.before_request
def prepare():
    if request.method not in ("GET", "HEAD"):
        abort(405)
    if request.endpoint in ("season", "seasons"):
        schedule(snapshot_target())


@archive.after_request
def headers(response):
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; object-src 'none'; "
        "base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
    if request.endpoint in ("cups","supplemental","open_history","nba_catalog"):
        response.headers["Content-Security-Policy"] = response.headers["Content-Security-Policy"].replace(
            "form-action 'none'", "form-action 'self'")
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store" if request.endpoint in ("matchday","supplemental","open_history","nba_catalog") else "no-cache"
    return response


@archive.get("/")
@archive.get("/index.html")
@archive.get("/archivo/")
def page():
    if personal_mode_enabled():
        content = (ROOT / "public" / "archivo.html").read_bytes().replace(
            b'<body data-page="archive"', b'<body data-personal-mode="1" data-page="archive"', 1)
        return Response(content, mimetype="text/html")
    return send_from_directory(ROOT / "public", "archivo.html")


@archive.get("/archivo/<path:name>")
def asset(name):
    if name in {"nba-golden-01.webp", "nba-golden-02.webp", "nba-golden-03.webp", "nba-golden-04.webp", "nba-golden-05.webp", "nba-golden-06.webp", "nba-golden-07.webp"}:
        return send_from_directory(ROOT / "public", name)
    if name == "golden-mobile.css":
        return send_from_directory(ROOT / "design", name)
    if name in {"nba-profile.js", "nba-profile.css", "archive.js", "matchday.js", "dashboard-live.css", "dashboard-live.js"}:
        return send_from_directory(ROOT / "public", name)
    if name not in {"stitch-theme.css", "seasons.js", "fonts/inter.woff2",
                    "fonts/manrope.woff2", "fonts/geist-mono.woff2"}:
        abort(404)
    return send_from_directory(ROOT / "app/static", name)


archive.add_url_rule("/archivo/golden-data/seasons", view_func=seasons)
archive.add_url_rule("/archivo/golden-data/season", view_func=season)

archive.add_url_rule("/archivo/golden-data/references", view_func=reference_finals)

