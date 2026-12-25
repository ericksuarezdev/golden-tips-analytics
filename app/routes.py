from math import isfinite
import re
from datetime import datetime, timezone
from app.analytics import db
from app.launch import sport_clause, public_sports, is_public_viewer
from app.professional import normalize_time, safe_score, state_of, result_observed_at
from app.team_logos import image_url, remember, enrich
from flask import Blueprint, current_app, jsonify, request, send_from_directory, render_template, g

from app.db import db_session
from app.engine.markets import analyze_price, remove_overround
from app.engine.advanced import poisson_match as football_1x2
from app.engine.backtest import evaluate_binary_predictions
from app.providers.base import ProviderError
from app.services.provider_service import provider_service
from app.providers.public_sports import PublicSportsProvider

api = Blueprint("api", __name__)


def provider_error(exc):
    return jsonify({"error": str(exc)}), 503


@api.get("/health")
def health():
    return jsonify({
        "status": "ok",
        "app": "Golden Tips Analytics",
        "version": "6.0.0" if current_app.config.get("COMMERCIAL_ENABLED") else "4.0.0",
        "release": "11.0.0"
    })


@api.get("/providers")
def list_providers():
    return jsonify({
        "providers": provider_service.available_providers()
    })


@api.get("/providers/football/fixtures")
def provider_football_fixtures():
    allowed = {
        "date", "league", "season", "team",
        "last", "next", "from", "to", "status"
    }

    params = {
        key: value
        for key, value in request.args.items()
        if key in allowed
    }

    if not params:
        return jsonify({
            "error": "Indica al menos un filtro, por ejemplo ?date=2026-12-16"
        }), 400

    try:
        fixtures = provider_service.football_fixtures(**params)
        return jsonify({
            "count": len(fixtures),
            "fixtures": fixtures
        })
    except ProviderError as exc:
        return provider_error(exc)


@api.get("/providers/odds/sports")
def provider_odds_sports():
    all_sports = request.args.get("all", "false").lower() == "true"

    try:
        sports_data = provider_service.sports(all_sports=all_sports)
        if not all_sports:
            sports_data = [
                item for item in sports_data
                if item.get("active", True)
            ]

        return jsonify({
            "count": len(sports_data),
            "sports": sports_data
        })
    except ProviderError as exc:
        return provider_error(exc)


@api.get("/providers/odds/<sport>/events")
def provider_odds_events(sport):
    if not re.fullmatch(r"[a-zA-Z0-9_]+",sport): return jsonify(error="Liga inválida."),400
    regions = request.args.get("regions", "us")
    markets = request.args.get("markets", "h2h")

    try:
        result = provider_service.odds_events(
            sport=sport,
            regions=regions,
            markets=markets
        )
        return jsonify(result)
    except ProviderError as exc:
        return provider_error(exc)




@api.post("/providers/football/fixtures/sync")
def sync_football_fixtures():
    return sync_public_sport_events("football")

@api.get("/providers/football/fixture-statistics")
def football_fixture_statistics():
    fixture_id = request.args.get("fixture")
    if not fixture_id:
        return jsonify({"error": "Indica fixture=<id>."}), 400
    try:
        provider = provider_service.registry.get("api_football")
        return jsonify({"statistics": provider.get_fixture_statistics(fixture_id)})
    except ProviderError as exc:
        return provider_error(exc)


@api.get("/providers/football/fixture-players")
def football_fixture_players():
    fixture_id = request.args.get("fixture")
    if not fixture_id:
        return jsonify({"error": "Indica fixture=<id>."}), 400
    try:
        provider = provider_service.registry.get("api_football")
        return jsonify({"players": provider.get_fixture_players(fixture_id)})
    except ProviderError as exc:
        return provider_error(exc)


@api.get("/providers/football/standings")
def football_standings():
    league, season = request.args.get("league"), request.args.get("season")
    if not league or not season:
        return jsonify({"error": "Indica league=<id>&season=<año>."}), 400
    try:
        provider = provider_service.registry.get("api_football")
        return jsonify({"standings": provider.get_standings(league, season, request.args.get("team"))})
    except ProviderError as exc:
        return provider_error(exc)


@api.get("/providers/football/team-statistics")
def football_team_statistics():
    required = ("league", "season", "team")
    if any(not request.args.get(k) for k in required):
        return jsonify({"error": "Indica league, season y team."}), 400
    try:
        provider = provider_service.registry.get("api_football")
        result = provider.get_team_statistics(
            request.args["league"], request.args["season"], request.args["team"],
            request.args.get("date")
        )
        return jsonify({"statistics": result})
    except ProviderError as exc:
        return provider_error(exc)


@api.post("/providers/odds/<sport>/sync")
def sync_odds(sport):
    if not re.fullmatch(r"[a-zA-Z0-9_]+",sport): return jsonify(error="Liga inválida."),400
    regions = request.args.get("regions", "us")
    markets = request.args.get("markets", "h2h")
    if regions not in {"us","us2","uk","eu","au"}: return jsonify(error="Selecciona una sola región soportada para conservar su procedencia."),400
    try:
        payload = provider_service.odds_events(sport, regions, markets)
        saved_events = saved_odds = 0
        with db() as con:
            for event in payload["events"]:
                sport_key = event.get("sport") or sport
                sport_name = ("nba" if sport_key.startswith("basketball") else
                              "nfl" if sport_key.startswith("americanfootball") else
                              "tennis" if sport_key.startswith("tennis") else
                              "football" if sport_key.startswith("soccer") else
                              "nhl" if sport_key.startswith("icehockey") else
                              "mlb" if sport_key.startswith("baseball") else sport_key)
                con.execute("""
                    INSERT INTO events(sport, league, home_team, away_team, start_time, status, source, external_id)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(source, external_id) WHERE external_id IS NOT NULL AND external_id <> '' DO UPDATE SET start_time=excluded.start_time,home_team=excluded.home_team,away_team=excluded.away_team
                """, (sport_name, event.get("league") or sport,
                      event.get("home_team") or "TBD", event.get("away_team") or "TBD",
                      normalize_time(event.get("start_time")), event.get("status", "scheduled"),
                      event["source"], event["external_id"]))
                row = con.execute("SELECT id FROM events WHERE source = ? AND external_id = ?",
                                  (event["source"], event["external_id"])).fetchone()
                if row:
                    saved_events += 1
                    for odd in payload["odds"]:
                        if odd["external_event_id"] == event["external_id"]:
                            con.execute("""
                                INSERT INTO odds(event_id, bookmaker, market, selection, decimal_odds, point, provider_updated_at, captured_at, region)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """, (row["id"], odd["bookmaker"], odd["market"],
                                  odd["selection"], odd["decimal_odds"], odd.get("point"), odd.get("provider_updated_at"), datetime.now(timezone.utc).isoformat(), regions))
                            saved_odds += 1
        return jsonify({"status": "ok", "events_processed": saved_events,
                        "odds_snapshots_saved": saved_odds,
                        "note": "Cada sincronización agrega una captura de cuotas para conservar movimientos."})
    except ProviderError as exc:
        return provider_error(exc)


PUBLIC_SPORTS = PublicSportsProvider(timeout=10)
SUPPORTED_SPORTS = {"football", "nba", "tennis", "nfl", "nhl", "mlb"}


def requested_events(sport):
    """Keep API-Football and public ESPN data clearly separated."""
    if sport=="football":
        if request.args.get("provider")=="espn":
            date=request.args.get("date")
            if not date: raise ValueError("Selecciona fecha para fútbol público.")
            return PUBLIC_SPORTS.soccer_events(request.args.get("league","col.1"),date,request.args.get("end"))
        params={k:v for k,v in request.args.items() if k in {"date","league","season","team","last","next","from","to","status"}}
        if not params:raise ValueError("Indica filtros de API-Football o provider=espn y fecha.")
        return provider_service.football_fixtures(**params)
    if sport=="mlb" and request.args.get("end"):
        if not request.args.get("date"):raise ValueError("Indica fecha inicial del intervalo MLB.")
        return PUBLIC_SPORTS.mlb_range(request.args["date"],request.args["end"])
    return PUBLIC_SPORTS.events(sport,request.args.get("date"),request.args.get("tour"))

@api.get("/providers/<sport>/events")
def public_sport_events(sport):
    sport=sport.lower()
    if sport not in SUPPORTED_SPORTS:return jsonify(error="Deporte no soportado."),404
    try:events=requested_events(sport)
    except ProviderError as exc:return provider_error(exc)
    except ValueError as exc:return jsonify(error=str(exc)),400
    return jsonify(sport=sport,count=len(events),events=events,data_type="schedule_and_results")

@api.post("/providers/<sport>/events/sync")
def sync_public_sport_events(sport):
    sport=sport.lower()
    if sport not in SUPPORTED_SPORTS:return jsonify(error="Deporte no soportado."),404
    try:events=requested_events(sport)
    except ProviderError as exc:return provider_error(exc)
    except ValueError as exc:return jsonify(error=str(exc)),400
    return jsonify(persist_event_records(sport,events))

def persist_event_records(sport,events):
    """Persist verified-source rows; called inside a real/demo request context."""
    from app.v4data import put_log
    inserted = 0
    updated = 0
    with db() as con:
        for event in events:
            if not event.get("external_id") or event.get("sport")!=sport or not event.get("home_team") or not event.get("away_team") or not normalize_time(event.get("start_time")):
                continue
            now=datetime.now(timezone.utc).isoformat()
            status=event.get("status") or "scheduled"
            hs,aws=safe_score(event.get("home_score")),safe_score(event.get("away_score"))
            if state_of(status)=="finished" and (hs is None or aws is None): hs=aws=None
            cur = con.execute("""
                INSERT INTO events(sport, league, home_team, away_team, start_time, status, source, external_id, home_score, away_score, updated_at, home_logo, away_logo, result_observed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(source, external_id) WHERE external_id IS NOT NULL AND external_id <> '' DO NOTHING
                RETURNING id
            """, (event["sport"], event.get("league") or sport.upper(), event["home_team"], event["away_team"],
                  normalize_time(event.get("start_time")), status, event["source"], event["external_id"], hs, aws, now, image_url(event.get("home_logo")), image_url(event.get("away_logo")), result_observed_at(None,status,hs,aws,now)))
            row = cur.fetchone()
            if row:
                inserted += 1
            else:
                old=con.execute("SELECT * FROM events WHERE source=? AND external_id=?",(event["source"],event["external_id"])).fetchone()
                if old and state_of(old["status"])=="finished":
                    if state_of(status)!="finished" or hs is None or aws is None:
                        status,hs,aws=old["status"],old["home_score"],old["away_score"]
                if state_of(status)=="finished" and (hs is None or aws is None):
                    # Never combine a partial final score with earlier live scores.
                    hs=aws=None
                new_start=normalize_time(event.get("start_time")) or old["start_time"]
                same_identity=(new_start==old["start_time"] and old["home_team"]==event["home_team"] and old["away_team"]==event["away_team"])
                observed=result_observed_at(old if same_identity else None,status,hs,aws,now)
                con.execute("UPDATE events SET status=?,start_time=?,home_score=?,away_score=?,updated_at=?,home_logo=COALESCE(?,home_logo),away_logo=COALESCE(?,away_logo),result_observed_at=? WHERE source=? AND external_id=?",
                            (status,new_start,hs,aws,now,image_url(event.get("home_logo")),image_url(event.get("away_logo")),observed,event["source"],event["external_id"]))
                updated += 1
            for side in ("home","away"):
                remember(con,event["sport"],event[side+"_team"],event.get(side+"_logo"),event["source"])
            if sport=="tennis" and state_of(event.get("status"))=="finished" and event.get("tennis_games") and safe_score(event.get("home_score")) is not None and safe_score(event.get("away_score")) is not None:
                for i,(side,rival) in enumerate((("home","away"),("away","home"))):
                    for metric,value in (("sets_won",event[side+"_score"]),("games_won",event["tennis_games"][i])):
                        put_log(con,"tennis",event[side+"_team"],metric,event["external_id"],normalize_time(event["start_time"]),event[rival+"_team"],event[side+"_team"],None,value,event["source"])
                    logo=image_url(event.get(side+"_logo"))
                    if logo:
                        con.execute("INSERT INTO player_profiles VALUES(?,?,?,?,?,?) ON CONFLICT(sport,player,source) DO UPDATE SET headshot=excluded.headshot,team=excluded.team,updated=excluded.updated",("tennis",event[side+"_team"],event["source"],logo,event[side+"_team"],now))
    return {"status":"ok","sport":sport,"received":len(events),"inserted":inserted,"already_existing_updated":updated}


@api.get("/providers/<sport>/events/<event_id>/statistics")
def public_sport_statistics(sport, event_id):
    if not re.fullmatch(r"[A-Za-z0-9_:-]{1,150}",event_id): return jsonify(error="ID inválido."),400
    sport = sport.lower()
    if sport not in SUPPORTED_SPORTS:
        return jsonify({"error": "Deporte no soportado."}), 404
    if sport == "football":
        try:
            if request.args.get("provider")=="espn":
                stats=PUBLIC_SPORTS.event_statistics("football",event_id,league=request.args.get("league"))
            else: stats = provider_service.registry.get("api_football").get_fixture_statistics(event_id)
        except ProviderError as exc:
            return provider_error(exc)
    else:
        try:
            stats = PUBLIC_SPORTS.event_statistics(sport, event_id, request.args.get("tour"))
        except ProviderError as exc:
            return provider_error(exc)
    return jsonify({"sport": sport, "event_id": event_id, "statistics": stats})


@api.get("/sports")
def sports():
    items = [
        {"id": "football", "name": "Fútbol", "statistics_source": "API-Football (clave) / ESPN público (no oficial; ligas seleccionadas)", "odds_source": "The Odds API (optional key)", "status": "public_data_available"},
        {"id": "nba", "name": "NBA", "statistics_source": "ESPN public scoreboard/summary (unofficial)", "odds_source": "The Odds API (optional key)", "status": "public_data_available"},
        {"id": "tennis", "name": "Tenis", "statistics_source": "ESPN ATP/WTA scoreboard/summary (unofficial)", "odds_source": "The Odds API (optional key)", "status": "public_data_available"},
        {"id": "nfl", "name": "NFL", "statistics_source": "ESPN public scoreboard/summary (unofficial)", "odds_source": "The Odds API (optional key)", "status": "public_data_available"},
        {"id": "nhl", "name": "NHL", "statistics_source": "NHL public web API (undocumented)", "odds_source": "The Odds API (optional key)", "status": "public_data_available"},
        {"id": "mlb", "name": "MLB", "statistics_source": "MLB Stats API public endpoints", "odds_source": "The Odds API (optional key)", "status": "public_data_available"}
    ]
    return jsonify(sports=[x for x in items if not is_public_viewer() or x["id"] in public_sports()])


@api.get("/events")
def list_events():
    try:
        limit=max(1,min(500,int(request.args.get("limit","500"))))
        offset=max(0,min(1000000,int(request.args.get("offset","0"))))
    except ValueError: return jsonify(error="Paginación inválida."),400
    with db() as con:
        clause,args=sport_clause()
        rows = con.execute("SELECT * FROM events WHERE "+clause+" ORDER BY start_time DESC, id DESC LIMIT ? OFFSET ?",(*args,limit,offset)).fetchall()

        events = enrich(con,[dict(r) for r in rows])
    return jsonify({"events": events,"limit":limit,"offset":offset})


@api.post("/events")
def create_event():
    data = request.get_json(silent=True)
    if not isinstance(data, dict): return jsonify({"error":"Envía un objeto JSON válido."}), 400
    required = ["sport", "league", "home_team", "away_team"]

    missing = [
        key for key in required
        if not isinstance(data.get(key), str) or not data[key].strip() or len(data[key]) > 150
    ]

    if missing:
        return jsonify({
            "error": "Faltan campos obligatorios.",
            "missing": missing
        }), 400

    if data.get("start_time"):
        try:
            parsed = datetime.fromisoformat(str(data["start_time"]).replace("Z","+00:00"))
            if parsed.tzinfo is None: parsed = parsed.replace(tzinfo=timezone.utc)
            data["start_time"] = parsed.astimezone(timezone.utc).isoformat()
        except ValueError: return jsonify({"error":"Fecha de inicio inválida."}),400
    sport = data["sport"].strip().lower()

    if sport not in {"football", "nba", "tennis", "nfl", "nhl", "mlb", "other"}:
        return jsonify({"error": "Deporte no soportado."}), 400

    with db() as con:
        cur = con.execute(
            """
            INSERT INTO events(
                sport, league, home_team, away_team, start_time
            ) VALUES (?, ?, ?, ?, ?)
            RETURNING id
            """,
            (
                sport,
                data["league"].strip(),
                data["home_team"].strip(),
                data["away_team"].strip(),
                data.get("start_time")
            )
        )
        event_id = cur.fetchone()["id"]

    return jsonify({
        "id": event_id,
        "message": "Evento creado."
    }), 201


@api.post("/odds")
def add_odds():
    data = request.get_json(silent=True)
    if not isinstance(data, dict): return jsonify({"error":"Envía un objeto JSON válido."}), 400

    try:
        event_id = int(data["event_id"])
        if event_id < 1 or event_id > 2**53-1 or float(data["event_id"]) != event_id: raise ValueError()
        odds = float(data["decimal_odds"])

        if not isfinite(odds) or odds <= 1 or odds > 10000:
            raise ValueError()

        market = str(data["market"]).strip()
        selection = str(data["selection"]).strip()
        bookmaker = str(data.get("bookmaker", "manual")).strip()
        point = float(data["point"]) if data.get("point") not in (None, "") else None
        if point is not None and not isfinite(point): raise ValueError()
        if not bookmaker or any(len(x)>150 for x in (market,selection,bookmaker)): raise ValueError()

        if not market or not selection or (market in {"spreads", "totals"} and point is None):
            raise KeyError()

    except (KeyError, TypeError, ValueError, OverflowError):
        return jsonify({
            "error": "Envía event_id, market, selection y decimal_odds > 1."
        }), 400

    with db() as con:
        exists = con.execute(
            "SELECT id FROM events WHERE id = ?",
            (event_id,)
        ).fetchone()

        if not exists:
            return jsonify({"error": "El evento no existe."}), 404

        cur = con.execute(
            """
            INSERT INTO odds(
                event_id, bookmaker, market, selection, decimal_odds, point, captured_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            RETURNING id
            """,
            (event_id, bookmaker, market, selection, odds, point, datetime.now(timezone.utc).isoformat())
        )

        odds_id = cur.fetchone()["id"]

    return jsonify({
        "id": odds_id,
        "message": "Cuota guardada."
    }), 201


@api.get("/events/<int:event_id>/odds")
def event_odds(event_id):
    with db() as con:
        rows = con.execute(
            """
            SELECT * FROM odds
            WHERE event_id = ?
            ORDER BY captured_at DESC
            """,
            (event_id,)
        ).fetchall()

    return jsonify({"odds": [dict(r) for r in rows]})


@api.post("/engine/market-analysis")
def market_analysis():
    data = request.get_json(silent=True)
    if not isinstance(data, dict): return jsonify({"error":"Envía un objeto JSON válido."}), 400

    try:
        result = analyze_price(
            float(data["model_probability"]),
            float(data["decimal_odds"])
        )
        return jsonify(result)
    except (KeyError, TypeError, ValueError) as exc:
        return jsonify({"error": str(exc)}), 400


@api.post("/engine/overround")
def overround():
    data = request.get_json(silent=True)
    if not isinstance(data, dict): return jsonify({"error":"Envía un objeto JSON válido."}), 400

    try:
        odds = data["odds"]
        fair = remove_overround(odds)

        return jsonify({
            "raw_implied_probabilities": [
                round(1 / float(o), 6) for o in odds
            ],
            "normalized_probabilities": [
                round(x, 6) for x in fair
            ],
            "overround": round(
                sum(1 / float(o) for o in odds) - 1, 6
            )
        })
    except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
        return jsonify({"error": str(exc)}), 400


@api.post("/engine/football/1x2")
def football_prediction():
    data = request.get_json(silent=True)
    if not isinstance(data, dict): return jsonify({"error":"Envía un objeto JSON válido."}), 400

    try:
        return jsonify(
            football_1x2(
                data["home_expected_goals"],
                data["away_expected_goals"]
            )
        )
    except (KeyError, TypeError, ValueError) as exc:
        return jsonify({"error": str(exc)}), 400


@api.post("/engine/backtest/binary")
def backtest_binary():
    data = request.get_json(silent=True)
    if not isinstance(data, dict): return jsonify({"error":"Envía un objeto JSON válido."}), 400

    try:
        return jsonify(
            evaluate_binary_predictions(data["predictions"])
        )
    except (KeyError, TypeError, ValueError) as exc:
        return jsonify({"error": str(exc)}), 400


@api.get("/")
def dashboard():
    if current_app.config.get("COMMERCIAL_ENABLED"):
        from app.commercial import csrf, session_role, visible_campaigns, metric
        from app.plans import viewer_plan
        campaigns=visible_campaigns() if g.role=="public_viewer" else []
        if g.role=="public_viewer":
            from app.beta import record_activity
            from flask import session
            record_activity(session.get("username"))
            metric("page","dashboard")
            for c in campaigns: metric("impression",c["id"])
        return render_template("dashboard.html",public_viewer=g.role=="public_viewer",real_allowed=current_app.config["PUBLIC_REAL_DATA"],token=csrf() if session_role() else "",admin=g.role=="admin",campaigns=campaigns,beta=current_app.config.get("BETA_MODE",False),plan=viewer_plan() if g.role=="public_viewer" else "premium",launch_sports=",".join(public_sports()) if g.role=="public_viewer" else "all")
    return send_from_directory(
        current_app.static_folder,
        "index.html"
    )
