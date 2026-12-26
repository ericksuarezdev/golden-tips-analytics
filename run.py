"""Serve only the self-contained public beta. No legacy app or data imports."""
from pathlib import Path
from wsgiref.simple_server import make_server
import gzip
import os

PAGE = Path(__file__).with_name("public").joinpath("index.html").read_bytes()
COMPRESSED = gzip.compress(PAGE, compresslevel=6)
POLICY = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
          "img-src data:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")

def app(environ, start_response):
    path, method = environ['PATH_INFO'], environ['REQUEST_METHOD']
    status, mime, body = "200 OK", "text/html; charset=utf-8", PAGE
    headers = [('Content-Security-Policy', POLICY), ('Referrer-Policy', 'no-referrer'),
               ('X-Content-Type-Options', 'nosniff'), ('Cache-Control', 'public, max-age=120, stale-while-revalidate=86400' if path in ("/", "/index.html") else "no-store"),
               ('Vary', 'Accept-Encoding')]
    if method not in ('GET', 'HEAD'):
        status, body = '405 Method Not Allowed', b''
        headers.append(('Allow','GET, HEAD'))
    elif path == '/api/health':
        mime, body = 'application/json', b'{"status":"ok","version":"15.0","mode":"static"}'
    elif path == '/favicon.ico':
        status, body = '204 No Content', b''
    elif path not in ('/', '/index.html'):
        status, body = '404 Not Found', b'404'
    elif 'gzip' in [x.strip() for x in environ.get('HTTP_ACCEPT_ENCODING','').split(',')]:
        headers.append(('Content-Encoding','gzip'))
        body = COMPRESSED
    start_response(status,headers+[('Content-Type',mime),('Content-Length',str(len(body)))])
    return [] if method == 'HEAD' else [body]

if __name__ == '__main__':
    with make_server("127.0.0.1",int(os.getenv("PORT","8123")),app) as server:
        server.serve_forever()
