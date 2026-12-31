"""Private daily extension. No public feeds or event-level exports."""
import logging
import os
from datetime import date, datetime, timezone, timedelta

import requests

from app.db import db_session, is_postgres
from app.v4data import quota
from golden_data.market_journal import save_capture
from golden_data.matchday import instant
from golden_data.tennis_scores import TENNIS_SCORE_KEYS
from golden_data.history_window import history_start

LOG = logging.getLogger(__name__)
# EuroLeague scores are available on the existing free Odds API subscription.
# Keep the same two league calls/day and all existing shared credit limits.
# Never use Euroleague's restricted official statistics or infer player boxes.
LEAGUES = {"nfl":"americanfootball_nfl","nhl":"icehockey_nhl","mlb":"baseball_mlb",
           "euroleague":"basketball_euroleague"}
SERIES = {
    "tennis": ("Wimbledon", "Q107283026 Q113129382 Q121046430 Q127119087 Q135443554"),
    "table_tennis": ("World Table Tennis Championships", "Q66361273 Q110101625 Q114352422 Q118499999 Q136681819"),
}
HEADERS = {"User-Agent":"GoldenTipsAnalytics/1.0 (https://github.com/ericksuarezdev/golden-tips-analytics/issues)"}


def record(target, sport, now, state, eligible=0, inserted=0):
    source = "wikidata" if sport in SERIES else "the-odds-api"
    with db_session(target) as db:
        db.execute("""INSERT INTO golden_capture_runs
            (sport,source,observed_at,state,eligible,inserted)
            VALUES (?,?,?,?,?,?) ON CONFLICT DO NOTHING""",
            (sport,source,now.isoformat(),state,eligible,inserted))


def provider_key(league):
    if league in LEAGUES:
        return LEAGUES[league]
    if league in TENNIS_SCORE_KEYS:
        return league
    raise ValueError("unsupported score competition")


def assessed_finals(data, sport, now):
    if not isinstance(data,list) or len(data)>500:
        raise ValueError("invalid response")
    expected_key = provider_key(sport)
    games = {}
    conflicts = set()
    rejected = 0
    for row in data:
        # Ignore legitimate scheduled/live events. A malformed record or
        # invalid completed event is a partial/invalid capture, not success.
        if isinstance(row,dict) and row.get("completed") is False:
            continue
        try:
            if row["sport_key"] != expected_key or row["completed"] is not True:
                raise ValueError("unexpected completed event")
            key = row["id"]
            start = instant(row["commence_time"])
            if not isinstance(key,str) or not 1<=len(key)<=128 or not now-timedelta(days=3)<=start<now:
                raise ValueError("invalid key or start")
            home, away = row["home_team"], row["away_team"]
            if home==away or not all(isinstance(n,str) and 0<len(n.strip())<=100 for n in (home,away)):
                raise ValueError("invalid teams")
            scores = row["scores"]
            if len(scores)!=2 or not all(str(s["score"]).isascii() and str(s["score"]).isdigit() for s in scores):
                raise ValueError("invalid scores")
            by_name = {s["name"]:int(s["score"]) for s in scores}
            pair = [by_name[home],by_name[away]]
            if max(pair)>=500 or (sport=="euroleague" and pair[0]==pair[1]):
                raise ValueError("invalid final")
            game = dict(start=start.isoformat(),home=home,away=away,score=pair)
            if key in games and games[key]!=game:
                conflicts.add(key)
            games[key] = game
        except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
            rejected += 1
    return {k:v for k,v in games.items() if k not in conflicts}, rejected + len(conflicts)


def finals(data, sport, now):
    return assessed_finals(data, sport, now)[0]


def order(day, active):
    pool = [sport for sport in LEAGUES if sport in active]
    if not pool:
        return []
    # With four stable active competitions, the previous stride of one
    # allowed 72-hour gaps between visits. Two slots with stride two visit
    # every active competition across any two consecutive cycles.
    offset = (2*day.toordinal())%len(pool)
    return (pool[offset:]+pool[:offset])[:2]


def score_order(day, active):
    # Core schedule is unchanged. Only use tennis tournaments in otherwise
    # unused slots, preserving the shared two-request daily ceiling.
    core = order(day, active)
    spare = 2-len(core)
    candidates = [key for key in TENNIS_SCORE_KEYS if key in active]
    if not spare or not candidates:
        return core
    offset = (spare*day.toordinal())%len(candidates)
    return core+(candidates[offset:]+candidates[:offset])[:spare]


def active_leagues(secret):
    response = requests.get("https://api.the-odds-api.com/v4/sports/",
        params={"apiKey":secret}, timeout=(4,8), allow_redirects=False)
    if response.status_code!=200:
        raise ValueError("catalog unavailable")
    keys={r["key"] for r in response.json() if r.get("active") is True}
    if not keys:
        raise ValueError("empty catalog")
    return [sport for sport,key in LEAGUES.items() if key in keys] + [key for key in TENNIS_SCORE_KEYS if key in keys]


def score_batch(target, sport, now, secret):
    key = provider_key(sport)
    day = now.date().isoformat()
    try:
        quota(target, [("extended-"+sport+"-"+day,2),("extended-"+day,4),
                       ("extended-"+day[:7],108),("odds-"+day,15),("odds-"+day[:7],450)],2)
    except ValueError:
        record(target,sport,now,"quota")
        return
    response = requests.get("https://api.the-odds-api.com/v4/sports/"+key+"/scores/",
                            params={"apiKey":secret,"daysFrom":3}, timeout=(4,10), allow_redirects=False)
    if response.status_code!=200:
        record(target,sport,now,"http_"+str(response.status_code))
        return
    data = response.json()
    games, rejected = assessed_finals(data,sport,now)
    if not games and rejected:
        record(target,sport,now,"invalid_finals")
        return
    n = save_capture(target,sport,"scores",now,games) if games else 0
    state = "partial" if rejected else "ok" if games else "no_finals"
    record(target,sport,now,state,len(games),n)


def claim_day(entity, prop):
    # Wimbledon records P580/P582 as qualifiers on the P585 year.
    claims = entity.get("claims", {})
    snaks = [statement.get("mainsnak", {}) for statement in claims.get(prop, [])
             if statement.get("rank") != "deprecated"]
    for statement in claims.get("P585", []):
        if statement.get("rank") != "deprecated":
            snaks.extend(statement.get("qualifiers", {}).get(prop, []))
    values = set()
    for snak in snaks:
        value = snak.get("datavalue", {}).get("value", {})
        if value.get("precision")==11 and value.get("time","").startswith("+"):
            values.add(date.fromisoformat(value["time"][1:11]))
    return next(iter(values)) if len(values)==1 else None


def editions(target, sport, now, entities):
    series, ids = SERIES[sport]
    today = now.date()
    cutoff=history_start(today,sport)
    eligible = inserted = outside = 0
    with db_session(target) as db:
        for key in ids.split():
            entity=entities.get(key,{})
            if entity.get("id")!=key:
                continue
            start,end=claim_day(entity,"P580"),claim_day(entity,"P582")
            if start and end and start<=end<cutoff:
                outside+=1
                continue
            if not start or not end or not cutoff<=start<=end<=today or (end-start).days>31:
                continue
            eligible+=1
            inserted+=db.execute("""INSERT INTO golden_competition_editions
                (source,entity,sport,series,starts,ends,license,observed_at)
                VALUES (?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING""",
                ("wikidata",key,sport,series,start.isoformat(),end.isoformat(),"CC0-1.0",now.isoformat())).rowcount
    record(target,sport,now,"ok" if eligible and eligible==len(ids.split())-outside else "partial" if eligible else "no_dates",
           eligible,inserted)


def sync():
    target = os.getenv("GOLDEN_DAY_DATABASE_URL") or os.getenv("DATABASE_URL","")
    if (os.getenv("RENDER")!="true" or not is_postgres(target) or
            any(os.getenv(k,"1")!="1" for k in ("GOLDEN_DAY","GOLDEN_DAY_AUTO","GOLDEN_EXTENDED"))):
        return
    now = datetime.now(timezone.utc)
    try:
        sync_scores(target, now)
    except Exception as exc:
        LOG.warning("Score rotation %s", type(exc).__name__)
    sync_editions(target, now)


def sync_scores(target, now):
    secret = os.getenv("THE_ODDS_API_KEY")
    try:
        quota(target,[("extended-run-"+now.date().isoformat(),1)],1)
    except ValueError:
        return
    try:
        active = active_leagues(secret) if secret else []
    except Exception as exc:
        LOG.warning("League catalog %s",type(exc).__name__)
        active = None
    selected = score_order(now.date(),active or [])
    # Do not write an offseason row for every tournament every day; include
    # tennis attempts only for explicitly active score-enabled competitions.
    for sport in list(LEAGUES) + [key for key in TENNIS_SCORE_KEYS if key in (active or [])]:
        try:
            if not secret:
                record(target,sport,now,"no_key")
            elif active is None:
                record(target,sport,now,"catalog_error")
            elif sport not in active:
                record(target,sport,now,"offseason")
            elif sport not in selected:
                record(target,sport,now,"rotation")
            else:
                score_batch(target,sport,now,secret)
        except Exception as exc:
            LOG.warning("Extended %s %s",sport,type(exc).__name__)
            record(target,sport,now,"error")


def sync_editions(target, now):
    try:
        quota(target,[("wd-editions-v2-"+now.date().isoformat(),1)],1)
    except ValueError:
        return
    try:
        ids = "|".join(q for _,group in SERIES.values() for q in group.split())
        res=requests.get("https://www.wikidata.org/w/api.php",headers=HEADERS,timeout=(4,15),
            params={"action":"wbgetentities","ids":ids,"format":"json","props":"claims"},
            allow_redirects=False)
        if res.status_code!=200:
            raise ValueError("Wikidata unavailable")
        entities=res.json()["entities"]
    except Exception as exc:
        LOG.warning("Edition feed %s",type(exc).__name__)
        for sport in SERIES:
            record(target,sport,now,"error")
        return
    for sport in SERIES:
        try:
            editions(target,sport,now,entities)
        except Exception as exc:
            LOG.warning("Edition %s %s",sport,type(exc).__name__)
            record(target,sport,now,"error")

