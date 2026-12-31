"""Private, read-only observation and collector ledger summary.

An observation is not a unique match; a successful cycle is not exhaustive
coverage. No provider calls, credentials, raw feeds or writes are involved.
Each layer can be unavailable without masking the other layers.
"""
from datetime import date, datetime, timezone
import logging
from zoneinfo import ZoneInfo

from app.db import db_session
from golden_data.tennis_scores import TENNIS_SCORE_KEYS

LOG = logging.getLogger(__name__)
LOCAL = ZoneInfo("America/Bogota")
DAY_SOURCE = "the-odds-api"
DAY_LEAGUES = (
    ("epl", "Fútbol · Premier League"), ("laliga", "Fútbol · La Liga"),
    ("nba", "NBA"), ("nfl", "NFL"), ("nhl", "NHL"), ("mlb", "MLB"),
    ("tennis", "Tenis"), ("table_tennis", "Tenis de mesa"), ("euroleague", "Euroliga"),
)
JOURNEY_CACHE_LEAGUES = DAY_LEAGUES[:3]
COLLECTORS = (
    ("dunkapi", ("nba",), "DunkAPI · NBA", "Marcadores y estadísticas individuales"),
    ("dunkapi", ("nba-plays",), "DunkAPI · jugadas", "Martes/viernes UTC y arranque inicial elegible"),
    ("puck-nightly", ("nhl",), "Puck Nightly · NHL", "Archivo abierto · intento diario"),
    ("puckapi", ("nhl",), "PuckAPI · NHL", "Detalle · intento diario si está habilitado"),
    ("strikerapi", ("epl","laliga","bundesliga","serie-a","ligue-1","ucl","uel",
                    "libertadores","sudamericana"), "StrikerAPI · fútbol", "Rotación de competición"),
)
RUN_STATES = {"started", "complete", "partial", "failed", "unchanged"}


def _unknown():
    return {"state": "unavailable", "count": None, "last_local": None, "age_hours": None}


def _timestamp(value, now):
    if not isinstance(value, str):
        raise ValueError("invalid observation time")
    stamped = datetime.fromisoformat(value)
    if stamped.tzinfo is None:
        raise ValueError("missing offset")
    stamped = stamped.astimezone(timezone.utc)
    if stamped > now:
        raise ValueError("future timestamp")
    age = int((now - stamped).total_seconds() // 3600)
    return stamped, stamped.astimezone(LOCAL).strftime("%Y-%m-%d %H:%M"), age


def _observation(row, now):
    if row is None:
        return {"state": "empty", "count": 0, "last_local": None, "age_hours": None}
    try:
        count = row["n"]
        if type(count) is not int or count < 0:
            raise ValueError("invalid count")
        if count == 0:
            if row["latest"] is not None:
                raise ValueError("timestamp without observations")
            return {"state": "empty", "count": 0, "last_local": None, "age_hours": None}
        _, local, hours = _timestamp(row["latest"], now)
        return {"state": "aged" if hours >= 48 else "recent", "count": count,
                "last_local": local, "age_hours": hours}
    except (ValueError, TypeError, KeyError, OverflowError):
        return {**_unknown(), "state": "invalid"}


def _run(row, now):
    if row is None:
        return {"state": "not-recorded"}
    try:
        state, cycle = row["state"], row["cycle"]
        if state not in RUN_STATES or date.fromisoformat(cycle).isoformat() != cycle:
            raise ValueError("invalid cycle")
        stamped, local, hours = _timestamp(row["observed_at"], now)
        if stamped.date().isoformat() != cycle:
            raise ValueError("cycle mismatch")
        games, players = row["game_count"], row["player_count"]
        if type(games) is not int or type(players) is not int or min(games, players) < 0:
            raise ValueError("invalid count")
        return {"state": state, "cycle": cycle, "competition": row["competition"],
                "last_local": local, "age_hours": hours, "games": games, "players": players}
    except (ValueError, TypeError, KeyError, OverflowError):
        return {"state": "invalid"}


def _cache_stamp(row, now):
    """Only cache metadata, not the historical append-only ledger."""
    if row is None:
        return {"state": "not-recorded"}
    try:
        _, local, hours = _timestamp(row["updated"],now)
        return {"state": "aged" if hours>=48 else "recent",
                "last_local": local, "age_hours": hours}
    except (ValueError, TypeError, KeyError, OverflowError):
        return {"state": "invalid"}


def snapshot(target, now, *, available=True):
    """Source-scoped aggregates; distinguish real zero from an unread ledger."""
    if now.tzinfo is None:
        raise ValueError("timezone required")
    now = now.astimezone(timezone.utc)
    cards = [{"league": league, "label": label, "scores": _unknown(), "odds": _unknown()}
             for league, label in DAY_LEAGUES]
    cache = [{"league": league, "label": label, "scores": {"state":"unavailable"},
              "odds": {"state":"unavailable"}} for league,label in JOURNEY_CACHE_LEAGUES]
    ledger_readable = False
    props = _unknown()
    collectors = [{"label": label, "cadence": cadence, "state": "unavailable"}
                  for _, _, label, cadence in COLLECTORS]
    if available:
        try:
            keys = tuple(key for key, _ in DAY_LEAGUES) + TENNIS_SCORE_KEYS
            marks = ",".join("?" for _ in keys)
            with db_session(target) as db:
                rows = db.execute(
                    "SELECT CASE WHEN substr(league,1,11) IN ('tennis_atp_','tennis_wta_') "
                    "THEN 'tennis' ELSE league END AS league_group,kind,COUNT(*) AS n,MAX(observed_at) AS latest "
                    "FROM golden_day_observations WHERE source=? "
                    f"AND league IN ({marks}) AND kind IN ('scores','odds') GROUP BY league_group,kind",
                    (DAY_SOURCE,*keys)).fetchall()
            by_key = {(row["league_group"],row["kind"]):row for row in rows}
            for card in cards:
                for kind in ("scores","odds"):
                    card[kind] = _observation(by_key.get((card["league"],kind)), now)
            ledger_readable = True
        except Exception as exc:
            LOG.warning("Golden Data observation summary unavailable: %s",type(exc).__name__)

        try:
            # Jornada already reads this normal cache. Do not read raw data,
            # attempt to reconstruct the ledger, or obtain a privileged role.
            keys = tuple(f"golden-day-v1-{league}-{kind}" for league,_ in JOURNEY_CACHE_LEAGUES
                         for kind in ("scores","odds"))
            marks = ",".join("?" for _ in keys)
            with db_session(target) as db:
                rows = db.execute("SELECT name,updated FROM model_cache "
                                  f"WHERE name IN ({marks})",keys).fetchall()
            by_key = {row["name"]:row for row in rows}
            for card in cache:
                for kind in ("scores","odds"):
                    card[kind]=_cache_stamp(by_key.get(f"golden-day-v1-{card['league']}-{kind}"),now)
        except Exception as exc:
            LOG.warning("Golden Data Jornada cache metadata unavailable: %s",type(exc).__name__)

        try:
            # The existing table is exclusively the NBA props rotation.
            with db_session(target) as db:
                row = db.execute("SELECT COUNT(*) AS n,MAX(observed_at) AS latest "
                                 "FROM golden_player_prop_observations").fetchone()
            props = _observation(row, now)
        except Exception as exc:
            LOG.warning("Golden Data prop summary unavailable: %s",type(exc).__name__)

        try:
            # Scope each lookup to the known collectors; rotating football is
            # represented by its last actual competition rather than a daily
            # activity assertion for every league.
            with db_session(target) as db:
                for item, (source, competitions, _, _) in zip(collectors,COLLECTORS):
                    marks = ",".join("?" for _ in competitions)
                    row = db.execute(
                        "SELECT competition,cycle,state,game_count,player_count,observed_at "
                        "FROM golden_detail_runs WHERE source=? "
                        f"AND competition IN ({marks}) "
                        "ORDER BY cycle DESC,observed_at DESC,competition LIMIT 1",
                        (source,*competitions)).fetchone()
                    item.update(_run(row,now))
        except Exception as exc:
            LOG.warning("Golden Data run summary unavailable: %s",type(exc).__name__)
    return {"checked_local": now.astimezone(LOCAL).strftime("%Y-%m-%d %H:%M"),
            "day": cards, "ledger_readable": ledger_readable, "cache": cache,
            "props": props, "collectors": collectors}

