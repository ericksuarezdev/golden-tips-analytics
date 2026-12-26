"""Initialize Golden Data explicitly; does not modify existing app tables."""
from pathlib import Path
from app.db import db_session

COMPETITIONS = {
    "world-cup": "Mundial FIFA", "euro": "Eurocopa",
    "copa-america": "Copa América", "nations-league": "UEFA Nations League",
    "world-cup-qualifiers": "Eliminatorias al Mundial",
    "afcon": "Copa Africana de Naciones", "gold-cup": "Copa Oro",
    "asian-cup": "Copa Asiática", "ucl": "Champions League",
    "uel": "Europa League", "uecl": "Conference League",
    "uefa-supercup": "Supercopa de Europa", "club-world-cup": "Mundial de Clubes",
    "intercontinental": "Copa Intercontinental", "libertadores": "Copa Libertadores",
    "sudamericana": "Copa Sudamericana", "recopa": "Recopa Sudamericana",
    "laliga": "La Liga", "epl": "Premier League", "bundesliga": "Bundesliga",
    "serie-a": "Serie A", "ligue-1": "Ligue 1", "primeira": "Primeira Liga",
    "eredivisie": "Eredivisie", "championship": "Championship",
    "belgium": "Liga de Bélgica", "colombia": "Liga colombiana",
    "brazil": "Brasileirão", "argentina": "Liga argentina", "liga-mx": "Liga MX",
    "mls": "MLS", "chile": "Liga chilena", "uruguay": "Liga uruguaya",
    "colombia-b": "Torneo BetPlay", "colombia-cup": "Copa BetPlay",
    "colombia-supercup": "Superliga colombiana", "brazil-b": "Brasileirão Série B",
    "brazil-cup": "Copa do Brasil", "argentina-cup": "Copa Argentina",
    "us-open-cup": "US Open Cup", "chile-cup": "Copa Chile",
    "peru": "Liga 1 Perú", "ecuador": "LigaPro Ecuador",
    "paraguay": "Primera División Paraguay", "bolivia": "Primera División Bolivia",
    "venezuela": "Liga FUTVE", "concacaf-champions": "Concacaf Champions Cup",
    "leagues-cup": "Leagues Cup",
    "nba": "NBA", "nba-playoffs": "NBA · Playoffs",
}

def initialize(target):
    schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    with db_session(target) as con:
        for statement in schema.split(";"):
            if statement.strip():
                con.execute(statement)
        for key, name in COMPETITIONS.items():
            con.execute(
                "INSERT INTO gd_competitions VALUES (?,?,?) ON CONFLICT DO NOTHING",
                (key, "nba" if key in ("nba", "nba-playoffs") else "football", name),
            )

def public_matches(target, competition_id):
    with db_session(target) as con:
        rows = con.execute(
            "SELECT m.* FROM gd_matches m JOIN gd_sources s ON s.source_id=m.source_id "
            "WHERE s.approved=1 AND m.competition_id=? ORDER BY m.match_date",
            (competition_id,),
        ).fetchall()
        return [dict(row) for row in rows]

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", required=True)
    args = parser.parse_args()
    initialize(args.database)
    print("Golden Data initialized")
