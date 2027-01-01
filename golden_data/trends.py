"""Private, source-separated historical trend analysis. No new provider calls.
Missing measurements stay null; historical frequency is not a forecast.
"""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
from statistics import mean, median
from zoneinfo import ZoneInfo

from app.db import db_session, is_postgres
from golden_data.detail_stats import CREDITS as DETAIL_CREDITS, FOOT_LEAGUES
from golden_data.history_window import history_start

BOG = ZoneInfo("America/Bogota")
MAX_ROWS = 1000
FOOT = {"epl":"Premier League","laliga":"La Liga","bundesliga":"Bundesliga",
        "serie-a":"Serie A","ligue-1":"Ligue 1","eredivisie":"Eredivisie",
        "primeira":"Primeira Liga","championship":"Championship"}
SOURCES = {
    "nba-recent": ("NBA · detalle reciente","sportscore","nba","nba"),
    "epl-recent": ("Premier League · detalle reciente","sportscore","football","epl"),
    "laliga-recent": ("La Liga · detalle reciente","sportscore","football","laliga"),
    "nba-history": ("NBA · archivo regular","wiki-nba","nba","nba"),
    "nba-playoffs": ("NBA · playoffs","wiki-nba","nba","nba-playoffs"),
    **{f"{k}-history": (f"{v} · archivo","openfootball-json","football",k) for k,v in FOOT.items()},
    "nfl-history": ("NFL · archivo","nflverse","nfl","nfl"),
    "mlb-history": ("MLB · archivo","retrosheet","mlb","mlb"),
    "nhl-xg": ("NHL · xG y porteros (Puck Nightly)","puck-nightly","nhl","nhl"),
    "nba-dunk": ("NBA · detalle DunkAPI","dunkapi","nba","nba"),
    "nhl-puck": ("NHL · detalle PuckAPI","puckapi","nhl","nhl"),
    **{f"{k}-striker": (f"{FOOT.get(k,k.upper())} · detalle StrikerAPI","strikerapi","football",k) for k in FOOT_LEAGUES},
}
CREDITS = {
    **DETAIL_CREDITS,
    "sportscore":"SportScore · caché temporal (máximo 36 h) · https://sportscore.com/",
    "wiki-nba":"Colaboradores de Wikipedia en inglés · CC BY-SA 4.0 · datos adaptados",
    "openfootball-json":"OpenFootball · CC0 1.0 · datos normalizados",
    "nflverse":"nflverse · Lee Sharpe y nflfastR · CC BY 4.0 · datos normalizados",
    "retrosheet":'The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".',
}
NBA_METRICS = {"pts":"Puntos","reb":"Rebotes","ast":"Asistencias","tpm":"Triples anotados",
    "pra":"Puntos + rebotes + asistencias","pr":"Puntos + rebotes","pa":"Puntos + asistencias",
    "ra":"Rebotes + asistencias","stl":"Robos","blk":"Tapones","to":"Pérdidas",
    "oreb":"Rebotes ofensivos","dreb":"Rebotes defensivos","fgm":"Tiros de campo anotados",
    "fga":"Tiros de campo intentados","tpa":"Triples intentados","2pm":"Dobles anotados",
    "2pa":"Dobles intentados","ftm":"Libres anotados","fta":"Libres intentados","pf":"Faltas"}
FOOT_METRICS = {"corners":"Córners","shots":"Remates totales","on_target":"Remates a puerta",
    "off_target":"Remates fuera","yellow":"Amarillas","red":"Rojas","fouls":"Faltas","saves":"Paradas"}
FOOT_FIELDS = dict(zip(FOOT_METRICS,["Córners","Remates totales","Remates a puerta","Remates fuera",
    "Amarillas","Rojas","Faltas","Paradas"]))
NFL_METRICS = {"passing_yards":"Yardas de pase","passing_tds":"TD de pase",
    "completions":"Pases completos","attempts":"Intentos de pase","passing_interceptions":"Intercepciones lanzadas",
    "rushing_yards":"Yardas de carrera","carries":"Acarreos","rushing_tds":"TD de carrera",
    "receiving_yards":"Yardas de recepción","receptions":"Recepciones","targets":"Targets",
    "receiving_tds":"TD de recepción","rush_rec":"Yardas carrera + recepción",
    "def_tackles_solo":"Tacleos individuales","def_sacks":"Capturas","def_interceptions":"Intercepciones defensivas"}
MLB_METRICS = {"hits":"Hits","home_runs":"Jonrones","rbi":"Carreras impulsadas","strikeouts":"Ponches",
    "walks":"Bases por bolas","stolen_bases":"Bases robadas","errors":"Errores"}
# Retrosheet individual counting metrics use separate batting/pitching keys so a
# zero in one role can never substitute for an unobserved stat in the other.
MLB_PLAYER_METRICS = {
    "b_h":"Hits (bateo)","b_hr":"Jonrones","b_rbi":"Carreras impulsadas","b_r":"Carreras anotadas",
    "b_pa":"Apariciones al plato","b_ab":"Turnos al bate","b_d":"Dobles","b_t":"Triples",
    "b_w":"Bases por bolas recibidas","b_k":"Ponches sufridos","b_sb":"Bases robadas",
    "b_tb":"Bases totales","b_hrr":"Hits + carreras + impulsadas",
    "p_k":"Ponches de lanzamiento","p_ipouts":"Outs registrados por lanzador",
    "p_bfp":"Bateadores enfrentados","p_h":"Hits permitidos","p_hr":"Jonrones permitidos",
    "p_r":"Carreras permitidas","p_er":"Carreras limpias permitidas","p_w":"Bases por bolas concedidas",
}
NHL_METRICS = {"goals":"Goles","ast":"Asistencias","pts":"Puntos","shots":"Tiros a puerta",
    "hits":"Golpes","blocks":"Bloqueos","pim":"Minutos de penalización","saves":"Paradas",
    "shots_against":"Tiros recibidos","goals_against":"Goles recibidos"}
GOALIE_METRICS = {"gsax":"Goles salvados sobre esperado (GSAx)","xga":"Goles esperados en contra (xGA)",
    "gsax_5v5":"GSAx 5 contra 5","xga_5v5":"xGA 5 contra 5",
    "high_danger_gsax":"GSAx alto peligro","high_danger_xga":"xGA alto peligro"}
DETAIL_SOURCES = set(DETAIL_CREDITS)
PERIODS = {"game":"Partido completo (incluye prórroga si existe)","q1":"1.er cuarto","q2":"2.º cuarto",
           "q3":"3.er cuarto","q4":"4.º cuarto","h1":"1.ª mitad","h2":"2.ª mitad"}

def cutoff(today):
    return history_start(today, "football")
def date_local(now):
    return now.astimezone(BOG).date()
def iso(value):
    d=datetime.fromisoformat(value.replace("Z","+00:00"))
    if d.tzinfo is None: raise ValueError("Fecha sin zona horaria")
    return d.astimezone(timezone.utc)
def num(x):
    return x if type(x) in (int,float) and math.isfinite(x) and abs(x) <= 100000 else None
def total(values):
    return sum(values) if values and all(num(x) is not None for x in values) else None
def val(obj,key):
    if not isinstance(obj,dict): return None
    sums={"pra":("pts","reb","ast"),"pr":("pts","reb"),"pa":("pts","ast"),"ra":("reb","ast"),
          "rush_rec":("rushing_yards","receiving_yards")}
    if key in sums: return total([num(obj.get(x)) for x in sums[key]])
    if key=="b_tb":
        h,d,t,hr=(num(obj.get(x)) for x in ("b_h","b_d","b_t","b_hr"))
        if all(x is not None and x>=0 and x==int(x) for x in (h,d,t,hr)) and d+t+hr<=h:
            return h+d+2*t+3*hr
        return None
    if key=="b_hrr":
        values=[num(obj.get(x)) for x in ("b_h","b_r","b_rbi")]
        return sum(values) if all(x is not None and x>=0 and x==int(x) for x in values) else None
    if key in ("2pm","2pa"):
        a,b=(("fgm","tpm") if key=="2pm" else ("fga","tpa"))
        x,y=num(obj.get(a)),num(obj.get(b))
        return x-y if x is not None and y is not None and x>=y else None
    return num(obj.get(key))
def player_key(p):
    # Scope-local identity, never merge two teams with the same display name.
    return hashlib.sha256(json.dumps([p["team_key"],p["name"].casefold()],ensure_ascii=False).encode()).hexdigest()[:24]
def cache_for(target,scope,now):
    _,source,_,league=SOURCES[scope]
    if source!="sportscore": return None
    name=f"gd-supplemental-v1-sportscore-{league}-data"
    with db_session(target) as db:
        row=db.execute("SELECT updated,data FROM model_cache WHERE name=?",(name,)).fetchone()
    if not row: return None
    at=iso(row["updated"])
    if not timedelta(0)<=now-at<timedelta(hours=36): return None
    data=json.loads(row["data"])
    return dict(games=data.get("games",[]),captured=row["updated"],partial=bool(data.get("partial",True)))

def credit_for(src,mode):
    if src=="retrosheet" and mode=="player":
        from golden_data.mlb_players import NOTICE
        return NOTICE+" · https://www.retrosheet.org/downloads/csvdownloads.html"
    return CREDITS[src]

def options():
    return [{"id":k,"label":v[0],"sport":v[2],"source":v[1]} for k,v in SOURCES.items()]

def metrics(scope,mode):
    _,src,sport,_=SOURCES[scope]
    if src=="puck-nightly":
        return GOALIE_METRICS if mode=="player" else {"xg":"Goles esperados (xG de Puck Nightly)"}
    if mode=="player":
        if src=="dunkapi": return {**NBA_METRICS,"minutes":"Minutos"}
        if src=="strikerapi": return {"goals":"Goles","ast":"Asistencias","shots":"Remates","on_target":"Remates a puerta","xg":"xG","xa":"xA","minutes":"Minutos","yellow":"Amarillas","red":"Rojas","saves":"Paradas"}
        if src=="puckapi": return NHL_METRICS
        if src=="sportscore" and sport=="nba": return {**NBA_METRICS,"minutes":"Minutos"}
        if src=="nflverse": return NFL_METRICS
        if src=="retrosheet": return MLB_PLAYER_METRICS
        return {}
    if mode not in ("team","match","against"): raise ValueError("Vista desconocida")
    label={"nba":"Puntos","football":"Goles","nfl":"Puntos","mlb":"Carreras","nhl":"Goles"}[sport]
    result={"score":label}
    if mode=="team": result.update(margin="Margen (a favor − en contra)",win="Victoria (1 = sí)")
    if mode=="match" and sport=="football": result["btts"]="Ambos marcan (1 = sí)"
    if src=="sportscore": result.update(NBA_METRICS if sport=="nba" else FOOT_METRICS)
    if src=="retrosheet": result.update(MLB_METRICS)
    if src=="dunkapi": result.update(NBA_METRICS)
    if src=="strikerapi": result.update({**{k:v for k,v in FOOT_METRICS.items() if k!="off_target"},"xg":"Goles esperados","blocked_shots":"Remates bloqueados"})
    if src=="puckapi": result.update({k:v for k,v in NHL_METRICS.items() if k not in ("pts","goals_against","shots_against")})
    return result

def detail_capture_status(target,source,league):
    """Last attempted UTC cycle, not a claim that source coverage is complete.

    Keep the optional status lookup separate from the catalog transaction:
    an unavailable run ledger must not hide previously saved detail records.
    """
    try:
        with db_session(target) as db:
            row=db.execute("""SELECT state,cycle,observed_at FROM golden_detail_runs
                WHERE source=? AND competition=? ORDER BY cycle DESC LIMIT 1""",
                (source,league)).fetchone()
        if not row: return {"state":"not-recorded"}
        state=row["state"]
        if state not in ("started","complete","unchanged","partial","failed"):
            return {"state":"unavailable"}
        cycle=datetime.strptime(row["cycle"],"%Y-%m-%d").date().isoformat()
        if cycle!=row["cycle"]: return {"state":"unavailable"}
        observed=iso(row["observed_at"])
        if observed.date().isoformat()!=cycle: return {"state":"unavailable"}
        return {"state":state,"cycle":cycle,"observed_at":observed.isoformat()}
    except Exception:
        # Never return SQL errors, DSNs, provider response bodies or raw data.
        return {"state":"unavailable"}

def catalog(target,scope,mode,now,cache=None):
    _,src,sport,league=SOURCES[scope]
    available=metrics(scope,mode)
    lo=history_start(date_local(now),sport).isoformat()
    today=date_local(now).isoformat()
    items={}; teams={}; seasons=set(); events=[]
    captured=None; partial=False; capture_run=None; archive_state=None
    if src=="sportscore":
        cache=cache if cache is not None else cache_for(target,scope,now)
        if cache:
            captured=cache["captured"]; partial=cache["partial"]
            for g in cache["games"]:
                start=iso(g["start"])
                day=start.astimezone(BOG).date()
                if g["status"]=="finished" and day.isoformat()<lo:
                    continue
                for side in ("home","away"):
                    teams[g[side+"_key"]]=g[side]
                if g["status"]=="finished" and start<now:
                    day=start.astimezone(BOG).date()
                    seasons.add(f"{day.year if day.month>=7 else day.year-1}-{str(day.year+1 if day.month>=7 else day.year)[-2:]}")
                    for p in g.get("box",{}).get("players",[]):
                        items[player_key(p)]=p["name"]+" · "+p["team"]
                elif g["status"]=="upcoming" and now<start<=now+timedelta(days=2):
                    events.append({k:g[k] for k in ("home","away","home_key","away_key","start")})
        else: partial=True
    elif src in DETAIL_SOURCES:
        partial=True
        capture_run=detail_capture_status(target,src,league)
        with db_session(target) as db:
            rows=db.execute("""SELECT team,season,MAX(observed_at) AS observed_at FROM (
                SELECT home_team AS team,season,observed_at FROM golden_detail_games
                WHERE source=? AND competition=? AND game_date BETWEEN ? AND ?
                UNION ALL SELECT away_team AS team,season,observed_at FROM golden_detail_games
                WHERE source=? AND competition=? AND game_date BETWEEN ? AND ?
                ) AS teams GROUP BY team,season""",
                (src,league,lo,today,src,league,lo,today)).fetchall()
            if rows: captured=max(r["observed_at"] for r in rows)
            if mode=="player":
                for row in db.execute("""SELECT p.player_id,max(p.player_name) AS name FROM golden_detail_players p
                    JOIN golden_detail_games g ON g.source=p.source AND g.competition=p.competition AND g.external_id=p.external_id
                    WHERE g.source=? AND g.competition=? AND g.game_date BETWEEN ? AND ?
                    GROUP BY p.player_id ORDER BY name LIMIT 5000""",(src,league,lo,today)).fetchall():
                    items[row["player_id"]]=row["name"]
            for row in rows:
                teams[row["team"]]=row["team"];seasons.add(str(row["season"]))
    else:
        with db_session(target) as db:
            if src in ("wiki-nba","openfootball-json"):
                rows=db.execute("""SELECT DISTINCT home_team AS team, season FROM golden_reference_finals
                 WHERE source=? AND competition=? AND game_date BETWEEN ? AND ?
                 UNION SELECT DISTINCT away_team AS team, season FROM golden_reference_finals
                 WHERE source=? AND competition=? AND game_date BETWEEN ? AND ?""",(src,league,lo,today,src,league,lo,today)).fetchall()
            else:
                rows=db.execute("""SELECT DISTINCT home_team AS team, season FROM golden_open_games
                 WHERE source=? AND sport=? AND game_date BETWEEN ? AND ?
                 UNION SELECT DISTINCT away_team AS team, season FROM golden_open_games
                 WHERE source=? AND sport=? AND game_date BETWEEN ? AND ?""",(src,sport,lo,today,src,sport,lo,today)).fetchall()
                if mode=="player" and available and src!="retrosheet":
                    for row in db.execute("""SELECT p.player_id, max(p.player_name) AS name
                       FROM golden_open_player_games p JOIN golden_open_games g
                       ON g.source=p.source AND g.external_id=p.external_id
                       WHERE g.source=? AND g.sport=? AND g.game_date BETWEEN ? AND ?
                       GROUP BY p.player_id ORDER BY name LIMIT 5000""",(src,sport,lo,today)).fetchall():
                        items[row["player_id"]]=row["name"]
            for row in rows:
                teams[row["team"]]=row["team"];seasons.add(str(row["season"]))
    if src=="retrosheet" and mode=="player":
        partial=True
        seasons=set()
        # This is deliberately a separate transaction: an unprovisioned archive
        # or a restricted reader must not break team or other-sport catalogs.
        try:
            with db_session(target) as db:
                for row in db.execute("""SELECT p.player_id,MAX(p.player_name) AS name
                    FROM golden_mlb_player_games p JOIN golden_open_games g
                    ON g.source=p.source AND g.external_id=p.external_id
                    WHERE g.source=? AND g.sport=? AND g.game_date BETWEEN ? AND ?
                    GROUP BY p.player_id ORDER BY name LIMIT 5000""",(src,sport,lo,today)).fetchall():
                    items[row["player_id"]]=row["name"]
                captures=db.execute("""SELECT g.season,MAX(p.observed_at) AS observed_at
                    FROM golden_mlb_player_games p JOIN golden_open_games g
                    ON g.source=p.source AND g.external_id=p.external_id
                    WHERE g.source=? AND g.sport=? AND g.game_date BETWEEN ? AND ?
                    GROUP BY g.season""",(src,sport,lo,today)).fetchall()
                seasons={str(r["season"]) for r in captures}
                captured=max((r["observed_at"] for r in captures),default=None)
            archive_state="available" if items else "empty"
        except Exception:
            items={}; seasons=set(); captured=None; archive_state="unavailable"
    if mode!="player": items=teams
    return {"entities":[{"id":k,"label":v} for k,v in sorted(items.items(),key=lambda x:(x[1].casefold(),x[0]))],
            "opponents":[{"id":k,"label":v} for k,v in sorted(teams.items(),key=lambda x:x[1].casefold())],
            "seasons":sorted(seasons,reverse=True),"metrics":available,
            "periods":(PERIODS if (src=="sportscore" and sport=="nba" and mode!="player") else
                {"game":PERIODS["game"],"h1":PERIODS["h1"]} if src=="openfootball-json" and mode!="player" else {"game":PERIODS["game"]}),
            "events":sorted(events,key=lambda g:g["start"])[:30],"captured":captured,"partial":partial,
            "credit":credit_for(src,mode),"scope":scope,"capture_run":capture_run,"archive_state":archive_state}

def score_pair(game,period):
    if period=="game": return game.get("score",[None,None])
    if "_half" in game:
        return game["_half"] if period=="h1" else [None,None]
    periods=game.get("box",{}).get("periods",[])
    wanted={"h1":("Q1","Q2"),"h2":("Q3","Q4")}.get(period,(period.upper(),))
    result=[]
    for side in ("home","away"):
        values=[]
        for label in wanted:
            rows=[p for p in periods if p.get("label")==label]
            values.append(num(rows[0].get(side)) if len(rows)==1 else None)
        result.append(total(values))
    return result

def metric_pair(game,metric,period,sport):
    if metric in ("score","margin","win","btts"): return score_pair(game,period)
    if period!="game": return [None,None]
    if game.get("_detail"):
        return [val(game.get("metrics",{}).get(side,{}),metric) for side in ("home","away")]
    if sport=="nba":
        result=[]
        for side in ("home","away"):
            players=[p for p in game.get("box",{}).get("players",[]) if p["team_key"]==game[side+"_key"]]
            result.append(total([val(p,metric) for p in players]) if len(players)>=5 else None)
        return result
    if sport=="football":
        return game.get("football",{}).get("metrics",{}).get(FOOT_FIELDS.get(metric),[None,None])
    if sport=="mlb":
        return [val(game.get("metrics",{}).get(side,{}),metric) for side in ("home","away")]
    return [None,None]

def base_rows(target,scope,mode,entity,now,cache=None,calendar_cache=None):
    _,src,sport,league=SOURCES[scope]
    lo=history_start(date_local(now),sport).isoformat(); today=date_local(now).isoformat()
    if src=="sportscore":
        cache=cache if cache is not None else cache_for(target,scope,now)
        if not cache: return []
        if calendar_cache is not None:
            calendar_cache["games"]=cache["games"]
        out=[]
        for game in cache["games"]:
            start=iso(game["start"])
            if game["status"]!="finished" or start>=now: continue
            d=start.astimezone(BOG).date()
            if d.isoformat()<lo: continue
            year=d.year if d.month>=7 else d.year-1
            item={**game,"day":d.isoformat(),"season":f"{year}-{str(year+1)[-2:]}"}
            if mode=="player":
                for p in game.get("box",{}).get("players",[]):
                    if player_key(p)==entity:
                        out.append((item,p["team_key"],p))
            elif entity in (game["home_key"],game["away_key"]):
                out.append((item,entity,None))
        return out
    with db_session(target) as db:
        if src in DETAIL_SOURCES:
            fields="g.external_id,g.season,g.game_date,g.home_team,g.away_team,g.home_score,g.away_score,g.metrics"
            if mode=="player":
                rows=db.execute(f"""SELECT {fields},p.team,p.metrics AS player_metrics
                    FROM golden_detail_players p JOIN golden_detail_games g
                    ON g.source=p.source AND g.competition=p.competition AND g.external_id=p.external_id
                    WHERE g.source=? AND g.competition=? AND p.player_id=? AND g.game_date BETWEEN ? AND ?
                    ORDER BY g.game_date DESC""",(src,league,entity,lo,today)).fetchall()
            else:
                rows=db.execute(f"""SELECT {fields} FROM golden_detail_games g
                    WHERE g.source=? AND g.competition=? AND g.game_date BETWEEN ? AND ?
                    AND (g.home_team=? OR g.away_team=?) ORDER BY g.game_date DESC""",
                    (src,league,lo,today,entity,entity)).fetchall()
        elif src in ("openfootball-json","wiki-nba"):
            rows=db.execute("""SELECT season,game_date,home_team,away_team,home_score,away_score,
                 home_half,away_half FROM golden_reference_finals WHERE source=? AND competition=?
                 AND game_date BETWEEN ? AND ? AND (home_team=? OR away_team=?) ORDER BY game_date DESC""",
                 (src,league,lo,today,entity,entity)).fetchall()
        elif mode=="player":
            # Fixed allowlist, never interpolate a caller-supplied identifier.
            table="golden_mlb_player_games" if src=="retrosheet" else "golden_open_player_games"
            rows=db.execute(f"""SELECT g.season,g.game_date,g.home_team,g.away_team,g.home_score,g.away_score,
                 g.external_id,p.team,p.metrics AS player_metrics FROM {table} p
                 JOIN golden_open_games g ON g.source=p.source AND g.external_id=p.external_id
                 WHERE g.source=? AND g.sport=? AND p.player_id=? AND g.game_date BETWEEN ? AND ? ORDER BY g.game_date DESC""",
                 (src,sport,entity,lo,today)).fetchall()
        else:
            rows=db.execute("""SELECT season,game_date,home_team,away_team,home_score,away_score,
                 external_id,metrics FROM golden_open_games WHERE source=? AND sport=? AND game_date BETWEEN ? AND ?
                 AND (home_team=? OR away_team=?) ORDER BY game_date DESC""",
                 (src,sport,lo,today,entity,entity)).fetchall()
    out=[]
    for row in rows:
        r=dict(row)
        day=r["game_date"]
        game={"id":r.get("external_id") or "|".join((day,r["home_team"],r["away_team"])),
              "day":day,"season":str(r["season"]),"home":r["home_team"],"away":r["away_team"],
              "home_key":r["home_team"],"away_key":r["away_team"],
              "score":[r["home_score"],r["away_score"]]}
        if src in DETAIL_SOURCES: game["_detail"]=True
        if "home_half" in r: game["_half"]=[r["home_half"],r["away_half"]]
        if "metrics" in r: game["metrics"]=json.loads(r["metrics"])
        out.append((game,r["team"] if mode=="player" else entity,
                    json.loads(r["player_metrics"]) if mode=="player" else None))
    return out

def shooting_context(player):
    """Return only valid integer makes/attempts; never replace absent values with zero."""
    def pair(made, attempted):
        m,a=val(player,made),val(player,attempted)
        if m is None or a is None or not (0 <= m <= a and m == int(m) and a == int(a)):
            return None
        return [m,a]
    field=pair("fgm","fga")
    three=pair("tpm","tpa")
    free=pair("ftm","fta")
    two=None
    if field and three and three[0]<=field[0] and three[1]<=field[1]:
        m,a=field[0]-three[0],field[1]-three[1]
        if 0<=m<=a: two=[m,a]
    return {"field":field,"two":two,"three":three,"free":free}


def shot_mix(rows):
    """Comparable per-game shot composition on complete, reconciled box scores."""
    valid=[]
    for row in rows:
        shots=row.get("shooting")
        pts=row.get("points")
        if not shots or pts is None or not all(shots.get(k) for k in ("two","three","free")):
            continue
        if sum(shots[k][0]*factor for k,factor in (("two",2),("three",3),("free",1)))!=pts:
            continue
        valid.append(shots)
    pieces=[]
    for key,factor in (("two",2),("three",3),("free",1)):
        made=sum(r[key][0] for r in valid)
        attempted=sum(r[key][1] for r in valid)
        pieces.append({"kind":key,"points":made*factor/len(valid) if valid else None,
                       "attempts":attempted/len(valid) if valid else None,
                       "accuracy":made/attempted if attempted else None})
    return {"games":len(rows),"complete":len(valid),"parts":pieces}


def result_rows(raw,metric,period,mode,sport):
    result=[]
    for game,team,p in raw:
        side=0 if game["home_key"]==team else 1
        opp="away" if side==0 else "home"
        parts=None
        shooting=None; points=None
        if mode=="player":
            value=val(p,metric); minutes=val(p,"minutes")
            if sport=="nba":
                shooting=shooting_context(p); points=val(p,"pts")
        else:
            pair=metric_pair(game,metric,period,sport)
            a,b=map(num,pair)
            x,y=(a,b) if side==0 else (b,a)
            if metric=="margin": value=x-y if x is not None and y is not None else None
            elif metric=="win": value=int(x>y) if x is not None and y is not None else None
            elif metric=="btts": value=int(x>0 and y>0) if x is not None and y is not None else None
            elif mode=="match":
                value=total([x,y]);parts=[x,y] if value is not None else None
            elif mode=="against": value=y
            else: value=x
            minutes=None
        result.append({"id":game["id"],"day":game["day"],"season":game["season"],
            "opponent":game[opp],"opponent_id":game[opp+"_key"],"venue":"home" if side==0 else "away",
            "value":value,"parts":parts,"minutes":minutes,"score":game["score"],
             "team":game["home"] if side==0 else game["away"],"shooting":shooting,"points":points})
    # Deterministic, native game IDs preserve MLB doubleheaders.
    return sorted(result,key=lambda r:(r["day"],r["id"]),reverse=True)

def consecutive(rows,line,direction):
    """Newest-to-oldest observed sequence; null/tie/miss break a hit streak."""
    current=longest=run=0
    open_run=True
    for row in rows:
        v=num(row["value"])
        hit=v is not None and (v>line if direction=="over" else v<line)
        if hit:
            run+=1
            longest=max(longest,run)
            if open_run: current+=1
        else:
            run=0; open_run=False
    return {"current":current,"longest":longest}


def summary(rows,line,direction):
    values=[r["value"] for r in rows if num(r["value"]) is not None]
    push=sum(v==line for v in values)
    hits=sum(v>line if direction=="over" else v<line for v in values)
    n=len(values)-push
    rate=hits/n if n else None
    # Wilson interval describes the observed proportion, not predictive confidence.
    interval=None
    if n:
        z=1.959963984540054
        center=(rate+z*z/(2*n))/(1+z*z/n)
        radius=z*math.sqrt(rate*(1-rate)/n+z*z/(4*n*n))/(1+z*z/n)
        interval=[max(0,center-radius),min(1,center+radius)]
    return {"games":len(rows),"observed":len(values),"missing":len(rows)-len(values),
            "hits":hits,"misses":n-hits,"pushes":push,"resolved":n,"rate":rate,
            "mean":mean(values) if values else None,"median":median(values) if values else None,
            "min":min(values) if values else None,"max":max(values) if values else None,
            "interval":interval,"streak":consecutive(rows,line,direction),
            "minutes":mean([r["minutes"] for r in rows if r["minutes"] is not None]) if any(r["minutes"] is not None for r in rows) else None}

def analyze(target,scope,mode,entity,metric,period,window,venue,opponent,season,line,direction,now):
    if scope not in SOURCES or mode not in ("team","player","match","against"): raise ValueError("Fuente o vista inválida")
    if not entity or len(entity)>160 or len(opponent)>160 or len(season)>16: raise ValueError("Selección inválida")
    if metric not in metrics(scope,mode): raise ValueError("Métrica sin cobertura")
    if direction not in ("over","under") or not math.isfinite(line) or abs(line)>10000: raise ValueError("Línea inválida")
    if window not in ("5","10","20","all","h2h") or venue not in ("all","home","away"): raise ValueError("Filtro inválido")
    if window=="h2h" and not opponent: raise ValueError("Selecciona un rival para H2H")
    src=SOURCES[scope][1]; sport=SOURCES[scope][2]
    is_nba=src=="sportscore" and sport=="nba" and mode!="player"
    if period!="game" and not (metric in ("score","margin","win","btts") and (is_nba and period in PERIODS or src=="openfootball-json" and mode!="player" and period=="h1")):
        raise ValueError("No hay estadística de esa métrica por período")
    cache=cache_for(target,scope,now) if src=="sportscore" else None
    if src=="retrosheet" and mode=="player":
        try:
            raw=base_rows(target,scope,mode,entity,now,cache)
        except Exception:
            raise ValueError("Archivo individual MLB no disponible") from None
    else:
        raw=base_rows(target,scope,mode,entity,now,cache)
    rows=result_rows(raw,metric,period,mode,sport)
    eligible=[r for r in rows if (venue=="all" or r["venue"]==venue) and (not season or r["season"]==season)]
    h2h=[r for r in eligible if opponent and r["opponent_id"]==opponent]
    filtered=h2h if window=="h2h" or opponent else eligible
    visible=filtered[:{"5":5,"10":10,"20":20,"all":MAX_ROWS,"h2h":MAX_ROWS}[window]]
    # Compare the chosen window with the chosen (or most recent observed) season.
    # Source stays identical; the season benchmark intentionally has no venue/rival filter.
    shooting=None
    if sport=="nba" and mode=="player":
        baseline_season=season or (visible[0]["season"] if visible else None)
        season_rows=[r for r in rows if r["season"]==baseline_season]
        shooting={"window":shot_mix(visible),"season":shot_mix(season_rows),"season_id":baseline_season}
    return {"summary":summary(visible,line,direction),"shooting":shooting,"windows":{str(n):summary(filtered[:n],line,direction) for n in (5,10,20)},
            "h2h":summary(h2h[:MAX_ROWS],line,direction) if opponent else None,"rows":visible,
            "truncated":len(filtered)>MAX_ROWS and window in ("all","h2h"),"credit":credit_for(src,mode),
            "captured":cache["captured"] if cache else None,"partial":cache["partial"] if cache else src=="sportscore" or src in DETAIL_SOURCES or (src=="retrosheet" and mode=="player")}

# Current normalized provider observations are deliberately a separate board.
def current_props(target,now,fixture=None):
    # Fixture filtering is exact: no same-name guesses or cross-event prices.
    expected=None
    if fixture is not None:
        if (not isinstance(fixture,(tuple,list)) or len(fixture)!=3
                or any(not isinstance(v,str) or not v or len(v)>120 for v in fixture)):
            raise ValueError("Partido de cuotas inválido")
        home,away,kickoff=fixture
        if home==away:
            raise ValueError("Partido de cuotas inválido")
        expected=(home,away,iso(kickoff))
    where=" AND home_team=? AND away_team=?" if expected else ""
    pair=expected[:2] if expected else ()
    low=(now-timedelta(hours=12)).isoformat()
    with db_session(target) as db:
        if is_postgres(target):
            # The service role can only read this narrow time-limited projection.
            rows=db.execute("""SELECT event_id,observed_at,start_time,home_team,away_team,metric,player,line,
                oldest,book_count,over_price,under_price FROM golden_trends_current_props_v1
                WHERE observed_at>=? AND start_time>?"""+where+" ORDER BY observed_at DESC LIMIT 500",(low,now.isoformat(),*pair)).fetchall()
        else:
            rows=db.execute("""SELECT event_id,observed_at,start_time,home_team,away_team,metric,player,line,payload
                FROM golden_player_prop_observations WHERE source=? AND observed_at>=? AND start_time>?
                """+where+" ORDER BY observed_at DESC LIMIT 500",("the-odds-api",low,now.isoformat(),*pair)).fetchall()
    result=[]; seen=set()
    for r in rows:
        try:
            data=json.loads(r["payload"]) if "payload" in r.keys() else dict(r)
            seen_key=(r["event_id"],r["metric"],r["player"],r["line"])
            observed,oldest,start=map(iso,[r["observed_at"],data["oldest"],r["start_time"]])
            if expected and (r["home_team"],r["away_team"],start)!=expected: continue
            if seen_key in seen or not (oldest<=observed<=now<start<=now+timedelta(days=2)) or now-oldest>timedelta(hours=12): continue
            if data["metric"]!=r["metric"] or data["player"]!=r["player"] or data["line"]!=r["line"] or data["book_count"]<2: continue
            over,under=map(num,[data["over_price"],data["under_price"]])
            if over is None or under is None or min(over,under)<=1: continue
            seen.add(seen_key)
            result.append({k:r[k] for k in ("start_time","home_team","away_team","metric","player","line","observed_at")} |
                          {"over":over,"under":under,"book_count":data["book_count"],"oldest":data["oldest"]})
        except (TypeError,ValueError,KeyError,AttributeError): continue
    return result[:200 if expected else 60]

BOARD_PATTERNS={"4/5":(5,4),"8/10":(10,8),"18/20":(20,18)}

def board_window_checks(history,line,direction):
    """Fixed windows: never treat a missing or unobserved game as a hit."""
    checks=[]
    for window,minimum in BOARD_PATTERNS.values():
        rows=history[:window]
        stat=summary(rows,line,direction)
        complete=stat["games"]==window and stat["observed"]==window
        checks.append({"window":window,"threshold":minimum,"hits":stat["hits"],
                       "observed":stat["observed"],"games":stat["games"],
                       "complete":complete,"qualified":complete and stat["hits"]>=minimum,
                       "values":[r["value"] for r in reversed(rows)]})
    return checks


def board_sample(history,line,direction,pattern):
    """Longest qualifying complete sample; ties count as known non-hits."""
    if pattern in ("all","3","5"):
        rows=history[:5]
        stat=summary(rows,line,direction)
        if pattern!="all" and (stat["streak"]["current"]<int(pattern) or
                                (pattern=="5" and stat["observed"]!=5)):
            return None
        return rows,stat,[]
    requested=BOARD_PATTERNS.items() if pattern=="qualified" else [(pattern,BOARD_PATTERNS[pattern])]
    qualified=[]
    for key,(window,minimum) in requested:
        rows=history[:window]
        stat=summary(rows,line,direction)
        # Use exactly the most recent N records, including nulls.
        if stat["games"]==window and stat["observed"]==window and stat["hits"]>=minimum:
            qualified.append((window,rows,stat,{"window":window,"hits":stat["hits"],"threshold":minimum}))
    if not qualified:
        return None
    _,rows,stat,_=max(qualified,key=lambda x:x[0])
    return rows,stat,[x[3] for x in qualified]

def nba_verified_board_history(history,team_games,entity,team):
    """Align appearances to known team fixtures, preserving unverified gaps.

    A missing box or missing player cannot prove non-participation. Only the
    provider's explicit zero-minute entry can be skipped. A conflict is unknown.
    This is scoped to the captured calendar, not proof of full league coverage.
    """
    recorded=defaultdict(list)
    for game,_,player in history:
        recorded[game["id"]].append(player)
    aligned=[]
    for game in team_games:
        matches=recorded.get(game["id"],[])
        zeros=game.get("box",{}).get("zero_minutes",[])
        confirmed_zero=any(player_key(p)==entity for p in zeros
                           if isinstance(p,dict) and "team_key" in p and "name" in p)
        if not matches and confirmed_zero:
            continue
        player=matches[0] if len(matches)==1 and not confirmed_zero else None
        aligned.append((game,team,player))
    return aligned


def day_board(target,scope,mode,metric,period,line,direction,now,day_offset=0,venue="all",season="",pattern="all"):
    """Descriptive board for today/tomorrow; filter before the card limit.
    Same user-entered threshold for all cards, not a prediction or lineup.
    """
    if scope not in SOURCES or mode not in ("team","player","match","against") or metric not in metrics(scope,mode):
        raise ValueError("Vista o métrica inválida")
    if not math.isfinite(line) or abs(line)>10000 or direction not in ("over","under"):
        raise ValueError("Línea inválida")
    if day_offset not in (0,1) or venue not in ("all","home","away") or len(season)>16 or pattern not in ("all","3","5","qualified",*BOARD_PATTERNS):
        raise ValueError("Filtro de jornada inválido")
    # An old bookmark or direct API request must not bypass the player's
    # qualification floor. Team/match/rival boards retain their own filters.
    if mode=="player" and pattern in ("all","3","5"):
        pattern="qualified"
    _,src,sport,_=SOURCES[scope]
    today=date_local(now)+timedelta(days=day_offset)
    if src!="sportscore": return {"day":today.isoformat(),"cards":[],"total":0,"reason":"El archivo no contiene calendario futuro verificado."}
    if period!="game" and not (sport=="nba" and mode!="player" and metric in ("score","margin","win") and period in PERIODS):
        raise ValueError("Período sin cobertura")
    cache=cache_for(target,scope,now)
    if not cache: return {"day":today.isoformat(),"cards":[],"total":0,"reason":"No hay una captura vigente."}
    upcoming={}; histories=defaultdict(list); names={}; team_games=defaultdict(list)
    for game in cache["games"]:
        start=iso(game["start"]); day=start.astimezone(BOG).date()
        if game["status"]=="upcoming" and now<start and day==today:
            for side in ("home","away"):
                if mode=="match" and side=="away": continue
                team=game[side+"_key"]
                upcoming[team]=game if team not in upcoming else None
        elif game["status"]=="finished" and start<now and day>=history_start(date_local(now),sport):
            year=day.year if day.month>=7 else day.year-1
            item={**game,"day":day.isoformat(),"season":f"{year}-{str(year+1)[-2:]}"}
            if mode=="player":
                if sport=="nba":
                    for side in ("home","away"):
                        team_games[game[side+"_key"]].append(item)
                for player in game.get("box",{}).get("players",[]):
                    ident=player_key(player); names[ident]=(player["name"],player["team_key"])
                    histories[ident].append((item,player["team_key"],player))
            else:
                for side in ("home","away"):
                    ident=game[side+"_key"]; names[ident]=(game[side],ident)
                    histories[ident].append((item,ident,None))
    cards=[]; comparable=0; unverified=0
    for ident,(name,team) in names.items():
        fixture=upcoming.get(team)
        if not fixture: continue
        raw=histories[ident]
        if mode=="player" and sport=="nba":
            raw=nba_verified_board_history(raw,team_games[team],ident,team)
        history=result_rows(raw,metric,period,mode,sport)
        eligible=[r for r in history if (venue=="all" or r["venue"]==venue) and (not season or r["season"]==season)]
        if not any(r["value"] is not None for r in eligible[:20]): continue
        comparable+=1
        if mode=="player" and sport=="nba" and (len(eligible)<20 or any(r["value"] is None for r in eligible[:20])):
            unverified+=1
        sample=board_sample(eligible,line,direction,pattern)
        if sample is None: continue
        rows,stat,qualifications=sample
        if not stat["observed"]: continue
        opp="away" if team==fixture["home_key"] else "home"
        if mode=="match": name=fixture["home"]+" — "+fixture["away"]
        cards.append({"entity":ident,"label":name,"opponent":fixture[opp],"opponent_id":fixture[opp+"_key"],"start":fixture["start"],
                      "home":fixture["home"],"away":fixture["away"],"fixture_key":fixture.get("id") or fixture["start"]+"|"+fixture["home_key"],
                      "team":fixture["home"] if team==fixture["home_key"] else fixture["away"],
                     "summary":stat,"window":len(rows) if pattern=="qualified" else BOARD_PATTERNS.get(pattern,(5,0))[0],"qualifications":qualifications,"values":[r["value"] for r in reversed(rows)],
                      "window_checks":board_window_checks(eligible,line,direction) if mode=="player" else []})
    cards.sort(key=lambda c:(c["start"],-c["summary"]["observed"],c["label"].casefold(),c["entity"]))
    visible=cards[:60]
    if mode=="player":
        # Sport-scoped local catalog: identical names cannot inherit NBA art.
        from golden_data.player_profiles import portrait
        for card in visible:
            card["portrait"]=portrait(card["label"],sport)
    return {"day":today.isoformat(),"cards":visible,"total":len(cards),"captured":cache["captured"],
            "comparable":comparable,"pattern":pattern,
            **({"coverage_unverified":unverified,"coverage_basis":"team_fixtures"} if mode=="player" and sport=="nba" else {}),
            "reason":("Ningún participante cumple el filtro con muestra completa." if comparable and pattern!="all" else "No hay próximos encuentros de esta fecha con datos históricos comparables.") if not cards else "",
            "credit":CREDITS[src]}


