"""Replay only current authorized Jornada snapshots, never call providers."""
import json
import logging
from datetime import datetime, timedelta, timezone

from app.db import db_session
from golden_data.market_journal import save_capture
from golden_data.matchday import LEAGUES, instant

log = logging.getLogger(__name__)


def replay(target, now):
    inserted = failures = 0
    with db_session(target) as db:
        rows = db.execute(
            "SELECT name, updated, data FROM model_cache WHERE name LIKE ?",
            ("golden-day-v1-%",)
        ).fetchall()
    allowed = {f"golden-day-v1-{league}-{kind}": (league, kind)
               for league in LEAGUES for kind in ("scores", "odds")}
    for row in rows:
        if row["name"] not in allowed:
            continue
        league, kind = allowed[row["name"]]
        try:
            observed = instant(row["updated"])
            if not now - timedelta(days=7) <= observed <= now:
                continue
            games = json.loads(row["data"])
            if not isinstance(games, dict) or len(games) > 500:
                raise ValueError("Invalid snapshot")
            valid = {}
            for key, game in games.items():
                start = instant(game["start"])
                if not observed - timedelta(days=3) <= start <= observed + timedelta(days=7):
                    continue
                if (kind == "odds") != (start > observed):
                    continue
                valid[key] = game
            if valid:
                inserted += save_capture(target, league, kind, observed, valid)
        except Exception as exc:
            failures += 1
            log.warning("Jornada replay %s %s %s", league, kind, type(exc).__name__)
    log.info("Jornada replay inserted=%d failed_batches=%d", inserted, failures)
    return inserted, failures


if __name__ == "__main__":
    import os
    target = os.environ.get("GOLDEN_DAY_DATABASE_URL") or os.environ["DATABASE_URL"]
    try:
        count, failed = replay(target, datetime.now(timezone.utc))
    except Exception as exc:
        raise SystemExit(type(exc).__name__) from None
    print(f"inserted={count} failed_batches={failed}")
    raise SystemExit(int(bool(failed)))
