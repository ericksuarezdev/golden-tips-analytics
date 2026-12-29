import gzip
import json
from functools import lru_cache
from pathlib import Path
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from golden_data.history_window import history_start, nba_seasons
from flask import current_app, Blueprint, jsonify, request
from app.db import db_session
from golden_data.environments import targets

golden_api = Blueprint("golden_data_public", __name__, url_prefix="/api/golden-data")

@golden_api.get("/upcoming")
def upcoming():
    sport = request.args.get("sport", "football")
    if sport not in ("football", "nba"):
        return jsonify(error="Deporte no disponible"), 400
    today = date.today()
    with db_session(current_app.config.get("SNAPSHOT_DB") or targets()["production"]) as con:
        rows = con.execute("""
          SELECT m.match_date,m.kickoff_utc,m.status,c.name AS competition,
                 h.name AS home_team,a.name AS away_team,m.external_id,m.source_id
          FROM gd_matches m JOIN gd_sources s ON s.source_id=m.source_id
          JOIN gd_competitions c ON c.competition_id=m.competition_id
          JOIN gd_teams h ON h.team_id=m.home_id
          JOIN gd_teams a ON a.team_id=m.away_id
          WHERE s.approved=1 AND c.sport=? AND m.status='scheduled'
          AND m.match_date BETWEEN ? AND ?
          ORDER BY m.match_date,m.kickoff_utc LIMIT 200
        """,(sport,today.isoformat(),(today+timedelta(days=14)).isoformat())).fetchall()
    return jsonify(matches=[dict(r) for r in rows])

@golden_api.get("/players")
def players():
    sport = request.args.get("sport","football")
    if sport not in ("football","nba"):
        return jsonify(error="Deporte no disponible"),400
    today=datetime.now(ZoneInfo("America/Bogota")).date()
    with db_session(current_app.config.get("SNAPSHOT_DB") or targets()["production"]) as con:
        rows=con.execute("""
          SELECT p.player_id,p.name,ps.metric,AVG(ps.value) AS average,
                 COUNT(*) AS observations
          FROM gd_player_stats ps JOIN gd_players p ON p.player_id=ps.player_id
          JOIN gd_sources s ON s.source_id=ps.source_id
          JOIN gd_matches m ON m.source_id=ps.source_id AND m.external_id=ps.external_id
          WHERE s.approved=1 AND p.sport=? AND m.status='finished'
          AND m.match_date BETWEEN ? AND ?
          GROUP BY p.player_id,p.name,ps.metric
          ORDER BY p.name,ps.metric LIMIT 500
        """,(sport,history_start(today,sport).isoformat(),today.isoformat())).fetchall()
    return jsonify(statistics=[dict(r) for r in rows])


@lru_cache(maxsize=1)
def nba_revisions():
    data = json.loads(gzip.decompress(Path(__file__).with_name("nba.json.gz").read_bytes()))
    return {year: detail["revisions"] for year, detail in data.items()}


@golden_api.get("/seasons")
def seasons():
    with db_session(current_app.config.get("SNAPSHOT_DB") or targets()["production"]) as con:
        rows = con.execute("""
            SELECT c.competition_id, c.name, m.season, COUNT(*) AS total
            FROM gd_matches m JOIN gd_sources s ON m.source_id=s.source_id
            JOIN gd_competitions c ON c.competition_id=m.competition_id
            WHERE s.approved=1 AND m.source_id IN ('openfootball-json','538-nba','wiki-regular-2022','wiki-regular-2023','wiki-regular-2024','wiki-regular-2025','wiki-regular-2026','wikipedia-nba-2022','wikipedia-nba-2023','wikipedia-nba-2024','wikipedia-nba-2025','wikipedia-nba-2026') AND m.status<>'superseded'
            GROUP BY c.competition_id,c.name,m.season
            ORDER BY m.season DESC,c.name
        """).fetchall()
    today=datetime.now(ZoneInfo("America/Bogota")).date()
    return jsonify(seasons=[dict(r) for r in rows],
                   nba_window={"start":history_start(today,"nba").isoformat(),"seasons":nba_seasons(today)})


@golden_api.get("/season")
def season():
    with db_session(current_app.config.get("SNAPSHOT_DB") or targets()["production"]) as con:
        rows = con.execute("""
            SELECT s.source_url, m.match_date AS day, h.name AS home, a.name AS away,
                   m.home_score AS hg, m.away_score AS ag, m.status
            FROM gd_matches m JOIN gd_sources s ON m.source_id=s.source_id
            JOIN gd_teams h ON m.home_id=h.team_id
            JOIN gd_teams a ON m.away_id=a.team_id
            WHERE s.approved=1 AND m.source_id IN ('openfootball-json','538-nba','wiki-regular-2022','wiki-regular-2023','wiki-regular-2024','wiki-regular-2025','wiki-regular-2026','wikipedia-nba-2022','wikipedia-nba-2023','wikipedia-nba-2024','wikipedia-nba-2025','wikipedia-nba-2026') AND m.status<>'superseded'
              AND m.competition_id=? AND m.season=?
            ORDER BY m.match_date,m.external_id
        """, (request.args.get("league"), request.args.get("season"))).fetchall()
        profiles = con.execute("""
            SELECT p.player_name,p.team,p.metrics,s.source_url FROM gd_profiles p
            JOIN gd_sources s ON s.source_id=p.source_id
            WHERE s.approved=1 AND p.competition_id=? AND p.season=?
        """, (request.args.get("league"), request.args.get("season"))).fetchall()
    if not rows:
        return jsonify(error="Temporada sin registros autorizados"), 404
    today = date.today().isoformat()
    matches = [dict(r) for r in rows]
    for match in matches:
        source_url = match.pop("source_url")
        if match["status"] == "scheduled" and match["day"] < today:
            match["status"] = "unknown"
    from golden_data.stats import standings
    sport = "nba" if request.args.get("league") in ("nba", "nba-playoffs") else "football"
    players = sorted([[p["player_name"], p["team"], *json.loads(p["metrics"])] for p in profiles],
                     key=lambda row: (-row[2], row[0]))
    credit = ("FiveThirtyEight · Historical NBA Elo (Basketball-Reference.com) y RAPTOR · "
              "https://github.com/fivethirtyeight/data · CC BY 4.0 https://creativecommons.org/licenses/by/4.0/ · "
              "Temporadas regulares seleccionadas, métricas redondeadas y fechas normalizadas. "
              "En sede neutral se usa el equipo de referencia como local."
              if sport == "nba" else "OpenFootball · CC0 1.0")
    if request.args.get("league") == "nba-playoffs":
        credit = ("Colaboradores de Wikipedia en inglés · NBA playoffs · " + source_url +
                  " · Fechas y marcadores reordenados. Adaptación bajo CC BY-SA 4.0 · "
                  "https://creativecommons.org/licenses/by-sa/4.0/")
    revisions = {}
    if sport == "nba" and request.args.get("season","") >= "2021-22":
        if request.args.get("league") == "nba":
            credit = ("Colaboradores de Wikipedia en inglés · Fase regular parcial. Solo se incluyen "
                      "marcadores que coinciden en las fichas de ambos equipos. Datos reordenados "
                      "bajo CC BY-SA 4.0 · https://creativecommons.org/licenses/by-sa/4.0/")
        if players or request.args.get("league") == "nba":
            revisions = nba_revisions().get(str(int(request.args["season"][:4])+1), {})
            credit += " Promedios individuales de las fichas de equipo disponibles. Consulta Fuentes."
    return jsonify(matches=matches, players=players, credit=credit, revisions=revisions,
                   player_source=profiles[0]["source_url"] if profiles else None,
                   **standings(matches, sport))
