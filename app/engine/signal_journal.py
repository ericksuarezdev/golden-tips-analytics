"""Prospective, append-only application journal (no wagers or model training).

A forecast is attached to a known fixture and receives the server's time.
Odds/training metadata and permission references are owner declarations, not
independently certified. Settlement reads an observed final result from the
same fixture. Corrections/rescheduling are quarantined, not silently rewritten.
"""
import json
import uuid
from datetime import datetime, timedelta, timezone

from app.db import db_session, is_postgres
from app.engine.signal_lab import (
    MAX_QUOTE_AGE_SECONDS, _label, _market_probability, _number, _timestamp,
    evaluate_signal_history,
)

FORECASTS = "golden_signal_forecasts_v1"
SETTLEMENTS = "golden_signal_settlements_v1"
RULES = {
    "football": ("api_football", "1x2_90", ("home", "draw", "away"),
                 {"ns", "scheduled"}, "ft"),
    "nba": ("espn_nba", "winner_full_game", ("home", "away"),
            {"status_scheduled", "scheduled"}, "status_final"),
}
MAX_FIXTURE_AGE = timedelta(hours=48)
MAX_LOOKAHEAD = timedelta(days=7)
WARNING = "Registro experimental; datos, permisos y entrenamiento declarados, no certificados."


class JournalConflict(ValueError):
    """Duplicate, changed event or impossible settlement."""


class ResultUnavailable(JournalConflict):
    """No reliable final observation yet; no result has been recorded."""


def _now(now):
    if now is None:
        return datetime.now(timezone.utc)
    if not isinstance(now, datetime) or now.utcoffset() is None:
        raise ValueError("Reloj interno inválido.")
    return now.astimezone(timezone.utc)


def _utc(value, field):
    # psycopg may return native datetimes for event observation timestamps.
    if isinstance(value, datetime):
        value = value.isoformat()
    return _timestamp(value, field)


def _schema(con):
    con.execute(f"""CREATE TABLE IF NOT EXISTS {FORECASTS} (
        forecast_id TEXT PRIMARY KEY, event_id BIGINT NOT NULL,
        event_source TEXT NOT NULL, event_external_id TEXT NOT NULL,
        sport TEXT NOT NULL, market TEXT NOT NULL, home_team TEXT NOT NULL,
        away_team TEXT NOT NULL, event_start TEXT NOT NULL,
        model_version TEXT NOT NULL, trained_until TEXT NOT NULL,
        forecast_at TEXT NOT NULL, selection TEXT NOT NULL,
        selection_index INTEGER NOT NULL,
        probability DOUBLE PRECISION NOT NULL CHECK(probability >= 0 AND probability <= 1),
        quote_source TEXT NOT NULL, odds_observed_at TEXT NOT NULL,
        market_odds TEXT NOT NULL, market_probability DOUBLE PRECISION NOT NULL,
        authorization_ref TEXT NOT NULL,
        UNIQUE(event_source, event_external_id, market, model_version)
    )""")
    con.execute(f"""CREATE TABLE IF NOT EXISTS {SETTLEMENTS} (
        forecast_id TEXT PRIMARY KEY REFERENCES {FORECASTS}(forecast_id),
        outcome INTEGER NOT NULL CHECK(outcome IN (0,1)),
        home_score INTEGER NOT NULL, away_score INTEGER NOT NULL,
        result_status TEXT NOT NULL, result_observed_at TEXT NOT NULL,
        settled_at TEXT NOT NULL
    )""")
    con.execute(f"CREATE INDEX IF NOT EXISTS idx_golden_signal_scope_v1 ON {FORECASTS}(sport,market,model_version,forecast_at)")


def _ready(con, target):
    if is_postgres(target):
        row = con.execute("SELECT to_regclass(?) AS forecasts, to_regclass(?) AS settlements",
                          (FORECASTS, SETTLEMENTS)).fetchone()
        return bool(row["forecasts"] and row["settlements"])
    row = con.execute("SELECT COUNT(*) AS n FROM sqlite_master WHERE type='table' AND name IN (?,?)",
                      (FORECASTS, SETTLEMENTS)).fetchone()
    return row["n"] == 2


def _begin_write(con, target):
    if not is_postgres(target):
        con.execute("BEGIN IMMEDIATE")
    _schema(con)


def _event(con, target, event_id, lock=False):
    suffix = " FOR UPDATE" if lock and is_postgres(target) else ""
    row = con.execute("""SELECT id,sport,source,external_id,home_team,away_team,start_time,
          status,home_score,away_score,updated_at,result_observed_at FROM events WHERE id=?""" + suffix,
                      (event_id,)).fetchone()
    if row is None:
        raise JournalConflict("Evento no disponible en Golden Data.")
    return dict(row)


def _event_id(value):
    if type(value) is not int or not 1 <= value <= 2**53 - 1:
        raise ValueError("event_id: identificador entero válido requerido.")
    return value


def _eligible_event(event, now):
    sport = event["sport"]
    if sport not in RULES:
        raise ValueError("El diario admite inicialmente fútbol y NBA.")
    source, market, selections, scheduled, _ = RULES[sport]
    if event["source"] != source or str(event["status"]).lower() not in scheduled:
        raise JournalConflict("Fuente o estado previo al partido no admitido.")
    if event["result_observed_at"] or event["home_score"] is not None or event["away_score"] is not None:
        raise JournalConflict("El evento ya contiene resultado o marcador.")
    start = _utc(event["start_time"], "event_start")
    updated = _utc(event["updated_at"], "fixture_updated_at")
    if not now < start <= now + MAX_LOOKAHEAD:
        raise JournalConflict("El partido debe comenzar en los próximos siete días.")
    if not updated <= now or now - updated > MAX_FIXTURE_AGE:
        raise JournalConflict("Calendario antiguo o no verificable: actualiza antes de registrar.")
    external = _label(event["external_id"], "event_external_id")
    home = _label(event["home_team"], "home_team")
    away = _label(event["away_team"], "away_team")
    if home == away:
        raise JournalConflict("Equipos inválidos.")
    return source, market, selections, start, external, home, away


def available_events(target, *, now=None):
    """Read only. A limited view, not a claim of complete schedule or license."""
    now = _now(now)
    with db_session(target) as con:
        rows = con.execute("""SELECT id,sport,source,external_id,home_team,away_team,start_time,
              status,home_score,away_score,updated_at,result_observed_at FROM events
              WHERE sport IN ('football','nba') AND source IN ('api_football','espn_nba')
              AND start_time>=? AND start_time<=? ORDER BY start_time,id LIMIT 1000""",
              (now.isoformat(), (now + MAX_LOOKAHEAD).isoformat())).fetchall()
        # Jornada's verified calendar is useful without weakening the existing
        # source-specific settlement contract. Count these separately; never
        # offer them as selectable fixtures or create forecasts from them.
        bridge = con.execute("""SELECT sport,start_time,updated_at FROM events
              WHERE source='the_odds_api' AND sport IN ('football','nba')
              AND status='scheduled' AND home_score IS NULL AND away_score IS NULL
              AND result_observed_at IS NULL AND external_id IS NOT NULL
              AND external_id<>'' AND start_time>=? AND start_time<=?
              ORDER BY start_time,id LIMIT 1001""",
              (now.isoformat(), (now + MAX_LOOKAHEAD).isoformat())).fetchall()
    calendar_only = {"football": 0, "nba": 0}
    from golden_data.calendar_bridge import MAX_AGE as BRIDGE_AGE
    for row in bridge[:1000]:
        try:
            start = _utc(row["start_time"], "event_start")
            observed = _utc(row["updated_at"], "fixture_updated_at")
            if now - BRIDGE_AGE <= observed <= now < start <= now + MAX_LOOKAHEAD:
                calendar_only[row["sport"]] += 1
        except ValueError:
            continue
    eligible = []
    for raw in rows:
        event = dict(raw)
        try:
            source, market, selections, start, _, home, away = _eligible_event(event, now)
        except ValueError:
            continue
        eligible.append(dict(event_id=event["id"], sport=event["sport"], source=source,
                             market=market, selections=list(selections), home_team=home,
                             away_team=away, event_start=start.isoformat()))
    return {"events": eligible[:100], "limited": len(rows) == 1000 or len(eligible) > 100,
            "calendar_only": calendar_only, "calendar_only_limited": len(bridge)>1000,
            "warning": WARNING}


def record_forecast(target, data, *, now=None):
    """Append one forecast. Clients cannot backdate or supply an outcome."""
    if not isinstance(data, dict):
        raise ValueError("Se requiere un objeto JSON.")
    fields = {"event_id", "model_version", "trained_until", "selection", "probability",
              "quote_source", "odds_observed_at", "market_odds", "authorized_use",
              "authorization_ref"}
    if set(data) != fields:
        raise ValueError("Campos incompletos o no admitidos; la fecha del pronóstico y resultado son del servidor.")
    if data["authorized_use"] is not True:
        raise ValueError("Confirma que tienes autorización para utilizar el calendario y las cuotas.")
    event_id = _event_id(data["event_id"])
    version = _label(data["model_version"], "model_version")
    trained = _timestamp(data["trained_until"], "trained_until")
    quote_source = _label(data["quote_source"], "quote_source")
    observed = _timestamp(data["odds_observed_at"], "odds_observed_at")
    authorization = _label(data["authorization_ref"], "authorization_ref")
    probability = _number(data["probability"], "probability", 0, 1)
    selection = _label(data["selection"], "selection")
    with db_session(target) as con:
        _begin_write(con, target)
        event = _event(con, target, event_id, lock=True)
        current = _now(now)  # Server time after the fixture is locked.
        source, market, selections, start, external, home, away = _eligible_event(event, current)
        if selection not in selections:
            raise ValueError("Selección no admitida para este mercado.")
        if not trained < current or observed > current:
            raise ValueError("Entrenamiento/cuotas posteriores al pronóstico.")
        if (current - observed).total_seconds() > MAX_QUOTE_AGE_SECONDS:
            raise ValueError("Cuotas demasiado antiguas.")
        index = selections.index(selection)
        odds = data["market_odds"]
        if not isinstance(odds, list) or len(odds) != len(selections):
            raise ValueError("Incluye todas las cuotas del mismo mercado, en el orden indicado.")
        benchmark = _market_probability(odds, index)
        key = uuid.uuid4().hex
        row = con.execute(f"""INSERT INTO {FORECASTS}
            (forecast_id,event_id,event_source,event_external_id,sport,market,home_team,
             away_team,event_start,model_version,trained_until,forecast_at,selection,
             selection_index,probability,quote_source,odds_observed_at,market_odds,
             market_probability,authorization_ref) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(event_source,event_external_id,market,model_version) DO NOTHING
            RETURNING forecast_id""",
            (key,event_id,source,external,event["sport"],market,home,away,start.isoformat(),
             version,trained.isoformat(),current.isoformat(),selection,index,probability,
             quote_source,observed.isoformat(),json.dumps(odds,allow_nan=False),benchmark,authorization)).fetchone()
        if row is None:
            raise JournalConflict("Ya existe un pronóstico para este evento, mercado y versión. No se sobrescribe.")
    return {"forecast_id": key, "forecast_at": current.isoformat(), "status": "recorded",
            "market": market, "market_probability": benchmark, "qualification": "not_certified",
            "warning": WARNING}


def _same_fixture(forecast, event):
    try:
        return (forecast["event_source"] == event["source"]
                and forecast["event_external_id"] == event["external_id"]
                and forecast["sport"] == event["sport"]
                and forecast["home_team"] == event["home_team"]
                and forecast["away_team"] == event["away_team"]
                and _utc(forecast["event_start"], "event_start") == _utc(event["start_time"], "start_time"))
    except ValueError:
        return False


def _score(value):
    return int(value) if type(value) in (float, int) and 0 <= value <= 1000 and int(value) == value else None


def _observed_result(forecast, event, now):
    if not _same_fixture(forecast, event):
        raise JournalConflict("El calendario o la identidad del partido cambió; requiere revisión.")
    source, market, _, _, final = RULES[forecast["sport"]]
    status = str(event["status"]).lower()
    if event["source"] != source or forecast["market"] != market or status != final:
        raise ResultUnavailable("No existe un resultado final admisible para este mercado.")
    home, away = _score(event["home_score"]), _score(event["away_score"])
    if home is None or away is None or (forecast["sport"] == "nba" and home == away):
        raise ResultUnavailable("Marcador final incompleto o inválido.")
    try:
        observed = _utc(event["result_observed_at"], "result_observed_at")
    except ValueError:
        raise ResultUnavailable("Falta la hora real de observación del resultado.") from None
    if not _utc(forecast["event_start"], "event_start") < observed <= now:
        raise ResultUnavailable("Hora de resultado inválida o todavía no observada.")
    winner = "home" if home > away else "away" if away > home else "draw"
    return int(forecast["selection"] == winner), home, away, status, observed.isoformat()


def _same_result(settled, result):
    return (settled["outcome"],settled["home_score"],settled["away_score"],
            settled["result_status"],settled["result_observed_at"]) == result


def settle_forecast(target, forecast_id, *, now=None):
    """Append one settlement based on a stored observation, not client input."""
    key = _label(forecast_id, "forecast_id")
    with db_session(target) as con:
        _begin_write(con, target)
        suffix = " FOR UPDATE" if is_postgres(target) else ""
        row = con.execute(f"SELECT * FROM {FORECASTS} WHERE forecast_id=?" + suffix, (key,)).fetchone()
        if row is None:
            raise JournalConflict("Pronóstico inexistente.")
        f = dict(row)
        event = _event(con, target, f["event_id"], lock=True)
        current = _now(now)
        result = _observed_result(f, event, current)
        prior = con.execute(f"SELECT * FROM {SETTLEMENTS} WHERE forecast_id=?", (key,)).fetchone()
        if prior is not None:
            if not _same_result(prior, result):
                raise JournalConflict("Resultado corregido: liquidación original conservada, revisión requerida.")
            return {"forecast_id": key, "status": "already_settled", "outcome": prior["outcome"]}
        con.execute(f"""INSERT INTO {SETTLEMENTS}
            (forecast_id,outcome,home_score,away_score,result_status,result_observed_at,settled_at)
            VALUES (?,?,?,?,?,?,?)""", (key,*result,current.isoformat()))
    return {"forecast_id": key, "status": "settled", "outcome": result[0]}


def _journal_rows(con, where="", params=(), limit=100):
    return con.execute(f"""SELECT f.*,s.outcome,s.home_score AS settled_home,s.away_score AS settled_away,
           s.result_observed_at AS settled_observed,s.result_status AS settled_status,s.settled_at,
           e.source AS current_source,e.external_id AS current_external,e.sport AS current_sport,
           e.home_team AS current_home,e.away_team AS current_away,e.start_time AS current_start,
           e.status AS current_status,e.home_score AS current_home_score,e.away_score AS current_away_score,
           e.result_observed_at AS current_observed
           FROM {FORECASTS} f LEFT JOIN {SETTLEMENTS} s ON s.forecast_id=f.forecast_id
           LEFT JOIN events e ON e.id=f.event_id {where}
           ORDER BY f.forecast_at DESC,f.forecast_id LIMIT {int(limit)}""",params).fetchall()


def _current_event(row):
    return dict(source=row["current_source"],external_id=row["current_external"],
                sport=row["current_sport"],home_team=row["current_home"],away_team=row["current_away"],
                start_time=row["current_start"],status=row["current_status"],
                home_score=row["current_home_score"],away_score=row["current_away_score"],
                result_observed_at=row["current_observed"])


def _state(row, now):
    event = _current_event(row)
    if not _same_fixture(row,event):
        return "review_required"
    if row["settled_at"] is None:
        try:
            _observed_result(row,event,now)
        except ResultUnavailable:
            return "pending"
        except JournalConflict:
            return "review_required"
        return "ready_to_settle"
    try:
        result = _observed_result(row,event,now)
    except JournalConflict:
        return "review_required"
    prior = (row["outcome"],row["settled_home"],row["settled_away"],
             row["settled_status"],row["settled_observed"])
    return "settled" if prior == result else "review_required"


def journal_summary(target, *, now=None):
    current = _now(now)
    with db_session(target) as con:
        if not _ready(con,target):
            return {"total": 0, "records": [], "limited": False, "warning": WARNING}
        total = con.execute(f"SELECT COUNT(*) AS n FROM {FORECASTS}").fetchone()["n"]
        rows = _journal_rows(con)
    records = []
    for raw in rows:
        row = dict(raw)
        item = {key:row[key] for key in ("forecast_id","event_id","sport","market","home_team",
                    "away_team","event_start","model_version","forecast_at","selection",
                    "probability","market_probability","quote_source")}
        item["state"] = _state(row,current)
        item["outcome"] = row["outcome"] if item["state"] == "settled" else None
        records.append(item)
    return {"total": total, "records": records,"limited": total > len(records),"warning": WARNING}


def journal_metrics(target, *, sport, model_version, now=None):
    if not isinstance(sport,str) or sport not in RULES:
        raise ValueError("Deporte no admitido.")
    version = _label(model_version,"model_version")
    market = RULES[sport][1]
    current = _now(now)
    with db_session(target) as con:
        rows = _journal_rows(con,"WHERE f.sport=? AND f.market=? AND f.model_version=?",
                             (sport,market,version),10001) if _ready(con,target) else []
    if len(rows)>10000:
        raise ValueError("Cohorte superior a 10.000 registros; no se trunca una evaluación.")
    history, states = [],{"pending":0,"ready_to_settle":0,"review_required":0,"settled":0}
    for raw in rows:
        row=dict(raw)
        state=_state(row,current)
        states[state]+=1
        if state!="settled":
            continue
        history.append(dict(event_id=row["event_external_id"],source=row["quote_source"],
           probability=row["probability"],outcome=row["outcome"],trained_until=row["trained_until"],
           forecast_at=row["forecast_at"],event_start=row["event_start"],
           result_observed_at=row["settled_observed"],odds_observed_at=row["odds_observed_at"],
           market_odds=json.loads(row["market_odds"]),selection_index=row["selection_index"]))
    metrics=evaluate_signal_history(history,sport=sport,market=market,model_version=version,
                as_of=current.isoformat()) if history else None
    return dict(sport=sport,market=market,model_version=version,states=states,
                metrics=metrics,qualification="not_certified",warning=WARNING)

