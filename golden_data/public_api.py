from datetime import date, timedelta
from flask import Blueprint, jsonify, request
from app.db import db_session
from golden_data.environments import targets

golden_api = Blueprint("golden_data_public", __name__, url_prefix="/api/golden-data")

@golden_api.get("/upcoming")
def upcoming():
    sport = request.args.get("sport", "football")
    if sport not in ("football", "nba"):
        return jsonify(error="Deporte no disponible"), 400
    today = date.today()
    with db_session(targets()["production"]) as con:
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
    with db_session(targets()["production"]) as con:
        rows=con.execute("""
          SELECT p.player_id,p.name,ps.metric,AVG(ps.value) AS average,
                 COUNT(*) AS observations
          FROM gd_player_stats ps JOIN gd_players p ON p.player_id=ps.player_id
          JOIN gd_sources s ON s.source_id=ps.source_id
          JOIN gd_matches m ON m.source_id=ps.source_id AND m.external_id=ps.external_id
          WHERE s.approved=1 AND p.sport=? AND m.status='finished'
          GROUP BY p.player_id,p.name,ps.metric
          ORDER BY p.name,ps.metric LIMIT 500
        """,(sport,)).fetchall()
    return jsonify(statistics=[dict(r) for r in rows])
