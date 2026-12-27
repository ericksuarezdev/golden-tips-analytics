import csv
import io
import os
import re
from datetime import datetime, timezone
from collections import defaultdict
from flask import Blueprint, current_app, request, jsonify, Response, g
from app.db import db_session
from app.team_logos import enrich
from app.professional import state_of,parse_time,safe_score,result_observed_at
from app.engine.advanced import number, poisson_match, elo_match, normal_margin, calibration
from app.engine.markets import analyze_price, remove_overround
from app.engine.signal_lab import evaluate_signal_history
from personal_access import personal_mode_enabled

analytics = Blueprint("analytics", __name__)
SPORTS = {"football","nba","tennis","nfl","nhl","mlb"}
FINAL = {"finished","ft","aet","pen","status_final","status_full_time","final","off","game over","completed","status_final_ot","status_final_shootout"}
def timestamp():
    return datetime.now(timezone.utc).isoformat()
def data_mode():
    return "demo" if request.headers.get("X-Data-Mode") == "demo" else "real"
def db():
    target = current_app.config["DEMO_TARGET"] if data_mode() == "demo" else current_app.config["DATABASE_TARGET"]
    return db_session(target)
def payload():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValueError("Envía un objeto JSON válido.")
    return data
def label(value, field, maxlen=150):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > maxlen:
        raise ValueError(f"{field}: texto obligatorio de hasta {maxlen} caracteres.")
    return value.strip()
def row_dict(row):
    return {k:(v.isoformat() if isinstance(v, datetime) else v) for k,v in dict(row).items()}
def event_to_dict(row):
    r = row_dict(row)
    r["state"] = state_of(r.get("status"))
    r["is_final"] = r["state"] == "finished"
    r["home_score"] = safe_score(r.get("home_score"))
    r["away_score"] = safe_score(r.get("away_score"))
    return r
def event_or_404(con, event_id):
    if event_id<1 or event_id>2**53-1: return None
    row = con.execute("SELECT * FROM events WHERE id = ?",(event_id,)).fetchone()
    if not row:
        return None
    return event_to_dict(row)
def error(message, code=400):
    return jsonify({"error":message}),code

@analytics.errorhandler(ValueError)
@analytics.errorhandler(TypeError)
@analytics.errorhandler(KeyError)
def invalid(exc):
    return error(str(exc) if isinstance(exc, ValueError) else "Revisa los campos obligatorios y su formato.")

@analytics.get("/overview")
def overview():
    sport = request.args.get("sport","all")
    if sport != "all" and sport not in SPORTS: return error("Deporte no válido.")
    where = "" if sport=="all" else " WHERE sport = ?"
    args = () if sport=="all" else (sport,)
    with db() as con:
        events = enrich(con,[event_to_dict(r) for r in con.execute("SELECT * FROM events"+where+" ORDER BY start_time DESC, id DESC LIMIT 500", args).fetchall()])
        stat = con.execute("SELECT COUNT(*) AS n FROM events"+where,args).fetchone()
        odds_count = con.execute("SELECT COUNT(*) AS n FROM odds o JOIN events e ON e.id=o.event_id"+(" WHERE e.sport=?" if args else ""),args).fetchone()["n"]
        books = con.execute("SELECT COUNT(DISTINCT bookmaker) AS n FROM odds o JOIN events e ON e.id=o.event_id"+(" WHERE e.sport=?" if args else ""),args).fetchone()["n"]
        coverage = [dict(r) for r in con.execute("SELECT sport, COUNT(*) AS count FROM events GROUP BY sport ORDER BY sport").fetchall()]
        sources = [dict(r) for r in con.execute("SELECT source, COUNT(*) AS count FROM events"+where+" GROUP BY source ORDER BY source",args).fetchall()]
        pred = con.execute("SELECT COUNT(*) AS n FROM predictions").fetchone()["n"]
    return jsonify({"mode":data_mode(),"total_events":stat["n"],"odds_count":odds_count,"bookmakers":books,"predictions":pred,"events":events,"coverage":coverage,"sources":sources,"updated_at":timestamp(),"limit":500})

@analytics.get("/event/<int:event_id>")
def event_detail(event_id):
    with db() as con:
        event = event_or_404(con,event_id)
        if not event: return error("Evento no encontrado.",404)
        enrich(con,[event])
        odds = [row_dict(r) for r in con.execute("SELECT * FROM odds WHERE event_id=? ORDER BY captured_at DESC,id DESC LIMIT 5000",(event_id,)).fetchall()]
        history = [event_to_dict(r) for r in con.execute("""SELECT * FROM events WHERE sport=? AND id<>? AND start_time<? AND home_score IS NOT NULL AND away_score IS NOT NULL AND
        (home_team=? OR away_team=? OR home_team=? OR away_team=?) ORDER BY start_time DESC,id DESC LIMIT 500""",
        (event["sport"],event_id,event["start_time"] or timestamp(),event["home_team"],event["home_team"],event["away_team"],event["away_team"])).fetchall()]
        enrich(con,history)
        from app.v8 import related_events
        related=related_events(con,event_id)
    # Exclude data at or after kickoff; never leak future information into form.
    def parse(s):
        try: return datetime.fromisoformat(str(s).replace("Z","+00:00")).replace(tzinfo=timezone.utc) if not re.search(r'(Z|[+-]\d\d:\d\d)$',str(s)) else datetime.fromisoformat(str(s).replace("Z","+00:00")).astimezone(timezone.utc)
        except ValueError: return None
    cutoff = parse_time(event["start_time"])
    eligible = [e for e in history if cutoff and e["is_final"] and e["home_score"] is not None and e["away_score"] is not None and parse(e["start_time"]) and parse(e["start_time"]) < cutoff]
    seen=set()
    eligible=[e for e in eligible if (k:=(e["sport"],e["start_time"],e["home_team"],e["away_team"])) not in seen and not seen.add(k)]
    def form(team):
        results=[]
        for e in eligible:
            if team not in (e["home_team"],e["away_team"]): continue
            ishome = team==e["home_team"]
            scored,allowed = (e["home_score"],e["away_score"]) if ishome else (e["away_score"],e["home_score"])
            results.append({"opponent":e["away_team"] if ishome else e["home_team"],"opponent_logo":e["away_logo"] if ishome else e["home_logo"],"sport":e["sport"],"date":e["start_time"],"result":"W" if scored>allowed else "D" if scored==allowed else "L","for":scored,"against":allowed})
        r=results[:10]
        return {"team":team,"samples":len(r),"games":r,"wins":sum(x["result"]=="W" for x in r),"avg_for":sum(x["for"] for x in r)/len(r) if r else None,"avg_against":sum(x["against"] for x in r)/len(r) if r else None}
    latest = {}
    for r in odds: latest.setdefault((r["bookmaker"],r.get("region"),r["market"],r["selection"],r["point"]),r)
    return jsonify({"event":event,"forms":[form(event["home_team"]),form(event["away_team"])],"h2h":[e for e in eligible if {e["home_team"],e["away_team"]}=={event["home_team"],event["away_team"]}][:10],"latest_odds":list(latest.values()),"odds_history":odds,"history_limit":5000,"related_events":related})

@analytics.post("/event/<int:event_id>/result")
def save_result(event_id):
    data=payload()
    h=number(data.get("home_score"),0,1000,"Marcador local")
    a=number(data.get("away_score"),0,1000,"Marcador visitante")
    with db() as con:
        e=event_or_404(con,event_id)
        if not e: return error("Evento no encontrado.",404)
        if e["source"] not in ("manual","demo","csv"): return error("Los resultados de proveedor se actualizan por sincronización.")
        if h != int(h) or a != int(a): return error("El marcador debe ser entero.")
        now=timestamp()
        con.execute("UPDATE events SET home_score=?,away_score=?,status='finished',updated_at=?,result_observed_at=? WHERE id=?",(h,a,now,result_observed_at(e,"finished",h,a,now),event_id))
    return jsonify({"status":"ok"})

@analytics.post("/model/<model>")
def model_compute(model):
    d=payload()
    if model=="poisson": result=poisson_match(d.get("home"),d.get("away"))
    elif model=="elo": result=elo_match(d.get("home"),d.get("away"),d.get("advantage",0))
    elif model=="margin": result=normal_margin(d.get("mean"),d.get("sd"),d.get("threshold",0))
    else: return error("Modelo no soportado.",404)
    return jsonify(result)

@analytics.post("/market")
def market_compute():
    d=payload()
    p=number(d.get("probability"),0,1,"Probabilidad")
    odds=number(d.get("odds"),1.001,10000,"Cuota decimal")
    result=analyze_price(p,odds)
    result["fair_odds"]=1/p if p else None
    return jsonify(result)

@analytics.post("/margin")
def margin_compute():
    d=payload(); odds=d.get("odds")
    if not isinstance(odds,list) or not 2<=len(odds)<=30: return error("Introduce entre 2 y 30 resultados mutuamente excluyentes.")
    vals=[number(x,1.001,10000,"Cuota decimal") for x in odds]
    return jsonify({"implied":[1/x for x in vals],"normalized":remove_overround(vals),"overround":sum(1/x for x in vals)-1})

@analytics.get("/predictions")
def predictions():
    with db() as con:
        rows=[row_dict(r) for r in con.execute("SELECT * FROM predictions ORDER BY id DESC LIMIT 5000").fetchall()]
    done=[r for r in rows if r["outcome"] is not None]
    return jsonify({"predictions":rows,"metrics":calibration(done) if done else None,"limit":5000})

@analytics.post("/predictions")
def add_prediction():
    d=payload()
    p=number(d.get("probability"),0,1,"Probabilidad")
    title=label(d.get("label"),"Descripción")
    model=label(d.get("model"),"Modelo",80)
    event_id=d.get("event_id") or None
    with db() as con:
        if event_id:
            eid=number(event_id,1,2**53-1,"ID evento")
            if eid!=int(eid): return error("ID inválido.")
            event_id=int(eid)
            event=event_or_404(con,event_id)
            if not event: return error("Evento no encontrado.",404)
            if event["is_final"]: return error("No se permite registrar una predicción vinculada a un evento ya finalizado.")
            if event["start_time"]:
                try:
                    start=datetime.fromisoformat(str(event["start_time"]).replace("Z","+00:00"))
                    if start.tzinfo is None: start=start.replace(tzinfo=timezone.utc)
                    if start<=datetime.now(timezone.utc): return error("El evento ya comenzó; registra predicciones antes del inicio.")
                except ValueError: return error("Fecha de inicio inválida; corrígela antes de registrar.")
        row=con.execute("INSERT INTO predictions(event_id,label,model,probability,created_at) VALUES (?,?,?,?,?) RETURNING id",(event_id,title,model,p,timestamp())).fetchone()
    return jsonify({"id":row["id"]}),201

@analytics.post("/predictions/<int:pid>/resolve")
def resolve_prediction(pid):
    d=payload()
    y=number(d.get("outcome"),0,1,"Resultado")
    if y not in (0,1): return error("El resultado debe ser 0 o 1.")
    with db() as con:
        row=con.execute("UPDATE predictions SET outcome=?,resolved_at=? WHERE id=? AND outcome IS NULL RETURNING id",(int(y),timestamp(),pid)).fetchone()
        if not row: return error("Predicción inexistente o ya resuelta.",404)
    return jsonify({"status":"ok"})

@analytics.post("/calibration")
def calibration_compute():
    return jsonify(calibration(payload().get("predictions")))

@analytics.post("/signals/evaluate-history")
def signal_history():
    if not personal_mode_enabled() or getattr(g, "role", None) != "admin":
        return error("Disponible solo para el propietario en Golden Personal.", 403)
    data = payload()
    return jsonify(evaluate_signal_history(data.get("records"), sport=data.get("sport"),
        market=data.get("market"), model_version=data.get("model_version"), as_of=timestamp()))

@analytics.get("/connections")
def connections():
    return jsonify({"mode":data_mode(),"providers":[
        {"name":"API-Football","type":"Fútbol / calendario y estadísticas","configured":bool(os.getenv("API_FOOTBALL_KEY")),"requires_key":True},
        {"name":"The Odds API","type":"Cuotas de seis deportes según cobertura","configured":bool(os.getenv("THE_ODDS_API_KEY") or os.getenv("ODDS_API_KEY")),"requires_key":True},
        {"name":"ESPN","type":"NBA, NFL, tenis (fuente pública no oficial)","configured":True,"requires_key":False},
        {"name":"NHL Web API","type":"Calendario / resultados NHL (fuente pública)","configured":True,"requires_key":False},
        {"name":"MLB Stats API","type":"Calendario / resultados MLB (fuente pública)","configured":True,"requires_key":False}
    ],"database":"PostgreSQL" if str(current_app.config["DATABASE_TARGET"]).startswith("postgres") else "SQLite","access_protected":bool(os.getenv("APP_PASSWORD"))})

@analytics.get("/export/<kind>")
def export(kind):
    queries={"events":"SELECT * FROM events ORDER BY start_time DESC,id DESC","odds":"SELECT * FROM odds ORDER BY id DESC","predictions":"SELECT * FROM predictions ORDER BY id DESC"}
    if kind not in queries: return error("Exportación no soportada.",404)
    with db() as con:
        cursor=con.execute(queries[kind])
        fields=[c[0] for c in cursor.description]
        rows=cursor.fetchall()
    def safe(value):
        return "'"+value if isinstance(value,str) and value.lstrip().startswith(("=","+","-","@")) else value
    stream=io.StringIO()
    writer=csv.writer(stream)
    writer.writerow(fields)
    writer.writerows([[safe(r[c]) for c in fields] for r in rows])
    return Response("\ufeff"+stream.getvalue(), mimetype="text/csv",headers={"Content-Disposition":f"attachment; filename=golden-{data_mode()}-{kind}.csv"})

@analytics.post("/import/events")
def import_events():
    import hashlib
    text=payload().get("csv")
    if not isinstance(text,str) or not text.strip() or len(text)>1000000: return error("CSV vacío o superior a 1 MB.")
    reader=csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    required={"sport","league","home_team","away_team","start_time","status","home_score","away_score"}
    if not reader.fieldnames or not required.issubset(reader.fieldnames): return error("Encabezado incorrecto. Descarga la plantilla.")
    records=[]
    for i,row in enumerate(reader,2):
        if i>5001: return error("Máximo 5.000 filas por importación.")
        try:
            sport=label(row.get("sport"),"Deporte",30).lower()
            if sport not in SPORTS: raise ValueError("Deporte no soportado.")
            league=label(row.get("league"),"Liga")
            home=label(row.get("home_team"),"Local")
            away=label(row.get("away_team"),"Visitante")
            if home==away: raise ValueError("Los participantes deben ser distintos.")
            dt=datetime.fromisoformat(label(row.get("start_time"),"Fecha",80).replace("Z","+00:00"))
            if dt.tzinfo is None: raise ValueError("La fecha debe tener zona horaria (Z o ±HH:MM).")
            date=dt.astimezone(timezone.utc).isoformat()
            status=label(row.get("status"),"Estado",30).lower()
            if status not in {"finished","scheduled","cancelled"}: raise ValueError("Estado: finished, scheduled o cancelled.")
            h=number(row.get("home_score"),0,1000,"Marcador local") if row.get("home_score") not in ("",None) else None
            a=number(row.get("away_score"),0,1000,"Marcador visitante") if row.get("away_score") not in ("",None) else None
            if status=="finished" and (h is None or a is None): raise ValueError("Un resultado final requiere ambos marcadores.")
            if any(v is not None and v!=int(v) for v in (h,a)): raise ValueError("Marcadores enteros requeridos.")
            key=label(row.get("external_id"),"ID externo",150) if row.get("external_id") else hashlib.sha256(f"{sport}|{league}|{home}|{away}|{date}".encode()).hexdigest()
            if data_mode()=="real" and key.startswith("example-"): raise ValueError("Elimina las filas de ejemplo antes de importar a Datos reales.")
            records.append((sport,league,home,away,date,status,key,h,a))
        except (ValueError,TypeError) as exc: return error(f"Fila {i}: {exc}")
    if not records:return error("No hay filas para importar.")
    inserted=updated=0
    with db() as con:
        for sport,league,h,a,dt,status,key,hs,as_ in records:
            now=timestamp()
            row=con.execute("""INSERT INTO events(sport,league,home_team,away_team,start_time,status,source,external_id,home_score,away_score,updated_at,result_observed_at)
            VALUES (?,?,?,?,?,?,'csv',?,?,?,?,?) ON CONFLICT(source, external_id) WHERE external_id IS NOT NULL AND external_id <> '' DO NOTHING RETURNING id""",
            (sport,league,h,a,dt,status,key,hs,as_,now,result_observed_at(None,status,hs,as_,now))).fetchone()
            if row: inserted+=1
            else:
                old=con.execute("SELECT * FROM events WHERE source='csv' AND external_id=?",(key,)).fetchone()
                same=tuple(old[k] for k in ("sport","league","home_team","away_team","start_time"))==(sport,league,h,a,dt)
                con.execute("""UPDATE events SET sport=?,league=?,home_team=?,away_team=?,start_time=?,status=?,home_score=?,away_score=?,updated_at=?,result_observed_at=? WHERE source='csv' AND external_id=?""",
                (sport,league,h,a,dt,status,hs,as_,now,result_observed_at(old if same else None,status,hs,as_,now),key));updated+=1
    return jsonify({"processed":len(records),"inserted":inserted,"updated":updated})
