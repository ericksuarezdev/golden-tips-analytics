"""Owner-only DunkAPI game logs. No team, DNP reason or lineup inferred."""
from datetime import date, timedelta
import json
import os
import re

from app.db import db_session
from golden_data import detail_stats as d
from golden_data.history_window import history_start

PREFIX = "gd-nba-log-v1-"
SOURCE = "https://dunkapi.com/docs/get-player-games"


class Limit(Exception):
    pass


def reserve(target, now):
    # Existing regular cycle uses at most 2+10 per day. Leave live's 44 untouched.
    # 31*12 + 44 + 30 = 446. The shared 450 ceiling remains authoritative.
    month = now.strftime("%Y-%m")
    with db_session(target) as db:
        for period, limit in ((month,d.MONTHLY_CREDIT_LIMIT),(month+"-logs",30),
                              (now.strftime("%Y-%m-%d")+"-logs",5)):
            if not db.execute("""INSERT INTO golden_detail_quota(source,period,used)
                 VALUES('dunkapi',?,5) ON CONFLICT(source,period) DO UPDATE
                 SET used=golden_detail_quota.used+5
                 WHERE golden_detail_quota.used+5<=? RETURNING used""",
                 (period,limit)).fetchone():
                raise Limit()


def normalize(data, pid, start, end):
    games = data.get("games")
    if (str(data.get("player_id"))!=pid or not isinstance(games,list)
            or len(games)>100 or data.get("count")!=len(games)):
        raise ValueError("unverified game log")
    out={}
    for game in games:
        gid=d.ident(game["game_id"])
        day=date.fromisoformat(game["date"])
        if not start<=day<=end or game.get("season")!=day.year+int(day.month>=7):
            raise ValueError("wrong game date")
        if game.get("season_type") not in ("regular","postseason","play_in"):
            continue
        if game.get("did_not_play") is not False:
            continue
        minutes=d.number(game.get("minutes"),0,80)
        if not minutes:
            continue
        stats=d.mapped(game,d.NBA)
        if not all(k in stats for k in ("pts","reb","ast")):
            continue
        if any(type(v) is not int or v>150 for k,v in stats.items() if k!="minutes"):
            raise ValueError("invalid counts")
        for m,a in (("fgm","fga"),("tpm","tpa"),("ftm","fta"),("tpm","fgm"),("tpa","fga")):
            if m in stats and a in stats and stats[m]>stats[a]:
                raise ValueError("invalid shooting")
        if all(k in stats for k in ("fgm","tpm","ftm")) and stats["pts"]!=2*stats["fgm"]+stats["tpm"]+stats["ftm"]:
            raise ValueError("score mismatch")
        if type(game.get("starter")) is bool:
            stats["starter"]=game["starter"]
        rival=game.get("opponent")
        if not isinstance(rival,str) or not re.fullmatch("[A-Z]{2,4}",rival) or type(game.get("home")) is not bool:
            continue
        row=dict(stats,id=gid,day=day.isoformat(),opponent=rival,home=game["home"],phase=game["season_type"])
        if gid in out and out[gid]!=row:
            raise ValueError("conflicting final")
        out[gid]=row
    return sorted(out.values(),key=lambda x:x["day"],reverse=True)


def candidate(target, today):
    with db_session(target) as db:
        rows=db.execute("""SELECT p.player_id,p.metrics FROM golden_detail_players p
            JOIN golden_detail_games g ON p.external_id=g.external_id AND p.source=g.source
             AND p.competition=g.competition
            WHERE p.source='dunkapi' AND p.competition='nba' AND g.game_date>=? AND g.game_date<?
            AND NOT EXISTS (SELECT 1 FROM model_cache c WHERE c.name=? || p.player_id)
            ORDER BY g.game_date DESC LIMIT 1200""",
            ((today-timedelta(days=30)).isoformat(),today.isoformat(),PREFIX)).fetchall()
    mins={}
    for row in rows:
        pid=row["player_id"]
        if re.fullmatch("[0-9]{1,18}",pid):
            mins[pid]=mins.get(pid,0)+(d.number(json.loads(row["metrics"]).get("minutes"),0,80) or 0)
    return min(mins,key=lambda k:(-mins[k],k),default=None)


def daily(target,now):
    if not os.getenv("DUNKAPI_API_KEY") or os.getenv("GOLDEN_DETAIL_DUNKAPI_FREE")!="1":
        return
    today=now.astimezone(d.ZoneInfo("America/Bogota")).date()
    start,end=history_start(today,"nba"),today-timedelta(days=1)
    pid=candidate(target,today)
    if not pid or not d.claim(target,"dunkapi","nba-logs",now):
        return
    state="failed"
    count=0
    try:
        payload=d.request_json(target,"dunkapi","get_player_games",{
            "league":"nba","player_id":pid,"season":"all","date_from":start.isoformat(),
            "date_to":end.isoformat(),"limit":100},5,now)
        rows=normalize(payload,pid,start,end)
        if not rows:
            state="empty"
            return
        record=dict(player_id=pid,source=SOURCE,through=end.isoformat(),games=rows,
                    partial=payload.get("next_offset") is not None or len(rows)<len(payload["games"]))
        with db_session(target) as db:
            db.execute("""INSERT INTO model_cache(name,updated,data) VALUES(?,?,?)
                ON CONFLICT(name) DO NOTHING""",(PREFIX+pid,now.isoformat(),d.compact(record)))
        count=len(rows)
        state="complete"
    except Limit:
        state="budget"
    finally:
        d.finish(target,"dunkapi","nba-logs",now,state,count,int(count>0))


def read(target,pid,today):
    """Combine stored finals on demand. Never cache a second copy or infer teammates."""
    if not re.fullmatch("[0-9]{1,18}",pid):
        return None
    start,end=history_start(today,"nba").isoformat(),today.isoformat()
    with db_session(target) as db:
        boxes=db.execute("""SELECT g.external_id,g.game_date,g.home_team,g.away_team,p.team,p.metrics
            FROM golden_detail_players p JOIN golden_detail_games g
            USING(source,competition,external_id)
            WHERE p.source='dunkapi' AND p.competition='nba' AND p.player_id=?
            AND g.game_date>=? AND g.game_date<?""",(pid,start,end)).fetchall()
        row=db.execute("SELECT data FROM model_cache WHERE name=?",(PREFIX+pid,)).fetchone()
    record=json.loads(row["data"]) if row else {}
    games={}
    if record.get("player_id")==pid and record.get("source")==SOURCE:
        games={g["id"]:dict(g,origin="log") for g in record["games"] if start<=g["day"]<end}
    conflicts=0
    for box in boxes:
        home,away=box["home_team"],box["away_team"]
        if box["team"] not in (home,away):
            continue
        stats=json.loads(box["metrics"])
        if not stats.get("minutes") or any(stats.get(k) is None for k in ("pts","reb","ast")):
            continue
        gid=box["external_id"]
        local=box["team"]==home
        old=games.get(gid)
        if old:
            if (old["day"]!=box["game_date"] or old["home"]!=local or
                    any(old[k]!=stats[k] for k in d.NBA.keys() & stats.keys() & old.keys())):
                del games[gid]
                conflicts+=1
                continue
            old["origin"]="both"
            continue
        games[gid]=dict(stats,id=gid,day=box["game_date"],home=local,
                        opponent=away if local else home,origin="box")
    if not games:
        return None
    rows=sorted(games.values(),key=lambda g:(g["day"],g["id"]),reverse=True)
    return dict(player_id=pid,source=SOURCE,through=rows[0]["day"],games=rows,
                conflicts=conflicts,partial=True)
