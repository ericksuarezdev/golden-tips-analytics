"""Observed team statistics, normalized only from explicit provider fields."""
from datetime import datetime, timedelta, timezone
import math
from app.db import db_session
from app.professional import parse_time
from app.providers.base import ProviderError
from app.providers.football_api import APIFootballProvider
from app.providers.public_sports import PublicSportsProvider

METRICS={
 "shots":("Tiros",""),"shots_on_target":("Tiros a puerta",""),"corners":("Córners",""),
 "possession":("Posesión","%"),"fouls":("Faltas",""),"yellow_cards":("Tarjetas amarillas",""),
 "red_cards":("Tarjetas rojas",""),"offsides":("Fuera de juego",""),"saves":("Paradas",""),
 "passes":("Pases",""),"pass_accuracy":("Precisión de pases","%"),"xg":("xG informado",""),
 "rebounds":("Rebotes",""),"assists":("Asistencias",""),"turnovers":("Pérdidas",""),
 "steals":("Robos",""),"blocks":("Bloqueos",""),"field_goal_pct":("Tiros de campo","%"),
 "three_pct":("Triples","%"),"free_throw_pct":("Tiros libres","%"),
 "off_rebounds":("Rebotes ofensivos",""),"def_rebounds":("Rebotes defensivos",""),
 "fg_attempts":("Intentos de campo",""),"ft_attempts":("Intentos de tiro libre",""),
 "estimated_possessions":("Posesiones estimadas",""),"offensive_rating":("Puntos por 100 posesiones (estim.)",""),
}
FOOT={
 "totalshots":"shots","shotsongoal":"shots_on_target","shotsontarget":"shots_on_target","totalshotsontarget":"shots_on_target",
 "cornerkicks":"corners","corners":"corners","ballpossession":"possession","possessionpct":"possession","possession":"possession",
 "fouls":"fouls","foulscommitted":"fouls","yellowcards":"yellow_cards","redcards":"red_cards","offsides":"offsides",
 "goalkeepersaves":"saves","saves":"saves","totalpasses":"passes","passes":"passes","passes%":"pass_accuracy",
 "passcompletionpct":"pass_accuracy","passaccuracy":"pass_accuracy","expectedgoals":"xg","xg":"xg",
}
BASKET={
 "totalrebounds":"rebounds","rebounds":"rebounds","assists":"assists","turnovers":"turnovers","totalturnovers":"turnovers",
 "steals":"steals","blocks":"blocks","fieldgoalpct":"field_goal_pct","threepointfieldgoalpct":"three_pct",
 "freethrowpct":"free_throw_pct","offensiverebounds":"off_rebounds","defensiverebounds":"def_rebounds",
 "fieldgoalsattempted":"fg_attempts","freethrowsattempted":"ft_attempts",
}

def init_match_stats(target):
    with db_session(target) as c:
        c.execute("""CREATE TABLE IF NOT EXISTS match_stats (
          event_id BIGINT NOT NULL REFERENCES events(id) ON DELETE CASCADE,side TEXT NOT NULL,metric TEXT NOT NULL,
          value DOUBLE PRECISION NOT NULL, source TEXT NOT NULL, observed_at TEXT NOT NULL,
          PRIMARY KEY(event_id,side,metric))""")
        c.execute("""CREATE TABLE IF NOT EXISTS match_stat_sync (
          event_id BIGINT PRIMARY KEY REFERENCES events(id) ON DELETE CASCADE,attempted_at TEXT NOT NULL,status TEXT NOT NULL)""")
        c.execute("CREATE INDEX IF NOT EXISTS idx_match_stat_sync_attempt ON match_stat_sync(attempted_at)")

def normalized_name(x):return "".join(c for c in str(x or "").lower() if c.isalnum() or c=="%")
def numeric(x,metric):
    if isinstance(x,bool) or x is None:return None
    try:
        v=float(str(x).strip().removesuffix("%"))
    except (ValueError,TypeError):return None
    maxval=100 if METRICS[metric][1]=="%" else 20 if metric=="xg" else 10000
    return v if math.isfinite(v) and 0<=v<=maxval else None

def normalize(event,data):
    sport=event["sport"]; mapping=FOOT if sport=="football" else BASKET
    if event["source"]=="api_football": teams=data if isinstance(data,list) else []
    elif isinstance(data,dict):teams=(data.get("boxscore") or {}).get("teams") or []
    else:teams=[]
    values={}; conflicts=set()
    for t in teams:
        if not isinstance(t,dict):continue
        team=t.get("team") or {}; name=team.get("displayName") or team.get("name")
        # Do not guess side from ordering or an unmatched provider alias.
        side="home" if name==event["home_team"] else "away" if name==event["away_team"] else None
        if not side:continue
        def record(metric,raw):
            if not metric:return
            v=numeric(raw,metric)
            if v is not None:
                k=(side,metric)
                if k in values and values[k]!=v:conflicts.add(k)
                else:values[k]=v
        for r in t.get("statistics") or []:
            if not isinstance(r,dict):continue
            label=normalized_name(r.get("name") or r.get("type") or r.get("label"))
            raw=r.get("displayValue") if r.get("displayValue") is not None else r.get("value")
            record(mapping.get(label),raw)
            # ESPN sometimes exposes made-attempted, not separate attempts.
            if sport=="nba" and label in ("fieldgoalsmadefieldgoalsattempted","freethrowsmadefreethrowsattempted"):
                parts=str(raw).split("-")
                if len(parts)==2:
                    made,attempts=(numeric(p,"fg_attempts") for p in parts)
                    if made is not None and attempts is not None and made<=attempts:
                        record("fg_attempts" if label.startswith("field") else "ft_attempts",attempts)
    for k in conflicts: values.pop(k,None)
    # Only an explicitly calculated approximation, never named observed pace.
    if sport=="nba":
        for side in ("home","away"):
            needed=[values.get((side,k)) for k in ("fg_attempts","ft_attempts","off_rebounds","turnovers")]
            if None not in needed:
                fga,fta,oreb,to=needed;p=fga+.44*fta-oreb+to
                if p>0:
                    values[side,"estimated_possessions"]=p
                    score=event.get(side+"_score")
                    if isinstance(score,(int,float)) and math.isfinite(score) and score>=0:values[side,"offensive_rating"]=100*score/p
    return values

def fetch(event):
    if not str(event.get("external_id") or "").isdigit():raise ValueError("El encuentro no tiene identificador de proveedor válido.")
    if event["source"]=="api_football":return APIFootballProvider().get_fixture_statistics(event["external_id"])
    if event["source"] in ("espn_football","espn_nba"):
        return PublicSportsProvider(timeout=10).event_statistics(event["sport"],event["external_id"],league=event["league"])
    raise ValueError("No hay conexión de estadísticas para esta fuente.")

def sync_event(app,event):
    # Reserve before network I/O, in a short transaction; one attempt per 30 min.
    target=app.config["DATABASE_TARGET"];now=datetime.now(timezone.utc);stamp=now.isoformat()
    with db_session(target) as c:
        c.execute("INSERT INTO match_stat_sync VALUES(?,?,'pending') ON CONFLICT(event_id) DO NOTHING",(event["id"],"1970-01-01T00:00:00+00:00"))
        changed=c.execute("UPDATE match_stat_sync SET attempted_at=?,status='running' WHERE event_id=? AND attempted_at<=?",(stamp,event["id"],(now-timedelta(minutes=30)).isoformat())).rowcount
    if changed!=1:return {"status":"limited","count":0}
    try:
        with app.app_context():values=normalize(event,fetch(event))
        with db_session(target) as c:
            for (side,metric),v in values.items():
                c.execute("INSERT INTO match_stats VALUES(?,?,?,?,?,?) ON CONFLICT(event_id,side,metric) DO UPDATE SET value=excluded.value,source=excluded.source,observed_at=excluded.observed_at WHERE match_stats.observed_at<=excluded.observed_at",(event["id"],side,metric,v,event["source"],stamp))
            c.execute("UPDATE match_stat_sync SET status=? WHERE event_id=? AND attempted_at=?",("ok" if values else "empty",event["id"],stamp))
        return {"status":"ok" if values else "empty","count":len(values)}
    except (ProviderError,ValueError):
        with db_session(target) as c:c.execute("UPDATE match_stat_sync SET status='error' WHERE event_id=? AND attempted_at=?",(event["id"],stamp))
        raise

def batch(app):
    from app.launch import configured_sports
    active=configured_sports(app);now=datetime.now(timezone.utc)
    with db_session(app.config["DATABASE_TARGET"]) as c:
        candidates=[dict(r) for r in c.execute("""SELECT e.* FROM events e LEFT JOIN match_stat_sync s ON s.event_id=e.id
         WHERE e.sport IN ("""+",".join("?" for _ in active)+""") AND e.source IN ('espn_football','espn_nba','api_football')
         AND e.home_score IS NOT NULL AND e.away_score IS NOT NULL AND e.start_time>=?
         AND (s.event_id IS NULL OR (s.status<>'ok' AND s.attempted_at<?))
         ORDER BY e.start_time DESC LIMIT 10""",(*active,(now-timedelta(days=30)).isoformat(),(now-timedelta(hours=6)).isoformat())).fetchall()]
    errors=0;total=0
    from app.professional import state_of
    for e in [x for x in candidates if state_of(x["status"])=="finished"][:2]:
        try:total+=sync_event(app,e)["count"]
        except (ProviderError,ValueError):errors+=1
    return f"{total} estadísticas de equipo · {errors} consultas fallidas"
