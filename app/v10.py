"""Match centre analytics and source-scoped player profiles."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from math import isfinite
from statistics import mean, median, pstdev
from flask import Blueprint, current_app, request, jsonify, g
from app.analytics import db, data_mode, row_dict, error
from app.engine.match_model import observations, estimate, validation
from app.match_stats import METRICS, sync_event
from app.launch import is_public_viewer, public_sports
from app.plans import plan_at_least
from app.professional import parse_time
from app.team_logos import image_url
from app.providers.base import ProviderError

v10=Blueprint("v10",__name__)
@v10.errorhandler(ValueError)
def invalid(exc):return error(str(exc))

def event_for(con,event_id):
    if not 1<=event_id<=2**53-1:return None
    e=con.execute("SELECT * FROM events WHERE id=?",(event_id,)).fetchone()
    if not e or (is_public_viewer() and e["sport"] not in public_sports()):return None
    return row_dict(e)

def market_reference(rows,event,cutoff):
    """No cross-book/region/line or asynchronous outcome aggregation."""
    groups=defaultdict(dict);conflicts=set()
    home,away=event["home_team"].strip().casefold(),event["away_team"].strip().casefold()
    required={"home","away","draw"} if event["sport"]=="football" else {"home","away"}
    for raw in rows:
        r=dict(raw);t=parse_time(r.get("captured_at"))
        if not t or t>=cutoff or r.get("market")!="h2h" or r.get("point") is not None:continue
        if cutoff-t>timedelta(hours=24):continue
        name=str(r.get("selection") or "").strip().casefold()
        pick="home" if name==home else "away" if name==away else "draw" if name in {"draw","empate","x"} else None
        if pick not in required:continue
        try:p=float(r["decimal_odds"])
        except (TypeError,ValueError):continue
        if not isfinite(p) or not 1<p<=10000:continue
        group=(r["bookmaker"],r.get("region") or "Sin región verificada",t)
        if pick in groups[group] and groups[group][pick]!=p:conflicts.add(group)
        groups[group][pick]=p
    latest={}
    for (book,region,t),prices in groups.items():
        if (book,region,t) in conflicts or set(prices)!=required:continue
        label=(book,region)
        if label not in latest or latest[label][0]<t:latest[label]=(t,prices)
    out=[]
    for (book,region),(t,prices) in sorted(latest.items()):
        total=sum(1/x for x in prices.values())
        out.append({"bookmaker":book,"region":region,"captured_at":t.isoformat(),"overround":total-1,
                    "probabilities":{k:(1/v)/total for k,v in prices.items()},"prices":prices})
    return out[:40]

def stats_rows(con,event_id):
    rows=[dict(r) for r in con.execute("SELECT side,metric,value,source,observed_at FROM match_stats WHERE event_id=? ORDER BY metric,side",(event_id,)).fetchall()]
    grouped=defaultdict(dict)
    for r in rows:
        if r["metric"] in METRICS:
            label,unit=METRICS[r["metric"]]
            grouped[r["metric"]].update(metric=r["metric"],label=label,unit=unit)
            grouped[r["metric"]][r["side"]]=r["value"]
            grouped[r["metric"]][r["side"]+"_observed_at"]=r["observed_at"]
            grouped[r["metric"]]["source"]=r["source"]
    return list(grouped.values())

@v10.get("/match/<int:event_id>")
def match(event_id):
    with db() as con:
        event=event_for(con,event_id)
        if not event:return error("Encuentro no encontrado.",404)
        if event["sport"] not in {"football","nba"}:return error("El centro analítico V10 está disponible para fútbol y NBA.")
        now=datetime.now(timezone.utc);start=parse_time(event.get("start_time"));cutoff=min(start,now) if start else None
        stats=stats_rows(con,event_id)
        if cutoff:
            hist=con.execute("""SELECT * FROM events WHERE sport=? AND league=? AND source=? AND start_time<? AND start_time>=?
              AND home_score IS NOT NULL AND away_score IS NOT NULL ORDER BY start_time DESC LIMIT 1500""",
              (event["sport"],event["league"],event["source"],cutoff.isoformat(),(cutoff-timedelta(days=730)).isoformat())).fetchall()
            odds=con.execute("SELECT * FROM odds WHERE event_id=? ORDER BY captured_at DESC LIMIT 5000",(event_id,)).fetchall()
        else:hist=odds=[]
    history,conflicts=observations(hist,event["sport"],event["league"],event["source"])
    result=estimate(history,event["sport"],event["home_team"],event["away_team"],cutoff) if cutoff else {"status":"insufficient","samples":{"league":0,"home":0,"away":0}}
    test=({"status":"premium"} if is_public_viewer() and not plan_at_least("premium") else validation(history,event["sport"],cutoff) if cutoff else {"status":"insufficient","samples":0})
    return jsonify(mode=data_mode(),sport=event["sport"],league=event["league"],source=event["source"],
        event_id=event_id,cutoff=cutoff.isoformat() if cutoff else None,model=result,validation=test,conflicting_rows=conflicts,
        statistics=stats,markets=market_reference(odds,event,cutoff) if cutoff else [],
        warning="Estimación experimental, no xG observado. Solo resultados conocidos antes del corte de la misma fuente y liga. No garantiza aciertos; no use como única base de decisiones.")

@v10.post("/match/<int:event_id>/sync")
def sync(event_id):
    if getattr(g,"role","")!="admin":return error("Acceso reservado.",403)
    if data_mode()!="real":return error("Selecciona datos reales para consultar proveedores.")
    with db() as con:event=event_for(con,event_id)
    if not event:return error("Encuentro no encontrado.",404)
    if event["sport"] not in {"football","nba"}:return error("Deporte sin soporte V10.")
    try:return jsonify(sync_event(current_app._get_current_object(),event))
    except ProviderError as exc:return error(str(exc),503)

@v10.get("/player")
def player():
    from app.v4 import METRICS as PLAYER_METRICS
    sport=request.args.get("sport","");name=request.args.get("name","").strip();metric=request.args.get("metric","").strip()
    selected=request.args.get("source","").strip()
    if sport not in {"football","nba"} or (is_public_viewer() and sport not in public_sports()) or not name or len(name)>150 or len(selected)>100 or (metric and metric not in PLAYER_METRICS):
        return error("Selecciona un jugador, deporte y métrica válidos.")
    with db() as con:
        records=[dict(r) for r in con.execute("SELECT * FROM player_logs WHERE sport=? AND player=? ORDER BY played_at DESC LIMIT 3000",(sport,name)).fetchall()]
        sources=sorted({r["source"] for r in records})
        if selected and selected not in sources:return error("Fuente no encontrada para el jugador.",404)
        chosen=selected or max(sources,key=lambda s:(sum(r["source"]==s for r in records),s),default="")
        rows=[r for r in records if r["source"]==chosen]
        metrics=sorted({r["metric"] for r in rows})
        chosen_metric=metric or (metrics[0] if metrics else "")
        profile=con.execute("SELECT team,headshot FROM player_profiles WHERE sport=? AND player=? AND source=?",(sport,name,chosen)).fetchone()
    seen=set();series=[]
    for r in rows:
        t=parse_time(r["played_at"]);k=(r["game_id"],r["played_at"])
        if r["metric"]!=chosen_metric or not t or k in seen:continue
        try:v=float(r["value"])
        except (ValueError,TypeError):continue
        if not isfinite(v):continue
        seen.add(k);series.append({"date":t.isoformat(),"value":v,"opponent":r["opponent"],"team":r["team"]})
        if len(series)>=20:break
    nums=[r["value"] for r in series]
    return jsonify(name=name,sport=sport,source=chosen,sources=sources,metric=chosen_metric,
        metrics=[{"id":m,"label":PLAYER_METRICS.get(m,m)} for m in metrics],series=list(reversed(series)),
        headshot=image_url(profile["headshot"]) if profile else None,team=profile["team"] if profile else series[0]["team"] if series else "",
        summary={"samples":len(nums),"average":mean(nums) if nums else None,"median":median(nums) if nums else None,
                 "deviation":pstdev(nums) if nums else None,"last_5":mean(nums[:5]) if nums else None},
        mode=data_mode(),warning="Observaciones de una sola fuente, hasta 20 partidos. No confundir frecuencia histórica con probabilidad futura.")
