"""Bounded, source-separated supplemental Golden Data snapshots.

SportScore permits analytics and caching, not redistribution of the raw feed.
OpenLigaDB is ODbL: keep its dataset independent. No third-party images, odds,
or raw payloads are stored. Neither dataset is silently mixed into archive stats.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
import hashlib
from functools import lru_cache
import json
import logging
import math
import os
from pathlib import Path
import re
import time
from threading import Lock, Thread
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler

from app.db import db_session

UTC = timezone.utc
BOG = timezone(timedelta(hours=-5))
LOG = logging.getLogger(__name__)
SPORTSCORE = "sportscore"
OPENLIGA = "openligadb"
SCOPES = {
    "nba": ("basketball", "nba", "national-basketball-association"),
    "epl": ("football", "premier-league", "english-premier-league"),
    "laliga": ("football", "la-liga", "spanish-la-liga"),
}
CREDITS = {
    SPORTSCORE: ("SportScore", "https://sportscore.com/", "https://sportscore.com/developers/terms/"),
    OPENLIGA: ("OpenLigaDB · ODbL 1.0", "https://www.openligadb.de/", "https://www.openligadb.de/en/license"),
}
GERMAN = {"bundesliga": "bl1", "bundesliga2": "bl2"}
TITLES = {"nba": "NBA", "epl": "Premier League", "laliga": "La Liga", "bundesliga": "Bundesliga", "bundesliga2": "2. Bundesliga"}
PLAYER_METRICS = ("pts", "reb", "oreb", "dreb", "ast", "stl", "blk", "to", "pf", "fgm", "fga", "tpm", "tpa", "ftm", "fta")
TTL = timedelta(hours=36)
RETRY = timedelta(hours=6)
WINDOW = timedelta(days=15)
NBA_LOOKBACK = timedelta(days=90)
NBA_BOX_LIMIT = 75
NBA_RECENT_LOOKBACK = timedelta(days=14)
NBA_RECENT_RESERVE = 15
MAX_BYTES = 6 * 1024 * 1024
guard = Lock()
running = set()
last_schedule = {}
http_guard = Lock()
last_http = 0.0

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def get_json(url):
    # All URLs generated from fixed providers, never from request data.
    global last_http
    with http_guard:
        delay = .25 - (time.monotonic()-last_http)
        if delay>0:
            time.sleep(delay)
        last_http=time.monotonic()
    req = Request(url, headers={"User-Agent": "GoldenTipsAnalytics/1.0 (+https://github.com/ericksuarezdev/golden-tips-analytics/issues)", "Accept": "application/json"})
    with build_opener(NoRedirect()).open(req, timeout=12) as response:
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("response too large")
    return json.loads(raw)

def sc(endpoint, **params):
    # The documented public date-filtered v1 endpoint complements the widget
    # endpoints. Keep it separate from historical paid/custom access.
    if endpoint == "fixtures":
        if set(params) != {"sport", "date", "competition"} or params["sport"] != "basketball" or params["competition"] != SCOPES["nba"][2]:
            raise ValueError("unsupported fixtures scope")
        return get_json("https://sportscore.com/api/v1/fixtures/?" + urlencode(params))
    if endpoint not in ("matches", "match", "standings", "team"):
        raise ValueError("unknown endpoint")
    return get_json("https://sportscore.com/api/widget/" + endpoint + "/?" +
                    urlencode(dict(params, src="golden-tips-analytics")))

def dt(value):
    x = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if x.tzinfo is None:
        raise ValueError("time zone required")
    return x.astimezone(UTC)

def slug(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,119}", value):
        raise ValueError("bad slug")
    return value

def name(value):
    if not isinstance(value, str) or not value.strip() or len(value)>120:
        raise ValueError("bad name")
    return value.strip()

def number(value, maximum=400):
    if isinstance(value, bool) or not isinstance(value, (int, str)) or not re.fullmatch(r"[0-9]{1,4}", str(value)):
        raise ValueError("invalid count")
    val = int(value)
    if not 0 <= val <= maximum:
        raise ValueError("out of range")
    return val

def game_id(scope, home, away, start):
    return hashlib.sha256("|".join((scope, home, away, start)).encode()).hexdigest()[:32]

def sportscore_game(row, scope, now):
    sport, _, competition = SCOPES[scope]
    if row.get("competition_slug") != competition:
        return None
    start = dt(row["time"])
    lookback = NBA_LOOKBACK if scope=="nba" else WINDOW
    if not now-lookback <= start <= now+WINDOW:
        return None
    home, away = slug(row["home_slug"]), slug(row["away_slug"])
    if home == away:
        raise ValueError("same team")
    status = row.get("status")
    if status not in ("finished", "live", "upcoming"):
        return None
    if status == "upcoming" and start <= now:
        return None
    if status in ("finished", "live") and start > now:
        return None
    game = dict(id=game_id(scope,home,away,start.isoformat()), home=name(row["home"]),
                away=name(row["away"]), home_key=home, away_key=away,
                start=start.isoformat(), status=status)
    if status in ("finished", "live"):
        ceiling = 400 if sport == "basketball" else 30
        game["score"] = [number(row["home_score"],ceiling), number(row["away_score"],ceiling)]
    path = row.get("url", "").strip("/").split("/")
    if len(path) in (3,4) and path[:2] == [sport,"match"]:
        game["detail_slug"] = slug(path[2])
        if len(path)==4:
            game["detail_id"] = slug(path[3])
    # Some listings provide an explicit native ID independently of the URL.
    # A disagreement is never resolved by overwriting one identifier.
    native = row.get("id")
    if isinstance(native,str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,119}", native):
        if game.get("detail_id") and game["detail_id"] != native:
            game.pop("detail_id",None)
            game["detail_ambiguous"]=True
        else:
            game["detail_id"]=native
    return game

def box_score(detail, game, now):
    """Slug can refer to a different game. Never join on slug alone."""
    m = detail.get("match", detail)
    check = sportscore_game(m, "nba", now)
    if not check or check["id"] != game["id"] or check["status"] != "finished" or check.get("score") != game.get("score"):
        return None
    if game.get("detail_id") and (check.get("detail_ambiguous") or
            (check.get("detail_id") and game["detail_id"]!=check["detail_id"])):
        return None
    raw = m.get("box_score")
    if not isinstance(raw,dict):
        return None
    output = []
    zero_minutes = []
    for i,side in enumerate(("home","away")):
        entries = raw.get(side)
        if not isinstance(entries,list) or not 5 <= len(entries) <= 25:
            return None
        rows = []
        seen = set()
        for p in entries:
            mins = str(p.get("min",""))
            if re.fullmatch(r"[0-9]{1,2}:[0-5][0-9]",mins):
                minute = int(mins.split(":")[0])+int(mins.split(":")[1])/60
            else:
                minute = number(mins,80)
            if minute == 0:
                # Explicit zero minute row is not evidence of an injury.
                player = name(p["name"])
                if player.casefold() in seen: return None
                seen.add(player.casefold())
                if all(number(p[k],200)==0 for k in PLAYER_METRICS if p.get(k) is not None):
                    zero_minutes.append(dict(name=player,team=game[side],team_key=game[side+"_key"]))
                continue
            if not 0 < minute <= 80:
                continue
            player = name(p["name"])
            if player.casefold() in seen:
                return None
            seen.add(player.casefold())
            stats = {k:number(p[k],200) for k in PLAYER_METRICS if p.get(k) is not None}
            if not all(k in stats for k in ("pts","reb","ast")):
                return None
            rows.append(dict(name=player,team=game[side],team_key=game[side+"_key"],minutes=round(minute,2),**stats))
        # A partial box score must not be used for trends.
        if len(rows)<5 or sum(r["pts"] for r in rows)!=game["score"][i]:
            return None
        output.extend(rows)
    periods=[]
    for p in m.get("periods") or []:
        label=p.get("label")
        if not isinstance(label,str) or not re.fullmatch(r"(Q[1-4]|OT[0-9]*)",label):
            continue
        periods.append(dict(label=label,home=number(p["home"]),away=number(p["away"])))
    return dict(players=output,periods=periods,**({"zero_minutes":zero_minutes} if zero_minutes else {}))

FOOTBALL_METRICS = {
    "Ball Possession": ("Posesión (%)", 100), "Shots on Target": ("Remates a puerta", 100),
    "Shots off Target": ("Remates fuera", 100), "Total Shots": ("Remates totales", 100),
    "Blocked Shots": ("Remates bloqueados", 100), "Corners": ("Córners", 100),
    "Yellow Cards": ("Amarillas", 30), "Red Cards": ("Rojas", 30),
    "Fouls": ("Faltas", 100), "Offsides": ("Fueras de juego", 100),
    "Saves": ("Paradas", 100), "Attacks": ("Ataques", 1000),
    "Dangerous Attacks": ("Ataques peligrosos", 1000),
}
INCIDENTS = {"Goal":"Gol", "Own goal":"Autogol", "Penalty goal":"Gol de penalti",
             "Yellow card":"Amarilla", "Red card":"Roja", "Substitution":"Cambio"}

def football_detail(detail, game, scope, now):
    """Select only verified fields, never turn missing metrics into zero."""
    m = detail.get("match", detail)
    check = sportscore_game(m, scope, now)
    if not check or check["id"] != game["id"] or check["status"] != "finished" or check.get("score") != game.get("score"):
        return None
    metrics, rejected = {}, set()
    for row in m.get("stats") or []:
        try:
            label,maximum=FOOTBALL_METRICS[row["label"]]
            pair=[number(row["home"],maximum),number(row["away"],maximum)]
            if label=="Posesión (%)" and not 98<=sum(pair)<=102:
                raise ValueError("possession mismatch")
            if label in metrics and metrics[label]!=pair:
                rejected.add(label)
            metrics[label]=pair
        except (KeyError,ValueError,TypeError):
            continue
    for label in rejected:
        metrics.pop(label,None)
    events=[]
    for row in m.get("incidents") or []:
        try:
            kind=INCIDENTS[row["type"]]
            side=row["side"]
            if side not in ("home","away"):
                continue
            item=dict(kind=kind,side=side,minute=number(row["time"],150))
            if kind=="Cambio":
                item.update(player=name(row["player_in"]),out=name(row["player_out"]))
            else:
                item["player"]=name(row["player"])
            if kind.startswith("Gol") or kind=="Autogol":
                pair=[number(row["home_score"],30),number(row["away_score"],30)]
                if any(a>b for a,b in zip(pair,game["score"])):
                    continue
                item["score"]=pair
            if item not in events:
                events.append(item)
        except (KeyError,ValueError,TypeError):
            continue
    lineups={}
    raw=m.get("lineups") or {}
    if raw.get("confirmed") is True:
        for side in ("home","away"):
            for role in ("xi","subs"):
                entries=raw.get(side+"_"+role)
                if not isinstance(entries,list) or not 0<=len(entries)<=25:
                    continue
                if role=="xi" and len(entries)!=11:
                    continue
                try:
                    players=[dict(name=name(p["name"]),number=number(p["number"],99),
                                  position=p["position"] if p.get("position") in ("G","D","M","F") else "") for p in entries]
                    if len({p["name"].casefold() for p in players})==len(players):
                        lineups[side+"_"+role]=players
                except (KeyError,ValueError,TypeError):
                    continue
    return dict(metrics=metrics,events=events,lineups=lineups) if metrics or events or lineups else None

def safe_games(rows, scope, now):
    games = {}
    for row in rows:
        try:
            game = sportscore_game(row,scope,now)
            if game:
                old=games.get(game["id"])
                if old and old.get("status")=="finished" and game.get("status")!="finished":
                    continue
                if old and old.get("status")==game.get("status")=="finished" and old.get("score")!=game.get("score"):
                    # Conflicting copies are withheld rather than arbitrarily resolved.
                    old["conflict"]=True
                    continue
                if old and old.get("conflict"):
                    continue
                if old:
                    # A second, less detailed fixture listing must not erase
                    # the first listing's exact identifier.
                    a,b=old.get("detail_id"),game.get("detail_id")
                    if old.get("detail_ambiguous") or game.get("detail_ambiguous") or (a and b and a!=b):
                        game.pop("detail_id",None)
                        game["detail_ambiguous"]=True
                    elif a and not b:
                        game["detail_id"]=a
                    if not game.get("detail_slug") and old.get("detail_slug"):
                        game["detail_slug"]=old["detail_slug"]
                games[game["id"]]=game
        except (KeyError, ValueError, TypeError, AttributeError):
            continue
    return {key:g for key,g in games.items() if not g.get("conflict")}

def batch(items, execute, workers=4):
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = [pool.submit(execute,item) for item in items]
        for future in as_completed(results):
            try:
                yield future.result()
            except Exception as exc:
                LOG.warning("Supplemental provider partial: %s",type(exc).__name__)

def prioritize_nba_boxes(games, attempts, now):
    """Reserve part of the existing budget for recent gaps, without starving history."""
    def rank(g):
        return (g["id"] not in attempts, bool(g.get("detail_id")),
                -dt(attempts[g["id"]]).timestamp() if g["id"] in attempts else 0,
                dt(g["start"]).timestamp())
    pending=sorted((g for g in games.values() if g["status"]=="finished" and not g.get("box")
                    and (g.get("detail_id") or g.get("detail_slug")) and dt(g["start"])>=now-NBA_LOOKBACK),
                   key=rank,reverse=True)
    recent=[g for g in pending if dt(g["start"])>=now-NBA_RECENT_LOOKBACK][:min(NBA_RECENT_RESERVE,NBA_BOX_LIMIT)]
    seen={g["id"] for g in recent}
    remaining=[g for g in pending if g["id"] not in seen]
    return recent+remaining[:NBA_BOX_LIMIT-len(recent)]


def collect_sportscore(scope, now, previous=None):
    sport, competition, expected = SCOPES[scope]
    listing = sc("matches",sport=sport,limit=50)
    if not isinstance(listing.get("matches"),list):
        raise ValueError("invalid list")
    rows = list(listing["matches"])
    teams=[]
    try:
        standings=sc("standings",sport=sport,slug=competition)
        if standings.get("competition_slug")==expected:
            teams=sorted({slug(row["team_slug"]) for table in standings.get("tables",[])
                          for row in table.get("rows",[]) if row.get("team_slug")})
    except Exception as exc:
        LOG.warning("SportScore standings %s", type(exc).__name__)
    teams=teams[:30 if scope=="nba" else 24]
    def fetch_team(team):
        response=sc("team",sport=sport,slug=team,limit=30)
        if response.get("team",{}).get("slug")!=team or not isinstance(response.get("matches"),list):
            raise ValueError("team mismatch")
        return response["matches"]
    completed=0
    for matches in batch(teams,fetch_team):
        rows.extend(matches)
        completed+=1
    dates_read=0
    dates_expected=0
    if scope=="nba":
        # The team endpoint returns at most 30 fixtures, so an active team
        # silently loses older dates. Probe the supported UTC date API instead.
        days=[(now-timedelta(days=i)).date().isoformat() for i in range(NBA_LOOKBACK.days+1)]
        dates_expected=len(days)
        def fetch_day(day):
            response=sc("fixtures",sport="basketball",date=day,competition=expected)
            items=response.get("matches")
            if (response.get("date")!=day or response.get("sport")!="basketball"
                    or not isinstance(items,list) or len(items)>50
                    or response.get("count")!=len(items)):
                raise ValueError("fixture day mismatch")
            if any(row.get("competition_slug")!=expected or dt(row["time"]).date().isoformat()!=day for row in items):
                raise ValueError("fixture scope mismatch")
            return items
        for matches in batch(days,fetch_day):
            dates_read+=1
            rows.extend(matches)
    games=safe_games(rows,scope,now)
    if not games:
        raise ValueError("no validated games; keep the previous snapshot")
    # Keep internally validated box scores for the same final only, within the allowed lookback.
    old={g["id"]:g for g in (previous or {}).get("games",[])}
    for game in games.values():
        past=old.get(game["id"],{})
        if game.get("score")==past.get("score") and game["status"]=="finished":
            field="box" if scope=="nba" else "football"
            if past.get(field):
                game[field]=past[field]
    if scope=="nba":
        # A failed/ambiguous slug should not permanently occupy the newest
        # slots. Rotate through unattempted finals, preferring native IDs,
        # then retry older attempts. State is only in the expiring cache.
        previous_attempts=(previous or {}).get("box_attempts",{})
        attempts={key:value for key,value in previous_attempts.items()
                  if key in games and isinstance(value,str)} if isinstance(previous_attempts,dict) else {}
        # Invalid cached metadata must not stop a refresh.
        for key,value in list(attempts.items()):
            try: dt(value)
            except (ValueError,TypeError,AttributeError): attempts.pop(key)
        candidates=prioritize_nba_boxes(games,attempts,now)
        for game in candidates:
            attempts[game["id"]]=now.isoformat()
        def fetch_box(game):
            params={"id":game["detail_id"]} if game.get("detail_id") else {"slug":game["detail_slug"]}
            box=box_score(sc("match",sport="basketball",**params),game,now)
            return game["id"],box
        for key,box in batch(candidates,fetch_box):
            if box:
                games[key]["box"]=box
    else:
        candidates=sorted((g for g in games.values() if g["status"]=="finished" and not g.get("football")
                           and g.get("detail_slug")),key=lambda g:g["start"],reverse=True)[:20]
        def fetch_football(game):
            params={"id":game["detail_id"]} if game.get("detail_id") else {"slug":game["detail_slug"]}
            return game["id"],football_detail(sc("match",sport="football",**params),game,scope,now)
        for key,detail in batch(candidates,fetch_football):
            if detail:
                games[key]["football"]=detail
    # This cache is for application display. Never persist raw transport fields or URLs.
    for game in games.values():
        game.pop("detail_slug",None)
        game.pop("detail_id",None)
        game.pop("detail_ambiguous",None)
    result=dict(games=sorted(games.values(),key=lambda g:g["start"]), teams_read=completed,
                teams_expected=len(teams), partial=not teams or completed!=len(teams) or dates_read!=dates_expected)
    if scope=="nba":
        result.update(dates_read=dates_read,dates_expected=dates_expected,
                      box_attempts={k:v for k,v in attempts.items() if not games[k].get("box")})
    return result

def season_year(now):
    return now.year if now.month>=7 else now.year-1

def collect_openliga(now, scope="bundesliga"):
    shortcut = GERMAN[scope]
    year=season_year(now)
    raw=get_json("https://api.openligadb.de/getmatchdata/"+shortcut+"/"+str(year))
    if not isinstance(raw,list) or not 1<=len(raw)<=400:
        raise ValueError("invalid Bundesliga list")
    games={}
    for row in raw:
        code=None
        try:
            if row.get("leagueShortcut")!=shortcut or row.get("leagueSeason")!=year:
                continue
            start=dt(row["matchDateTimeUTC"])
            if not datetime(year,7,1,tzinfo=UTC)<=start<datetime(year+1,7,1,tzinfo=UTC):
                continue
            home,away=row["team1"],row["team2"]
            h,a=str(number(home["teamId"],9999)),str(number(away["teamId"],9999))
            if h==a:
                continue
            code=str(row["matchID"])
            if not re.fullmatch(r"[0-9]{1,12}",code):
                continue
            status="finished" if row.get("matchIsFinished") is True else "upcoming" if start>now else "unknown"
            game=dict(id=code,home=name(home["teamName"]),away=name(away["teamName"]),
                      home_key=h,away_key=a,start=start.isoformat(),status=status)
            if status=="finished":
                if start>now:
                    continue
                final=[r for r in row.get("matchResults",[]) if r.get("resultTypeKind")=="After90Minutes" or r.get("resultTypeID")==2]
                if len(final)!=1:
                    continue
                game["score"]=[number(final[0]["pointsTeam1"],30),number(final[0]["pointsTeam2"],30)]
            if code in games and games[code]!=game:
                raise ValueError("conflicting OpenLigaDB id")
            games[code]=game
        except (KeyError,TypeError,AttributeError):
            continue
        except ValueError:
            # Reject malformed rows; conflicts are not silently overwritten.
            if code is not None and code in games:
                raise
            continue
    if not games:
        raise ValueError("no valid Bundesliga matches")
    return dict(games=sorted(games.values(),key=lambda g:g["start"]),season=year,partial=len(games)!=306)

def provider_for(scope):
    if scope in SCOPES:
        return SPORTSCORE
    if scope in GERMAN:
        return OPENLIGA
    raise ValueError("unsupported scope")

def cache_name(scope,kind="data"):
    if kind not in ("data","attempt"):
        raise ValueError("bad cache key")
    return f"gd-supplemental-v1-{provider_for(scope)}-{scope}-{kind}"

def init_cache(target):
    # The Render jornada role intentionally cannot CREATE tables. Its existing,
    # owner-provisioned model_cache table has only SELECT/INSERT/UPDATE grants.
    # Separate provider/scope prefixes and fixed keys preserve data isolation.
    if str(target).startswith(("postgres://","postgresql://")):
        return
    Path(target).resolve().parent.mkdir(parents=True,exist_ok=True)
    with db_session(target) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS model_cache(
                   name TEXT PRIMARY KEY, updated TEXT NOT NULL, data TEXT NOT NULL)""")

def read_cache(target,scope,now,allow_expired=False):
    init_cache(target)
    with db_session(target) as db:
        row=db.execute("SELECT updated,data FROM model_cache WHERE name=?",
                       (cache_name(scope),)).fetchone()
    if not row:
        return None
    expiry=dt(row["updated"])+TTL
    if expiry<=now and not allow_expired:
        return None
    payload=json.loads(row["data"])
    if not payload.get("games"):
        return None
    return dict(captured=row["updated"],expires=expiry.isoformat(),**payload)

def refresh(target,scope,now=None):
    now=now or datetime.now(UTC)
    provider=provider_for(scope)
    init_cache(target)
    with db_session(target) as db:
        # Expired content is overwritten in place; the restricted role has no
        # DELETE grant. Only this provider/scope key is affected.
        db.execute("UPDATE model_cache SET data=? WHERE name=? AND updated<=?",
                   ("{}",cache_name(scope),(now-TTL).isoformat()))
        reserved=db.execute("""INSERT INTO model_cache(name,updated,data) VALUES (?,?,?)
          ON CONFLICT(name) DO UPDATE SET updated=excluded.updated,data=excluded.data
          WHERE model_cache.updated<=?""",
          (cache_name(scope,"attempt"),now.isoformat(),"{}",(now-RETRY).isoformat())).rowcount
    if not reserved:
        return read_cache(target,scope,now)
    try:
        previous=read_cache(target,scope,now)
        payload=collect_sportscore(scope,now,previous) if provider==SPORTSCORE else collect_openliga(now,scope)
        with db_session(target) as db:
            db.execute("""INSERT INTO model_cache(name,updated,data) VALUES (?,?,?)
               ON CONFLICT(name) DO UPDATE SET updated=excluded.updated,data=excluded.data
               WHERE model_cache.updated<excluded.updated""",
               (cache_name(scope),now.isoformat(),json.dumps(payload,ensure_ascii=False)))
        return read_cache(target,scope,now)
    except Exception as exc:
        LOG.warning("Supplemental refresh %s retained previous: %s",scope,type(exc).__name__)
        return read_cache(target,scope,now)

def cache_target():
    # PostgreSQL if already configured; local ephemeral cache otherwise. Never use the lab DB.
    return os.environ.get("GOLDEN_SUPPLEMENTAL_DB") or os.environ.get("GOLDEN_DAY_DATABASE_URL") or os.environ.get("DATABASE_URL") or "/tmp/golden-supplemental-v1.db"

def enabled():
    return os.getenv("RENDER")=="true" and os.getenv("GOLDEN_SUPPLEMENTAL","1")=="1"

def schedule(scope):
    if not enabled():
        return
    now=datetime.now(UTC)
    with guard:
        if scope in running or (scope in last_schedule and now-last_schedule[scope]<timedelta(minutes=10)):
            return
        running.add(scope)
        last_schedule[scope]=now
    def job():
        try:
            refresh(cache_target(),scope)
        except Exception as exc:
            LOG.warning("Supplemental schedule %s %s",scope,type(exc).__name__)
        finally:
            with guard:
                running.discard(scope)
    Thread(target=job,daemon=True).start()

def schedule_all():
    for scope in TITLES:
        schedule(scope)

def get_snapshot(scope, now):
    if not enabled():
        return None
    try:
        return read_cache(cache_target(),scope,now)
    except Exception as exc:
        LOG.warning("Supplemental cache %s %s",scope,type(exc).__name__)
        return None

def trend_rows(games, window=5, venue="all", now=None):
    """Observed, completed games only; filter before slicing and reject duplicates.

    Missing venue is included only in the unfiltered view. A conflicting copy
    of a match is excluded rather than choosing an arbitrary set of stats.
    """
    unique, conflicts = {}, set()
    for game in games:
        try:
            when = dt(game["start"])
            if game.get("status") != "finished" or (now is not None and when >= now):
                continue
            key = (when, game.get("home_key") or game["home"],
                   game.get("away_key") or game["away"])
            if key in unique and unique[key] != game:
                conflicts.add(key)
            unique[key] = game
        except (KeyError, TypeError, ValueError, AttributeError):
            continue

    def valid_number(value, maximum):
        return type(value) in (int, float) and math.isfinite(value) and 0 <= value <= maximum

    players = {}
    for (when, _, _), game in sorted(unique.items(), key=lambda entry: entry[0][0], reverse=True):
        key = (when, game.get("home_key") or game["home"], game.get("away_key") or game["away"])
        if key in conflicts:
            continue
        entries = (game.get("box") or {}).get("players") or []
        seen, duplicates = {}, set()
        for p in entries:
            if not isinstance(p, dict):
                continue
            if not all(isinstance(p.get(k), str) and p[k].strip()
                       for k in ("team_key", "name", "team")):
                continue
            identity = (p["team_key"], p["name"].casefold())
            if identity in seen and seen[identity] != p:
                duplicates.add(identity)
            seen[identity] = p
        for identity, p in seen.items():
            if identity in duplicates or not all(valid_number(p.get(k), 400)
                                                   for k in ("pts", "reb", "ast")):
                continue
            if not valid_number(p.get("minutes"), 80) or not p["minutes"]:
                continue
            if p["team_key"] == game.get("home_key"):
                side, opponent = "home", game.get("away")
            elif p["team_key"] == game.get("away_key"):
                side, opponent = "away", game.get("home")
            else:
                side, opponent = "unknown", None
            if venue != "all" and side != venue:
                continue
            item = players.setdefault(identity, dict(name=p["name"], team=p["team"], games=[]))
            if len(item["games"]) < window:
                item["games"].append({**p, "day": when.astimezone(BOG).strftime("%d/%m/%Y"),
                                      "venue": side, "opponent": opponent})

    for item in players.values():
        rows = item["games"]
        item["count"] = len(rows)
        item["pra"] = round(sum(p["pts"]+p["reb"]+p["ast"] for p in rows)/len(rows), 1)
        item["shooting"] = []
        for label, made, attempted in (("Campo","fgm","fga"),("Triples","tpm","tpa"),("Libres","ftm","fta")):
            pairs = [(p[made],p[attempted]) for p in rows
                     if valid_number(p.get(made), 200) and valid_number(p.get(attempted), 200)
                     and p[made] <= p[attempted]]
            hits = sum(a for a,b in pairs)
            attempts = sum(b for a,b in pairs)
            item["shooting"].append(dict(label=label,n=len(pairs),hits=hits,attempts=attempts,
                                         pct=round(hits*100/attempts,1) if attempts else None))
        item["extras"] = []
        for label, key in (("Robos","stl"),("Tapones","blk"),("Pérdidas","to"),
                           ("Reb. ofensivos","oreb"),("Reb. defensivos","dreb")):
            values = [p[key] for p in rows if valid_number(p.get(key), 200)]
            if values:
                item["extras"].append((label,round(sum(values)/len(values),1),len(values)))
        for metric in ("pts","reb","ast","minutes"):
            item[metric] = round(sum(p[metric] for p in rows)/len(rows),1)
    return sorted(players.values(),key=lambda p:(-p["count"],-p["pts"],p["name"]))

def display(scope,now,snapshot,window=5,venue="all"):
    data=snapshot or {}
    games=data.get("games",[])
    upcoming=[g for g in games if g["status"]=="upcoming" and now<dt(g["start"])<=now+timedelta(days=7)]
    finals=[g for g in games if g["status"]=="finished" and now-timedelta(days=3)<=dt(g["start"])<=now]
    return dict(upcoming=upcoming,finals=list(reversed(finals)),players=trend_rows(games,window,venue,now) if scope=="nba" else [],
                game_count=len(games),final_count=sum(g["status"]=="finished" for g in games),
                box_count=sum(bool(g.get("box")) for g in games),partial=data.get("partial",True),
                captured=data.get("captured"),teams_read=data.get("teams_read"),teams_expected=data.get("teams_expected"))

@lru_cache(maxsize=1)
def nba_team_names():
    """Use only the existing 30-franchise registry; do not fuzzy-match clubs."""
    try:
        names = json.loads((Path(__file__).resolve().parents[1] / "tools" / "teams.json").read_text())
        if not isinstance(names, list) or len(names) != 30:
            return {}
        values = {x.casefold(): x for x in names}
        values["la clippers"] = values["los angeles clippers"]
        values["la lakers"] = values["los angeles lakers"]
        return values
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return {}


def nba_team_name(value):
    return nba_team_names().get(" ".join(value.casefold().split())) if isinstance(value, str) else None


def nba_schedule_signature(game):
    return (dt(game["start"]), nba_team_name(game.get("home")), nba_team_name(game.get("away")))


def same_nba_slot(a, b):
    return (a.astimezone(BOG).date() == b.astimezone(BOG).date()
            or abs(a-b) <= timedelta(hours=6))


def missing_nba_fixtures(primary, candidates):
    """Display-only union with known identities and conservative conflict handling.

    Primary keeps its own time, prices, and tracker. Never merge stats or odds
    across providers. A second record involving either franchise in the same
    slot is ambiguous; do not display it as an additional event.
    """
    try:
        existing = [nba_schedule_signature(g) for g in primary]
        alternate = [(g, nba_schedule_signature(g)) for g in candidates]
    except (KeyError, TypeError, ValueError, AttributeError):
        return []
    verified = [(g, (t,h,a)) for g,(t,h,a) in alternate if h and a and h != a]
    missing = []
    for i, (game, (t,h,a)) in enumerate(verified):
        teams = {h,a}
        if any(same_nba_slot(t,pt) and (not ph or not pa or teams & {ph,pa})
               for pt,ph,pa in existing):
            continue
        if any(j != i and same_nba_slot(t,pt) and teams & {ph,pa}
               for j,(_, (pt,ph,pa)) in enumerate(verified)):
            continue
        missing.append(game)
    return missing


def nba_fixture_previews(upcoming, snapshot, now):
    """Historical sample in the existing source-separated temporary cache.

    Nothing here establishes an active roster or a confirmed injury. Only
    completed games with a verified team identity enter the sample.
    """
    if not snapshot or not upcoming:
        return upcoming
    games = []
    team_keys = {}
    for g in snapshot.get("games", []):
        if g.get("status") != "finished" or dt(g["start"]) >= now:
            continue
        h,a = nba_team_name(g.get("home")),nba_team_name(g.get("away"))
        if not h or not a or h == a:
            continue
        games.append(g)
        for side, team in (("home",h), ("away",a)):
            key = g.get(side+"_key")
            if key:
                team_keys.setdefault(key,set()).add(team)

    # Exclude historical same-franchise/same-day conflicts before computing
    # player averages, even if a provider's kickoff time was corrected.
    appearances = {}
    for index,g in enumerate(games):
        day=dt(g["start"]).astimezone(BOG).date()
        for side in ("home","away"):
            appearances.setdefault((day,nba_team_name(g[side])),[]).append(index)
    rejected=set()
    for indexes in appearances.values():
        if len(indexes)>1 and any(games[i]!=games[indexes[0]] for i in indexes[1:]):
            rejected.update(indexes)
    games=[g for i,g in enumerate(games) if i not in rejected]

    grouped = {}
    for row in trend_rows(games,5,"all",now):
        team = nba_team_name(row.get("team"))
        key = row["games"][0]["team_key"]
        if not team or team_keys.get(key) != {team}:
            continue
        # Reject box rows with unknown/wrong home-away assignment.
        if any(g.get("venue") not in ("home","away") or nba_team_name(g.get("team")) != team
               for g in row["games"]):
            continue
        triples = next((x for x in row["shooting"] if x["label"]=="Triples"),{})
        n = triples.get("n",0)
        player = {k:row[k] for k in ("name","pts","reb","ast","pra","minutes","count")}
        player.update(tpm=round(triples["hits"]/n,1) if n else None, tpm_n=n,
                      last=row["games"][0]["day"],
                      entity=hashlib.sha256(json.dumps([key,row["name"].casefold()],ensure_ascii=False).encode()).hexdigest()[:24])
        grouped.setdefault(team,[]).append(player)

    team_games = {}
    for g in games:
        h,a = nba_team_name(g["home"]),nba_team_name(g["away"])
        score = g.get("score")
        if not isinstance(score,list) or len(score)!=2 or any(type(v)!=int or not 0<=v<=400 for v in score):
            continue
        t = dt(g["start"])
        for team,other,own,allowed in ((h,a,score[0],score[1]),(a,h,score[1],score[0])):
            team_games.setdefault(team,[]).append((t,other,own,allowed))

    def team_preview(value):
        team = nba_team_name(value)
        rows = sorted(grouped.get(team,[]),key=lambda p:(-p["minutes"],-p["count"],p["name"]))
        # Treat differing scores/times for the same local day as a conflict.
        daily = {}
        for t,other,own,allowed in team_games.get(team,[]):
            daily.setdefault(t.astimezone(BOG).date(),set()).add((t,other,own,allowed))
        recent = sorted((next(iter(items)) for items in daily.values() if len(items)==1),reverse=True)[:5]
        n = len(recent)
        return dict(team=value,players=rows[:20],total=len(rows),games=n,
                    scored=round(sum(r[2] for r in recent)/n,1) if n else None,
                    allowed=round(sum(r[3] for r in recent)/n,1) if n else None)

    return [dict(g,player_preview=[team_preview(g["home"]),team_preview(g["away"])],
                 preview_captured=snapshot.get("captured")) for g in upcoming]


def supplement_matchday(scope,now,upcoming,finals,snapshot):
    """NBA conservative upcoming union; other scopes/finals retain empty-phase fallback.
    Primary odds/score data remain untouched; supplemental records have no prices.
    """
    if not snapshot or scope not in SCOPES:
        return upcoming,finals,False
    view=display(scope,now,snapshot)
    def card(g):
        result={k:g[k] for k in ("home","away","start")}
        result["when"]=dt(g["start"]).astimezone(BOG).strftime("%d/%m/%Y · %H:%M")
        result["supplemental"]=True
        if g.get("id"):
            result["tracker_id"]=hashlib.sha256(("supplement:"+str(g["id"])).encode()).hexdigest()[:32]
        if "score" in g:
            result["score"]=g["score"]
        return result
    used=False
    if not upcoming and view["upcoming"]:
        upcoming=[card(g) for g in view["upcoming"]]
        used=True
    elif scope == "nba" and view["upcoming"]:
        extra = missing_nba_fixtures(upcoming, view["upcoming"])
        if extra:
            upcoming = sorted([*upcoming, *(card(g) for g in extra)], key=lambda g:dt(g["start"]))
            used = True
    if not finals and view["finals"]:
        finals=[card(g) for g in view["finals"]]
        used=True
    return upcoming,finals,used

def comparison(players, left, right):
    """Resolve stable player/team pairs even when query filters change."""
    roster = {}
    for p in players:
        if not p.get("games"):
            continue
        identity = [p["games"][0]["team_key"], p["name"].casefold()]
        code = hashlib.sha256(json.dumps(identity).encode()).hexdigest()[:20]
        roster[code] = p
    choices = sorted(((k, p["name"]+" · "+p["team"]) for k,p in roster.items()),
                     key=lambda pair:pair[1].casefold())
    result = dict(roster=choices, left=left, right=right, pair=None, warning="")
    if not left and not right:
        return result
    if left not in roster or right not in roster or left == right:
        result["warning"]="Selecciona dos jugadores distintos disponibles en esta captura."
        return result
    a,b=roster[left],roster[right]
    stats=[]
    for key,label in (("pts","Puntos"),("reb","Rebotes"),("ast","Asistencias"),
                      ("pra","PRA"),("minutes","Minutos")):
        x,y=a[key],b[key]
        limit=max(x,y,1)
        stats.append((label,x,y,round(x*100/limit),round(y*100/limit)))
    result.update(pair=(a,b),stats=stats)
    return result


def page():
    from flask import render_template, request
    from personal_access import personal_mode_enabled
    scope=request.args.get("liga","nba")
    if scope not in TITLES:
        return "Competición no disponible",404
    now=datetime.now(UTC)
    if request.method=="GET":
        schedule(scope)
    def stamp(value):
        return dt(value).astimezone(BOG).strftime("%d/%m/%Y · %H:%M") if value else "Sin captura"
    window={"5":5,"10":10,"20":20}.get(request.args.get("ventana"),5)
    venue = {"all":"all","home":"home","away":"away"}.get(request.args.get("localia"),"all")
    view=display(scope,now,get_snapshot(scope,now),window,venue)
    view.update(window=window,venue=venue,german=scope in GERMAN)
    query=request.args.get("jugador","")[:100].strip()
    view["max_sample"]=max((p["count"] for p in view["players"]),default=0)
    view["player_total"]=len(view["players"])
    if scope=="nba":
        view.update(comparison(view["players"],request.args.get("a","")[:20],request.args.get("b","")[:20]))
    if query:
        view["players"]=[item for item in view["players"] if query.casefold() in (item["name"]+" "+item["team"]).casefold()]
    return render_template("multi_source.html",scope=scope,titles=TITLES,credit=CREDITS[provider_for(scope)],
                           stamp=stamp,query=query,private=personal_mode_enabled(),**view)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--database",required=True)
    parser.add_argument("--scope",choices=list(TITLES)+["all"],default="all")
    args=parser.parse_args()
    for scope in TITLES if args.scope=="all" else [args.scope]:
        data=refresh(args.database,scope)
        info=display(scope,datetime.now(UTC),data)
        print(scope, json.dumps({key:info[key] for key in ("game_count","final_count","box_count","captured","partial","teams_read","teams_expected")},ensure_ascii=False))



