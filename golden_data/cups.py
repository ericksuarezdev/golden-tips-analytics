"""Cup results with a packaged fallback and additive refresh for incomplete editions."""
from functools import lru_cache
import logging
import os

from flask import abort, render_template, request
import psycopg

from golden_data.cup_data import SOURCES, baseline, parse, validate

log = logging.getLogger(__name__)
SEED = lru_cache(maxsize=1)(baseline)
PARTIAL = "lib2026"


def connect():
    return psycopg.connect(os.environ["GOLDEN_DAY_DATABASE_URL"], connect_timeout=4,
                           prepare_threshold=None)


def stored(db, key):
    rows = db.execute("""SELECT played::text,home,away,hg,ag,awarded
        FROM public.golden_cups WHERE edition=%s ORDER BY played DESC,home DESC""",
        (key,)).fetchall()
    validate(key, rows)
    additions(SEED()[key], rows)
    return rows


def additions(old, new):
    existing = set(map(tuple, old))
    incoming = set(map(tuple, new))
    if not existing.issubset(incoming):
        raise ValueError("Previously accepted matches changed")
    return sorted(incoming - existing)


def sync_partial():
    if not os.getenv("GOLDEN_DAY_DATABASE_URL"):
        return
    from golden_data.public_update import read
    key = PARTIAL
    _, repo, path, _ = SOURCES[key]
    try:
        with connect() as db:
            lease = db.execute("""INSERT INTO public.golden_cup_checks AS c (edition)
                VALUES (%s) ON CONFLICT(edition) DO UPDATE SET attempted=now()
                WHERE c.attempted < now() - interval '24 hours' RETURNING edition""", (key,)).fetchone()
        if not lease:
            return
        raw = read(f"https://raw.githubusercontent.com/openfootball/{repo}/master/{path}", 150000)
        rows = parse(key, raw.decode("utf-8-sig"))
        with connect() as db:
            extra = additions(stored(db, key), rows)
            with db.cursor() as cur:
                cur.executemany("""INSERT INTO public.golden_cups
                    (edition,played,home,away,hg,ag,awarded) VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                    [(key,*row) for row in extra])
            db.execute("UPDATE public.golden_cup_checks SET succeeded=now() WHERE edition=%s", (key,))
    except Exception as exc:
        log.warning("Cups retained prior results (%s)", type(exc).__name__)


def summary(rows):
    valid = [r for r in rows if not r[5]]
    n = len(valid)
    if not n:
        return None
    return [("Goles / partido", f"{sum(r[3]+r[4] for r in valid)/n:.2f}"),
            ("Ambos marcan", f"{sum(min(r[3:5]) > 0 for r in valid)/n:.1%}"),
            ("Más de 2,5 goles", f"{sum(r[3]+r[4] >= 3 for r in valid)/n:.1%}"),
            ("Empates", f"{sum(r[3] == r[4] for r in valid)/n:.1%}")]


def cups():
    key = request.args.get("edicion", "lib2026")
    if key not in SOURCES:
        abort(404)
    label, repo, path, _ = SOURCES[key]
    rows = SEED()[key]
    origin = "Archivo local"
    if os.getenv("RENDER") == "true" and os.getenv("GOLDEN_DAY_DATABASE_URL"):
        try:
            with connect() as db:
                rows = stored(db, key)
            origin = "Golden Data"
        except Exception as exc:
            log.warning("Cups using snapshot (%s)", type(exc).__name__)
    teams = sorted({team for r in rows for team in r[1:3]})
    selected = request.args.get("equipo", "")
    if selected and selected not in teams:
        abort(404)
    sample = [r for r in rows if not selected or selected in r[1:3]]
    return render_template("cups.html", sources=SOURCES, key=key, label=label, teams=teams,
                           selected=selected, rows=sample, stats=summary(sample), origin=origin,
                           total=len(rows), count=sum(not r[5] for r in sample),
                           partial=key == PARTIAL and len(rows)<155,
                           url=f"https://github.com/openfootball/{repo}/blob/master/{path}")
