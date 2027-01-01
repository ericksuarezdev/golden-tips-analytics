"""Aggregated match-day views. Never serve odds JSON or user-selected upstream URLs."""
import hashlib
import logging
import math
import os
import json
from datetime import datetime, timedelta, timezone
from statistics import mean
from threading import Lock
import requests
from flask import render_template, request
from app.db import db_session, is_postgres

LEAGUES = {"epl": ("Premier League", "soccer_epl"),
           "nba": ("NBA", "basketball_nba"),
           "laliga": ("La Liga", "soccer_spain_la_liga")}
UTC = timezone.utc
BOG = timezone(timedelta(hours=-5))
log = logging.getLogger(__name__)
locks = {key: Lock() for key in LEAGUES}


def instant(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("Missing time zone")
    return dt.astimezone(UTC)


def stamp(dt):
    return dt.astimezone(BOG).strftime("%d/%m/%Y · %H:%M")


def reserve(target, league, kind, now):
    """One cross-process reservation per slot, including failed attempts."""
    cost = 2 if kind == "scores" else 1
    date = now.date().isoformat()
    slot = date + ("-pm" if kind == "odds" and now.hour >= 12 else "-am")
    limits = [(f"journey-{league}-{kind}-{slot}", cost),
              ("journey-"+date, 12), ("journey-"+date[:7], 372),
              ("odds-"+date, 15), ("odds-"+date[:7], 450)]
    from app.v4data import quota
    try:
        quota(target, limits, cost)
        return True
    except ValueError:
        return False


def compare(event, now, nba):
    names = [event["home_team"], event["away_team"]]
    if not nba:
        names.insert(1, "Draw")
    books = {}
    for book in event.get("bookmakers", []):
        for market in book.get("markets", []):
            if market["key"] != "h2h":
                continue
            updated = instant(market.get("last_update") or book["last_update"])
            if not timedelta(0) <= now-updated <= timedelta(hours=12):
                continue
            prices = {o["name"]: o["price"] for o in market["outcomes"]}
            if set(prices) != set(names):
                continue
            values = [prices[n] for n in names]
            if not all(type(p) in (float, int) and 1 < p < 10000 and math.isfinite(p) for p in values):
                continue
            total = sum(1/p for p in values)
            books[book["key"]] = (str(book["title"])[:60], values, [1/p/total for p in values], updated)
    if len(books) < 2:
        return None
    rows = []
    for i, label in enumerate(["Local", "Visitante"] if nba else ["Local", "Empate", "Visitante"]):
        best = max(books.values(), key=lambda b: b[1][i])
        rows.append(dict(label=label, price=best[1][i], book=best[0],
                         avg=mean(b[1][i] for b in books.values()),
                         probability=mean(b[2][i] for b in books.values())))
    return dict(count=len(books), rows=rows, oldest=min(b[3] for b in books.values()).isoformat())


def normalize(data, league, kind, now):
    if not isinstance(data, list) or len(data)>500:
        raise ValueError("Invalid response")
    games = {}
    for event in data:
        try:
            if event["sport_key"] != LEAGUES[league][1]:
                continue
            start = instant(event["commence_time"])
            if not now-timedelta(days=3) <= start <= now+timedelta(days=7):
                continue
            a,b = event["home_team"],event["away_team"]
            if not all(isinstance(t,str) and 0<len(t)<=100 for t in (a,b)) or a==b:
                continue
            row = dict(home=a,away=b,start=start.isoformat())
            if kind=="odds":
                if start<=now:
                    continue
                row["market"]=compare(event,now,league=="nba")
            elif event.get("completed") is True and start<=now:
                scores = {s["name"]:int(s["score"]) for s in event["scores"]}
                if not all(0<=scores[t]<500 for t in (a,b)):
                    continue
                row["score"]=[scores[a],scores[b]]
            elif start<=now:
                continue
            games[event["id"]]=row
        except (TypeError,ValueError,KeyError,AttributeError,OverflowError):
            continue
    return games


def add_movement(games, previous, now):
    """Compare two pregame consensus snapshots, without retaining raw feeds."""
    captured, prior = previous
    if not captured or not timedelta(0) < now - captured <= timedelta(hours=36):
        return
    for key, game in games.items():
        old = prior.get(key)
        if not old or any(game[field] != old.get(field) for field in ("home", "away", "start")):
            continue
        market, before = game.get("market"), old.get("market")
        if not market or not before:
            continue
        rows, baseline = market["rows"], before["rows"]
        if [r["label"] for r in rows] != [r["label"] for r in baseline]:
            continue
        market["compared_at"] = stamp(captured)
        market["previous_count"] = before["count"]
        for row, original in zip(rows, baseline):
            change = round(100 * (row["probability"] - original["probability"]), 1)
            row["delta"] = change or 0.0


def refresh(target, secret, league, kind, now):
    name="golden-day-v1-"+league+"-"+kind
    with db_session(target) as db:
        old=db.execute("SELECT updated,data FROM model_cache WHERE name=?", (name,)).fetchone()
    previous=(instant(old["updated"]), json.loads(old["data"])) if old else (None,{})
    if old and now-previous[0]<timedelta(hours=10 if kind=="odds" else 20):
        return previous
    if not reserve(target,league,kind,now):
        return previous
    try:
        params={"regions":"us","markets":"h2h","oddsFormat":"decimal"} if kind=="odds" else {"daysFrom":3}
        url=f"https://api.the-odds-api.com/v4/sports/{LEAGUES[league][1]}/{kind}/"
        response=requests.get(url,params=dict(params,apiKey=secret),timeout=(3,6),allow_redirects=False)
        if response.status_code!=200:
            log.warning("Golden day %s %s HTTP %s",league,kind,response.status_code)
            return previous
        games=normalize(response.json(),league,kind,now)
        if kind == "odds":
            add_movement(games, previous, now)
        with db_session(target) as db:
            db.execute("""INSERT INTO model_cache(name,updated,data) VALUES(?,?,?)
            ON CONFLICT(name) DO UPDATE SET updated=excluded.updated,data=excluded.data
            WHERE model_cache.updated < excluded.updated""", (name,now.isoformat(),json.dumps(games)))
        # The public cache remains available even if the optional historical write fails.
        try:
            from golden_data.market_journal import save_capture
            save_capture(target, league, kind, now, games,
                         calendar_receipt=os.getenv("GOLDEN_PERSONAL_MODE")=="1")
        except Exception as exc:
            log.warning("Golden historical capture %s %s %s", league, kind, type(exc).__name__)
        return now,games
    except Exception as exc:
        # HTTP exceptions may contain query credentials.
        log.warning("Golden day %s %s %s",league,kind,type(exc).__name__)
        return previous


def cards(scores, odds, now):
    rows={}
    for capture,events in (scores,odds):
        if not capture or not timedelta(0)<=now-capture<=timedelta(hours=36):
            continue
        for key,item in events.items():
            game=dict(item)
            game["tracker_id"]=hashlib.sha256(("day:"+str(key)).encode()).hexdigest()[:32]
            start=instant(game["start"])
            if "score" in game:
                if not timedelta(0)<=now-start<=timedelta(days=3):
                    continue
            elif start<=now or "score" in rows.get(key,{}):
                continue
            market=game.get("market")
            if market and not timedelta(0)<=now-instant(market["oldest"])<=timedelta(hours=12):
                game.pop("market")
            if game.get("market"):
                game["price_time"]=stamp(instant(market["oldest"]))
            game["when"]=stamp(start)
            rows[key]=game
    upcoming=sorted((g for g in rows.values() if "score" not in g),key=lambda g:g["start"])
    finals=sorted((g for g in rows.values() if "score" in g),key=lambda g:g["start"],reverse=True)
    return upcoming,finals


def freshness(captured, now, hours):
    if captured is None:
        return "Sin captura disponible"
    elapsed=now-captured
    if elapsed<timedelta(0) or elapsed>timedelta(hours=36):
        return "Captura no vigente"
    if elapsed>timedelta(hours=hours):
        return "Pendiente de actualización"
    return "Consulta disponible"


def matchday():
    league=request.args.get("liga","epl")
    if league not in LEAGUES:
        return "Competición no disponible",404
    target=os.getenv("GOLDEN_DAY_DATABASE_URL") or os.getenv("DATABASE_URL","")
    secret=os.getenv("THE_ODDS_API_KEY","")
    scores=odds=(None,{})
    if (request.method=="GET" and os.getenv("RENDER")=="true" and is_postgres(target)
            and secret and os.getenv("GOLDEN_DAY","1")=="1"):
        with locks[league]:
            for kind in ("odds","scores"):
                try:
                    batch=refresh(target,secret,league,kind,datetime.now(UTC))
                    # Treat a broken cache independently from the other market.
                    cards((None,{}),batch,datetime.now(UTC))
                    if kind=="odds":
                        odds=batch
                    else:
                        scores=batch
                except Exception as exc:
                    log.warning("Golden day storage %s %s",kind,type(exc).__name__)
    now=datetime.now(UTC)
    upcoming,finals=cards(scores,odds,now)
    supplemental_used = False
    from golden_data.multi_source import schedule, get_snapshot, supplement_matchday, nba_fixture_previews
    if request.method == "GET":
        schedule(league)
    snapshot=get_snapshot(league,now)
    upcoming, finals, supplemental_used = supplement_matchday(
        league, now, upcoming, finals, snapshot)
    if league=="nba" and os.getenv("GOLDEN_PERSONAL_MODE")=="1":
        upcoming=nba_fixture_previews(upcoming,snapshot,now)
    today=now.astimezone(BOG)
    day_today=today.strftime("%d/%m/%Y")
    day_tomorrow=(today+timedelta(days=1)).strftime("%d/%m/%Y")
    return render_template("matchday.html",league=league,leagues=LEAGUES,upcoming=upcoming,
                           finals=finals,stamp=stamp,supplemental_used=supplemental_used,day_today=day_today,day_tomorrow=day_tomorrow,
                           odds_status=freshness(odds[0],now,12),scores_status=freshness(scores[0],now,24),odds_time=odds[0],scores_time=scores[0])


def sync_current():
    """Once per archive refresh cycle, share the existing day quota and caches."""
    target = os.getenv("GOLDEN_DAY_DATABASE_URL") or os.getenv("DATABASE_URL", "")
    secret = os.getenv("THE_ODDS_API_KEY", "")
    if (os.getenv("RENDER") != "true" or os.getenv("GOLDEN_DAY", "1") != "1"
            or os.getenv("GOLDEN_DAY_AUTO", "1") != "1" or not secret or not is_postgres(target)):
        return
    try:
        from golden_data.replay_jornada import replay
        replay(target, datetime.now(UTC))
    except Exception as exc:
        log.warning("Golden replay unavailable %s", type(exc).__name__)
    nba_games = {}
    for league in LEAGUES:
        with locks[league]:
            for kind in ("scores", "odds"):
                try:
                    batch = refresh(target, secret, league, kind, datetime.now(UTC))
                    if league == "nba" and kind == "odds" and isinstance(batch, tuple) and isinstance(batch[1], dict):
                        nba_games = batch[1]
                except Exception as exc:
                    log.warning("Golden daily capture %s %s %s", league, kind, type(exc).__name__)

    if nba_games and os.getenv("GOLDEN_DAY_PROPS", "1") == "1":
        try:
            from golden_data.props_daily import capture
            capture(target, secret, nba_games, datetime.now(UTC))
        except Exception as exc:
            log.warning("Golden daily props %s", type(exc).__name__)



