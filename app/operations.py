"""Read-only, private operations diagnostics. Never query an external feed."""
import os
from datetime import datetime, timezone
from app.db import db_session, is_postgres

SPORTS = ("football", "nba", "tennis", "nfl", "nhl", "mlb")

def iso(value):
    return value.isoformat() if hasattr(value, "isoformat") else value

def operations(target):
    now = datetime.now(timezone.utc)
    caps = [
        ("football-" + now.strftime("%Y-%m-%d"), 80, "Fútbol · día UTC"),
        ("odds-" + now.strftime("%Y-%m-%d"), 15, "Cuotas · día UTC"),
        ("odds-" + now.strftime("%Y-%m"), 450, "Cuotas · mes UTC"),
    ]
    sources = {sport: [] for sport in SPORTS}
    coverage = {sport: {"sport": sport, "events": 0, "scored": 0, "odds": 0, "player_rows": 0,
                       "logo_assets": 0, "player_names": 0, "last_update": None, "last_odds": None, "last_game": None} for sport in SPORTS}
    with db_session(target) as con:
        for r in con.execute("""SELECT sport,source,COUNT(*) AS n,
            SUM(CASE WHEN home_score IS NOT NULL AND away_score IS NOT NULL THEN 1 ELSE 0 END) AS scored,
            MAX(updated_at) AS updated FROM events GROUP BY sport,source""").fetchall():
            if r["sport"] not in coverage: continue
            c = coverage[r["sport"]]
            c["events"] += r["n"]; c["scored"] += r["scored"]
            if r["updated"]: c["last_update"] = max(c["last_update"] or "", r["updated"])
            sources[r["sport"]].append(dict(source=r["source"], records=r["n"]))
        for r in con.execute("""SELECT e.sport,COUNT(*) AS n,MAX(o.captured_at) AS updated
            FROM odds o JOIN events e ON e.id=o.event_id GROUP BY e.sport""").fetchall():
            if r["sport"] in coverage:
                coverage[r["sport"]].update(odds=r["n"], last_odds=iso(r["updated"]))
        for r in con.execute("SELECT sport,COUNT(*) AS n,COUNT(DISTINCT player) AS names,MAX(played_at) AS last_game FROM player_logs GROUP BY sport").fetchall():
            if r["sport"] in coverage:
                coverage[r["sport"]].update(player_rows=r["n"], player_names=r["names"], last_game=r["last_game"])
        for r in con.execute("SELECT sport,COUNT(DISTINCT logo_url) AS n FROM team_logos GROUP BY sport").fetchall():
            if r["sport"] in coverage: coverage[r["sport"]]["logo_assets"]=r["n"]
        jobs = [dict(r) for r in con.execute("SELECT name,status,last_at,next_at FROM job_state ORDER BY name").fetchall()]
        quotas = {r["period"]: r["used"] for r in con.execute("SELECT period,used FROM quota_usage WHERE period IN (?,?,?)", tuple(x[0] for x in caps)).fetchall()}
        backup = con.execute("SELECT MAX(created) AS created FROM backups").fetchone()["created"]
    by_name = {j["name"]: j for j in jobs}
    providers = []
    for name, configured, job in [
        ("API-Football", bool(os.getenv("API_FOOTBALL_KEY")), "conexion-football"),
        ("The Odds API", bool(os.getenv("THE_ODDS_API_KEY") or os.getenv("ODDS_API_KEY")), "conexion-odds"),
        ("ESPN fútbol público", True, "futbol-publico"),
        ("ESPN NBA", True, "calendario-nba"), ("ESPN NFL", True, "calendario-nfl"),
        ("ESPN ATP/WTA", True, "calendario-tennis"), ("NHL", True, "calendario-nhl"),
        ("MLB Stats", True, "calendario-mlb")]:
        j = by_name.get(job) or {}
        providers.append(dict(name=name, configured=configured, status=j.get("status","pending") if configured else "unconfigured", checked_at=j.get("last_at")))
    for sport in SPORTS:
        coverage[sport]["sources"] = sources[sport]
    return dict(mode="real", database="postgresql" if is_postgres(target) else "sqlite",
                hosting_render=os.getenv("RENDER")=="true", auto_sync=os.getenv("AUTO_SYNC","1")=="1",
                generated_at=now.isoformat(), providers=providers, coverage=list(coverage.values()),
                quotas=[dict(period=period, used=quotas.get(period,0), cap=cap, label=label) for period,cap,label in caps],
                jobs=jobs, last_backup=backup,
                warning="Conteos de registros, no partidos únicos ni cobertura oficial. Los límites son locales; el proveedor puede tener otros límites. Una consulta exitosa puede devolver cero eventos. Las tareas solo se ejecutan mientras el servicio está activo.")
