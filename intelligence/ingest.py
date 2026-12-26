"""Load only completed results. No URLs or credentials in logs."""

import datetime as dt, hashlib, json
from pathlib import Path
import psycopg

LEAGUES = "en.1 es.1 de.1 it.1 fr.1 nl.1 pt.1 en.2 br.1 uefa.cl".split()


def football(doc, asof):
    for m in doc["matches"]:
        score = m.get("score")
        if isinstance(score, dict):
            score = score.get("ft")
        if score is None or dt.date.fromisoformat(m["date"]) >= asof:
            continue
        h, a = score
        yield (m["date"], m["team1"], m["team2"], h, a, None)


def sync(db, comp, year, raw, asof):
    source = "openfootball"
    source = {
        "copa": "internationals",
        "uefa.el": "champions-league",
        "uefa.co": "champions-league",
        "uefa.cl": "champions-league" if year == 2025 else "openfootball",
        "wc": "worldcup",
        "cwc": "worldcup",
        "euro": "euro",
        "co.1": "south",
        "lib": "south",
        "sud": "south",
    }.get(comp, source)
    if comp not in [
        *LEAGUES,
        "copa",
        "uefa.el",
        "uefa.co",
        "wc",
        "cwc",
        "euro",
        "co.1",
        "lib",
        "sud",
    ]:
        raise ValueError("competition")
    origin = f"{comp}/{year}/" + hashlib.sha256(raw).hexdigest()
    changed = 0
    with db.transaction():
        run = db.execute(
            "INSERT INTO di.runs(source,origin) VALUES(%s,%s) RETURNING id",
            (source, origin),
        ).fetchone()[0]
        try:
            with db.transaction():
                if not db.execute(
                    "SELECT allow_results FROM di.permitted WHERE id=%s FOR SHARE",
                    (source,),
                ).fetchone()[0]:
                    raise PermissionError
                db.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (comp,))
                doc = json.loads(raw)
                rows = football(doc, asof)
                seen = {}
                existing = {
                    i: (x, y, d.isoformat(), h, a)
                    for i, x, y, d, h, a in db.execute(
                        "SELECT g.id,home,away,day,h,a FROM di.games g LEFT JOIN di.latest r ON r.game=g.id WHERE competition=%s AND yr=%s",
                        (comp, year),
                    )
                }
                names, games, results = {}, [], []
                for day, x, y, h, a, ext in rows:
                    if (
                        not all(isinstance(n, str) and n.strip() for n in (x, y))
                        or x == y
                        or any(
                            type(v) != int or not 0 <= v <= (300 if ext else 60)
                            for v in (h, a)
                        )
                        or (ext and h == a)
                        or dt.date.fromisoformat(day).year not in (year, year + 1)
                    ):
                        raise ValueError("row")
                    teams = [
                        source + ":" + comp.split(".")[0] + ":" + n.strip()
                        for n in (x, y)
                    ]
                    key = source + ":" + (ext or json.dumps([comp, year, *teams, day]))
                    record = (*teams, day, h, a)
                    if key in seen and seen[key] != record:
                        raise ValueError("conflict")
                    if key in seen or existing.get(key) == record:
                        continue
                    seen[key] = record
                    if key in existing:
                        if existing[key][:3] != record[:3]:
                            raise ValueError("identity")
                    else:
                        names.update(zip(teams, (x, y)))
                        games.append((key, source, comp, year, *teams, day))
                    results.append((key, h, a, origin))
                changed = len(results)
                if changed:
                    db.execute(
                        "INSERT INTO di.seasons VALUES(%s,%s) ON CONFLICT DO NOTHING",
                        (comp, year),
                    )
                    with db.cursor() as cur:
                        cur.executemany(
                            "INSERT INTO di.teams VALUES(%s,%s,%s) ON CONFLICT DO NOTHING",
                            [(t, source, n) for t, n in names.items()],
                        )
                        cur.executemany(
                            "INSERT INTO di.games VALUES(%s,%s,%s,%s,%s,%s,%s)", games
                        )
                        cur.executemany(
                            "INSERT INTO di.results(game,h,a,origin) VALUES(%s,%s,%s,%s)",
                            results,
                        )
                db.execute("UPDATE di.runs SET changed=%s WHERE id=%s", (changed, run))
        except Exception as exc:
            db.execute(
                "UPDATE di.runs SET error=%s WHERE id=%s", (type(exc).__name__, run)
            )
            return None
    return changed
