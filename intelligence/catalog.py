"""Reproduce reviewed historical snapshots from local checkouts."""

import datetime as dt, hashlib, json, os, re, sys
from pathlib import Path
import psycopg
from .ingest import sync


def parse_txt(text, year, comp=None):
    active = year
    day = None
    games = []
    ignored = 0
    for line in text.splitlines():
        date = re.fullmatch(
            r"\s*(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) (\w+) +(\d+)(?: (\d{4}))?\s*", line
        )
        if date:
            mon, d, yr = date.groups()
            active = int(yr or active)
            day = dt.date(
                active,
                "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split().index(mon)
                + 1,
                int(d),
            )
        elif comp == "copa" and " @ " in line:
            m = re.fullmatch(r"\s*(.+?)\s+(\d+)-(\d+)\s+(.+?)\s+@.*", line)
            if not m or not day or day == dt.date(2024, 7, 14):
                ignored += 1
                continue
            x, h, a, y = m.groups()
            games.append(dict(date=str(day), team1=x, team2=y, score=[int(h), int(a)]))
        elif re.search(r"\s+v\s+", line):
            match = re.fullmatch(
                r"\s*(?:\d\d:\d\d\s+)?(.+?)\s+v\s+(.+?)\s+(\d+)-(\d+)(?:\s+\(\d+-\d+\))?\s*",
                line,
            )
            if not match or not day:
                ignored += 1
                continue
            x, y, h, a = match.groups()
            games.append(dict(date=str(day), team1=x, team2=y, score=[int(h), int(a)]))
        elif (
            comp != "copa"
            and line.strip()
            and not line.strip().startswith(("#", "=", "▪", "("))
        ):
            day = None
    return json.dumps(dict(matches=games, excluded=ignored)).encode(), ignored


def load(root, db):
    manifest = json.loads(Path(__file__).with_name("files.json").read_text())
    with db.transaction():
        with db.cursor() as cur:
            cur.executemany(
                "INSERT INTO di.teams VALUES(%s,'wikidata',%s) ON CONFLICT DO NOTHING",
                [
                    ("nba:" + k, v)
                    for k, v in json.loads(
                        Path(__file__).with_name("nba.json").read_text()
                    ).items()
                ],
            )
    failed = False
    for path, (comp, year, digest) in manifest.items():
        data = (root / path).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(path)
        if path.endswith("-full.json"):
            from .players import enrich

            print(path, *enrich(db, comp, year, data))
            continue
        ignored = 0
        if path.endswith(".txt"):
            data, ignored = parse_txt(data.decode(), year, comp)
        count = sync(db, comp, year, data, dt.date(2026, 12, 25))
        print(path, count, ignored)
        failed |= count is None
    return int(failed)


if __name__ == "__main__":
    with psycopg.connect(os.environ["DI_DSN"], autocommit=True) as db:
        raise SystemExit(load(Path(sys.argv[1]), db))
