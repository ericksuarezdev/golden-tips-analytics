"""Bounded background work while the web process is awake. DB leases protect each job."""
import os, time, threading, json, math
from datetime import datetime, timezone, timedelta, date
from collections import defaultdict
from app.db import db_session
from app.analytics import event_to_dict, timestamp
from app.v4data import put_log, put_quote, alert, snapshot
from app.engine.intelligence import ratings_and_validation
from app.providers.odds_api import TheOddsAPIProvider
from app.providers.base import ProviderError
from app.providers.public_sports import PublicSportsProvider
from app.launch import configured_sports, odds_league_enabled
from app.player_stats import ingest as ingest_player_stats
from app.match_stats import batch as batch_team_stats
from app.team_logos import store_catalog, remember, image_url, catalog_rows

SPORTS=["football","nba","tennis","nfl","nhl","mlb"]
ODDS_SPORTS=["soccer_epl","basketball_nba","americanfootball_nfl","icehockey_nhl","baseball_mlb","soccer_spain_la_liga"]
MARKETS={"player_points":"points","player_rebounds":"rebounds","player_assists":"assists","player_threes":"threes","player_points_rebounds_assists":"pra","player_rebounds_assists":"ra","player_points_assists":"pa","player_points_rebounds":"pr"}
PUBLIC=PublicSportsProvider(timeout=10)

def claim(target,name,interval):
    now=time.time()
    with db_session(target) as con:
        con.execute("INSERT INTO job_state VALUES(?,0,'pending','',NULL) ON CONFLICT(name) DO NOTHING",(name,))
        return con.execute("UPDATE job_state SET next_at=?,status='running',last_at=? WHERE name=? AND next_at<=?",(now+interval,timestamp(),name,now)).rowcount==1

def finish(target,name,status,detail):
    with db_session(target) as con:
        con.execute("UPDATE job_state SET status=?,detail=? WHERE name=?",(status,str(detail)[:500],name))
        if status=="error": alert(con,"job:"+name+":"+timestamp()[:10],"sync",name+": "+str(detail)[:300])

def route_call(app,func,path,*args):
    with app.test_request_context(path,method="POST",headers={"X-Data-Mode":"real"}):
        resp=app.make_response(func(*args)); data=resp.get_json() or {}
        if resp.status_code>=400: raise ValueError(data.get("error","Consulta rechazada."))
        return data

def refresh_team_logos(app):
    """Four public catalog requests, isolated failures, no paid API keys."""
    provider=PublicSportsProvider(timeout=9)
    target=app.config["DATABASE_TARGET"]
    counts={}
    for sport in (s for s in ("nba","nfl","nhl","mlb") if s in configured_sports(app)):
        count=0
        try:
            rows=provider.team_catalog(sport)
            if rows:
                with db_session(target) as con: store_catalog(con,rows)
                count=len({row[2] for row in rows})
        except ProviderError:
            pass
        if not count:
            # If directory is unavailable, use the logos actually returned in a current scoreboard.
            names=set()
            day=datetime.now(timezone(timedelta(hours=-5))).date()
            for offset in (0,-1):
                try:
                    events=provider.events(sport,(day+timedelta(days=offset)).isoformat())
                    with db_session(target) as con:
                        for e in events:
                            for side in ("home","away"):
                                name=e.get(side+"_team");url=e.get(side+"_logo")
                                if name and image_url(url):
                                    remember(con,sport,name,url,e["source"]);names.add(name)
                except ProviderError:
                    continue
            count=len(names)
        counts[sport]=count if count else "sin escudos recibidos"
    if not any(isinstance(n,int) and n>0 for n in counts.values()):
        raise ProviderError("No fue posible consultar los catálogos públicos de equipos.")
    return "Escudos: "+", ".join(f"{k.upper()} {v}" for k,v in counts.items())+". Fútbol se incorpora desde sus fixtures."

def public_soccer_schedule(app):
    from app.routes import sync_public_sport_events
    day=datetime.now(timezone(timedelta(hours=-5))).date()
    start=(day-timedelta(days=4)).isoformat();end=(day+timedelta(days=2)).isoformat()
    results=[]; failures=[]
    targets=[(code,start,end) for code in PublicSportsProvider.SOCCER_LEAGUES]
    # During the December break, include the previous week in the two South American leagues.
    if day.month==12:
        targets.extend((code,(day-timedelta(days=11)).isoformat(),(day-timedelta(days=5)).isoformat()) for code in ("col.1","bra.1"))
    for code,start,end in targets:
        try:
            r=route_call(app,sync_public_sport_events,f"/api/providers/football/events/sync?provider=espn&league={code}&date={start}&end={end}","football")
            results.append(f"{code}: {r['received']}")
        except (ProviderError,ValueError):
            failures.append(code)
    if not results:raise ProviderError("No respondió ninguna liga pública de fútbol.")
    return "ESPN: "+", ".join(results)+(" · Sin respuesta: "+", ".join(failures) if failures else "")

def public_soccer_logos(app):
    combined={"sports":[]};failed=[]; provider=PublicSportsProvider(timeout=9)
    for code in PublicSportsProvider.SOCCER_LEAGUES:
        try:combined["sports"].extend(provider.soccer_catalog(code).get("sports") or [])
        except ProviderError:failed.append(code)
    rows=catalog_rows(combined,"football")
    if not rows:raise ProviderError("No hubo escudos válidos en los catálogos públicos de fútbol.")
    with db_session(app.config["DATABASE_TARGET"]) as con:store_catalog(con,rows)
    return f"{len(rows)} nombres completos con escudo de proveedor"+(" · Sin respuesta: "+", ".join(failed) if failed else "")

def history_targets(sport,today):
    """Small seasonal windows, not fabricated fixtures. Every date is queried."""
    if sport=="mlb":
        # During the winter, collect a small window from the last regular season.
        end=today-timedelta(days=2)
        if today.month in (11,12,1,2,3):
            year=today.year-(today.month in (1,2,3))
            end=date(year,9,26)
        return [((end-timedelta(days=6)).isoformat(),end.isoformat(),None)]
    if sport=="nfl":
        # Most regular-season Sundays, plus a recent date to cover other games.
        end=today-timedelta(days=1); sunday=end-timedelta(days=(end.weekday()+1)%7)
        if today.month in (3,4,5,6,7,8): sunday=date(today.year-1,12,15)
        return [(d.isoformat(),None,None) for d in (sunday,sunday-timedelta(days=7))]
    if sport=="tennis":
        end=today-timedelta(days=4)
        if today.month==12:end=date(today.year,11,2)
        return [(end.isoformat(),None,t) for t in ("atp","wta")]
    if sport=="nhl" and today.month in (7,8,9):
        dates=(date(today.year,3,15),date(today.year,3,16))
    elif sport=="nba" and today.month in (7,8,9):
        dates=(date(today.year,3,15),date(today.year,3,16))
    else:dates=(today-timedelta(days=3),today-timedelta(days=5))
    return [(d.isoformat(),None,None) for d in dates]

def public_history(app,sport,today=None):
    from app.routes import sync_public_sport_events
    today=today or datetime.now(timezone(timedelta(hours=-5))).date()
    reports=[]; failures=[]
    for start,end,tour in history_targets(sport,today):
        q=f"date={start}"+(f"&end={end}" if end else "")+(f"&tour={tour}" if tour else "")
        try:
            res=route_call(app,sync_public_sport_events,f"/api/providers/{sport}/events/sync?{q}",sport)
            reports.append(f"{start}{('/'+end) if end else ''}{(' '+tour) if tour else ''}: {res['received']}")
        except (ProviderError,ValueError):
            failures.append(start+(" "+tour if tour else ""))
    if not reports:raise ProviderError(f"{sport.upper()}: no respondió el histórico público.")
    return " · ".join(reports)+(" · Sin respuesta: "+", ".join(failures) if failures else "")

def player_batch(app,sport,source=None,limit=2):
    """Bounded ingestion; one failed match must not prevent other sports."""
    results=[]
    for _ in range(max(1,min(3,limit))):
        detail=ingest_player_stats(app,sport,source_override=source)
        results.append(detail)
        if "sin partidos" in detail:break
    return " · ".join(results)

def schedule_events(app, sport):
    from app.routes import sync_public_sport_events
    day=datetime.now(timezone(timedelta(hours=-5))).date()
    count=0
    tours=("atp","wta") if sport=="tennis" else (None,)
    for tour in tours:
        for delta in [-1,0,1]:
            q=(day+timedelta(days=delta)).isoformat()+("&tour="+tour if tour else "")
            r=route_call(app,sync_public_sport_events,f"/api/providers/{sport}/events/sync?date={q}",sport)
            count+=r["received"]
    return f"{count} registros consultados (ayer, hoy, mañana)"

def schedule_odds(app):
    from app.routes import sync_odds
    target=app.config["DATABASE_TARGET"]
    # Round robin persistent, even if process restarts.
    with db_session(target) as con:
        row=con.execute("SELECT data FROM model_cache WHERE name='odds_cursor'").fetchone()
        i=int(row["data"]) if row else 0
        con.execute("INSERT INTO model_cache VALUES('odds_cursor',?,?) ON CONFLICT(name) DO UPDATE SET data=excluded.data,updated=excluded.updated",(timestamp(),str(i+1)))
    leagues=[key for key in ODDS_SPORTS+["tennis"] if odds_league_enabled(key,configured_sports(app))]
    if not leagues: return "Sin ligas de lanzamiento habilitadas."
    league=leagues[i%len(leagues)]
    if league=="tennis":
        with app.app_context():
            active=TheOddsAPIProvider().get_sports()
        keys=[r["key"] for r in active if r.get("key","").startswith("tennis_") and r.get("active") and not r.get("has_outrights")]
        if not keys: return "Sin torneos activos de tenis en el proveedor."
        league=keys[(i//len(leagues))%len(keys)]

    r=route_call(app,sync_odds,f"/api/providers/odds/{league}/sync?regions=us&markets=h2h",league)
    return f"{league}: {r['odds_snapshots_saved']} capturas · región us"

def bootstrap_odds(app):
    """One bounded initial coverage pass; quota reservations remain authoritative."""
    outcomes=[]
    for _ in range(len([key for key in ODDS_SPORTS+["tennis"] if odds_league_enabled(key,configured_sports(app))])):
        try:outcomes.append(schedule_odds(app))
        except (ProviderError,ValueError) as exc:
            # Do not burn more requests if the local quota rejects the reservation.
            if "Presupuesto local" in str(exc):break
            outcomes.append("Consulta rechazada por proveedor.")
    if not outcomes:raise ProviderError("Presupuesto local agotado antes de la cobertura inicial.")
    return " · ".join(outcomes)

def schedule_props(app):
    target=app.config["DATABASE_TARGET"]
    with db_session(target) as con:
        rows=[dict(r) for r in con.execute("SELECT * FROM events WHERE sport='nba' AND source='the_odds_api' AND start_time>? ORDER BY start_time LIMIT 30",(timestamp(),)).fetchall()]
        # Prefer event least recently seen; rotate among available NBA events.
        seen={r["event_key"]:r["last"] for r in con.execute("SELECT event_key,MAX(captured) AS last FROM prop_quotes GROUP BY event_key").fetchall()}
        cursor=con.execute("SELECT data FROM model_cache WHERE name='prop_cursor'").fetchone()
        i=int(cursor["data"]) if cursor else 0
        con.execute("INSERT INTO model_cache VALUES('prop_cursor',?,?) ON CONFLICT(name) DO UPDATE SET data=excluded.data,updated=excluded.updated",(timestamp(),str(i+1)))
    if not rows: return "Sin partidos NBA de The Odds API; espera la sincronización de calendario/cuotas."
    row=rows[(i//len(MARKETS))%len(rows)]
    # One market, one region = at most one quota credit per query.
    market=list(MARKETS)[i%len(MARKETS)]
    with app.app_context():
        data=TheOddsAPIProvider()._request(f"sports/basketball_nba/events/{row['external_id']}/odds",{"regions":"us","markets":market,"oddsFormat":"decimal"})
    if not isinstance(data,dict): raise ValueError("Respuesta de props inesperada.")
    capture=timestamp(); count=0
    with db_session(target) as con:
        for book in data.get("bookmakers",[]):
            for m in book.get("markets",[]):
                if m.get("key") not in MARKETS: continue
                for out in m.get("outcomes",[]):
                    if out.get("name","").lower() not in ("over","under") or not out.get("description"): continue
                    try: line=float(out["point"]); price=float(out["price"])
                    except (ValueError,TypeError,KeyError): continue
                    if not (0<=line<=10000 and 1<price<=1000): continue
                    put_quote(con,("nba",out["description"],MARKETS[m["key"]],row["external_id"],row["start_time"],row["away_team"]+" @ "+row["home_team"],book.get("title",book["key"]),"us",out["name"].lower(),line,price,m.get("last_update") or book.get("last_update") or capture,capture,"the_odds_api")); count+=1
        if isinstance(data.get("bookmakers"),list):
            con.execute("DELETE FROM prop_quotes WHERE event_key=? AND metric=? AND region=? AND captured<>?", (row["external_id"],MARKETS[market],"us",capture))
        con.execute("DELETE FROM prop_quotes WHERE start_time<?",((datetime.now(timezone.utc)-timedelta(days=2)).isoformat(),))
    return f"NBA {market}: {count} líneas consultadas, región us"

def ingest_nba(app):
    target=app.config["DATABASE_TARGET"]
    with db_session(target) as con:
        rows=[event_to_dict(r) for r in con.execute("""SELECT e.* FROM events e WHERE e.sport='nba' AND e.source='espn_nba' AND e.home_score IS NOT NULL AND e.away_score IS NOT NULL AND NOT EXISTS (SELECT 1 FROM sync_processed p WHERE p.source=e.source AND p.event_key=e.external_id) ORDER BY e.start_time DESC LIMIT 30""").fetchall()]
    total=0
    for event in [r for r in rows if r["is_final"]][:2]:
        data=PUBLIC.event_statistics("nba",event["external_id"])
        count=0
        with db_session(target) as con:
            for team in data.get("boxscore",{}).get("players",[]):
                teamname=team.get("team",{}).get("displayName") or ""
                opponent=event["away_team"] if teamname==event["home_team"] else event["home_team"]
                for stat in team.get("statistics",[]):
                    keys=[str(k).upper() for k in stat.get("labels",[])]
                    for a in stat.get("athletes",[]):
                        if a.get("didNotPlay") or a.get("inactive"): continue
                        name=a.get("athlete",{}).get("displayName")
                        vals=dict(zip(keys,a.get("stats",[])))
                        if not name or not vals: continue
                        headshot=a.get("athlete",{}).get("headshot",{})
                        href=headshot.get("href") if isinstance(headshot,dict) else None
                        if image_url(href):
                            con.execute("INSERT INTO player_profiles VALUES(?,?,?,?,?,?) ON CONFLICT(sport,player,source) DO UPDATE SET headshot=excluded.headshot,team=excluded.team,updated=excluded.updated",("nba",name,"espn_nba",href,teamname,timestamp()))

                        def val(key,part=0):
                            try:
                                text=str(vals[key])
                                if key=="MIN" and ":" in text:
                                    m,sec=text.split(":",1);return float(m)+float(sec)/60
                                return float(text.split("-")[part])
                            except (ValueError,TypeError,KeyError,IndexError): return None
                        v={k:val(l,p) for k,l,p in [("points","PTS",0),("rebounds","REB",0),("assists","AST",0),("threes","3PT",0),("three_attempts","3PT",1),("steals","STL",0),("blocks","BLK",0),("turnovers","TO",0),("field_goals_made","FG",0),("field_goals_attempted","FG",1),("free_throws_made","FT",0)]}
                        if all(v[k] is not None for k in ("points","rebounds","assists")):
                            v.update(pra=v["points"]+v["rebounds"]+v["assists"],ra=v["rebounds"]+v["assists"],pa=v["points"]+v["assists"],pr=v["points"]+v["rebounds"])
                        for metric,value in v.items():
                            if value is None or not math.isfinite(value) or value<0: continue
                            put_log(con,"nba",name,metric,event["external_id"],event["start_time"],opponent,teamname,val("MIN"),value,"espn_nba");count+=1
            if count: con.execute("INSERT INTO sync_processed VALUES(?,?) ON CONFLICT DO NOTHING",(event["source"],event["external_id"]))
        total+=count
    return f"{total} estadísticas NBA almacenadas"

def football_availability(app):
    from app.providers.football_api import APIFootballProvider
    target=app.config["DATABASE_TARGET"]
    day=datetime.now(timezone(timedelta(hours=-5))).date().isoformat()
    provider=APIFootballProvider()
    count=0
    with app.app_context():
        data=provider._request("injuries",{"date":day})
    with db_session(target) as con:
        for item in data if isinstance(data,list) else []:
            pl=item.get("player",{}); team=item.get("team",{}); fixture=item.get("fixture",{})
            if not pl.get("name") or not team.get("name"): continue
            detail=f'{pl.get("reason") or "Sin motivo informado"} · partido {fixture.get("id","—")} · {fixture.get("date",day)}'
            con.execute("INSERT INTO availability VALUES(?,?,?,?,?,?,?) ON CONFLICT(sport,player,team,source) DO UPDATE SET state=excluded.state,detail=excluded.detail,updated=excluded.updated",("football",pl["name"],team["name"],pl.get("type") or "Sin estado",detail,timestamp(),"api_football_injuries"));count+=1
        events=[dict(r) for r in con.execute("SELECT * FROM events WHERE sport='football' AND source='api_football' AND start_time>? AND start_time<? ORDER BY start_time LIMIT 2",(timestamp(),(datetime.now(timezone.utc)+timedelta(hours=3)).isoformat())).fetchall()]
    for ev in events:
        with app.app_context():
            lines=provider._request("fixtures/lineups",{"fixture":ev["external_id"]})
        with db_session(target) as con:
            for team in lines if isinstance(lines,list) else []:
                name=team.get("team",{}).get("name")
                if not name: continue
                for entry in team.get("startXI",[]):
                    pl=entry.get("player",{})
                    if not pl.get("name"): continue
                    detail=f'Partido {ev["external_id"]} · {ev["start_time"]} · posición {pl.get("pos") or "—"}'
                    con.execute("INSERT INTO availability VALUES(?,?,?,?,?,?,?) ON CONFLICT(sport,player,team,source) DO UPDATE SET state=excluded.state,detail=excluded.detail,updated=excluded.updated",("football",pl["name"],name,"Titular publicado",detail,timestamp(),"api_football_lineups"));count+=1
    return f"{count} registros de disponibilidad y alineaciones; cobertura según proveedor"

def evaluate(app):
    target=app.config["DATABASE_TARGET"]
    with db_session(target) as con:
        rows=[event_to_dict(r) for r in con.execute("SELECT * FROM events WHERE home_score IS NOT NULL AND away_score IS NOT NULL ORDER BY start_time DESC LIMIT 30000").fetchall()]
        data=ratings_and_validation(rows)
        con.execute("INSERT INTO model_cache VALUES('validation',?,?) ON CONFLICT(name) DO UPDATE SET updated=excluded.updated,data=excluded.data",(timestamp(),json.dumps(data)))
    return f"{data['events_used']} partidos; {sum(m['status']=='evaluated' for m in data['models'])} modelos evaluados"

def backfill(app):
    """Rotate sports independently; retry a failed day on its next turn."""
    from app.routes import sync_public_sport_events
    target=app.config["DATABASE_TARGET"]
    with db_session(target) as con:
        r=con.execute("SELECT data FROM model_cache WHERE name='history_cursor_v6'").fetchone()
        i=int(r["data"]) if r else 0
        active=configured_sports(app)
        sport=active[i%len(active)]
        con.execute("INSERT INTO model_cache VALUES('history_cursor_v6',?,?) ON CONFLICT(name) DO UPDATE SET updated=excluded.updated,data=excluded.data",(timestamp(),str(i+1)))
        name="history_day_v6:"+sport
        r=con.execute("SELECT data FROM model_cache WHERE name=?",(name,)).fetchone()
        n=int(r["data"]) if r else 0
    if n>=90: return f"{sport}: ventana inicial consultada (no garantiza cobertura)."
    day=(datetime.now(timezone.utc).date()-timedelta(days=2+n)).isoformat()
    if sport=="football" and not os.getenv("API_FOOTBALL_KEY"): return "Fútbol: falta clave; se reintentará."
    result=route_call(app,sync_public_sport_events,f"/api/providers/{sport}/events/sync?date={day}",sport)
    with db_session(target) as con:
        con.execute("INSERT INTO model_cache VALUES(?,?,?) ON CONFLICT(name) DO UPDATE SET data=excluded.data,updated=excluded.updated",(name,timestamp(),str(n+1)))
    return f"{sport} {day}: {result['received']} registros"

def probe_football(app):
    from app.providers.football_api import APIFootballProvider
    # Probe the actual fixtures endpoint used by this account, not the
    # provider-specific account status endpoint (which may be unavailable).
    day=datetime.now(timezone(timedelta(hours=-5))).date().isoformat()
    with app.app_context():
        data=APIFootballProvider().get_fixtures(date=day)
    if not isinstance(data,list):raise ProviderError("Calendario inesperado de API-Football.")
    return f"Consulta de calendario respondida: {len(data)} registros."

def probe_odds(app):
    with app.app_context():
        data=TheOddsAPIProvider().get_sports()
    if not isinstance(data,list):raise ProviderError("Catálogo de deportes inesperado.")
    return f"Catálogo respondido: {len(data)} deportes."

def start_scheduler(app):
    def worker():
        time.sleep(15)
        target=app.config["DATABASE_TARGET"]
        while True:
            active=configured_sports(app)
            jobs=[("futbol-publico",8*3600,lambda:public_soccer_schedule(app))] if "football" in active else []
            jobs += [(f"historico-publico-{s}",24*3600,lambda s=s:public_history(app,s)) for s in ("nba","nfl","nhl","mlb","tennis") if s in active]
            if "football" in active: jobs += [("estadisticas-futbol-publico",1800,lambda:player_batch(app,"football","espn_football",3)),("escudos-futbol-publico",86400,lambda:public_soccer_logos(app))]
            jobs += [(f"jugadores-publicos-{s}",1800,lambda s=s:player_batch(app,s,limit=3)) for s in ("nfl","nhl","mlb") if s in active]
            if "nba" in active: jobs += [("jugadores-nba-ampliado",1800,lambda:ingest_nba(app))]
            if any(s in active for s in ("nba","nfl","nhl","mlb")): jobs += [("escudos-equipos",86400,lambda:refresh_team_logos(app))]
            jobs += [(f"calendario-{s}",3600*4,lambda s=s:schedule_events(app,s)) for s in active if s!="football" or os.getenv("API_FOOTBALL_KEY")]
            if "football" in active and os.getenv("API_FOOTBALL_KEY"):
                jobs += [("conexion-football",12*3600,lambda:probe_football(app)),("bajas-alineaciones",4*3600,lambda:football_availability(app)),("estadisticas-football",7200,lambda:ingest_player_stats(app,"football"))]
            if os.getenv("THE_ODDS_API_KEY") or os.getenv("ODDS_API_KEY"):
                jobs += [("conexion-odds",12*3600,lambda:probe_odds(app)),("cuotas-cobertura-inicial",365*86400,lambda:bootstrap_odds(app)),("cuotas",4*3600,lambda:schedule_odds(app))]
                if "nba" in active: jobs += [("props-nba",4*3600,lambda:schedule_props(app))]
            jobs += [("estadisticas-equipos",3600,lambda:batch_team_stats(app)),("historicos",1800,lambda:backfill(app)),("backtesting",3600,lambda:evaluate(app)),("copia-seguridad",86400,lambda:snapshot(target))]
            for name,interval,fn in jobs:
                try:
                    if claim(target,name,interval):
                        try: finish(target,name,"ok",fn())
                        except Exception as e:
                            # No raw response URLs, tokens or database credentials in job state.
                            detail=str(e) if isinstance(e,(ValueError,ProviderError)) and len(str(e))<300 and "://" not in str(e) else type(e).__name__
                            finish(target,name,"error",detail)
                except Exception: app.logger.warning("No se pudo actualizar estado de tarea %s",name)
            time.sleep(60)
    threading.Thread(target=worker,name="golden-automation",daemon=True).start()
