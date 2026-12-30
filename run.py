"""Serve the beta and a separate read-only archive."""
from pathlib import Path
from wsgiref.simple_server import make_server
import gzip
import json
import os
import re
from personal_access import personal_mode_enabled, protect_personal
from golden_brand import MARK

PERSONAL_MODE = personal_mode_enabled()


def _health_body():
    # Report the mode selected at startup, not a mutable request parameter.
    # The repository is public; an exact validated revision is non-secret.
    report = {"status": "ok", "version": "16.3",
              "mode": "personal" if PERSONAL_MODE else "public-archive"}
    revision = os.getenv("RENDER_GIT_COMMIT", "")
    if os.getenv("RENDER") == "true" and re.fullmatch(r"[0-9a-f]{40}", revision):
        report["revision"] = revision
    return json.dumps(report, separators=(",", ":")).encode("utf-8")

PAGE = Path(__file__).with_name("public").joinpath("index.html").read_bytes().replace(
    b'<main>', b'<main><a style="display:block;padding:12px;color:#ffd700;font-weight:700" href="/archivo/">Archivo deportivo &middot; F&uacute;tbol y NBA &rarr;</a><a style="display:block;padding:10px;color:#ffd700;font-weight:700" href="/radar/">Golden Radar &middot; Tendencias &rarr;</a>', 1)
RADAR = Path(__file__).with_name("public").joinpath("radar.html").read_bytes().replace(
    b'<main>', b'<main><a style="display:block;color:#ffd700;padding:12px" href="/">&larr; Golden Tips</a>', 1
).replace(b'let view="home",', b'let view="radar",', 1)
if PERSONAL_MODE:
    # Refresh legacy views too; retain their existing routes and functionality.
    def rebrand_legacy(page):
        image = ('<img alt="Golden" width="48" height="48" src="' + MARK + '">').encode("ascii")
        page = re.sub(rb'(<button class="brand" data-view="home">)(?:<img[^>]+>|<svg[^>]*>.*?</svg>)',
                      lambda match: match.group(1) + image, page, count=1, flags=re.DOTALL)
        return page.replace(b'<main>', b'<main><a style="display:block;padding:12px;color:#e8bd59;font-weight:750" href="/signals/home/">Inicio de Golden &rarr;</a>', 1)
    PAGE, RADAR = rebrand_legacy(PAGE), rebrand_legacy(RADAR)
RADAR_GZ = gzip.compress(RADAR, compresslevel=6)
COMPRESSED = gzip.compress(PAGE, compresslevel=6)
POLICY = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
          "img-src data:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")

def public_app(environ, start_response):
    path, method = environ['PATH_INFO'], environ['REQUEST_METHOD']
    if PERSONAL_MODE and (path.startswith("/signals/") or path == "/api/analytics/signals/evaluate-history"
                          or path == "/api/analytics/signals/journal"
                          or path.startswith("/api/analytics/signals/journal/")):
        from signal_portal import portal
        return portal(environ, start_response)
    # Golden Personal opens the actual analysis workspace; archive links with a
    # sport query remain backward compatible and /archivo/ stays available.
    if PERSONAL_MODE and path in ("/", "/index.html") and method in ("GET", "HEAD") and not environ.get("QUERY_STRING"):
        start_response("302 Found", [("Location", "/signals/home/"), ("Content-Length", "0")])
        return []
    if path in ('/', '/index.html', '/jornada/', '/copas/', '/datos/', '/archivo') or path.startswith('/archivo/'):
        from public_archive import archive
        return archive(environ, start_response)
    status, mime, body = "200 OK", "text/html; charset=utf-8", PAGE
    if path == '/radar/':
        body = RADAR
    headers = [('Content-Security-Policy', POLICY), ('Referrer-Policy', 'no-referrer'),
               ('X-Content-Type-Options', 'nosniff'), ('Cache-Control', 'no-cache, must-revalidate' if path in ("/", "/index.html") else "no-store"),
               ('Vary', 'Accept-Encoding')]
    if method not in ('GET', 'HEAD'):
        status, body = '405 Method Not Allowed', b''
        headers.append(('Allow','GET, HEAD'))
    elif path == '/api/health':
        mime, body = 'application/json', _health_body()
    elif path == '/favicon.ico':
        status, body = '204 No Content', b''
    elif path not in ('/beta/', '/radar/'):
        status, body = '404 Not Found', b'404'
    elif 'gzip' in [x.strip() for x in environ.get('HTTP_ACCEPT_ENCODING','').split(',')]:
        headers.append(('Content-Encoding','gzip'))
        body = RADAR_GZ if path == "/radar/" else COMPRESSED
    start_response(status,headers+[('Content-Type',mime),('Content-Length',str(len(body)))])
    return [] if method == 'HEAD' else [body]

WELCOME = Path(__file__).with_name("public").joinpath("welcome.html").read_bytes()
app = protect_personal(public_app, landing_page=WELCOME)

if __name__ == '__main__':
    with make_server("127.0.0.1",int(os.getenv("PORT","8123")),app) as server:
        server.serve_forever()



