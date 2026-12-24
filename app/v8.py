"""V8 evidence-first operations: bounded analytics and reversible source reconciliation."""
import re, unicodedata
from collections import defaultdict
from datetime import datetime, timedelta, timezone, date
from flask import Blueprint, request, jsonify, g
from app.analytics import db, data_mode, payload, timestamp, event_to_dict, label
from app.db import db_session, is_postgres
from app.professional import parse_time, safe_score, state_of, SPORTS
from app.engine.walkforward import evaluate

v8=Blueprint("v8",__name__)
MAX_ROWS=30000
SCHEMA="""CREATE TABLE IF NOT EXISTS event_links (
  secondary_id {idtype} PRIMARY KEY REFERENCES events(id) ON DELETE CASCADE,
  primary_id {idtype} NOT NULL REFERENCES events(id) ON DELETE CASCADE,
  reviewed_at TEXT NOT NULL, note TEXT NOT NULL,
  CHECK (secondary_id <> primary_id)
)"""

def init_v8(target):
    with db_session(target) as con:
        con.execute(SCHEMA.format(idtype="BIGINT" if is_postgres(target) else "INTEGER"))
        con.execute("CREATE INDEX IF NOT EXISTS idx_event_links_primary ON event_links(primary_id)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_events_sport_league ON events(sport,league,source,start_time)")
        # One-time retry of the four newly introduced worker jobs after
        # correcting portable PostgreSQL LIKE parameters; no quota reset.
        changed=con.execute("INSERT INTO app_migrations VALUES('v811_player_retry') ON CONFLICT DO NOTHING").rowcount
        if changed:
            con.execute("UPDATE job_state SET next_at=0 WHERE status='error' AND name IN (?,?,?,?,?)",("estadisticas-football","estadisticas-nfl","estadisticas-nhl","estadisticas-mlb","conexion-football"))

@v8.errorhandler(ValueError)
@v8.errorhandler(TypeError)
@v8.errorhandler(KeyError)
def bad(e): return jsonify(error=str(e) if isinstance(e,ValueError) else "Revisa los campos obligatorios."),400

def require_admin():
    if getattr(g,"role",None)!="admin": return jsonify(error="Acceso reservado al administrador."),403
    return None

def key_text(value):
    # Strict spelling normalization, not fuzzy aliases: preserve every word/token.
    text=unicodedata.normalize("NFKD",str(value or "").casefold())
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())

def match_key(e):
    return (e["sport"],key_text(e["league"]),key_text(e["home_team"]),key_text(e["away_team"]))

def eligible_pair(a,b):
    dt1,dt2=parse_time(a["start_time"]),parse_time(b["start_time"])
    if not dt1 or not dt2 or a["source"]==b["source"] or a["source"]=="" or b["source"]=="": return False
    if match_key(a)!=match_key(b) or not all(match_key(a)) or match_key(a)[2]==match_key(a)[3]: return False
    if abs((dt1-dt2).total_seconds())>900:return False
    if state_of(a["status"])=="cancelled" or state_of(b["status"])=="cancelled":return False
    if state_of(a["status"])==state_of(b["status"])=="finished":
        h1,a1=safe_score(a["home_score"]),safe_score(a["away_score"])
        h2,a2=safe_score(b["home_score"]),safe_score(b["away_score"])
        if None not in (h1,a1,h2,a2) and (h1,a1)!=(h2,a2): return False
    return True

def list_events(con, sport="all", only_final=False, max_rows=MAX_ROWS):
    where=[];args=[]
    if sport!="all": where.append("sport=?");args.append(sport)
    if only_final: where.append("home_score IS NOT NULL AND away_score IS NOT NULL")
    query="SELECT * FROM events"+(" WHERE "+" AND ".join(where) if where else "")+" ORDER BY start_time DESC,id DESC LIMIT ?"
    rows=con.execute(query,(*args,max_rows+1)).fetchall()
    return [dict(r) for r in rows[:max_rows]],len(rows)>max_rows

def sport_arg():
    sport=request.args.get("sport","all")
    if sport not in SPORTS: raise ValueError("Deporte inválido.")
    return sport

def related_events(con,event_id):
    primary=con.execute("SELECT primary_id FROM event_links WHERE secondary_id=?",(event_id,)).fetchone()
    primary=primary["primary_id"] if primary else event_id
    linked=con.execute("SELECT secondary_id FROM event_links WHERE primary_id=? ORDER BY secondary_id",(primary,)).fetchall()
    if not linked: return []
    ids=[primary]+[r["secondary_id"] for r in linked]
    rows=con.execute("SELECT * FROM events WHERE id IN ("+",".join("?" for _ in ids)+") ORDER BY id",ids).fetchall()
    return [{"id":r["id"],"source":r["source"],"league":r["league"],"home_team":r["home_team"],"away_team":r["away_team"],
             "start_time":r["start_time"],"status":r["status"],"primary":r["id"]==primary,
             "odds":con.execute("SELECT COUNT(*) AS n FROM odds WHERE event_id=?",(r["id"],)).fetchone()["n"]}
             for r in rows if r["id"]!=event_id]

def ids(p):
    values=[]
    for field in ("primary_id","secondary_id"):
        v=p.get(field)
        if type(v) is not int or not 1<=v<=2**53-1:raise ValueError("ID inválido.")
        values.append(v)
    if values[0]==values[1]:raise ValueError("Los encuentros deben ser diferentes.")
    return values

@v8.get("/reconciliation")
def reconciliation():
    if (denied:=require_admin()): return denied
    with db() as con:
        raw,limited=list_events(con,sport_arg(),max_rows=3000)
        rows=con.execute("SELECT * FROM event_links ORDER BY reviewed_at DESC LIMIT 501").fetchall()
        existing=[dict(r) for r in rows[:500]]
        parents={r["secondary_id"]:r["primary_id"] for r in con.execute("SELECT primary_id,secondary_id FROM event_links").fetchall()}
        grouped=defaultdict(list)
        for e in raw:
            dt=parse_time(e["start_time"])
            if dt: grouped[match_key(e)].append((dt,e))
        candidates=[];comparisons=0
        for _,items in grouped.items():
            sorted_items=sorted(items,key=lambda x:x[0])
            for i,(dt,a) in enumerate(sorted_items):
                for dt2,b in sorted_items[i+1:]:
                    if dt2-dt>timedelta(minutes=15):break
                    comparisons+=1
                    if comparisons>50000:break
                    if a["id"] in parents or b["id"] in parents:continue
                    if eligible_pair(a,b): candidates.append({"left":event_to_dict(a),"right":event_to_dict(b),"minutes":abs((dt-dt2).total_seconds())/60})
                    if len(candidates)>=100 or comparisons>50000:break
                if len(candidates)>=100 or comparisons>50000:break
            if len(candidates)>=100 or comparisons>50000:break
    return jsonify(candidates=candidates,links=existing,limited=limited or len(candidates)>=100 or comparisons>50000 or len(rows)>500,mode=data_mode())

@v8.post("/reconciliation/link")
def link_event():
    if (denied:=require_admin()): return denied
    p=payload();a,b=ids(p);note=label(p.get("note"),"Nota de verificación",250)
    with db() as con:
        # Serialize changes to this small review table; never modify source rows.
        if hasattr(con,"connection"):con.execute("LOCK TABLE event_links IN SHARE ROW EXCLUSIVE MODE")
        else:con.execute("BEGIN IMMEDIATE")
        x=con.execute("SELECT * FROM events WHERE id=?",(a,)).fetchone()
        y=con.execute("SELECT * FROM events WHERE id=?",(b,)).fetchone()
        if not x or not y:return jsonify(error="Encuentro inexistente."),404
        if not eligible_pair(x,y): raise ValueError("Coincidencia no verificable: comprueba deporte, competición, participantes, fecha y resultado.")
        if con.execute("SELECT 1 FROM event_links WHERE secondary_id IN (?,?) OR primary_id=?",(a,b,b)).fetchone():
            return jsonify(error="Ya pertenece a un grupo o crearía una cadena. Desvincula primero."),409
        # One record per source within a group; avoids conflating same-source events.
        source_exists=con.execute("SELECT 1 FROM event_links l JOIN events e ON e.id=l.secondary_id WHERE l.primary_id=? AND e.source=?",(a,y["source"])).fetchone()
        if source_exists:return jsonify(error="Ese grupo ya contiene un registro de esta fuente."),409
        con.execute("INSERT INTO event_links (secondary_id,primary_id,reviewed_at,note) VALUES(?,?,?,?)",(b,a,timestamp(),note))
    return jsonify(status="ok",primary_id=a,secondary_id=b),201

@v8.post("/reconciliation/unlink")
def unlink_event():
    if (denied:=require_admin()): return denied
    v=payload().get("secondary_id")
    if type(v) is not int or not 1<=v<=2**53-1:raise ValueError("ID inválido.")
    with db() as con:
        cur=con.execute("DELETE FROM event_links WHERE secondary_id=?",(v,))
        if not cur.rowcount:return jsonify(error="Vínculo inexistente."),404
    return jsonify(status="ok")

@v8.get("/quality")
def quality():
    if (denied:=require_admin()): return denied
    with db() as con:
        rows,limited=list_events(con,sport_arg())
        now=datetime.now(timezone.utc);counts=defaultdict(int);examples=defaultdict(list)
        def flag(e,k):
            counts[k]+=1
            if len(examples[k])<12:examples[k].append({"id":e["id"],"sport":e["sport"],"source":e["source"],"league":e["league"],"home":e["home_team"],"away":e["away_team"]})
        for e in rows:
            start=parse_time(e["start_time"]);updated=parse_time(e["updated_at"]);state=state_of(e["status"])
            if not start:flag(e,"invalid_date")
            if state=="unknown":flag(e,"unknown_status")
            if state=="finished" and None in (safe_score(e["home_score"]),safe_score(e["away_score"])):flag(e,"final_missing_score")
            if any(v is not None and safe_score(v) is None for v in (e["home_score"],e["away_score"])):flag(e,"invalid_score")
            if start and state=="scheduled" and start<now-timedelta(hours=6):flag(e,"past_scheduled")
            if state=="live" and (not updated or updated<now-timedelta(minutes=30)):flag(e,"stale_live")
            if not updated:flag(e,"missing_update")
        linked=con.execute("SELECT COUNT(*) AS n FROM event_links").fetchone()["n"]
        # Counts of unavailable URLs are not HTTP verification.
        odds=con.execute("SELECT COUNT(*) AS n FROM odds WHERE decimal_odds<=1 OR decimal_odds IS NULL").fetchone()["n"]
    return jsonify(counts=dict(counts),examples=dict(examples),scanned=len(rows),limited=limited,linked=linked,invalid_odds=odds,mode=data_mode())

@v8.get("/standings/options")
def standings_options():
    sport=sport_arg()
    with db() as con:
        sql="SELECT sport,league,source,COUNT(*) AS n FROM events"+(" WHERE sport=?" if sport!="all" else "")+" GROUP BY sport,league,source ORDER BY n DESC,league LIMIT 301"
        args=(sport,) if sport!="all" else ()
        rows=con.execute(sql,args).fetchall()
    return jsonify(options=[dict(r) for r in rows[:300]],limited=len(rows)>300,mode=data_mode())

def iso_day(value,name):
    try: d=date.fromisoformat(value)
    except (ValueError,TypeError):raise ValueError(name+" inválida.")
    if not 1900<=d.year<=2100:raise ValueError(name+" fuera de intervalo.")
    return d

@v8.get("/standings")
def standings():
    sport=sport_arg()
    if sport=="all":raise ValueError("Selecciona un deporte.")
    league=label(request.args.get("league"),"Competición")
    source=label(request.args.get("source"),"Fuente")
    from app.professional import day_bounds
    low=iso_day(request.args.get("from"),"Fecha inicial"); high=iso_day(request.args.get("to"),"Fecha final")
    if low>high or (high-low).days>1096:raise ValueError("Intervalo inválido: máximo tres años.")
    lo,_=day_bounds(low);_,hi=day_bounds(high)
    with db() as con:
        records=con.execute("SELECT * FROM events WHERE sport=? AND league=? AND source=? AND start_time>=? AND start_time<? ORDER BY start_time DESC,id DESC LIMIT ?",(sport,league,source,lo,hi,MAX_ROWS+1)).fetchall()
    if len(records)>MAX_ROWS:return jsonify(error="Demasiados registros; reduce el intervalo."),400
    teams=defaultdict(lambda:dict(games=0,wins=0,draws=0,losses=0,scored=0,allowed=0));names={}
    groups=defaultdict(list)
    for e in records:
        if state_of(e["status"])!="finished":continue
        h,a=safe_score(e["home_score"]),safe_score(e["away_score"])
        start=parse_time(e["start_time"])
        if None in (h,a,start) or not e["home_team"] or not e["away_team"] or key_text(e["home_team"])==key_text(e["away_team"]):continue
        groups[(start,key_text(e["home_team"]),key_text(e["away_team"]))].append((e["home_team"],e["away_team"],h,a))
    used=conflicts=0
    for rows in groups.values():
        if len({(r[2],r[3]) for r in rows})>1:conflicts+=1;continue
        home,away,h,a=rows[0];used+=1
        for team,sc,other in ((home,h,a),(away,a,h)):
            key=key_text(team);names.setdefault(key,team);t=teams[key];t["games"]+=1;t["scored"]+=sc;t["allowed"]+=other
            t["wins"]+=int(sc>other);t["draws"]+=int(sc==other);t["losses"]+=int(sc<other)
    out=[]
    for name,t in teams.items():
        row=dict(team=names[name],**t,difference=t["scored"]-t["allowed"],win_rate=t["wins"]/t["games"])
        if sport=="football":row["points"]=t["wins"]*3+t["draws"]
        out.append(row)
    # Not official rules, no tie-break assumptions. Display order only.
    out.sort(key=lambda x:(-(x.get("points",x["win_rate"])),-x["difference"],x["team"]))
    return jsonify(rows=out,used=used,conflicts=conflicts,source=source,sport=sport,league=league,mode=data_mode(),
                   from_date=str(low),to_date=str(high),warning="Tabla descriptiva de registros finalizados de una sola fuente. No es la clasificación oficial; no incluye sanciones, reglas de desempate, temporadas oficiales ni encuentros ausentes.")

@v8.get("/walkforward")
def walkforward():
    with db() as con:rows,limited=list_events(con,sport_arg(),only_final=True)
    return jsonify(**evaluate(rows),scanned=len(rows),limited=limited,mode=data_mode())

@v8.get("/operations")
def operations_status():
    if (denied:=require_admin()): return denied
    from flask import current_app
    from app.operations import operations
    return jsonify(operations(current_app.config["DATABASE_TARGET"]))

def page_number():
    try: page=int(request.args.get("page","1"))
    except ValueError: raise ValueError("Página inválida.")
    if not 1<=page<=100: raise ValueError("Página inválida.")
    return page

@v8.get("/player-stats")
def player_stats():
    """Recent observed player rows; no inferred or combined values."""
    from app.v4 import METRICS
    from app.team_logos import image_url, key
    sport=sport_arg();page=page_number()
    search=request.args.get("q","").strip()[:100]
    metric=request.args.get("metric","")
    event_id=request.args.get("event_id","")
    where=[]; args=[]
    if sport!="all": where.append("p.sport=?");args.append(sport)
    if metric:
        if metric not in METRICS:raise ValueError("Métrica inválida.")
        where.append("p.metric=?");args.append(metric)
    if search:
        where.append("LOWER(p.player) LIKE ?");args.append("%"+search.lower()+"%")
    if event_id:
        if not event_id.isdigit() or not 1<=int(event_id)<=2**53-1:raise ValueError("ID inválido.")
        where.append("EXISTS(SELECT 1 FROM events e WHERE e.id=? AND e.sport=p.sport AND e.source=p.source AND e.external_id=p.game_id)")
        args.append(int(event_id))
    with db() as con:
        query="""SELECT p.sport,p.player,p.metric,p.game_id,p.played_at,p.opponent,p.team,p.value,p.source,pr.headshot
                FROM player_logs p LEFT JOIN player_profiles pr ON pr.sport=p.sport AND pr.player=p.player AND pr.source=p.source"""
        rows=[dict(r) for r in con.execute(query+(" WHERE "+" AND ".join(where) if where else "")+" ORDER BY p.played_at DESC,p.player,p.metric,p.source,p.game_id LIMIT ? OFFSET ?",(*args,151,(page-1)*150)).fetchall()]
        logos={(r["sport"],r["name_key"]):image_url(r["logo_url"]) for r in con.execute("SELECT sport,name_key,logo_url FROM team_logos").fetchall()}
    for r in rows:
        r["headshot"]=image_url(r["headshot"])
        r["team_logo"]=logos.get((r["sport"],key(r["team"])))
    return jsonify(rows=rows[:150],limited=len(rows)>150,metrics=METRICS,mode=data_mode(),page=page)

@v8.get("/team-catalog")
def team_catalog():
    """One row per stored source image, not a claim of unique teams."""
    from app.team_logos import image_url
    sport=sport_arg(); page=page_number(); search=request.args.get("q","").strip()[:100]
    where=[];args=[]
    if sport!="all":where.append("sport=?");args.append(sport)
    if search:
        where.append("(LOWER(canonical) LIKE ? OR LOWER(name_key) LIKE ?)")
        args.extend(["%"+search.lower()+"%"]*2)
    grouped="SELECT sport,logo_url,source,MAX(canonical) AS name FROM team_logos"+(" WHERE "+" AND ".join(where) if where else "")+" GROUP BY sport,logo_url,source"
    with db() as con:
        count=con.execute("SELECT COUNT(*) AS n FROM ("+grouped+") AS catalog",args).fetchone()["n"]
        rows=[dict(r) for r in con.execute(grouped+" ORDER BY sport,name,source,logo_url LIMIT ? OFFSET ?",(*args,120,(page-1)*120)).fetchall()]
    rows=[r for r in rows if image_url(r["logo_url"])]
    return jsonify(rows=rows,total=count,page=page,limited=page*120<count,mode=data_mode())
