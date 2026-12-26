"""Load only completed results. No URLs or credentials in logs."""

import datetime as dt, hashlib, json, os, time
from pathlib import Path
import psycopg
import requests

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


def nba(doc, asof):
    for m in doc["data"]:
        if m["status"] == "Final" and dt.date.fromisoformat(m["date"]) < asof:
            yield m["date"], m["home_team"]["full_name"], m["visitor_team"][
                "full_name"
            ], m["home_team_score"], m["visitor_team_score"], str(m["id"])


def sync(db, comp, year, raw, asof):
    source = "bdl" if comp == "nba" else "openfootball"
    source = {
        "wc": "worldcup",
        "cwc": "worldcup",
        "euro": "euro",
        "co.1": "south",
        "lib": "south",
        "sud": "south",
    }.get(comp, source)
    if comp not in [*LEAGUES, "nba", "wc", "cwc", "euro", "co.1", "lib", "sud"]:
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
                    "SELECT allow_results FROM di.sources WHERE id=%s FOR SHARE",
                    (source,),
                ).fetchone()[0]:
                    raise PermissionError
                db.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (comp,))
                doc = json.loads(raw)
                rows = (nba if comp == "nba" else football)(doc, asof)
                seen = {}
                existing = {
                    i: (x, y, d.isoformat(), h, a)
                    for i, x, y, d, h, a in db.execute(
                        "SELECT g.id,home,away,day,h,a FROM di.games g JOIN di.latest r ON r.game=g.id WHERE competition=%s AND yr=%s",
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


def pages(year):
    cursor = None
    while True:
        params = {"seasons[]": year, "per_page": 100}
        if cursor is not None:
            params["cursor"] = cursor
        r = requests.get(
            "https://api.balldontlie.io/v1/games",
            headers={"Authorization": os.environ["BDL_KEY"]},
            params=params,
            timeout=25,
            allow_redirects=False,
        )
        if r.status_code != 200:
            raise RuntimeError("NBA HTTP " + str(r.status_code))
        yield r.content
        nxt = r.json()["meta"].get("next_cursor")
        if nxt is None:
            return
        if cursor is not None and nxt <= cursor:
            raise ValueError("cursor")
        cursor = nxt
        time.sleep(13)


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("folder", help="football.json checkout or nba")
    p.add_argument("year", type=int)
    p.add_argument("asof", type=dt.date.fromisoformat)
    args = p.parse_args()
    failed = False
    with psycopg.connect(os.environ["DI_DSN"], autocommit=True) as db:
        for year in range(args.year - 2, args.year + 1):
            if args.folder == "nba":
                for raw in pages(year):
                    count = sync(db, "nba", year, raw, args.asof)
                    print(year, count)
                    failed |= count is None
                time.sleep(13)
            else:
                for comp in LEAGUES:
                    season = (
                        str(year) if comp == "br.1" else f"{year}-{(year+1)%100:02}"
                    )
                    path = Path(args.folder) / season / (comp + ".json")
                    if not path.exists():
                        print(season, comp, "missing")
                        continue
                    count = sync(db, comp, year, path.read_bytes(), args.asof)
                    print(season, comp, count)
                    failed |= count is None
    raise SystemExit(int(failed))
