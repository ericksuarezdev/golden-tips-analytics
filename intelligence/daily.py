"""One local, fail-closed refresh of reviewed current-season league paths."""

import datetime as dt, hashlib, json, os, subprocess, sys
from pathlib import Path
import psycopg
from psycopg.types.json import Jsonb
from .ingest import sync
from .models import history, replay

LICENSE = "36ffd9dc085d529a7e60e1276d73ae5a030b020313e6c5408593a6ae2af39673"


def snapshot(repo, update):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(repo), *args])

    if update:
        git(
            "fetch",
            "--depth=1",
            "--no-tags",
            "https://github.com/openfootball/football.json.git",
            "HEAD",
        )
    revision = git("rev-parse", "FETCH_HEAD" if update else "HEAD").decode().strip()

    def read(path):
        return git("show", revision + ":" + path)

    if hashlib.sha256(read("LICENSE.md")).hexdigest() != LICENSE:
        raise PermissionError("Review license")
    return revision, read


def journal(db, comp, year, doc, today, revision):
    rows = history(db, comp)
    if not rows or (today - rows[-1][0]).days > 14:
        return 0
    model, report = replay(rows)
    if report.get("base", {}).get("n", 0) < 30:
        return 0
    written = 0
    for m in doc["matches"]:
        day = dt.date.fromisoformat(m["date"])
        if day != today + dt.timedelta(days=1) or m.get("score") is not None:
            continue
        x, y = [
            "openfootball:" + comp.split(".")[0] + ":" + m[k].strip()
            for k in ("team1", "team2")
        ]
        if not model.ready(x, y) or x == y:
            continue
        key = "openfootball:" + json.dumps([comp, year, x, y, str(day)])
        db.execute(
            "INSERT INTO di.games VALUES(%s,'openfootball',%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
            (key, comp, year, x, y, day),
        )
        if db.execute(
            "SELECT 1 FROM di.predictions WHERE game=%s AND model='mix-v1'", (key,)
        ).fetchone():
            continue
        for label, p in zip(
            ["home", "draw", "away"], model.forecast(x, y)[0]["calibrated"]
        ):
            written += db.execute(
                """INSERT INTO di.predictions SELECT id,'mix-v1',now(),%s,%s,%s FROM di.games WHERE id=%s AND day>(now() AT TIME ZONE 'UTC')::date AND NOT EXISTS(SELECT 1 FROM di.results WHERE game=%s)""",
                (
                    label,
                    p,
                    Jsonb(dict(commit=revision, through=str(rows[-1][0]), n=len(rows))),
                    key,
                    key,
                ),
            ).rowcount
    return written


def refresh(db, repo, update=False):
    rev, read = snapshot(repo, update)
    today = dt.datetime.now(dt.timezone.utc).date()
    manifest = json.loads(Path(__file__).with_name("files.json").read_text())
    for path, (comp, year, _) in manifest.items():
        if not path.startswith("football.json/2026-27/"):
            continue
        raw = read(path.split("/", 1)[1])
        doc = json.loads(raw)
        if not doc["matches"] or "2026/27" not in doc["name"]:
            raise ValueError(path)
        with db.transaction():
            n = sync(db, comp, year, raw, today)
            if n is not None:
                count = journal(db, comp, year, doc, today, rev)
                print(rev, comp, n, count)
        if n is None:
            raise RuntimeError(comp)


if __name__ == "__main__":
    with psycopg.connect(os.environ["DI_DSN"], autocommit=True) as db:
        refresh(db, Path(sys.argv[1]), "--fetch" in sys.argv[2:])
