"""Owner-only NBA profiles. Derived observations, never raw provider records."""
from collections import Counter, defaultdict
from statistics import mean
import json
import unicodedata

from app.db import db_session
from golden_data import trends as t

PORTRAITS = {
    "saddiq bey": ("bey.jpg", "Zafer Batık", "CC BY-SA 4.0", "Saddiq_Bey_20260826.JPG"),
    "stephen curry": ("curry.jpg", "Clément Bardot", "CC BY-SA 4.0", "Stephen_Curry,_Olympic_Games_2024.jpg"),
    "nikola jokic": ("jokic.jpg", "Erik Drost", "CC BY 2.0", "Nikola_Joki%C4%87_(2022).jpg"),
}
ZONES = ("restricted_area","paint","midrange","corner_3","above_break_3")
PROFILE_METRICS = ("pts","reb","ast","tpm","oreb","dreb","minutes","pra")

def portrait(name):
    key = "".join(c for c in unicodedata.normalize("NFKD",name.casefold()) if not unicodedata.combining(c))
    entry=PORTRAITS.get(key)
    if not entry: return None
    file,author,lic,source=entry
    return {"url":"/signals/portraits/"+file,"author":author,"license":lic,
            "source":"https://commons.wikimedia.org/wiki/File:"+source,
            "license_url":"https://creativecommons.org/licenses/"+("by-sa/4.0/" if "SA" in lic else "by/2.0/")}

def group(rows,metric,line,direction):
    vals={k:[t.val(p,k) for g,team,p in rows if t.val(p,k) is not None] for k in PROFILE_METRICS}
    series=t.result_rows(rows,metric,"game","player","nba")
    return {"games":len(rows),"stats":{k:{"mean":mean(v) if v else None,"n":len(v)} for k,v in vals.items()},
            "summary":t.summary(series,line,direction),"series":[{k:r[k] for k in ("day","opponent","minutes","value")} for r in series[:40]]}

def profile(target,scope,entity,metric,window,venue,opponent,season,min_minutes,teammate,line,direction,now):
    if scope not in ("nba-recent","nba-dunk") or metric not in t.metrics(scope,"player"):
        raise ValueError("Perfil NBA sin cobertura")
    if not entity or max(map(len,(entity,opponent,teammate)))>160 or len(season)>16:
        raise ValueError("Identidad inválida")
    if window not in ("5","10","20","all","h2h") or venue not in ("all","home","away") or not 0<=min_minutes<=80 or direction not in ("over","under") or t.num(line) is None or abs(line)>10000:
        raise ValueError("Filtros inválidos")
    if window=="h2h" and not opponent: raise ValueError("Selecciona rival")
    raw=t.base_rows(target,scope,"player",entity,now)
    eligible=[]; seen=set()
    for g,team,p in sorted(raw,key=lambda r:(r[0]["day"],r[0]["id"]),reverse=True):
        m=t.val(p,"minutes")
        if g["id"] in seen or m is None or m<=0 or m<min_minutes: continue
        if team not in (g["home_key"],g["away_key"]): continue
        if season and g["season"]!=season: continue
        home=team==g["home_key"]
        if venue!="all" and venue!=("home" if home else "away"): continue
        if opponent and opponent!=g["away_key" if home else "home_key"]: continue
        seen.add(g["id"]);eligible.append((g,team,p))
    raw=eligible[:{"5":5,"10":10,"20":20,"all":t.MAX_ROWS,"h2h":t.MAX_ROWS}[window]]
    rosters=defaultdict(list); names={}; participants={}; dnp={}
    if scope=="nba-dunk" and raw:
        # Same provider, native IDs, exact game/team. No fuzzy player joins.
        ids=[g["id"] for g,_,_ in raw]
        with db_session(target) as db:
            for i in range(0,len(ids),100):
                chunk=ids[i:i+100]
                sql="SELECT external_id,player_id,player_name,team,metrics FROM golden_detail_players WHERE source=? AND competition=? AND external_id IN ("+",".join("?" for _ in chunk)+")"
                for r in db.execute(sql,("dunkapi","nba",*chunk)).fetchall():
                    rosters[(r["external_id"],r["team"])].append((r["player_id"],r["player_name"],json.loads(r["metrics"])))
    player_name=None; teams=set()
    for g,team,p in raw:
        teams.add(g["home"] if team==g["home_key"] else g["away"])
        if scope=="nba-recent":
            peers=[(t.player_key(x),x["name"],x) for x in g.get("box",{}).get("players",[]) if x.get("team_key")==team]
            did_not_play=[(t.player_key(x),x["name"]) for x in g.get("box",{}).get("zero_minutes",[]) if x.get("team_key")==team]
            player_name=p["name"] if player_name is None else player_name
        else:
            peers=rosters[(g["id"],team)]
            did_not_play=[(x["id"],x["name"]) for x in g.get("metrics",{}).get("nba_dnp_v1",[]) if x.get("team")==team]
            if player_name is None: player_name=next((name for pid,name,_ in peers if pid==entity),None)
        present={pid for pid,name,m in peers if pid!=entity and (t.val(m,"minutes") or 0)>0}
        absent={pid for pid,name in did_not_play if pid!=entity}
        # Conflicting or ambiguous records are unknown.
        conflict=present & absent
        participants[g["id"]]=present-conflict
        dnp[g["id"]]=absent-conflict
        for pid,name,_ in peers:
            if pid in present: names[pid]=name
        for pid,name in did_not_play:
            if pid in absent: names[pid]=name
    counts=Counter(x for group_ in participants.values() for x in group_)
    options=[{"id":pid,"label":name,"shared":counts[pid]} for pid,name in sorted(names.items(),key=lambda r:(-counts[r[0]],r[1].casefold(),r[0]))]
    groups={"with":[],"without":[],"unknown":[]}
    if teammate:
        for row in raw:
            gid=row[0]["id"]
            category="with" if teammate in participants[gid] else "without" if teammate in dnp[gid] else "unknown"
            groups[category].append(row)
    events={"shot_games":0,"assist_games":0,"rebound_games":0,"zones":{},"recipients":{},"rebound_context":{}}
    if scope=="nba-dunk":
        for g,team,p in raw:
            e=g.get("metrics",{}).get("nba_events_v1",{}).get(entity,{})
            if e.get("zones") is not None:
                events["shot_games"]+=1
                for zone,stat in e["zones"].items():
                    dest=events["zones"].setdefault(zone,{"made":0,"attempts":0})
                    for k in dest:dest[k]+=stat[k]
            if e.get("assists") is not None:
                events["assist_games"]+=1
                for pid,n in e["assists"].items():
                    name=next((name for ident,name,_ in rosters[(g["id"],team)] if ident==pid),None)
                    if name:
                        item=events["recipients"].setdefault(pid,{"name":name,"count":0})
                        item["count"]+=n
            if e.get("rebound_context") is not None:
                events["rebound_games"]+=1
                for zone,n in e["rebound_context"].items():
                    events["rebound_context"][zone]=events["rebound_context"].get(zone,0)+n
    return {"name":player_name,"teams":sorted(teams),"portrait":portrait(player_name) if player_name else None,
            "all":group(raw,metric,line,direction),"teammates":options,"selected":teammate,
            "groups":{key:group(rows,metric,line,direction) for key,rows in groups.items()} if teammate else None,
            "events":events,"credit":t.CREDITS[t.SOURCES[scope][1]],"min_minutes":min_minutes}
