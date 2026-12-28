"""Private chronological ledger of authorized, normalized match-day observations.

The Odds API permits retention and derived analytics. This table is internal:
do not expose a raw API, feed, CSV or download. No API keys or raw response bodies.
"""
import json
import logging
import math
from datetime import timezone
from app.db import db_session, is_postgres

SOURCE = "the-odds-api"
log = logging.getLogger(__name__)
SCHEMA = """
CREATE TABLE IF NOT EXISTS golden_day_observations (
    source TEXT NOT NULL,
    league TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('odds','scores')),
    external_id TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    start_time TEXT NOT NULL,
    home_team TEXT NOT NULL,
    away_team TEXT NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY(source, league, kind, external_id, observed_at)
)
"""

def _payload(kind, game):
    if kind == "scores":
        score = game.get("score")
        if isinstance(score, list) and len(score) == 2 and all(type(v) is int and 0 <= v < 500 for v in score):
            return {"score": score}
        return None
    market = game.get("market")
    if not market or market.get("count", 0) < 2:
        return None
    raw_rows = market.get("rows", [])
    if len(raw_rows) not in (2, 3):
        return None
    rows = []
    for row in raw_rows:
        if any(not isinstance(row.get(k), (int, float)) or not math.isfinite(row[k]) for k in ("price","avg","probability")):
            return None
        if not (1 < row["price"] < 10000 and 1 < row["avg"] < 10000 and 0 <= row["probability"] <= 1):
            return None
        if not isinstance(row.get("label"), str) or not isinstance(row.get("book"), str):
            return None
        rows.append({k: row[k] for k in ("label", "price", "avg", "probability", "book")})
    if abs(sum(r["probability"] for r in rows) - 1) > 0.00001:
        return None
    return {"count": market["count"], "oldest": market["oldest"], "market": "h2h", "region": "us", "rows": rows}

def save_capture(target, league, kind, observed, games, *, calendar_receipt=False):
    """Retain finals and usable pregame aggregate snapshots without new requests."""
    if kind not in ("odds", "scores") or observed.tzinfo is None:
        raise ValueError("Invalid observation")
    stamp = observed.astimezone(timezone.utc).isoformat()
    count = 0
    inserted, accepted = [], 0
    with db_session(target) as db:
        if not is_postgres(target):
            db.execute(SCHEMA)
            db.execute("CREATE INDEX IF NOT EXISTS golden_day_lookup ON golden_day_observations(league, kind, external_id, observed_at)")
        for external_id, game in games.items():
            if not isinstance(external_id, str) or not 0 < len(external_id) <= 128:
                continue
            payload = _payload(kind, game)
            if payload is None:
                continue
            accepted += 1
            cursor = db.execute("""INSERT INTO golden_day_observations
                (source,league,kind,external_id,observed_at,start_time,home_team,away_team,payload)
                VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING""",
                (SOURCE, league, kind, external_id, stamp, game["start"], game["home"], game["away"],
                 json.dumps(payload, allow_nan=False, ensure_ascii=False)))
            count += max(0, cursor.rowcount)
            if calendar_receipt and kind=="odds" and cursor.rowcount==1:
                inserted.append(dict(external_id=external_id,start_time=game["start"],
                                     home_team=game["home"],away_team=game["away"]))
    # Reaching this line means the ledger transaction committed. Missing or
    # failed receipt must not lose ledger rows. Do not publish a partial set
    # or replace an existing revision when a retry only hits duplicate keys.
    if calendar_receipt and kind=="odds" and count==accepted:
        try:
            from golden_data.calendar_bridge import publish_receipt
            publish_receipt(target,league,observed,inserted)
        except Exception as exc:
            log.warning("Golden calendar receipt %s %s",league,type(exc).__name__)
    return count

