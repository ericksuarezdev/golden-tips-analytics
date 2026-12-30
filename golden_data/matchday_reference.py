"""Owner-only view of reviewed Golden Data finals; no provider calls or writes."""
import logging
import os
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from flask import abort, jsonify, request

from app.db import db_session, is_postgres
from golden_data.history_window import history_start, nba_seasons
from personal_access import personal_mode_enabled

LOG = logging.getLogger(__name__)
SOURCES = {
    "nba": ("nba", "wiki-nba", "https://creativecommons.org/licenses/by-sa/4.0/"),
    "epl": ("football", "openfootball-json", "https://creativecommons.org/publicdomain/zero/1.0/"),
    "laliga": ("football", "openfootball-json", "https://creativecommons.org/publicdomain/zero/1.0/"),
}
MAX_ROWS = 10000


def read_references(target, league, before, today):
    """Read just attributed finals in the active window, strictly before a fixture."""
    sport, source, license_url = SOURCES[league]
    start = history_start(today, sport)
    end = min(before, today + timedelta(days=1))
    window = {"start": start.isoformat()}
    if sport == "nba":
        window["seasons"] = nba_seasons(today)
    credits, matches = set(), []
    if end > start:
        with db_session(target) as db:
            rows = db.execute("""
                SELECT f.game_date AS day, f.home_team AS home, f.away_team AS away,
                       f.home_score AS hg, f.away_score AS ag, f.season,
                       i.attribution, i.source_url, i.license_url
                FROM golden_reference_finals f
                JOIN golden_reference_imports i ON i.source=f.source AND i.competition=f.competition
                  AND i.season=f.season AND i.checksum=f.checksum
                WHERE f.source=? AND f.competition=? AND f.sport=? AND i.license_url=?
                  AND f.game_date>=? AND f.game_date<?
                ORDER BY f.game_date DESC,f.home_team,f.away_team
                LIMIT ?
            """, (source, league, sport, license_url,
                  start.isoformat(), end.isoformat(), MAX_ROWS + 1)).fetchall()
        if len(rows) > MAX_ROWS:
            raise ValueError("reference row limit exceeded")
        for r in rows:
            try:
                game_day = date.fromisoformat(r["day"])
            except (TypeError, ValueError):
                continue
            if not start <= game_day < end:
                continue
            if sport == "nba" and r["season"] not in window["seasons"]:
                continue
            if not all(isinstance(r[k], str) and r[k].strip()
                       for k in ("home", "away", "season", "attribution", "source_url")):
                continue
            if r["home"].casefold() == r["away"].casefold():
                continue
            if not all(type(r[k]) is int and 0 <= r[k] <= (300 if sport == "nba" else 40)
                       for k in ("hg", "ag")):
                continue
            if sport == "nba" and r["hg"] == r["ag"]:
                continue
            matches.append({k: r[k] for k in ("day", "home", "away", "hg", "ag", "season")})
            credits.add(" · ".join((r["attribution"], r["source_url"], r["license_url"])))
    return {"matches": matches, "credits": sorted(credits), "window": window,
            "status": "available" if matches else "empty"}


def reference_finals():
    if not personal_mode_enabled():
        abort(404)
    league = request.args.get("league")
    before_text = request.args.get("before", "")
    try:
        before = date.fromisoformat(before_text)
        if before.isoformat() != before_text or league not in SOURCES:
            raise ValueError("invalid query")
    except ValueError:
        return jsonify(error="Consulta no válida"), 400
    target = os.getenv("GOLDEN_DAY_DATABASE_URL") or os.getenv("DATABASE_URL", "")
    if not is_postgres(target):
        return jsonify(status="unavailable"), 503
    try:
        today = datetime.now(ZoneInfo("America/Bogota")).date()
        return jsonify(**read_references(target, league, before, today))
    except Exception as exc:
        LOG.warning("Matchday reference history: %s", type(exc).__name__)
        return jsonify(status="unavailable"), 503
