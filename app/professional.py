"""Normalized, provenance-aware competition views; no network requests."""
from datetime import datetime, date, time, timezone, timedelta
from collections import defaultdict
import math
from app.db import db_session
from app.team_logos import enrich

COLOMBIA=timezone(timedelta(hours=-5))
SPORTS={"all":"Todos","football":"Fútbol","nba":"NBA","tennis":"Tenis","nfl":"NFL","nhl":"NHL","mlb":"MLB"}
FINAL={"finished","ft","aet","pen","status_final","status_full_time","final","off","game over","completed","status_final_ot","status_final_shootout","final: tied","final/ot","final/so"}
CANCEL={"cancelled","canceled","canc","pst","postponed","susp","suspended","abandoned","abd","status_postponed","status_canceled","status_cancelled","status_suspended","status_abandoned","awarded","awd","wo","walkover","retired","status_retired","withdrawn"}
LIVE={"live","crit","1h","2h","ht","et","bt","p","int","in_progress","status_in_progress","status_halftime","in progress","halftime","intermission","status_end_period","status_end_quarter","delayed","status_delayed"}
SCHEDULED={"scheduled","ns","tbd","pre","fut","status_scheduled","status_pre","preview","warmup","pre-game","status_pre_game"}
STATUS_LABELS={"all":"Todos","scheduled":"Programados","live":"En juego (último estado)","finished":"Finalizados","cancelled":"Aplazados / anulados","unknown":"Sin estado fiable"}
SOURCE_LABELS={"demo":"Demostración","api_football":"API-Football","espn_football":"ESPN fútbol público","the_odds_api":"The Odds API","espn_nba":"ESPN NBA","espn_nfl":"ESPN NFL","espn_tennis_atp":"ESPN ATP","espn_tennis_wta":"ESPN WTA","nhl_public_api":"NHL Web API","mlb_stats_api":"MLB Stats API","manual":"Manual","csv":"CSV importado"}

def parse_time(value):
    if not value: return None
    try:
        d=datetime.fromisoformat(str(value).replace("Z","+00:00"))
        return d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)
    except (ValueError,TypeError,OverflowError): return None

def normalize_time(value):
    d=parse_time(value)
    return d.isoformat() if d else None

def local_day():
    return datetime.now(COLOMBIA).date()

def state_of(value):
    v=str(value or "").strip().lower()
    if v in CANCEL or any(x in v for x in ("postpon","cancel","abandon","suspend")): return "cancelled"
    if v in FINAL or v.startswith("final") or v.startswith("status_final"): return "finished"
    if v in LIVE or v.startswith("status_in_progress") or v.startswith("status_end_"): return "live"
    if v in SCHEDULED: return "scheduled"
    return "unknown"

def safe_score(value):
    if value is None or value=="": return None
    try:
        f=float(value)
        return int(f) if math.isfinite(f) and f>=0 and f.is_integer() else None
    except (ValueError,TypeError,OverflowError): return None

def result_observed_at(old, status, h, a, now):
    """Keep first observed final for unchanged score; corrections use current observation.
    Old rows use their last recorded update conservatively; never infer from kickoff.
    """
    h,a=safe_score(h),safe_score(a)
    if state_of(status)!="finished" or h is None or a is None:return None
    if old and state_of(old["status"])=="finished" and (h,a)==(safe_score(old["home_score"]),safe_score(old["away_score"])):
        old=dict(old)
        previous=old.get("result_observed_at") or old.get("updated_at")
        if parse_time(previous):return previous
    return now

def day_bounds(day):
    low=datetime.combine(day,time.min,tzinfo=COLOMBIA).astimezone(timezone.utc)
    return low.isoformat(),(low+timedelta(days=1)).isoformat()

def present(row):
    e=dict(row)
    e["state"]=state_of(e.get("status"))
    e["state_label"]=STATUS_LABELS[e["state"]]
    dt=parse_time(e.get("start_time"))
    e["day"]=dt.astimezone(COLOMBIA).isoformat()[:10] if dt else ""
    e["hour"]=dt.astimezone(COLOMBIA).strftime("%H:%M") if dt else "—"
    e["start_display"]=dt.astimezone(COLOMBIA).strftime("%d/%m/%Y · %H:%M") if dt else "Sin fecha"
    e["source_label"]=SOURCE_LABELS.get(e.get("source"),e.get("source") or "Sin fuente")
    e["sport_label"]=SPORTS.get(e.get("sport"),e.get("sport"))
    e["home_score"]=safe_score(e.get("home_score"));e["away_score"]=safe_score(e.get("away_score"))
    update=parse_time(e.get("updated_at"))
    e["updated_display"]=update.astimezone(COLOMBIA).strftime("%d/%m/%Y · %H:%M") if update else "No registrada"
    # A last-reported live status is not proof of live coverage.
    e["stale"]=e["state"]=="live" and (not update or datetime.now(timezone.utc)-update>timedelta(minutes=30))
    if e["stale"]: e["state_label"]="Estado en juego desactualizado"
    return e

def favorite_key(e,mode):
    return mode+":"+str(e["id"])

def query_schedule(target,sport,day,status="all",search="",league="",page=1,favorites=None,only_favorites=False,allowed_sports=None):
    # Dates stored in canonical UTC. Fetch one day from the indexed date range.
    args=[];filters=[]
    if allowed_sports:
        filters.append("sport IN ("+",".join("?" for _ in allowed_sports)+")");args.extend(allowed_sports)
    if sport!="all": filters.append("sport=?");args.append(sport)
    if day:
        low,high=day_bounds(day)
        filters.append("start_time>=? AND start_time<?");args.extend([low,high])
    # Limit to a bounded day/most recent dataset; never claim complete source coverage.
    where=" WHERE "+" AND ".join(filters) if filters else ""
    with db_session(target) as con:
        total=con.execute("SELECT COUNT(*) AS n FROM events"+where,args).fetchone()["n"]
        order="start_time ASC,id ASC" if day else "CASE WHEN start_time IS NULL THEN 1 ELSE 0 END,start_time DESC,id DESC"
        rows=con.execute("SELECT * FROM events"+where+" ORDER BY "+order+" LIMIT 3001",args).fetchall()
        events=enrich(con,[present(row) for row in rows[:3000]])
    leagues=sorted({e["league"] for e in events})
    counts={s:sum(e["state"]==s for e in events) for s in STATUS_LABELS if s!="all"}
    mode="demo" if favorites is None else favorites[0]
    keys=set() if favorites is None else favorites[1]
    search=search.casefold()
    events=[e for e in events if (not league or e["league"]==league) and (status=="all" or e["state"]==status) and (not search or search in " ".join(str(e.get(k,"")) for k in ("home_team","away_team","league")).casefold()) and (not only_favorites or favorite_key(e,mode) in keys)]
    for e in events: e["favorite"]=favorite_key(e,mode) in keys
    size=45;pages=max(1,math.ceil(len(events)/size));page=min(max(1,page),pages)
    selected=events[(page-1)*size:page*size]
    grouped=defaultdict(list)
    for e in selected: grouped[(e["sport_label"],e["league"],e["source_label"])].append(e)
    return dict(groups=[{"sport":k[0],"league":k[1],"source":k[2],"events":v} for k,v in grouped.items()],leagues=leagues,counts=counts,count=len(events),total=total,truncated=total>3000,page=page,pages=pages)

def historical(target,event,window=10):
    cutoff=parse_time(event.get("start_time"))
    if not cutoff: return [],[]
    args=(event["sport"],event["id"],cutoff.isoformat(),event["home_team"],event["away_team"],event["home_team"],event["away_team"])
    with db_session(target) as con:
        rows=con.execute("""SELECT * FROM events WHERE sport=? AND id<>? AND start_time<? AND
        (home_team=? OR home_team=? OR away_team=? OR away_team=?) 
        AND home_score IS NOT NULL AND away_score IS NOT NULL ORDER BY start_time DESC,id DESC LIMIT 500""",args).fetchall()
        events=enrich(con,[present(r) for r in rows])
    # Avoid counting identical records twice, without merging aliases or different matches.
    seen=set();eligible=[]
    for e in events:
        k=(e["sport"],e["start_time"],e["home_team"].casefold(),e["away_team"].casefold())
        if e["state"]!="finished" or None in (e["home_score"],e["away_score"]) or k in seen: continue
        seen.add(k);eligible.append(e)
    forms=[]
    for team in (event["home_team"],event["away_team"]):
        games=[]
        for e in eligible:
            if team not in (e["home_team"],e["away_team"]): continue
            home=e["home_team"]==team
            a,b=(e["home_score"],e["away_score"]) if home else (e["away_score"],e["home_score"])
            games.append(dict(opponent=e["away_team"] if home else e["home_team"],opponent_logo=e["away_logo"] if home else e["home_logo"],result="V" if a>b else "E" if a==b else "D",score=a,against=b,day=e["day"],source=e["source_label"]))
            if len(games)>=window: break
        n=len(games)
        forms.append(dict(team=team,games=games,n=n,wins=sum(g["result"]=="V" for g in games),draws=sum(g["result"]=="E" for g in games),losses=sum(g["result"]=="D" for g in games),avg_for=round(sum(g["score"] for g in games)/n,2) if n else None,avg_against=round(sum(g["against"] for g in games)/n,2) if n else None))
    return forms,[e for e in eligible if {e["home_team"],e["away_team"]}=={event["home_team"],event["away_team"]}][:10]

def coverage(target):
    with db_session(target) as con:
        rows=con.execute("""SELECT sport,source,COUNT(*) AS n,MAX(updated_at) AS updated,
          SUM(CASE WHEN home_score IS NOT NULL AND away_score IS NOT NULL THEN 1 ELSE 0 END) AS scores,
          SUM(CASE WHEN home_logo IS NOT NULL AND away_logo IS NOT NULL THEN 1 ELSE 0 END) AS logos,
          SUM(CASE WHEN start_time IS NULL THEN 1 ELSE 0 END) AS undated
          FROM events GROUP BY sport,source ORDER BY sport,source""").fetchall()
        total=sum(r["n"] for r in rows)
        dup=con.execute("""SELECT COUNT(*) AS n FROM (SELECT sport,start_time,home_team,away_team
         FROM events WHERE start_time IS NOT NULL GROUP BY sport,start_time,home_team,away_team HAVING COUNT(*)>1) duplicate_groups""").fetchone()["n"]
        logs=con.execute("SELECT COUNT(*) AS n FROM player_logs").fetchone()["n"]
        odds=con.execute("SELECT COUNT(*) AS n FROM odds").fetchone()["n"]
        latest=con.execute("SELECT MAX(captured_at) AS last FROM odds").fetchone()["last"]
        jobs=[dict(r) for r in con.execute("SELECT name,status,last_at FROM job_state ORDER BY name").fetchall()]
    records=[]
    for r in rows:
        d=dict(r);d["source_label"]=SOURCE_LABELS.get(d["source"],d["source"])
        d["sport_label"]=SPORTS.get(d["sport"],d["sport"])
        updated=parse_time(d["updated"])
        d["updated_display"]=updated.astimezone(COLOMBIA).strftime("%d/%m/%Y %H:%M") if updated else "Sin registro"
        records.append(d)
    return dict(rows=records,total=total,duplicates=dup,logs=logs,odds=odds,latest_odds=str(latest or "Sin capturas"),jobs=jobs)
