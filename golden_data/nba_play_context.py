"""Normalize authorized DunkAPI plays into small, reconciled game aggregates.
Never store raw play text or equate the shot origin with a rebound location.
"""
from collections import Counter, defaultdict
import json
import os
import re

from app.db import db_session
from golden_data import detail_stats as d
from golden_data.history_window import history_start
from golden_data.reference_history import today_local

ZONES={"restricted_area","paint","midrange","corner_3","above_break_3"}
THREES={"corner_3","above_break_3"}

def normalize(game_id,payload,players):
    plays=payload.get("plays")
    if not isinstance(plays,list) or not 1<=len(plays)<=1000 or payload.get("next_offset") is not None or payload.get("count")!=len(plays):
        raise ValueError("incomplete play sample")
    roster={r["player_id"]:(r["team"],json.loads(r["metrics"])) for r in players}
    zones=defaultdict(lambda:defaultdict(lambda:{"attempts":0,"made":0}))
    field=defaultdict(Counter); assists=defaultdict(Counter); rebound=defaultdict(Counter)
    missing=Counter()
    changes={}
    seqs=set(); previous=None
    for p in plays:
        seq=p.get("seq")
        if p.get("game_id")!=game_id or type(seq) is not int or seq in seqs or (previous and seq<=previous[0]):
            raise ValueError("invalid play identity/order")
        seqs.add(seq)
        pid=p.get("player_id"); shot=p.get("shot"); zone=None
        if str(p.get("type_id"))=="584":
            other=p.get("player2_id")
            period,clock=p.get("period"),p.get("clock_seconds")
            if (pid in roster and other in roster and pid!=other and roster[pid][0]==roster[other][0]
                    and type(period) is int and period==1 and type(clock) is int and 0<=clock<=720):
                for player in (pid,other):
                    changes.setdefault(player,clock)
        if pid in roster and isinstance(shot,dict) and shot.get("points_attempted") in (2,3):
            points=shot["points_attempted"]; made=shot.get("made"); zone=shot.get("zone")
            if type(made) is not bool: raise ValueError("invalid shot")
            field[pid]["attempted"]+=1
            field[pid]["made"]+=int(made)
            if points==3:
                field[pid]["three_attempted"]+=1
                field[pid]["three_made"]+=int(made)
            if zone not in ZONES or (zone in THREES)!=(points==3):
                missing[pid]+=1; zone=None
            if zone:
                zones[pid][zone]["attempts"]+=1
                zones[pid][zone]["made"]+=int(made)
            assister=p.get("player2_id")
            # Explicit assist annotation, a made field goal, same-game same-team native IDs.
            if made and assister in roster and assister!=pid and roster[assister][0]==roster[pid][0] and re.search(r"\(assist:\s*[^)]+\)",str(p.get("text","")),re.I):
                assists[assister][pid]+=1
        if pid in roster and isinstance(p.get("type"),str) and "rebound" in p["type"].casefold() and previous:
            # Adjacent missed field goal, same period. This denotes shot origin, NOT where the rebound was grabbed.
            _,period,z,miss=previous
            if period==p.get("period") and z and miss:
                rebound[pid][z]+=1
        previous=(seq,p.get("period"),zone,isinstance(shot,dict) and shot.get("made") is False)
    out={}
    for pid,(_,stats) in roster.items():
        f=field[pid]; a=assists[pid]; r=rebound[pid]
        item={}
        if pid in changes and type(stats.get("starter")) is bool:
            item["first_q1_change"]=changes[pid]
        if all(type(stats.get(key)) in (int,float) and stats[key]==f[k] for key,k in (("fga","attempted"),("fgm","made"),("tpa","three_attempted"),("tpm","three_made"))) and not missing[pid]:
            item["zones"]=dict(zones[pid])
        if type(stats.get("ast")) in (int,float) and sum(a.values())==stats["ast"]:
            item["assists"]=dict(a)
        if type(stats.get("reb")) in (int,float) and 0<sum(r.values())<=stats["reb"]:
            item["rebound_context"]=dict(r)
        if item:out[pid]=item
    if not out: raise ValueError("no box-score reconciled aggregates")
    return out

def due(target, now):
    """Bootstrap the play layer on the first eligible day; then Tue/Fri UTC.

    A prior unchanged run consumed no plays. A failed/started real attempt
    returns to the fixed calendar rather than spending credits every day.
    All actual requests remain subject to the shared quota and daily claim.
    """
    if not os.getenv("DUNKAPI_API_KEY") or os.getenv("GOLDEN_DETAIL_DUNKAPI_FREE") != "1":
        return False
    if now.weekday() in (1, 4):
        return True
    with db_session(target) as db:
        return bool(db.execute("""SELECT 1 FROM golden_detail_games
            WHERE source='dunkapi' AND competition='nba' AND game_date>=? AND metrics NOT LIKE ? AND source_url<>?
            AND NOT EXISTS (SELECT 1 FROM golden_detail_runs
                WHERE source='dunkapi' AND competition='nba-plays'
                AND state<>'unchanged') LIMIT 1""", (history_start(today_local(now),'nba').isoformat(),'%"nba_events_v1"%',d.DUNK_SUMMARY_URL)).fetchone())


def daily(target,now):
    # Advanced days are bounded by the same daily/monthly provider ledger.
    if not os.getenv("DUNKAPI_API_KEY") or os.getenv("GOLDEN_DETAIL_DUNKAPI_FREE")!="1": return "missing-key"
    if not d.claim(target,"dunkapi","nba-plays",now): return "already-attempted"
    state="partial"; count=pc=0
    try:
        with db_session(target) as db:
            g=db.execute("""SELECT external_id,metrics,revision FROM golden_detail_games
                WHERE source='dunkapi' AND competition='nba' AND game_date>=? AND metrics NOT LIKE ? AND source_url<>?
                ORDER BY game_date DESC,external_id LIMIT 1""",(history_start(today_local(now),'nba').isoformat(),'%"nba_events_v1"%',d.DUNK_SUMMARY_URL)).fetchone()
            if not g: state="unchanged"; return state
            roster=db.execute("""SELECT player_id,team,metrics FROM golden_detail_players
                WHERE source='dunkapi' AND competition='nba' AND external_id=?""",(g["external_id"],)).fetchall()
        if not roster: raise ValueError("no validated roster")
        payload=d.request_json(target,"dunkapi","get_plays",{"league":"nba","game_id":g["external_id"],"limit":1000},10,now)
        data=normalize(g["external_id"],payload,roster)
        metrics=json.loads(g["metrics"]);metrics["nba_events_v1"]=data
        with db_session(target) as db:
            updated=db.execute("""UPDATE golden_detail_games SET metrics=? WHERE source='dunkapi' AND competition='nba'
                AND external_id=? AND revision=? AND metrics=? RETURNING external_id""",
                (d.compact(metrics),g["external_id"],g["revision"],g["metrics"])).fetchone()
            if not updated: raise ValueError("game revised during processing")
        count=1;pc=len(data);state="complete"
    except Exception as exc:
        d.LOG.warning("NBA advanced capture stopped: %s",type(exc).__name__)
        state="failed"
    finally:d.finish(target,"dunkapi","nba-plays",now,state,count,pc)
    return state
