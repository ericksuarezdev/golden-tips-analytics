"""Server-side subscription entitlements; no payment processor or card data."""
from datetime import datetime, timedelta, timezone
from flask import current_app, g, session
from app.db import db_session

PLANS = {
    "free":{"name":"Gratis","rank":0,"ads":True},
    "standard":{"name":"Estándar","rank":1,"ads":True},
    "premium":{"name":"Premium","rank":2,"ads":False},
}
SCHEMA = """CREATE TABLE IF NOT EXISTS commercial_plan_grants (
    username TEXT PRIMARY KEY REFERENCES commercial_users(username) ON DELETE CASCADE,
    plan TEXT NOT NULL CHECK(plan IN ('standard','premium')),
    expires TEXT NOT NULL, updated TEXT NOT NULL
)"""

def today_co():
    return (datetime.now(timezone.utc)-timedelta(hours=5)).date().isoformat()

def entitlement(username):
    with db_session(current_app.config["DATABASE_TARGET"]) as con:
        row=con.execute("SELECT plan,expires FROM commercial_plan_grants WHERE username=? AND expires>=?",(username,today_co())).fetchone()
    return (row["plan"],row["expires"]) if row and row["plan"] in PLANS else ("free",None)

def viewer_plan():
    # Effective access only: the beta never creates or modifies paid grants.
    if current_app.config.get("BETA_MODE"): return "premium"
    if not hasattr(g,"commercial_plan"):
        g.commercial_plan, g.plan_expiry = entitlement(session.get("username",""))
    return g.commercial_plan

def plan_at_least(plan):
    return PLANS[viewer_plan()]["rank"] >= PLANS[plan]["rank"]

def api_requirement(path):
    if path in {"/api/v8/walkforward","/api/analytics/calibration"}:
        return "premium"
    if path.startswith(("/api/analytics/model/","/api/v10/")) or path in {
        "/api/v4/props","/api/v4/players","/api/v4/intelligence","/api/v4/availability",
        "/api/v4/simulation","/api/v8/player-stats","/api/v8/standings","/api/v8/standings/options",
        "/api/analytics/market","/api/analytics/margin",
    }:
        return "standard"
    return "free"
