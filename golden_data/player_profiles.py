"""Owner-only NBA profiles. Derived observations, never raw provider records."""
from collections import Counter, defaultdict
from datetime import date
from statistics import mean, median, pstdev
import json
import unicodedata

from app.db import db_session
from golden_data import trends as t

PORTRAITS = {
    "saddiq bey": ("bey.jpg", "Zafer Batık", "CC BY-SA 4.0", "Saddiq_Bey_20260826.JPG"),
    "stephen curry": ("curry.jpg", "Clément Bardot", "CC BY-SA 4.0", "Stephen_Curry,_Olympic_Games_2024.jpg"),
    "nikola jokic": ("jokic.jpg", "Erik Drost", "CC BY 2.0", "Nikola_Joki%C4%87_(2022).jpg"),
    'dillon brooks': ('dillon-brooks.jpg', 'Sandro Halank, Wikimedia Commons', 'CC BY-SA 4.0', '2023-08-09_Deutschland_gegen_Kanada_(Basketball-L%C3%A4nderspiel)_by_Sandro_Halank%E2%80%93091.jpg'),
    'alperen sengun': ('alperen-sengun.jpg', 'Zafer', 'CC BY 4.0', 'Alperen_%C5%9Eeng%C3%BCn_23_T%C3%BCrkiye_20250823_(12).jpg'),
    'anthony davis': ('anthony-davis.jpg', 'Erik Drost', 'CC BY 2.0', 'Anthony_Davis_-_53368614509.jpg'),
    'austin reaves': ('austin-reaves.jpg', 'Erik Drost', 'CC BY 2.0', 'Austin_Reaves_drives.jpg'),
    'bam adebayo': ('bam-adebayo.jpg', 'File:Bam Adebayo.jpg : Joe Glorioso derivative work: Shakeydeal33', 'CC BY-SA 2.0', 'Bam_Adebayo_(cropped).jpg'),
    'devin booker': ('devin-booker.jpg', 'Clément Bardot', 'CC BY-SA 4.0', 'Devin_Booker,_Olympic_Games_2024_(cropped).jpg'),
    'cooper flagg': ('cooper-flagg.jpg', 'Hameltion', 'CC0', 'Duke_at_UNC,_Mar_2025,_Flagg.jpg'),
    'donovan mitchell': ('donovan-mitchell.jpg', 'Erik Drost', 'CC BY 2.0', 'Donovan_Mitchell_Pregame.jpg'),
    'giannis antetokounmpo': ('giannis-antetokounmpo.jpg', 'Erik Drost', 'CC BY 2.0', 'Giannis_Antetokounmpo_(51915153421)_(cropped).jpg'),
    'james harden': ('james-harden.jpg', 'Erik Drost', 'CC BY 2.0', 'Harden_dribbling_midcourt,_Cavaliers_vs_Nets_on_January_17,_2022_(cropped).jpg'),
    'ja morant': ('ja-morant.jpg', 'Rh723', 'CC BY 4.0', 'Ja_Morant_Blazers_2026_(cropped).jpg'),
    'jalen brunson': ('jalen-brunson.jpg', 'Erik Drost', 'CC BY 2.0', 'Jalen_Brunson_2023_(cropped).jpg'),
    'jamal murray': ('jamal-murray.jpg', 'All-Pro Reels', 'CC BY-SA 2.0', 'Jamal_Murray_free_throw_(cropped).jpg'),
    'jayson tatum': ('jayson-tatum.jpg', 'Clément Bardot', 'CC BY-SA 4.0', 'Jayson_Tatum,_Olympic_Games_2024.jpg'),
    'joel embiid': ('joel-embiid.jpg', 'All-Pro Reels', 'CC BY-SA 2.0', 'Joel_Embiid_2019.jpg'),
    'pascal siakam': ('pascal-siakam.jpg', 'Chensiyuan', 'CC BY-SA 4.0', '1_pascal_siakam_2025_(cropped).jpg'),
    'julius randle': ('julius-randle.jpg', 'Erik Drost', 'CC BY 2.0', 'Jalen_Brunson_-_52977333593_(cropped).jpg'),
    'karl-anthony towns': ('karl-anthony-towns.jpg', 'Erik Drost', 'CC BY 2.0', 'Karl-Anthony_Towns_(51914283512)_(cropped)_(cropped).jpg'),
    'kevin durant': ('kevin-durant.jpg', 'Clément Bardot', 'CC BY-SA 4.0', 'Kevin_Durant,_Paris_2024_(cropped).jpg'),
    'lamelo ball': ('lamelo-ball.jpg', 'Erik Drost', 'CC BY 2.0', 'LaMelo_Ball_(cropped).jpg'),
    'lebron james': ('lebron-james.jpg', 'Erik Drost', 'CC BY 2.0', 'LeBron_James_(51959977144)_(cropped2).jpg'),
    'luka doncic': ('luka-doncic.jpg', 'Erik Drost', 'CC BY 4.0', 'Luka_Doncic_(55095317361)_(cropped).jpg'),
    'michael porter jr.': ('michael-porter-jr.jpg', 'All-Pro Reels', 'CC BY-SA 2.0', 'Michael_Porter_Nuggets_(cropped).jpg'),
    'tyrese haliburton': ('tyrese-haliburton.jpg', 'Chensiyuan', 'CC BY-SA 4.0', '1_tyrese_haliburton_2025_(cropped_2).jpg'),
    'tyrese maxey': ('tyrese-maxey.jpg', 'Chensiyuan', 'CC BY-SA 4.0', '1_tyrese_maxey_2026.jpg'),
    'shai gilgeous-alexander': ('shai-gilgeous-alexander.jpg', 'Sandro Halank, Wikimedia Commons', 'CC BY-SA 4.0', '2023-08-09_Deutschland_gegen_Kanada_(Basketball-L%C3%A4nderspiel)_by_Sandro_Halank%E2%80%93109.jpg'),
    'scottie barnes': ('scottie-barnes.jpg', 'All-Pro Reels from District of Columbia, USA', 'CC BY-SA 2.0', 'Scottie_Barnes,_Wizards_vs_Raptors_on_October_12,_2021.jpg'),
    'victor wembanyama': ('victor-wembanyama.jpg', 'Frenchieinportland', 'CC BY 4.0', 'Victor_Wembanyama_San_Antonio_Spurs_2024.jpg'),
    'zion williamson': ('zion-williamson.jpg', 'Erik Drost', 'CC BY 2.0', 'Zion_Williamson_2020_(cropped).jpg'),
}
# Local editorial artwork, reviewed against the original source and license.
PORTRAITS_BY_SPORT = {"nba": PORTRAITS, "football": {}, "euroleague": {}, "nfl": {},
                      "nhl": {}, "mlb": {}, "tennis": {}, "table_tennis": {}}
ARTWORK = {("nba", "cooper flagg"): "art-cooper-flagg.jpg",
           ("nba", "nikola jokic"): "art-jokic.jpg"}

ZONES = ("restricted_area","paint","midrange","corner_3","above_break_3")
PROFILE_METRICS = ("pts","reb","ast","tpm","oreb","dreb","minutes","pra")
RATE_METRICS = ("pts","reb","ast","tpm","oreb","dreb","stl","blk","tov","pra")
RATE_MIN_GAMES = 5
RATE_MIN_MINUTES = 60
COHORT_MIN_GAMES = 5
# Each teammate is independently observed as played (p), explicit DNP (a),
# or unknown (u). The 3x3 partition is exhaustive and disjoint.
PAIR_KEYS = tuple("pair_"+a+b for a in "pau" for b in "pau")

def participation(pid, present, absent):
    if pid in present and pid not in absent:
        return "p"
    if pid in absent and pid not in present:
        return "a"
    return "u"

def portrait(name, sport="nba"):
    key = "".join(c for c in unicodedata.normalize("NFKD",name.casefold()) if not unicodedata.combining(c))
    entry=PORTRAITS_BY_SPORT.get(sport, {}).get(key)
    if not entry: return None
    file,author,lic,source=entry
    result={"url":"/signals/portraits/"+file,"author":author,"license":lic,
            "source":"https://commons.wikimedia.org/wiki/File:"+source,
            "license_url":("https://creativecommons.org/publicdomain/zero/1.0/" if lic=="CC0" else
                "https://creativecommons.org/licenses/"+("by-sa/" if "SA" in lic else "by/")+lic.split()[-1]+"/")}
    art=ARTWORK.get((sport, key))
    if art:
        result["illustration"]={"url":"/signals/portraits/"+art, "kind":"ai-editorial",
                                "disclosure":"Ilustración IA no oficial, adaptada de la foto atribuida."}
    return result

def shooting_summary(rows):
    """Per-type box-score sample. Missing pairs remain unavailable, not zero.

    Each type uses its own validated makes/attempts denominator; precision is
    weighted by attempts, not the mean of per-game percentages.
    """
    pairs=[t.shooting_context(player) for _,_,player in rows]
    result={}
    for kind in ("field","two","three","free"):
        valid=[p[kind] for p in pairs if p[kind] is not None]
        n=len(valid)
        made=sum(p[0] for p in valid)
        attempts=sum(p[1] for p in valid)
        result[kind]={"games":n, "made_per_game":made/n if n else None,
                      "attempts_per_game":attempts/n if n else None,
                      "accuracy":made/attempts if attempts else None,
                      "made":made if n else None,"attempts":attempts if n else None}
    return result

def valid_minutes(value):
    minutes=t.num(value)
    return minutes if minutes is not None and 0<minutes<=80 else None


def count_stat(player,metric):
    """Only non-negative integer counting stats; every PRA component must exist."""
    if not isinstance(player,dict):
        return None
    if metric=="tov":
        # Both normalized NBA sources store turnovers as "to"; the profile
        # response has historically exposed the rate key "tov".
        canonical=t.num(player.get("to"))
        legacy=t.num(player.get("tov"))
        if canonical is not None and legacy is not None and canonical!=legacy:
            return None
        values=[canonical if canonical is not None else legacy]
    else:
        keys=("pts","reb","ast") if metric=="pra" else (metric,)
        values=[t.num(player.get(key)) for key in keys]
    return sum(values) if all(v is not None and v>=0 and v==int(v) for v in values) else None


def productivity(rows):
    """Per-36 counting rates on matched minutes and stats, pooled by minutes.

    Each metric gets its own sample. A zero count is a valid observation;
    missing/invalid stats or minutes cannot contribute either numerator or
    denominator. A small-sample label is descriptive, not a forecast.
    """
    result={}
    for metric in RATE_METRICS:
        observed=[]
        for _,_,player in rows:
            minutes=valid_minutes(t.val(player,"minutes"))
            count=count_stat(player,metric)
            if minutes is not None and count is not None:
                observed.append((count,minutes))
        games=len(observed)
        minutes=sum(m for _,m in observed)
        total=sum(v for v,_ in observed)
        result[metric]={"games":games,"minutes":minutes if games else None,
                        "per_game":total/games if games else None,
                        "per_minute":total/minutes if games else None,
                        "per36":36*total/minutes if games else None,
                        "small_sample":bool(games and (games<RATE_MIN_GAMES or minutes<RATE_MIN_MINUTES))}
    return result

def event_context(rows,scope,entity,rosters):
    """One selected cohort, never borrow advanced observations from another."""
    events={"games":len(rows),"shot_games":0,"assist_games":0,"rebound_games":0,
            "zones":{},"recipients":{},"rebound_context":{},
            "assists_total":0,"unmapped_assists":0,"rebounds_linked":0,"rebounds_total":0}
    if scope!="nba-dunk":
        return events
    changes={"starting":[],"bench":[]}
    for g,team,p in rows:
        e=g.get("metrics",{}).get("nba_events_v1",{}).get(entity,{})
        clock=e.get("first_q1_change")
        if type(clock) is int and 0<=clock<=720 and type(p.get("starter")) is bool:
            changes["starting" if p["starter"] else "bench"].append(clock)
        if e.get("zones") is not None:
            events["shot_games"]+=1
            for zone,stat in e["zones"].items():
                dest=events["zones"].setdefault(zone,{"made":0,"attempts":0})
                for k in dest:dest[k]+=stat[k]
        if e.get("assists") is not None:
            events["assist_games"]+=1
            for pid,n in e["assists"].items():
                events["assists_total"]+=n
                name=next((name for ident,name,_ in rosters[(g["id"],team)] if ident==pid),None)
                if name:
                    item=events["recipients"].setdefault(pid,{"name":name,"count":0})
                    item["count"]+=n
                else:
                    events["unmapped_assists"]+=n
        if e.get("rebound_context") is not None:
            # The collector reconciles the linked count against the player's
            # total rebounds. Report coverage only on those games; origin is
            # the preceding missed shot, not the actual rebound coordinates.
            reb=t.val(p,"reb")
            linked=sum(e["rebound_context"].values())
            if reb is None or not 0<linked<=reb:
                continue
            events["rebound_games"]+=1
            events["rebounds_linked"]+=linked
            events["rebounds_total"]+=reb
            for zone,n in e["rebound_context"].items():
                events["rebound_context"][zone]=events["rebound_context"].get(zone,0)+n
    events["rotations"]={role:{"n":len(times),"clock":round(median(times)) if len(times)>=3 else None}
                         for role,times in changes.items()}
    return events

def calendar_context(target,scope,now,cache):
    """Same-source team scores only. Never use the game being analyzed."""
    index=defaultdict(dict)
    if scope=="nba-recent":
        for g in (cache or {}).get("games",[]):
            if g["status"]!="finished" or t.iso(g["start"])>=now:
                continue
            day=t.iso(g["start"]).astimezone(t.BOG).date()
            score=g.get("score")
            if isinstance(score,list) and len(score)==2:
                index[g["home_key"]][day]=t.num(score[1])
                index[g["away_key"]][day]=t.num(score[0])
    else:
        today=t.date_local(now)
        with db_session(target) as db:
            games=db.execute("""SELECT game_date,home_team,away_team,home_score,away_score
                FROM golden_detail_games WHERE source='dunkapi' AND competition='nba'
                AND game_date BETWEEN ? AND ?""",
                (t.history_start(today,"nba").isoformat(),today.isoformat())).fetchall()
        for g in games:
            day=date.fromisoformat(g["game_date"])
            index[g["home_team"]][day]=g["away_score"]
            index[g["away_team"]][day]=g["home_score"]
    return index


def enrich(rows,index):
    """Compute context before venue, minutes, H2H or teammate filtering."""
    past=defaultdict(list)
    result=[]
    seen=set()
    for g,team,p in sorted(rows,key=lambda row:row[0]["day"]):
        minutes=valid_minutes(t.val(p,"minutes"))
        if g["id"] in seen or minutes is None or team not in (g["home_key"],g["away_key"]):
            continue
        seen.add(g["id"])
        day=date.fromisoformat(g["day"])
        start=date(day.year if day.month>=7 else day.year-1,7,1)
        opponent=g["away_key"] if team==g["home_key"] else g["home_key"]
        dates=index.get(team,{})
        prior=max((d for d in dates if start<=d<day),default=None)
        allowed=index.get(opponent,{})
        previous=sorted((d for d in allowed if start<=d<day and (day-d).days<=30),reverse=True)[:5]
        defense=None
        if len(previous)==5 and all(allowed[d] is not None and 0<allowed[d]<=300 for d in previous):
            defense=mean(allowed[d] for d in previous)
        recent=[m for d,m in past[team,start] if d<day and (day-d).days<=30][-5:]
        drop=minutes<=0.8*median(recent) if len(recent)==5 else None
        past[team,start].append((day,minutes))
        result.append(({**g,"gap":(day-prior).days if prior else None,
                        "allowed5":defense,"drop20":drop},team,p))
    return result


def patterns(rows,series,line,direction):
    values=[r["value"] for r in series if t.num(r["value"]) is not None]
    by_id={r["id"]:r for r in series}
    def split(matches):
        subset=[by_id[g["id"]] for g,_,p in rows if matches(g,p)]
        s=t.summary(subset,line,direction)
        return {key:s[key] for key in ("observed","mean","hits","resolved","minutes")}
    drops=[g["drop20"] for g,_,_ in rows if g.get("drop20") is not None]
    reference=rows[0][0].get("allowed5") if rows else None
    similar=split(lambda g,p:g["id"]!=rows[0][0]["id"] and
                  g.get("allowed5") is not None and abs(g["allowed5"]-reference)<=3) if reference is not None else None
    attempts=[t.shooting_context(p) for _,_,p in rows]
    matched=[s for s in attempts if s["two"] and s["three"]]
    return {"spread":pstdev(values) if len(values)>1 else None,
            "drop_games":len(drops),"drops":sum(drops),
            "back_to_back":split(lambda g,p:g.get("gap")==1),
            "one_day_gap":split(lambda g,p:g.get("gap")==2),
            "long_gap":split(lambda g,p:3<=(g.get("gap") or 0)<=7),
            "starting":split(lambda g,p:p.get("starter") is True),
            "bench":split(lambda g,p:p.get("starter") is False),
            "allowed5":reference,"similar":similar,
            "mix_games":len(matched),"three":sum(s["three"][1] for s in matched),
            "field":sum(s["field"][1] for s in matched)}


def group(rows,metric,line,direction,scope,entity,rosters):
    vals={k:[t.val(p,k) for g,team,p in rows if t.val(p,k) is not None] for k in PROFILE_METRICS}
    series=t.result_rows(rows,metric,"game","player","nba")
    return {"games":len(rows),"stats":{k:{"mean":mean(v) if v else None,"n":len(v)} for k,v in vals.items()},
            "patterns":patterns(rows,series,line,direction),
            "shooting":shooting_summary(rows),"productivity":productivity(rows),
            "events":event_context(rows,scope,entity,rosters),
            "summary":t.summary(series,line,direction),"series":[{k:r[k] for k in ("day","opponent","minutes","value","venue","score","team","shooting","parts")} for r in series[:40]]}

def teammate_options(raw, metric, participants, dnp, names, peer_minutes):
    """Comparison coverage in the same filtered window and metric.

    Unknown participation is never counted as a confirmed absence. A
    recommendation orders candidates by balanced observed sample, then the
    total known sample and observed teammate minutes, never by effect size,
    hit rate or a future prediction.
    """
    shared=Counter(pid for present in participants.values() for pid in present)
    with_valid,without_valid=Counter(),Counter()
    observed=0
    for game,_,player in raw:
        if t.num(t.val(player,metric)) is None:
            continue
        observed+=1
        with_valid.update(participants[game["id"]])
        without_valid.update(dnp[game["id"]])
    options=[]
    for pid,name in sorted(names.items(),key=lambda r:(-shared[r[0]],r[1].casefold(),r[0])):
        w,wo=with_valid[pid],without_valid[pid]
        minutes=peer_minutes.get(pid,[])
        options.append({"id":pid,"label":name,"shared":shared[pid],
                        "coverage":{"with":w,"without":wo,"unknown":observed-w-wo,
                                    "missing_metric":len(raw)-observed},
                        "minutes_mean":mean(minutes) if minutes else None})
    candidates=[o for o in options if min(o["coverage"]["with"],o["coverage"]["without"])>=COHORT_MIN_GAMES]
    candidates.sort(key=lambda o:(-min(o["coverage"]["with"],o["coverage"]["without"]),
                                  -(o["coverage"]["with"]+o["coverage"]["without"]),
                                  -(o["minutes_mean"] or 0),o["label"].casefold(),o["id"]))
    return options, candidates[0] if candidates else None


def profile(target,scope,entity,metric,window,venue,opponent,season,min_minutes,teammate,line,direction,now,teammate2=""):
    if scope not in ("nba-recent","nba-dunk") or metric not in t.metrics(scope,"player"):
        raise ValueError("Perfil NBA sin cobertura")
    if not entity or max(map(len,(entity,opponent,teammate,teammate2)))>160 or len(season)>16:
        raise ValueError("Identidad inválida")
    if window not in ("5","10","20","all","h2h") or venue not in ("all","home","away") or not 0<=min_minutes<=80 or direction not in ("over","under") or t.num(line) is None or abs(line)>10000:
        raise ValueError("Filtros inválidos")
    if window=="h2h" and not opponent: raise ValueError("Selecciona rival")
    if teammate==entity or teammate2==entity or (teammate2 and (not teammate or teammate2==teammate)):
        raise ValueError("Selecciona compañeros distintos")
    cache={}
    raw=t.base_rows(target,scope,"player",entity,now,calendar_cache=cache)
    if raw:
        raw=enrich(raw,calendar_context(target,scope,now,cache))
    eligible=[]; seen=set()
    for g,team,p in sorted(raw,key=lambda r:(r[0]["day"],r[0]["id"]),reverse=True):
        m=valid_minutes(t.val(p,"minutes"))
        if g["id"] in seen or m is None or m<min_minutes: continue
        if team not in (g["home_key"],g["away_key"]): continue
        if season and g["season"]!=season: continue
        home=team==g["home_key"]
        if venue!="all" and venue!=("home" if home else "away"): continue
        if opponent and opponent!=g["away_key" if home else "home_key"]: continue
        seen.add(g["id"]);eligible.append((g,team,p))
    raw=eligible[:{"5":5,"10":10,"20":20,"all":t.MAX_ROWS,"h2h":t.MAX_ROWS}[window]]
    rosters=defaultdict(list); names={}; participants={}; dnp={}; peer_minutes=defaultdict(list)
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
        present={pid for pid,name,m in peers if pid!=entity and valid_minutes(t.val(m,"minutes")) is not None}
        absent={pid for pid,name in did_not_play if pid!=entity}
        # Conflicting or ambiguous records are unknown.
        conflict=present & absent
        participants[g["id"]]=present-conflict
        dnp[g["id"]]=absent-conflict
        observed_minutes=defaultdict(set)
        for pid,name,metrics in peers:
            if pid in participants[g["id"]]:
                names[pid]=name
                m=valid_minutes(t.val(metrics,"minutes"))
                if m is not None:
                    observed_minutes[pid].add(m)
        for pid,values in observed_minutes.items():
            if len(values)==1:
                peer_minutes[pid].append(next(iter(values)))
        for pid,name in did_not_play:
            if pid in dnp[g["id"]]: names[pid]=name
    options,suggested=teammate_options(raw,metric,participants,dnp,names,peer_minutes)
    groups={"with":[],"without":[],"unknown":[]}
    pairs={key:[] for key in PAIR_KEYS} if teammate2 else None
    if teammate:
        for row in raw:
            gid=row[0]["id"]
            selected={x for x in (teammate,teammate2) if x}
            category="with" if selected <= participants[gid] else "without" if selected & dnp[gid] else "unknown"
            groups[category].append(row)
            if pairs is not None:
                first=participation(teammate,participants[gid],dnp[gid])
                second=participation(teammate2,participants[gid],dnp[gid])
                pairs["pair_"+first+second].append(row)
    overall=group(raw,metric,line,direction,scope,entity,rosters)
    if teammate and not teammate2:
        started=[row for row in groups["with"] if any(
            pid==teammate and stats.get("starter") is True
            for pid,_,stats in rosters[row[0]["id"],row[1]])]
        overall["peer_starts"]=t.summary(t.result_rows(started,metric,"game","player","nba"),line,direction)
    if scope=="nba-dunk" and player_name:
        from golden_data import nba_logs
        try:
            overall["player_log"]=nba_logs.read(target,entity,t.date_local(now))
        except Exception:
            # Optional log storage must not disable ordinary box-score analysis.
            overall["player_log"]=None
    return {"name":player_name,"teams":sorted(teams),"portrait":portrait(player_name) if player_name else None,
            "all":overall,"teammates":options,"suggested_teammate":suggested,
            "cohort_min_games":COHORT_MIN_GAMES,"selected":teammate,"selected2":teammate2,
            "groups":{key:group(rows,metric,line,direction,scope,entity,rosters) for key,rows in groups.items()} if teammate else None,
            "pair_groups":{key:group(rows,metric,line,direction,scope,entity,rosters) for key,rows in pairs.items()} if pairs is not None else None,
            "events":overall["events"],"credit":t.CREDITS[t.SOURCES[scope][1]],"min_minutes":min_minutes}

