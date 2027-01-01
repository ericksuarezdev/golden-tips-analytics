"""Private calendar-only bridge from the persisted, normalized Jornada ledger.

No upstream calls, bookmaker payloads, scores, inferred results or new identities.
The existing Odds API identity namespace in events is preserved. This is not a
license to use fixtures from other sources or a change to journal eligibility.
"""
import json
import logging
import os
from datetime import datetime, timedelta, timezone

from app.db import db_session, is_postgres

log = logging.getLogger(__name__)
LEDGER_SOURCE = "the-odds-api"
EVENT_SOURCE = "the_odds_api"
SCOPES = {
    "epl": ("football", "EPL"),
    "laliga": ("football", "La Liga - Spain"),
    "nba": ("nba", "NBA"),
}
MAX_AGE = timedelta(hours=36)
MAX_LOOKAHEAD = timedelta(days=7)
MAX_BATCH = 1000
STATUS_KEY = "golden-calendar-bridge-status-v1"
RECEIPT_PREFIX = "golden-calendar-receipt-v1-"
MAX_RECEIPT_SIZE = 300000
COUNT_KEYS = ("eligible", "inserted", "refreshed", "unchanged", "conflicts", "rejected")
# Rejected raw candidates may be ambiguous or invalid; do not attribute them
# to a league. Scope counts describe only validated entries reconciled in the
# canonical events transaction, not the number of observations in the ledger.
SCOPE_COUNT_KEYS = tuple(key for key in COUNT_KEYS if key != "rejected")
SCOPE_BY_EVENT = {value: key for key, value in SCOPES.items()}


class CalendarLedgerMissing(RuntimeError):
    """Canonical connection has no ledger/cache relation (SQLSTATE 42P01)."""


def _instant(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("Timestamp must have a timezone")
    return value.astimezone(timezone.utc)


def _text(value, limit):
    return (isinstance(value, str) and 0 < len(value) <= limit
            and value == value.strip() and all(c.isprintable() for c in value))


def _candidate(raw, now):
    if raw["source"] != LEDGER_SOURCE or raw["league"] not in SCOPES:
        raise ValueError("Scope not admitted")
    if not _text(raw["external_id"], 128) or not all(
            _text(raw[k], 100) for k in ("home_team", "away_team")):
        raise ValueError("Invalid identity")
    if raw["home_team"].casefold() == raw["away_team"].casefold():
        raise ValueError("Invalid teams")
    observed, start = _instant(raw["observed_at"]), _instant(raw["start_time"])
    if not now - MAX_AGE <= observed <= now < start <= now + MAX_LOOKAHEAD:
        raise ValueError("Stale, future-observed or non-upcoming fixture")
    sport, league = SCOPES[raw["league"]]
    return dict(external_id=raw["external_id"], sport=sport, league=league,
                home_team=raw["home_team"], away_team=raw["away_team"],
                start_time=start.isoformat(), updated_at=observed.isoformat())


def read_candidates(ledger_target, now):
    """Only current persisted batches, no payload or even market columns.

    Match the exact cache revision so an empty/newer batch cannot refresh an
    obsolete fixture. The timestamp must come from the capture, not this job.
    """
    now = _instant(now)
    try:
        with db_session(ledger_target) as db:
            rows = db.execute("""SELECT j.source,j.league,j.external_id,j.observed_at,
                                    j.start_time,j.home_team,j.away_team
            FROM golden_day_observations j
            JOIN model_cache c ON c.name='golden-day-v1-'||j.league||'-odds'
                              AND c.updated=j.observed_at
            WHERE j.source=? AND j.kind='odds' AND j.league IN ('nba','epl','laliga')
                ORDER BY j.league,j.external_id LIMIT 1001""", (LEDGER_SOURCE,)).fetchall()
    except Exception as exc:
        # Fallback is permitted only for a missing read-side relation, never
        # for a write-side error, privilege failure or arbitrary DB exception.
        if getattr(exc, "sqlstate", None) == "42P01":
            raise CalendarLedgerMissing("Canonical ledger relation unavailable") from exc
        raise
    return _project_candidates(rows, now)


def _project_candidates(rows, now):
    if len(rows) > MAX_BATCH:
        raise ValueError("Calendar batch exceeds safe limit")
    result, rejected = {}, 0
    ambiguous = set()
    for row in rows:
        try:
            entry = _candidate(row, now)
        except (KeyError, ValueError, TypeError, OverflowError):
            rejected += 1
            continue
        key = entry["external_id"]
        if key in ambiguous:
            rejected += 1
        elif key in result:
            # An external ID shared by two scopes is ambiguous; do not guess.
            result.pop(key)
            ambiguous.add(key)
            rejected += 2
        else:
            result[key] = entry
    return list(result.values()), rejected


def publish_receipt(target, league, observed, inserted):
    """Called only after successful ledger commit; contains no market data.

    The cache role can write its existing namespace but cannot read the ledger.
    Publish only the identity of rows confirmed newly inserted in their exact
    revision. A newer/empty cache revision invalidates an older receipt.
    """
    if league not in SCOPES or len(inserted) > MAX_BATCH:
        return
    now = _instant(observed)
    stamp = now.isoformat()
    games = []
    for row in inserted:
        raw = dict(source=LEDGER_SOURCE, league=league, observed_at=stamp, **row)
        try:
            entry = _candidate(raw, now)
        except (KeyError, ValueError, TypeError, OverflowError):
            continue
        games.append({k:entry[k] for k in ("external_id","home_team","away_team","start_time")})
    payload = json.dumps({"version":1,"source":LEDGER_SOURCE,"league":league,
                          "games":games}, separators=(",", ":"), ensure_ascii=False)
    if len(payload) > MAX_RECEIPT_SIZE:
        raise ValueError("Calendar receipt too large")
    with db_session(target) as db:
        db.execute("""INSERT INTO model_cache (name,updated,data)
            SELECT ?,?,? WHERE EXISTS (SELECT 1 FROM model_cache WHERE name=? AND updated=?)
            ON CONFLICT(name) DO UPDATE SET updated=excluded.updated,data=excluded.data
            WHERE model_cache.updated<excluded.updated""",
            (RECEIPT_PREFIX+league,stamp,payload,"golden-day-v1-"+league+"-odds",stamp))


def read_receipt_candidates(target, now):
    """Minimal identity-only receipts from the configured Jornada cache.

    No raw normalized odds cache, market fields or ledger SELECT permission.
    A receipt is written post-commit, and must match the current cache revision.
    """
    now = _instant(now)
    with db_session(target) as db:
        receipts = db.execute("""WITH scopes(league) AS (VALUES ('epl'),('laliga'),('nba'))
            SELECT s.league,r.updated,r.data FROM scopes s
            JOIN model_cache c ON c.name='golden-day-v1-'||s.league||'-odds'
            JOIN model_cache r ON r.name=?||s.league AND r.updated=c.updated
            WHERE LENGTH(r.data)<=? ORDER BY s.league""",
            (RECEIPT_PREFIX, MAX_RECEIPT_SIZE)).fetchall()
    rows, matched = [], 0
    for receipt in receipts:
        stamp = _instant(receipt["updated"])
        if not now-MAX_AGE <= stamp <= now:
            continue
        payload = json.loads(receipt["data"])
        if (not isinstance(payload,dict) or payload.get("version") != 1
                or payload.get("source") != LEDGER_SOURCE or payload.get("league") != receipt["league"]
                or not isinstance(payload.get("games"),list)):
            raise ValueError("Invalid calendar receipt")
        for item in payload["games"]:
            if not isinstance(item,dict) or set(item) != {"external_id","home_team","away_team","start_time"}:
                raise ValueError("Invalid calendar receipt identity")
            rows.append(dict(source=LEDGER_SOURCE,league=receipt["league"],
                             observed_at=receipt["updated"],**item))
            if len(rows)>MAX_BATCH:
                raise ValueError("Calendar receipt batch exceeds safe limit")
        matched += 1
    entries, rejected = _project_candidates(rows, now)
    return entries, rejected, matched


def reconcile(ledger_target, events_target, now):
    """Insert/update only exact source-scoped, upcoming, scoreless fixtures."""
    entries, rejected = read_candidates(ledger_target, now)
    return reconcile_entries(events_target, entries, rejected)


def reconcile_entries(events_target, entries, rejected):
    """Write only validated identity projections, not scores or forecasts."""
    counts = dict(eligible=len(entries), rejected=rejected, inserted=0,
                  refreshed=0, unchanged=0, conflicts=0)
    by_scope = {scope: dict.fromkeys(SCOPE_COUNT_KEYS, 0) for scope in SCOPES}
    counts["scope_counts"] = by_scope
    if not entries:
        return counts
    with db_session(events_target) as db:
        if not is_postgres(events_target):
            db.execute("BEGIN IMMEDIATE")
        suffix = " FOR UPDATE" if is_postgres(events_target) else ""
        for e in entries:
            scope_counts = by_scope[SCOPE_BY_EVENT[(e["sport"], e["league"])]]
            scope_counts["eligible"] += 1
            values = (e["sport"], e["league"], e["home_team"], e["away_team"],
                      e["start_time"], EVENT_SOURCE, e["external_id"], e["updated_at"])
            inserted = db.execute("""INSERT INTO events
                (sport,league,home_team,away_team,start_time,status,source,external_id,updated_at)
                VALUES (?,?,?,?,?,'scheduled',?,?,?)
                ON CONFLICT(source,external_id)
                    WHERE external_id IS NOT NULL AND external_id<>'' DO NOTHING
                RETURNING id""", values).fetchone()
            if inserted:
                counts["inserted"] += 1
                scope_counts["inserted"] += 1
                continue
            old = db.execute("""SELECT id,sport,league,home_team,away_team,start_time,
                        status,home_score,away_score,result_observed_at,updated_at
                        FROM events WHERE source=? AND external_id=?""" + suffix,
                        (EVENT_SOURCE, e["external_id"])).fetchone()
            if old is None:
                counts["conflicts"] += 1
                scope_counts["conflicts"] += 1
                continue
            try:
                exact = (all(old[k] == e[k] for k in ("sport", "league", "home_team", "away_team"))
                         and _instant(old["start_time"]) == _instant(e["start_time"]))
                previous = _instant(old["updated_at"]) if old["updated_at"] is not None else None
            except (ValueError, TypeError, OverflowError):
                counts["conflicts"] += 1
                scope_counts["conflicts"] += 1
                continue
            if (not exact or old["status"] != "scheduled"
                    or any(old[k] is not None for k in ("home_score", "away_score", "result_observed_at"))):
                counts["conflicts"] += 1
                scope_counts["conflicts"] += 1
                continue
            if previous is not None and previous >= _instant(e["updated_at"]):
                counts["unchanged"] += 1
                scope_counts["unchanged"] += 1
                continue
            # The row lock (or SQLite write transaction) protects against
            # concurrent result writes. No result/status field is overwritten.
            db.execute("UPDATE events SET updated_at=? WHERE id=?",
                       (e["updated_at"], old["id"]))
            counts["refreshed"] += 1
            scope_counts["refreshed"] += 1
    return counts


def _record_status(target, started, state, counts=None, error_type=None, *, source_mode=None, matched_scopes=None):
    """One bounded, private operational record, not a sports observation.

    The cache already exists; never provision tables or request privileges.
    Fixed-width UTC timestamps order runs reliably in its TEXT column.
    A late-finishing older worker must not obscure a newer execution.
    """
    stamp = _instant(started).isoformat(timespec="microseconds")
    record = {"version": 1, "state": state, "started_at": stamp}
    if state != "started":
        record["finished_at"] = datetime.now(timezone.utc).isoformat(timespec="microseconds")
    if counts is not None:
        record["counts"] = {key: counts[key] for key in COUNT_KEYS
                            if type(counts.get(key)) is int and counts[key] >= 0}
        raw_scopes = counts.get("scope_counts")
        if isinstance(raw_scopes, dict):
            scope_counts = {}
            for scope in SCOPES:
                values = raw_scopes.get(scope)
                if not isinstance(values, dict):
                    continue
                clean = {key: values[key] for key in SCOPE_COUNT_KEYS
                         if type(values.get(key)) is int and values[key] >= 0}
                if (len(clean) == len(SCOPE_COUNT_KEYS)
                        and clean["eligible"] == sum(clean[key] for key in SCOPE_COUNT_KEYS if key != "eligible")):
                    scope_counts[scope] = clean
            # Never present a partial or inconsistent breakdown as complete.
            if (len(scope_counts) == len(SCOPES)
                    and all(sum(row[key] for row in scope_counts.values()) == record["counts"].get(key)
                            for key in SCOPE_COUNT_KEYS)):
                record["scope_counts"] = scope_counts
    if error_type and error_type.isidentifier() and len(error_type) <= 80:
        record["error_type"] = error_type
    if source_mode in ("ledger", "receipt"):
        record["source_mode"] = source_mode
    if type(matched_scopes) is int and 0<=matched_scopes<=len(SCOPES):
        record["matched_scopes"] = matched_scopes
    with db_session(target) as db:
        db.execute("""INSERT INTO model_cache (name,updated,data) VALUES (?,?,?)
            ON CONFLICT(name) DO UPDATE SET updated=excluded.updated,data=excluded.data
            WHERE model_cache.updated<=excluded.updated""",
            (STATUS_KEY, stamp, json.dumps(record, separators=(",", ":"))))


def _report_status(target, started, state, counts=None, error_type=None, **metadata):
    """Telemetry is best-effort, never a prerequisite for reconciliation."""
    if not is_postgres(target):
        return
    try:
        _record_status(target, started, state, counts, error_type, **metadata)
    except Exception as exc:
        log.warning("Calendar bridge status unavailable: %s", type(exc).__name__)


def sync():
    """Only the private production entrypoint; opt out without changing code."""
    if (os.getenv("RENDER") != "true" or os.getenv("GOLDEN_PERSONAL_MODE") != "1"
            or os.getenv("GOLDEN_CALENDAR_BRIDGE", "1") != "1"):
        return None
    # The capture credential is deliberately INSERT-only on the ledger.
    # Prefer the canonical ledger when present. When it is absent, an explicit
    # configured cache provides minimal post-commit identity receipts only;
    # it does not grant access to odds, results or the underlying ledger.
    target = os.getenv("DATABASE_URL", "")
    # Status is aggregate operational metadata only. Prefer the existing cache
    # credential, which can report canonical-connection failures independently.
    cache_target = os.getenv("GOLDEN_DAY_DATABASE_URL", "")
    status_target = cache_target if is_postgres(cache_target) else target
    started = datetime.now(timezone.utc)
    _report_status(status_target, started, "started")
    if not is_postgres(target):
        log.warning("Calendar bridge requires the canonical persistent PostgreSQL target")
        _report_status(status_target, started, "missing_canonical")
        return None
    try:
        counts = reconcile(target, target, started)
    except CalendarLedgerMissing:
        if not is_postgres(cache_target):
            _report_status(status_target, started, "error", error_type="UndefinedTable", source_mode="ledger")
            raise
        matched = None
        try:
            entries,rejected,matched = read_receipt_candidates(cache_target, started)
            counts = reconcile_entries(target, entries, rejected)
        except Exception as exc:
            _report_status(status_target, started, "error", error_type=type(exc).__name__,
                           source_mode="receipt", matched_scopes=matched)
            raise
        state = ("waiting_receipt" if matched==0 else "partial_receipts" if matched<len(SCOPES)
                 else "ok" if counts["eligible"] else "no_candidates")
        _report_status(status_target, started, state, counts,
                       source_mode="receipt", matched_scopes=matched)
        log.info("Private calendar receipts matched_scopes=%d eligible=%d inserted=%d refreshed=%d",
                 matched,counts["eligible"],counts["inserted"],counts["refreshed"])
        return counts
    except Exception as exc:
        _report_status(status_target, started, "error", error_type=type(exc).__name__)
        raise
    _report_status(status_target, started, "ok" if counts["eligible"] else "no_candidates", counts,
                   source_mode="ledger")
    log.info("Private calendar bridge eligible=%d inserted=%d refreshed=%d unchanged=%d conflicts=%d rejected=%d",
             *(counts[key] for key in COUNT_KEYS))
    return counts


