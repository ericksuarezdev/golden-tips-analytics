"""Private, source-separated detailed stats; never persist raw or odds feeds.

All provider calls are opt-in, bounded by persistent conservative budgets.
Puck Nightly only imports the provider's explicitly licensed computed metrics.
"""
import argparse
import csv
import hashlib
import io
import json
import logging
import math
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import re
import time
from zoneinfo import ZoneInfo

from golden_data.history_window import history_start

import requests
from app.db import db_session, is_postgres

LOG = logging.getLogger(__name__)
UTC = timezone.utc
DUNK_SUMMARY_URL = "https://dunkapi.com/docs/list-games"
# Build a recent base of individual stats before spending 10 credits on one
# play-by-play. Keep advanced capture on its established Tue/Fri schedule.
NBA_DETAIL_FLOOR = 10
NBA_DETAIL_LOOKBACK_DAYS = 14
MONTHLY_CREDIT_LIMIT = 450
DAILY_CREDIT_LIMIT = 13
DAILY_CALL_LIMIT = 36
PIN = "8e703cc56bcd7fdc2c31c1110e625bbec69d2482"
PUCK_REPO = "nightlydata-official/nhl-analytics-open-data"
PUCK_BASE = "https://raw.githubusercontent.com/" + PUCK_REPO + "/"
PUCK_LICENSE = "https://pucknightly.com/data-license"
# SHA-256 of LICENSE at the independently reviewed immutable PIN.
PUCK_LICENSE_SHA256 = "70ce44df7185230582c1c3a5e704eb9ea0f5018ab128d922dc8dba11f70a31da"
PROVIDERS = {
    "dunkapi": ("DUNKAPI_API_KEY", "nba", "list_games", "get_game", 2, 5),
    "strikerapi": ("STRIKERAPI_API_KEY", "football", "list_games", "get_game", 2, 5),
    "puckapi": ("PUCKAPI_API_KEY", "nhl", "get_games", "get_game_detail", 5, 0),
}
FOOT_LEAGUES = {"epl":"soccer", "laliga":"laliga", "bundesliga":"bundesliga",
                "serie-a":"seriea", "ligue-1":"ligue1", "ucl":"ucl", "uel":"uel",
                "libertadores":"libertadores", "sudamericana":"sudamericana"}
NBA = {k:k for k in ("pts","reb","oreb","dreb","ast","stl","blk","pf","fgm","fga","tpm","tpa","ftm","fta","minutes")}
NBA["to"] = "tov"
FOOT = {"goals":"goals","ast":"assists","shots":"shots","on_target":"shots_on_target",
        "blocked_shots":"blocked_shots","corners":"corners","yellow":"yellow_cards","red":"red_cards",
        "fouls":"fouls","saves":"saves","offsides":"offsides","xg":"xg","xa":"xa",
        "minutes":"minutes","possession":"possession_pct"}
NHL = {"goals":"goals","ast":"assists","pts":"points","shots":"shots","hits":"hits",
       "blocks":"blocks","pim":"penalty_minutes","saves":"saves","shots_against":"shots_against",
       "goals_against":"goals_against"}
GOALIE = ("xga","gsax","xga_5v5","gsax_5v5","high_danger_xga","high_danger_gsax")
CREDITS = {"puck-nightly":"Puck Nightly · CC BY 4.0 · métricas propias seleccionadas y normalizadas · https://pucknightly.com/data-license",
           **{p:f"{p} · datos normalizados · https://{p}.com/docs/usage-rights" for p in PROVIDERS}}
def compact(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",",":"), allow_nan=False)
def cutoff(day):
    return history_start(day, "nhl")
def clean(value, maxlen=120):
    if not isinstance(value,str) or not 0<len(value.strip())<=maxlen or not value.isprintable():
        raise ValueError("invalid identity")
    return value.strip()
def ident(value):
    if isinstance(value,int) and not isinstance(value,bool): value=str(value)
    if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",value):
        raise ValueError("invalid id")
    return value
def number(v, low=0, high=1000):
    if v is None or v=="": return None
    if isinstance(v,bool): raise ValueError("boolean metric")
    n=float(v)
    if not math.isfinite(n) or not low<=n<=high: raise ValueError("invalid metric")
    return int(n) if n.is_integer() else n
def score(v):
    n=number(v,0,300)
    if type(n) is not int: raise ValueError("invalid final score")
    return n
def mapped(row, fields):
    return {dst:v for dst,src in fields.items() if (v:=number(row.get(src))) is not None}
def checked_day(value, now, sport=None):
    d=date.fromisoformat(value)
    today=now.astimezone(ZoneInfo("America/Bogota")).date() if sport=="nba" else now.date()
    if not history_start(today, sport)<=d<now.date(): raise ValueError("outside completed historical window")
    return d
def season_for(day):
    y=day.year if day.month>=7 else day.year-1
    return f"{y}-{str(y+1)[-2:]}"
def game_record(source,league,gid,day,home,away,hs,as_,metrics,url,license_url,revision,now):
    if home==away: raise ValueError("same team")
    return (source,league,gid,day.isoformat(),season_for(day),home,away,hs,as_,
            compact(metrics),url,license_url,revision,now.isoformat())
def player_record(game,pid,name,team,metrics,now):
    if team not in game[5:7] or not metrics: raise ValueError("player/game mismatch")
    return (*game[:3],ident(pid),clean(name),team,compact(metrics),now.isoformat())

def nba_list_finals(listed,start,end,now):
    """Keep only validated NBA final scores from the already-paid list call.

    Score-only rows have no box score or player rows. Their provenance is
    distinct from get_game; an empty metrics object is not a zero measurement.
    """
    rows={}
    for g in listed:
        if g.get("status")!="final": raise ValueError("not final NBA list entry")
        gid=ident(g["game_id"]); day=checked_day(g["date"],now,"nba")
        if not start<=day.isoformat()<=end: raise ValueError("NBA list date outside requested window")
        began=datetime.fromisoformat(g["starts_at"].replace("Z","+00:00"))
        if began.tzinfo is None or began>=now: raise ValueError("invalid NBA list start")
        home,away=clean(g["home"]["name"]),clean(g["away"]["name"])
        if ident(g["home"]["team_id"])==ident(g["away"]["team_id"]): raise ValueError("duplicate team id")
        hs,as_=score(g["home"]["score"]),score(g["away"]["score"])
        revision=hashlib.sha256(compact([gid,day.isoformat(),home,away,hs,as_]).encode()).hexdigest()
        row=game_record("dunkapi","nba",gid,day,home,away,hs,as_,{},DUNK_SUMMARY_URL,
                        "https://dunkapi.com/docs/usage-rights",revision,now)
        if gid in rows and rows[gid]!=row: raise ValueError("conflicting NBA list identity")
        rows[gid]=row
    return list(rows.values())
def csv_rows(raw, fields):
    if len(raw)>6_000_000: raise ValueError("CSV too large")
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    if not set(fields).issubset(reader.fieldnames or []): raise ValueError("schema changed")
    return reader
def puck_nightly(g_raw,p_raw,revision,now):
    """Only xG and GSAx; all score, shot-count and raw NHL fields discarded."""
    if not re.fullmatch(r"[0-9a-f]{40}",revision): raise ValueError("invalid release")
    url=PUCK_BASE+revision+"/data/"
    games={}
    for r in csv_rows(g_raw,("game_id","date","game_type","home","away","home_xg","away_xg")):
        day=date.fromisoformat(r["date"])
        if not cutoff(now.date())<=day<now.date(): continue
        if r["game_type"] not in ("2","3"): continue
        gid=ident(r["game_id"])
        if gid in games: raise ValueError("duplicate game")
        h,a=ident(r["home"]),ident(r["away"])
        metrics={side:{"xg":n} for side in ("home","away") if (n:=number(r[side+"_xg"],0,30)) is not None}
        if set(metrics)!={"home","away"}: continue
        games[gid]=game_record("puck-nightly","nhl",gid,day,h,a,None,None,metrics,url+"games.csv",PUCK_LICENSE,revision,now)
    players={}
    for r in csv_rows(p_raw,("game_id","date","player_id","name","team","opponent","home",*GOALIE)):
        game=games.get(r["game_id"])
        if not game: continue
        h,a=game[5:7]
        if r["date"]!=game[3] or (r["team"],r["opponent"]) not in ((h,a),(a,h)) or r["home"]!=("true" if r["team"]==h else "false"):
            raise ValueError("goalie-game mismatch")
        vals={k:n for k in GOALIE if (n:=number(r[k],-30 if "gsax" in k else 0,30)) is not None}
        if not vals: continue
        row=player_record(game,r["player_id"],r["name"],r["team"],vals,now)
        key=(row[2],row[3])
        if key in players: raise ValueError("duplicate goalie-game")
        players[key]=row
    if not games or not players: raise ValueError("empty release")
    return list(games.values()),list(players.values())

def normalize_api(source,league,payload,now):
    """Detail responses only; refuse nonfinal/unknown response shape."""
    g=payload["game"]
    if source=="puckapi":
        if league!="nhl" or g.get("gameState") not in ("FINAL","OFF"): raise ValueError("not final NHL")
        gid=ident(g["id"]); day=checked_day(g["gameDate"],now)
        home,away=ident(g["homeTeam"]),ident(g["awayTeam"])
        hs,as_=score(g["homeScore"]),score(g["awayScore"])
        box=payload.get("box_score")
        if not isinstance(box,dict) or not isinstance(box.get("teams"),dict) or not isinstance(box.get("skaters"),list):
            raise ValueError("NHL box score unavailable")
        # Use explicit side dictionaries; different shapes need a real sample review.
        teams=box["teams"]
        metrics={side:mapped(teams[side],NHL) for side in ("home","away")}
        players_raw=box["skaters"]+box.get("goalies",[])
        if not players_raw: raise ValueError("missing skaters")
        id_team={home:home,away:away}
        fields=NHL
        # Explicit period data only. Validate sum of regulation and OT goals where present;
        # shootouts may add a deciding goal, so do not infer missing periods.
        # NHL period schema must be verified with an authenticated sample first.
    else:
        if g.get("status")!="final": raise ValueError("not final")
        if source=="strikerapi" and g.get("league")!=FOOT_LEAGUES[league]: raise ValueError("wrong competition")
        if source=="dunkapi" and league!="nba": raise ValueError("wrong competition")
        gid=ident(g["game_id"]); day=checked_day(g["date"],now,league)
        start=datetime.fromisoformat(g["starts_at"].replace("Z","+00:00"))
        if start.tzinfo is None or start>=now: raise ValueError("future or missing timezone")
        home,away=clean(g["home"]["name"]),clean(g["away"]["name"])
        hs,as_=score(g["home"]["score"]),score(g["away"]["score"])
        id_team={ident(g["home"]["team_id"]):home,ident(g["away"]["team_id"]):away}
        if len(id_team)!=2: raise ValueError("duplicate team id")
        fields=NBA if source=="dunkapi" else FOOT
        metrics={}
        for r in payload["team_stats"]:
            team=id_team[ident(r["team_id"])]
            side="home" if team==home else "away"
            if side in metrics: raise ValueError("duplicate team stats")
            if r.get("home") is not None and r["home"]!=(side=="home"): raise ValueError("wrong venue")
            values=mapped(r,fields)
            count=values.get("pts" if source=="dunkapi" else "goals")
            if count is not None and count!=(hs if side=="home" else as_): raise ValueError("score mismatch")
            metrics[side]=values
        players_raw=payload["players"]
    if set(metrics)!={"home","away"} or not all(metrics.values()) or not isinstance(players_raw,list) or len(players_raw)>100:
        raise ValueError("incomplete box score")
    revision=hashlib.sha256(compact(payload).encode()).hexdigest()
    url=f"https://{source}.com/docs/{'get-game-detail' if source=='puckapi' else 'get-game'}"
    game=game_record(source,league,gid,day,home,away,hs,as_,metrics,url,f"https://{source}.com/docs/usage-rights",revision,now)
    players={}
    dnp=[]
    for p in players_raw:
        if p.get("did_not_play") is True:
            if source=="dunkapi":
                try:
                    pid=ident(p.get("player_id",p.get("playerId")))
                    key=ident(p.get("team_id",p.get("team")))
                    dnp.append({"id":pid,"name":clean(p["name"]),"team":id_team[key]})
                except (KeyError,TypeError,ValueError):
                    pass # DNP identity unavailable; don't discard the completed box score.
            continue
        if source=="strikerapi" and p.get("starter") is not True and p.get("minute_on") is None and not p.get("minutes"): continue
        if source=="dunkapi" and (p.get("did_not_play") is not False or not p.get("minutes")): continue
        pid=ident(p.get("player_id",p.get("playerId")))
        key=ident(p.get("team_id",p.get("team")))
        team=id_team[key]
        vals=mapped(p,fields)
        if not vals: continue
        if source=="dunkapi" and type(p.get("starter")) is bool:
            vals["starter"]=p["starter"]
        if pid in players: raise ValueError("duplicate player")
        players[pid]=player_record(game,pid,p["name"],team,vals,now)
    if not players: raise ValueError("no validated individual stats")
    if source=="dunkapi" and dnp:
        metrics["nba_dnp_v1"]=[r for r in dnp if r["id"] not in players]
        game=game[:9]+(compact(metrics),)+game[10:]
    return [game],list(players.values())

def init_local(target):
    if is_postgres(target): return
    with db_session(target) as db:
        for sql in (Path(__file__).parents[1]/"scripts/provision_detail_stats.sql").read_text().split(";"):
            if sql.strip(): db.execute(sql)
def save(target, games, players, *, score_only=False):
    if score_only and (players or any(r[0:2]!=("dunkapi","nba") or r[9]!="{}" or r[10]!=DUNK_SUMMARY_URL for r in games)):
        raise ValueError("invalid score-only batch")
    init_local(target)
    with db_session(target) as db:
        for table,cols,keys,rows in (
          ("golden_detail_games","source,competition,external_id,game_date,season,home_team,away_team,home_score,away_score,metrics,source_url,license_url,revision,observed_at","source,competition,external_id",games),
          ("golden_detail_players","source,competition,external_id,player_id,player_name,team,metrics,observed_at","source,competition,external_id,player_id",players)):
            fields=cols.split(","); update=",".join(f"{k}=excluded.{k}" for k in fields if k not in keys.split(","))
            newer=f"{table}.observed_at<excluded.observed_at"
            if table=="golden_detail_games":
                if score_only:
                    # A list refresh must never erase an existing full box score or play context.
                    newer+=f" AND {table}.source_url=excluded.source_url"
                else:
                    # Detail can upgrade a score-only row in the same capture cycle.
                    newer+=f" OR ({table}.source='dunkapi' AND {table}.source_url='{DUNK_SUMMARY_URL}' AND excluded.source_url<>'{DUNK_SUMMARY_URL}' AND {table}.observed_at=excluded.observed_at)"
            for i in range(0,len(rows),100):
                chunk=rows[i:i+100]; placeholders="("+",".join("?" for k in fields)+")"
                db.execute(f"INSERT INTO {table}({cols}) VALUES "+",".join([placeholders]*len(chunk))+
                           f" ON CONFLICT({keys}) DO UPDATE SET {update} WHERE {newer}",
                           tuple(x for row in chunk for x in row))
def reserve(target,source,now,cost):
    # Conservative: all attempts count even when provider refunds; 450/month.
    # Daily call cap also covers zero-credit NHL boxscores, including failed attempts.
    if source not in PROVIDERS or cost not in (0,2,5,10): raise ValueError("unsupported budget")
    with db_session(target) as db:
        for period,inc,limit in ((now.strftime("%Y-%m"),cost,MONTHLY_CREDIT_LIMIT),(now.strftime("%Y-%m-%d")+"-credits",cost,DAILY_CREDIT_LIMIT),
                                  (now.strftime("%Y-%m-%d")+"-calls",1,DAILY_CALL_LIMIT)):
            row=db.execute("""INSERT INTO golden_detail_quota(source,period,used) VALUES(?,?,?)
                 ON CONFLICT(source,period) DO UPDATE SET used=golden_detail_quota.used+excluded.used
                 WHERE golden_detail_quota.used+excluded.used<=? RETURNING used""",(source,period,inc,limit)).fetchone()
            if not row: raise ValueError("local budget exhausted")
def affordable_detail_calls(target,source,now,cost):
    """Conservative read after a list request; reserve() still arbitrates writes."""
    periods=(now.strftime("%Y-%m"),now.strftime("%Y-%m-%d")+"-credits",now.strftime("%Y-%m-%d")+"-calls")
    with db_session(target) as db:
        used={r["period"]:int(r["used"]) for r in db.execute(
            "SELECT period,used FROM golden_detail_quota WHERE source=? AND period IN (?,?,?)",
            (source,*periods)).fetchall()}
    calls=DAILY_CALL_LIMIT-used.get(periods[2],0)
    if cost:
        calls=min(calls,(MONTHLY_CREDIT_LIMIT-used.get(periods[0],0))//cost,
                  (DAILY_CREDIT_LIMIT-used.get(periods[1],0))//cost)
    return max(0,calls)

def request_json(target,source,endpoint,args,cost,now):
    key=os.getenv(PROVIDERS[source][0],"")
    if not key or os.getenv("GOLDEN_DETAIL_"+source.upper()+"_FREE","0")!="1":
        raise PermissionError("free account not confirmed")
    if source=="dunkapi" and endpoint=="get_live_scores":
        from golden_data.nba_live import reserve_live
        if cost!=2: raise ValueError("unsupported live budget")
        reserve_live(target,now)
    elif source=="dunkapi" and endpoint=="get_player_games":
        from golden_data.nba_logs import reserve as reserve_log
        if cost!=5: raise ValueError("unsupported player budget")
        reserve_log(target,now)
    else:
        reserve(target,source,now,cost)
    # Do not log responses / exceptions containing credentials or raw odds.
    with requests.post(f"https://mcp.{source}.com/v1/{endpoint}",json=args,
            headers={"x-api-key":key,"User-Agent":"GoldenTipsAnalytics/1.0"},
            timeout=(4,12),allow_redirects=False,stream=True) as r:
        if r.status_code!=200: raise ValueError(f"provider HTTP {r.status_code}")
        content=bytearray()
        for b in r.iter_content(32768):
            content.extend(b)
            if len(content)>4_000_000: raise ValueError("response too large")
        result=json.loads(content)["data"]
        if not isinstance(result,dict): raise ValueError("unsupported response")
        time.sleep(.25)
        return result

def claim(target,source,league,now):
    with db_session(target) as db:
        row=db.execute("""INSERT INTO golden_detail_runs(source,competition,cycle,state,game_count,player_count,observed_at)
                        VALUES(?,?,?,?,?,?,?) ON CONFLICT DO NOTHING RETURNING cycle""",
                       (source,league,now.date().isoformat(),"started",0,0,now.isoformat())).fetchone()
        return bool(row)
def finish(target,source,league,now,state,games,players):
    with db_session(target) as db:
        db.execute("""UPDATE golden_detail_runs SET state=?,game_count=?,player_count=? WHERE source=? AND competition=? AND cycle=?""",
                   (state,games,players,source,league,now.date().isoformat()))

def api_daily(target,source,league,now,*,detail_limit=None):
    if detail_limit is not None and (source!="dunkapi" or type(detail_limit) is not int or detail_limit not in (0,2)):
        raise ValueError("invalid NBA detail limit")
    if not os.getenv(PROVIDERS[source][0]) or os.getenv("GOLDEN_DETAIL_"+source.upper()+"_FREE")!="1": return "missing-key-or-free-confirmation"
    if not claim(target,source,league,now): return "already-attempted"
    _,_,list_ep,detail_ep,list_cost,detail_cost=PROVIDERS[source]
    count=pc=0; state="partial"
    try:
        end=(now.date()-timedelta(days=1)).isoformat()
        # Seven-day score catch-up in the same 2-credit NBA list request.
        start=(now.date()-timedelta(days=7 if source=="dunkapi" else 3)).isoformat()
        code=FOOT_LEAGUES[league] if source=="strikerapi" else league
        args={"league":code,"from":start,"to":end,"limit":100}
        args.update({"game_state":"FINAL"} if source=="puckapi" else {"status":"final"})
        res=request_json(target,source,list_ep,args,list_cost,now)
        listed=res["games"]
        if not isinstance(listed,list) or len(listed)>100: raise ValueError("invalid list")
        if source=="dunkapi":
            # Commit useful final scores even if a subsequent detail call fails.
            # No additional API request, no provider odds/raw feed, no player estimates.
            summaries=nba_list_finals(listed,start,end,now)
            save(target,summaries,[],score_only=True)
            LOG.info("DunkAPI final-score candidates: %s; detail count tracked separately",len(summaries))
        with db_session(target) as db:
            sql="SELECT external_id FROM golden_detail_games WHERE source=? AND competition=? AND game_date>=?"
            params=(source,league,start)
            if source=="dunkapi":
                sql+=" AND source_url<>?"
                params+=(DUNK_SUMMARY_URL,)
            known={r["external_id"] for r in db.execute(sql,params).fetchall()}
        if source=="dunkapi":
            # List order isn't a recency contract. Keep newest first, stable
            # native ID tie-break, and never request the same game twice.
            ordered=sorted(summaries,key=lambda g:(-date.fromisoformat(g[3]).toordinal(),g[2]))
            ids=[g[2] for g in ordered]
            expected={g[2]:g for g in ordered}
        else:
            ids=list(dict.fromkeys(ident(g["id" if source=="puckapi" else "game_id"]) for g in listed))
        pending=[gid for gid in ids if gid not in known]
        # Advanced NBA days can still save the 2-credit final-score list
        # while explicitly reserving zero detail calls (10+2 <= daily cap).
        limit=detail_limit if detail_limit is not None else (24 if source=="puckapi" else 2)
        if source=="dunkapi":
            limit=min(limit,affordable_detail_calls(target,source,now,detail_cost))
        for gid in pending[:limit]:
            detail=request_json(target,source,detail_ep,{"league":code,"game_id":gid},detail_cost,now)
            try:
                games,players=normalize_api(source,league,detail,now)
                if len(games)!=1 or games[0][2]!=gid: raise ValueError("response id mismatch")
                if source=="dunkapi" and games[0][3:9]!=expected[gid][3:9]:
                    raise ValueError("NBA list/detail conflict")
            except (ValueError,TypeError,KeyError,IndexError) as exc:
                if source!="dunkapi": raise
                # A malformed game must not prevent the next already-budgeted
                # game from being captured. HTTP/rate-limit/DB failures still stop.
                LOG.warning("NBA detail validation rejected: %s",type(exc).__name__)
                continue
            save(target,games,players); count+=len(games);pc+=len(players)
        state="complete" if len(pending)==count and not res.get("next_offset") else ("failed" if pending and limit and count==0 else "partial")
    except Exception as exc:
        LOG.warning("Detail %s %s stopped: %s",source,league,type(exc).__name__)
        state="failed" if count==0 else "partial"
    finally: finish(target,source,league,now,state,count,pc)
    return state

class OpenFetchError(ValueError):
    """Safe diagnostic code only, never include response content or secrets."""
    def __init__(self, code, retryable=False):
        self.code=code
        self.retryable=retryable
        super().__init__(code)


def _fetch_open_once(url,limit):
    with requests.get(url,timeout=(4,15),allow_redirects=False,stream=True,
                      headers={"User-Agent":"GoldenTipsAnalytics/1.0 (licensed xG archive)"}) as r:
        if r.status_code!=200:
            # Respect provider backoff; no retry on 403/429 or Retry-After.
            retryable=r.status_code in (500,502,503,504) and not r.headers.get("Retry-After")
            raise OpenFetchError(f"http-{r.status_code}",retryable=retryable)
        buf=bytearray()
        for b in r.iter_content(32768):
            buf.extend(b)
            if len(buf)>limit: raise OpenFetchError("size-limit")
        return bytes(buf)


def fetch_open(url,limit):
    """At most one retry for transient transport/5xx of this open archive.

    No replay for licensing, rate limits, content/schema failures, TLS errors
    or oversized responses. Authenticated providers use request_json instead.
    """
    for attempt in range(2):
        try:
            return _fetch_open_once(url,limit)
        except OpenFetchError as exc:
            if attempt or not exc.retryable: raise
        except requests.exceptions.SSLError:
            raise
        except (requests.exceptions.Timeout,requests.exceptions.ConnectionError,
                requests.exceptions.ChunkedEncodingError):
            if attempt: raise
        time.sleep(1)


def latest_puck_revision():
    # A commit-detail response includes potentially huge CSV patches.
    # A single Git ref has the same immutable SHA without any patch bodies.
    ref=json.loads(fetch_open(f"https://api.github.com/repos/{PUCK_REPO}/git/ref/heads/main",10000))
    if not isinstance(ref,dict) or ref.get("ref")!="refs/heads/main":
        raise OpenFetchError("invalid-ref")
    obj=ref.get("object")
    if not isinstance(obj,dict) or obj.get("type")!="commit":
        raise OpenFetchError("invalid-ref-object")
    rev=obj.get("sha")
    if not isinstance(rev,str) or not re.fullmatch(r"[0-9a-f]{40}",rev):
        raise OpenFetchError("invalid-revision")
    return rev


def open_sync(target,now):
    if not claim(target,"puck-nightly","nhl",now): return "already-attempted"
    state="failed";gcount=pcount=0
    stage="revision"
    try:
        rev=latest_puck_revision()
        # The data-license page still requires periodic independent review.
        # Check the current immutable LICENSE against the reviewed PIN's hash.
        stage="license"
        if hashlib.sha256(fetch_open(PUCK_BASE+rev+"/LICENSE",2000)).hexdigest()!=PUCK_LICENSE_SHA256:
            raise OpenFetchError("license-changed")
        stage="stored-revision"
        with db_session(target) as db:
            prev=db.execute("""SELECT revision FROM golden_detail_games WHERE source='puck-nightly' AND competition='nhl'
                   ORDER BY observed_at DESC LIMIT 1""").fetchone()
        if prev and prev["revision"]==rev: state="unchanged"; return state
        stage="games-csv"
        raw_games=fetch_open(PUCK_BASE+rev+"/data/games.csv",500000)
        stage="goalies-csv"
        raw_players=fetch_open(PUCK_BASE+rev+"/data/goalie-game-gsax.csv",2000000)
        stage="validation"
        games,players=puck_nightly(raw_games,raw_players,rev,now)
        stage="persist"
        save(target,games,players);gcount=len(games);pcount=len(players);state="complete"
    except Exception as exc:
        reason=exc.code if isinstance(exc,OpenFetchError) else type(exc).__name__
        LOG.warning("Puck Nightly kept previous: stage=%s reason=%s",stage,reason)
    finally: finish(target,"puck-nightly","nhl",now,state,gcount,pcount)
    return state
def nba_recent_detail_count(target,now):
    # Score-only games and empty rosters do not count towards the floor.
    start=(now.date()-timedelta(days=NBA_DETAIL_LOOKBACK_DAYS)).isoformat()
    end=(now.date()-timedelta(days=1)).isoformat()
    with db_session(target) as db:
        row=db.execute("""SELECT COUNT(*) AS n FROM golden_detail_games g
            WHERE g.source='dunkapi' AND g.competition='nba'
              AND g.game_date BETWEEN ? AND ? AND g.source_url<>?
              AND EXISTS (SELECT 1 FROM golden_detail_players p WHERE p.source=g.source
                  AND p.competition=g.competition AND p.external_id=g.external_id)""",
            (start,end,DUNK_SUMMARY_URL)).fetchone()
        return int(row["n"])

def nba_daily(target,now):
    from golden_data.nba_play_context import daily, due
    if not due(target,now) or nba_recent_detail_count(target,now)<NBA_DETAIL_FLOOR:
        return api_daily(target,"dunkapi","nba",now)
    advanced=daily(target,now)
    # Preserve the daily list on advanced days, even on failed/repeated
    # advanced attempts. The shared persistent quota remains authoritative.
    return api_daily(target,"dunkapi","nba",now,detail_limit=2 if advanced=="unchanged" else 0)

def sync():
    if os.getenv("GOLDEN_PERSONAL_MODE")!="1": return
    target=os.getenv("GOLDEN_DAY_DATABASE_URL")
    if not target or not is_postgres(target): return
    now=datetime.now(UTC)
    open_sync(target,now)
    try:
        from golden_data.nba_logs import daily as player_log
        player_log(target,now)
    except Exception as exc:
        LOG.warning("NBA log unavailable: %s",type(exc).__name__)
    # One football competition per day; share budget across all competitions.
    league=tuple(FOOT_LEAGUES)[now.date().toordinal()%len(FOOT_LEAGUES)]
    for source,league in (("dunkapi","nba"),("strikerapi",league),("puckapi","nhl")):
        try:
            if source=="dunkapi":
                nba_daily(target,now)
            else: api_daily(target,source,league,now)
        except Exception as exc: LOG.warning("Detailed stage %s %s",source,type(exc).__name__)
if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database",required=True)
    parser.add_argument("--puck-open-dir",type=Path)
    a=parser.parse_args();now=datetime.now(UTC)
    if a.puck_open_dir:
        games,players=puck_nightly((a.puck_open_dir/"games.csv").read_bytes(),(a.puck_open_dir/"goalie-game-gsax.csv").read_bytes(),PIN,now)
        save(a.database,games,players);print(len(games),len(players))
    else:
        init_local(a.database)
        print(open_sync(a.database,now))


