"""Commercial launch scope. Historical data and private admin endpoints are retained."""
import os
from flask import current_app, g, has_request_context

SPORT_LABELS = {"football":"Fútbol", "nba":"NBA", "tennis":"Tenis", "nfl":"NFL", "nhl":"NHL", "mlb":"MLB"}

def configured_sports(app):
    raw = app.config.get("LAUNCH_SPORTS", os.getenv("LAUNCH_SPORTS", "football,nba"))
    parts = tuple(dict.fromkeys(str(raw).lower().replace(" ", "").split(",")))
    if parts == ("all",):
        return tuple(SPORT_LABELS)
    if not parts or any(s not in SPORT_LABELS for s in parts):
        raise ValueError("LAUNCH_SPORTS debe contener deportes válidos separados por comas.")
    return parts

def public_sports():
    return configured_sports(current_app)

def public_labels():
    return {"all":"Todos", **{s:SPORT_LABELS[s] for s in public_sports()}}

def is_public_viewer():
    return has_request_context() and getattr(g, "role", None) == "public_viewer"

def sport_clause(sport="all", column="sport", *, public=False):
    """Return a parameterized predicate and tuple; preserve unrestricted admin queries."""
    if public or is_public_viewer():
        active = public_sports()
        if sport != "all":
            if sport not in active:
                raise ValueError("Este deporte no está habilitado para el lanzamiento.")
            return column+"=?", (sport,)
        return column+" IN ("+",".join("?" for _ in active)+")", active
    if sport != "all":
        return column+"=?", (sport,)
    return "1=1", ()

def odds_league_enabled(key, active):
    return ((key.startswith("soccer_") and "football" in active)
            or (key == "basketball_nba" and "nba" in active)
            or (key.startswith("tennis") and "tennis" in active)
            or (key == "americanfootball_nfl" and "nfl" in active)
            or (key == "icehockey_nhl" and "nhl" in active)
            or (key == "baseball_mlb" and "mlb" in active))
