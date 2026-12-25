import csv, io, os, math, base64
from datetime import datetime, timezone
from collections import defaultdict
from flask import Blueprint, request, jsonify, current_app, Response, g
from werkzeug.security import generate_password_hash
from app.analytics import db, data_mode, payload, timestamp, event_to_dict, SPORTS, label, row_dict
from app.db import db_session
from app.launch import sport_clause
from app.v4data import put_log, put_quote, snapshot, alert
from app.engine.intelligence import prop_summary, ratings_and_validation, monte_carlo, logistic

v4=Blueprint("v4",__name__)
BOOKS=["Rushbet","Betano","BetPlay","Wplay","Stake","Betsson","Sportium"]
METRICS={"points":"Puntos","rebounds":"Rebotes","assists":"Asistencias","threes":"Triples","pra":"PTS + REB + AST","ra":"REB + AST","pa":"PTS + AST","pr":"PTS + REB","goals":"Goles","shots":"Tiros","saves":"Paradas","hits":"Hits","strikeouts":"Ponches","passing_yards":"Yardas de pase","rushing_yards":"Yardas terrestres","receiving_yards":"Yardas de recepción","receptions":"Recepciones","passing_touchdowns":"TD de pase","rushing_touchdowns":"TD terrestre","receiving_touchdowns":"TD de recepción","interceptions_thrown":"Intercepciones lanzadas","body_checks":"Golpes de cuerpo","blocked_shots":"Tiros bloqueados","home_runs":"Jonrones","rbi":"Carreras impulsadas","walks":"Bases por bolas","batting_strikeouts":"Ponches al bate","earned_runs":"Carreras limpias","hits_allowed":"Hits permitidos","passes":"Pases","tackles":"Entradas"}
METRICS.update({"shots_on_target":"Tiros a puerta","accurate_passes":"Pases acertados","yellow_cards":"Tarjetas amarillas","red_cards":"Tarjetas rojas","fouls_committed":"Faltas cometidas","sets_won":"Sets ganados","games_won":"Juegos ganados","rushing_attempts":"Acarreos","targets":"Pases dirigidos","at_bats":"Turnos al bate","runs":"Carreras","total_bases":"Bases totales","pitches":"Lanzamientos","walks_allowed":"Boletos permitidos","steals":"Robos","blocks":"Bloqueos","turnovers":"Pérdidas","free_throws_made":"Tiros libres anotados","field_goals_made":"Tiros de campo anotados","field_goals_attempted":"Tiros de campo intentados","three_attempts":"Triples intentados"})
@v4.errorhandler(ValueError)
@v4.errorhandler(KeyError)
@v4.errorhandler(TypeError)
def bad(e): return jsonify(error=str(e) if isinstance(e,ValueError) else "Revisa los campos."),400

def numeric(x,lo,hi):
    n=float(x)
    if not math.isfinite(n) or not lo<=n<=hi: raise ValueError("Número fuera del intervalo permitido.")
    return n

def dt(s):
    d=datetime.fromisoformat(str(s).replace("Z","+00:00"))
    return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).astimezone(timezone.utc).isoformat()

@v4.get("/props")
def props():
    sport=request.args.get("sport","all"); n=int(request.args.get("window",10))
    if n not in (5,10,20): raise ValueError("Ventana inválida.")
    with db() as con:
        clause,args=sport_clause(sport)
        quotes=[dict(r) for r in con.execute("SELECT * FROM prop_quotes WHERE start_time>? AND "+clause+" ORDER BY captured DESC LIMIT 1000",(timestamp(),*args)).fetchall()]
        # Group by exact line and market; not interchangeable across books/regions.
        groups={}
        for q in quotes:
            k=(q["sport"],q["event_key"],q["player"],q["metric"],q["side"],q["line"],q["region"])
            if k not in groups: groups[k]=dict(q,books=[])
            groups[k]["books"].append({x:q[x] for x in ("bookmaker","region","price","updated","captured","source")})
            if q["price"]>groups[k]["price"]:
                groups[k].update({x:q[x] for x in ("price","bookmaker","region","updated","captured")})
        out=[];selected=list(groups.values())[:250]
        # Batch queries rather than one round trip per prop, important for external PostgreSQL.
        names=sorted({q["player"] for q in selected})
        histories=defaultdict(list);profiles={}
        if names:
            marks=",".join("?" for _ in names)
            for r in con.execute("SELECT * FROM player_logs WHERE player IN ("+marks+") ORDER BY played_at DESC LIMIT 30000",names).fetchall():
                histories[(r["sport"],r["player"],r["metric"])].append(dict(r))
            for r in con.execute("SELECT * FROM player_profiles WHERE player IN ("+marks+") ORDER BY updated DESC",names).fetchall():
                profiles.setdefault((r["sport"],r["player"]),dict(r))
        for q in selected:
            rows=histories[(q["sport"],q["player"],q["metric"])]
            unique={}
            for r in rows:
                if dt(r["played_at"])<dt(q["start_time"]): unique.setdefault((dt(r["played_at"]),str(r.get("opponent") or "").casefold()),r)
                if len(unique)>=n: break
            logs=list(unique.values())
            q["stats"]=prop_summary(logs,q["line"],q["side"]);q["logs"]=list(reversed(logs));q["implied"]=1/q["price"]
            profile=profiles.get((q["sport"],q["player"]))
            if profile and profile["headshot"] and profile["headshot"].startswith("https://a.espncdn.com/"):
                q["headshot"]=profile["headshot"];q["team"]=profile["team"]
            q["age_minutes"]=max(0,(datetime.now(timezone.utc)-datetime.fromisoformat(dt(q["updated"]))).total_seconds()/60)
            out.append(q)
        counts=con.execute("SELECT COUNT(*) AS n FROM player_logs WHERE "+clause,args).fetchone()["n"]
    # Rank only historical consistency, not probability; avoid stale entries.
    out.sort(key=lambda x:(x["stats"]["lower"] or -1,x["stats"]["samples"]),reverse=True)
    return jsonify(props=out,logs_count=counts,window=n,books=BOOKS,metrics=METRICS,mode=data_mode())

@v4.get("/players")
def players():
    sport=request.args.get("sport","all")
    with db() as con:
        clause,args=sport_clause(sport)
        raw=[dict(r) for r in con.execute("SELECT sport,player,metric,value,played_at,source FROM player_logs WHERE "+clause+" ORDER BY played_at DESC LIMIT 30000",args).fetchall()]
    series=defaultdict(dict)
    for r in raw:
        series[(r["sport"],r["player"],r["metric"])].setdefault(dt(r["played_at"]),r)
    rows=[]
    for (sport,player,metric), values in series.items():
        logs=list(values.values())[:20];nums=[r["value"] for r in logs]
        prior=nums[5:];base=sum(prior)/len(prior) if len(prior)>=5 else None
        # 100 = own previous average, not cross-player skill.
        index=round(100*(sum(nums[:5])/5)/base,1) if base and len(nums)>=10 else None
        rows.append(dict(sport=sport,player=player,metric=metric,games=len(nums),average=sum(nums)/len(nums),last_game=logs[0]["played_at"],form_index=index))
    rows=sorted(rows,key=lambda x:(-x["games"],x["player"]))[:500]
    return jsonify(players=rows,metrics=METRICS)

@v4.post("/import/player-logs")
def import_logs():
    records=list(csv.DictReader(io.StringIO(payload()["csv"])))
    if len(records)>5000: raise ValueError("Máximo 5000 registros por archivo.")
    with db() as con:
        for r in records:
            sport=r["sport"].strip()
            if sport not in SPORTS or r["metric"] not in METRICS: raise ValueError("Deporte o métrica inválida.")
            put_log(con,sport,label(r["player"],"Jugador"),r["metric"],label(r["game_id"],"Partido"),dt(r["played_at"]),r.get("opponent","")[:150],r.get("team","")[:150],numeric(r["minutes"],0,1000) if r.get("minutes") else None,numeric(r["value"],0,10000),"csv")
    return jsonify(imported=len(records))

@v4.post("/import/prop-quotes")
def import_quotes():
    records=list(csv.DictReader(io.StringIO(payload()["csv"])))
    if len(records)>3000: raise ValueError("Máximo 3000 líneas por archivo.")
    with db() as con:
        for r in records:
            sport=r["sport"].strip();metric=r["metric"].strip(); side=r["side"].strip().lower()
            if sport not in SPORTS or metric not in METRICS or side not in ("over","under"): raise ValueError("Deporte, mercado o lado inválido.")
            # A user-supplied export doesn't verify a bookmaker's regional coverage.
            put_quote(con,(sport,label(r["player"],"Jugador"),metric,"csv:"+label(r["event_key"],"Evento"),dt(r["start_time"]),str(r.get("opponent",""))[:150],label(r["bookmaker"],"Casa")+" (importada)",label(r["region"],"Región",40)+" · declarada",side,numeric(r["line"],0,10000),numeric(r["price"],1.0001,1000),dt(r["updated"]),timestamp(),"csv_manual"))
    return jsonify(imported=len(records))

@v4.get("/intelligence")
def intel():
    with db() as con:
        clause,args=sport_clause(request.args.get("sport","all"))
        events=[event_to_dict(r) for r in con.execute("SELECT * FROM events WHERE home_score IS NOT NULL AND away_score IS NOT NULL AND "+clause+" ORDER BY start_time DESC LIMIT 30000",args).fetchall()]
        # Current rating uses latest completed games; validation runs on chronological data.
        result=ratings_and_validation(events)
        upcoming=[event_to_dict(r) for r in con.execute("SELECT * FROM events WHERE start_time>? AND "+clause+" ORDER BY start_time LIMIT 500",(timestamp(),*args)).fetchall()]
        models={m["sport"]:m for m in result["models"] if m["status"]=="evaluated" and m["brier"]<m["baseline_brier"]}
        teams={(r["sport"],r["team"]):r for r in result["teams"]}
        projections=[]
        for e in upcoming:
            model=models.get(e["sport"]);h=teams.get((e["sport"],e["home_team"]));a=teams.get((e["sport"],e["away_team"]))
            if e["is_final"] or not model or not h or not a or min(h["games"],a["games"])<3: continue
            p=logistic(model["intercept"]+model["slope"]*(h["rating"]-a["rating"])/400)
            projections.append(dict(event_id=e["id"],sport=e["sport"],home=e["home_team"],away=e["away_team"],start_time=e["start_time"],probability=p,test=model["test"],brier=model["brier"]))
        result["projections"]=projections
    return jsonify(result)

@v4.post("/simulation")
def simulation():
    p=payload()
    return jsonify(monte_carlo(numeric(p["home"],0.01,10),numeric(p["away"],0.01,10),int(numeric(p.get("n",10000),1000,50000)),42))

@v4.get("/availability")
def availability():
    clause,args=sport_clause(request.args.get("sport","all"))
    with db() as con: rows=[dict(r) for r in con.execute("SELECT * FROM availability WHERE "+clause+" ORDER BY updated DESC LIMIT 500",args).fetchall()]
    return jsonify(items=rows)

@v4.post("/availability")
def availability_save():
    p=payload(); sport=p["sport"]
    if sport not in SPORTS: raise ValueError("Deporte inválido.")
    with db() as con:
        con.execute("INSERT INTO availability VALUES(?,?,?,?,?,?,?) ON CONFLICT(sport,player,team,source) DO UPDATE SET state=excluded.state,detail=excluded.detail,updated=excluded.updated",(sport,label(p["player"],"Jugador"),label(p["team"],"Equipo"),label(p["state"],"Estado"),str(p.get("detail",""))[:500],timestamp(),"manual"))
    return jsonify(status="ok")

@v4.post("/logos/refresh")
def logos_refresh():
    if data_mode()=="demo": raise ValueError("Selecciona Datos reales para consultar escudos.")
    from app.automation import refresh_team_logos, claim, finish
    from app.providers.base import ProviderError
    target=current_app.config["DATABASE_TARGET"]
    # On demand: separate bounded lease, never repeatedly request from UI refreshing.
    with db_session(target) as con:
        running=con.execute("SELECT status,last_at,detail FROM job_state WHERE name='escudos-equipos'").fetchone()
    if running and running["status"]=="running" and running["last_at"] and (datetime.now(timezone.utc)-datetime.fromisoformat(dt(running["last_at"]))).total_seconds()<180:
        return jsonify(status="running",detail="La tarea automática ya está consultando los escudos.")
    if not claim(target,"escudos-equipos-manual",1800):
        return jsonify(status="limited",detail="Los escudos se consultaron recientemente. Puedes volver a intentarlo en 30 minutos.")
    try:
        detail=refresh_team_logos(current_app._get_current_object())
        finish(target,"escudos-equipos-manual","ok",detail)
        return jsonify(status="ok",detail=detail)
    except ProviderError as e:
        finish(target,"escudos-equipos-manual","error",str(e))
        return jsonify(error=str(e)),503

@v4.get("/system")
def system():
    if data_mode()=="demo": return jsonify(automatic=False,jobs=[],usage=[],backups=[],demo=True,alerts=[],role=getattr(g,"role","admin"))
    with db() as con:
        return jsonify(automatic=os.getenv("AUTO_SYNC","1")=="1",jobs=[dict(r) for r in con.execute("SELECT * FROM job_state ORDER BY name").fetchall()],usage=[dict(r) for r in con.execute("SELECT * FROM quota_usage ORDER BY period DESC LIMIT 40").fetchall()],backups=[dict(r) for r in con.execute("SELECT created,bytes FROM backups ORDER BY created DESC").fetchall()],alerts=[dict(r) for r in con.execute("SELECT * FROM alerts ORDER BY created DESC LIMIT 50").fetchall()],role=getattr(g,"role","admin"))

@v4.post("/alerts/read")
def read_alerts():
    with db() as con: con.execute("UPDATE alerts SET read_at=? WHERE read_at IS NULL",(timestamp(),))
    return jsonify(status="ok")

@v4.post("/backup")
def backup():
    if data_mode()=="demo": raise ValueError("Selecciona datos reales.")
    return jsonify(snapshot(current_app.config["DATABASE_TARGET"]))

@v4.get("/backup/download")
def download_backup():
    if data_mode()=="demo": raise ValueError("Selecciona datos reales.")
    with db() as con: row=con.execute("SELECT contents FROM backups ORDER BY created DESC LIMIT 1").fetchone()
    if not row: return jsonify(error="Todavía no hay copias."),404
    return Response(base64.b64decode(row["contents"]),mimetype="application/gzip",headers={"Content-Disposition":"attachment; filename=golden-tips-backup.json.gz"})

@v4.get("/accounts")
def accounts():
    if data_mode()=="demo": return jsonify(accounts=[])
    with db_session(current_app.config["DATABASE_TARGET"]) as con: rows=[dict(r) for r in con.execute("SELECT username,role FROM accounts ORDER BY username").fetchall()]
    return jsonify(accounts=rows)

@v4.post("/accounts")
def account_create():
    if data_mode()=="demo": raise ValueError("Selecciona datos reales.")
    if not os.getenv("APP_PASSWORD"): raise ValueError("Configura APP_PASSWORD antes de crear usuarios.")
    p=payload(); user=label(p["username"],"Usuario",64); role=p["role"]; password=p["password"]
    if role not in ("analyst","viewer") or not isinstance(password,str) or len(password)<12 or len(password)>128: raise ValueError("Rol inválido o contraseña inferior a 12 caracteres.")
    with db_session(current_app.config["DATABASE_TARGET"]) as con:
        if con.execute("SELECT username FROM accounts WHERE username=?",(user,)).fetchone(): raise ValueError("Usuario ya existente.")
        con.execute("INSERT INTO accounts VALUES(?,?,?)",(user,generate_password_hash(password),role))
    return jsonify(status="ok")

@v4.post("/accounts/remove")
def account_remove():
    if data_mode()=="demo": raise ValueError("Selecciona datos reales.")
    with db_session(current_app.config["DATABASE_TARGET"]) as con: con.execute("DELETE FROM accounts WHERE username=?",(payload()["username"],))
    return jsonify(status="ok")
