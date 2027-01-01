"""Budget-limited, private NBA player-prop snapshots.

Only normalized over/under comparisons; no provider feed, API key, or public raw export.
The free-tier budget permits two event-market credits per UTC day, if available.
Reserve one for the next-day preview and one for matchday; never raise the cap.
"""
import json
import math
import re
from datetime import timedelta, timezone
from collections import defaultdict
from statistics import mean
from app.db import db_session, is_postgres

# Provider-documented two-sided, non-DFS markets only. Yes/No and
# categorical outcomes require a different schema; never treat them as O/U.
MARKETS = (
    "player_points", "player_rebounds", "player_assists", "player_threes",
    "player_points_rebounds_assists", "player_points_rebounds",
    "player_points_assists", "player_rebounds_assists",
    "player_blocks", "player_steals", "player_blocks_steals", "player_turnovers",
    "player_points_q1", "player_rebounds_q1", "player_assists_q1",
    "player_field_goals", "player_frees_made", "player_frees_attempts",
    "player_points_alternate", "player_rebounds_alternate",
    "player_assists_alternate", "player_threes_alternate",
    "player_blocks_alternate", "player_steals_alternate",
    "player_turnovers_alternate", "player_points_assists_alternate",
    "player_points_rebounds_alternate", "player_rebounds_assists_alternate",
    "player_points_rebounds_assists_alternate",
)
# Keep requested markets at two per day, within the existing shared quota.
_ROTATING = MARKETS + ("player_points",)
ROTATION = tuple(zip(_ROTATING[::2], _ROTATING[1::2]))
BOG = timezone(timedelta(hours=-5))
# Frequent user-requested core markets. Rotate the broader authorized catalog
# periodically as well; no market is removed from MARKETS.
CORE = ("player_rebounds", "player_assists", "player_threes",
        "player_points_rebounds_assists", "player_field_goals")
SECONDARY = tuple(m for m in MARKETS if m != "player_points")

def parse_time(value):
    from datetime import datetime
    dt=datetime.fromisoformat(value.replace("Z","+00:00"))
    if dt.tzinfo is None:
        raise ValueError("missing offset")
    return dt.astimezone(timezone.utc)

def market_keys(now):
    day=now.astimezone(timezone.utc).date().toordinal()
    # Every fourth day, explore a broader market. Points get the pregame
    # slot every day; the afternoon slot rotates the second metric.
    second=SECONDARY[(day//4) % len(SECONDARY)] if day%4==0 else CORE[day % len(CORE)]
    return ("player_points",second)


def capture_slot(now):
    local=now.astimezone(BOG)
    # UTC resets at 19:00 in Colombia. That credit belongs to tomorrow,
    # not the last match tonight. Preserve a second credit for matchday.
    if local.hour>=19:
        return "preview",local.date()+timedelta(days=1)
    if local.hour<12:
        return "preview",local.date()
    return "matchday",local.date()


def choose_event(games, now):
    slot,day=capture_slot(now)
    verified=[]
    for event_id,game in games.items():
        try:
            if not re.fullmatch(r"[a-f0-9]{32}",event_id):
                continue
            start=parse_time(game["start"])
            if (start.astimezone(BOG).date()==day
                    and now+timedelta(minutes=30) <= start <= now+timedelta(hours=30)):
                verified.append((start,event_id,game))
        except (KeyError,TypeError,ValueError,AttributeError):
            continue
    return min(verified,key=lambda x:(x[0],x[1])) if verified else None

def aggregate(data, event_id, game, markets, now):
    if (not isinstance(data,dict) or data.get("id")!=event_id or data.get("sport_key")!="basketball_nba"
            or data.get("home_team")!=game["home"] or data.get("away_team")!=game["away"]
            or parse_time(data["commence_time"])!=parse_time(game["start"])):
        raise ValueError("event mismatch")
    if parse_time(game["start"]) <= now:
        return []
    groups=defaultdict(dict)
    for book in data.get("bookmakers",[]):
        try:
            book_id=book["key"]
            title=book["title"]
            if not isinstance(book_id,str) or not book_id or not isinstance(title,str):
                continue
            for market in book.get("markets",[]):
                key=market.get("key")
                if key not in markets:
                    continue
                updated=parse_time(market.get("last_update") or book["last_update"])
                if not timedelta(0)<=now-updated<=timedelta(hours=12):
                    continue
                lines=defaultdict(dict)
                duplicates=set()
                for item in market.get("outcomes",[]):
                    name=item.get("description")
                    side=item.get("name")
                    point=item.get("point")
                    price=item.get("price")
                    if (not isinstance(name,str) or not 0<len(name.strip())<=100 or not name.isprintable()
                            or side not in ("Over","Under") or type(point) not in (int,float)
                            or type(price) not in (int,float) or not math.isfinite(point) or not math.isfinite(price)
                            or not 0<=point<500 or not 1<price<10000):
                        continue
                    pair=(name.strip(),float(point))
                    if side in lines[pair]:
                        duplicates.add(pair)
                    lines[pair][side]=float(price)
                for pair,quotes in lines.items():
                    if pair in duplicates or set(quotes)!={"Over","Under"}:
                        continue
                    over,under=quotes["Over"],quotes["Under"]
                    probability=(1/over)/(1/over+1/under)
                    groups[(key,*pair)][book_id]=(over,under,probability,updated,title[:60])
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
            continue
    result=[]
    for (metric,player,line),books in sorted(groups.items()):
        if len(books)<2:
            continue
        rows=list(books.values())
        o=max(rows,key=lambda r:r[0])
        u=max(rows,key=lambda r:r[1])
        result.append(dict(metric=metric,player=player,line=line,book_count=len(rows),
                           over_price=o[0],under_price=u[1],over_book=o[4],under_book=u[4],
                           over_probability=mean(r[2] for r in rows),
                           oldest=min(r[3] for r in rows).isoformat()))
    return result

def store(target,event_id,game,now,rows):
    if not rows:
        return 0
    with db_session(target) as db:
        if not is_postgres(target):
            db.execute("""CREATE TABLE IF NOT EXISTS golden_player_prop_observations (
            source TEXT NOT NULL,event_id TEXT NOT NULL,observed_at TEXT NOT NULL,
            start_time TEXT NOT NULL,home_team TEXT NOT NULL,away_team TEXT NOT NULL,
            metric TEXT NOT NULL,player TEXT NOT NULL,line REAL NOT NULL,payload TEXT NOT NULL,
            PRIMARY KEY(source,event_id,observed_at,metric,player,line))""")
        count=0
        for row in rows:
            cursor=db.execute("""INSERT INTO golden_player_prop_observations
                VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING""",
                ("the-odds-api",event_id,now.isoformat(),game["start"],game["home"],game["away"],
                 row["metric"],row["player"],row["line"],json.dumps(row,allow_nan=False,ensure_ascii=False)))
            count+=max(0,cursor.rowcount)
        return count

def capture(target,secret,games,now):
    """One market per slot. Preserve the existing daily/monthly shared caps.

    The two slots provide separate pregame opportunities without consuming
    both credits for yesterday's game at the UTC rollover.
    """
    from app.v4data import quota
    import requests
    chosen=choose_event(games,now)
    if not chosen:
        return 0
    _,event_id,game=chosen
    if is_postgres(target):
        # Do not spend credits on props that cannot be persisted.
        with db_session(target) as db:
            ready = db.execute("""
                SELECT coalesce(has_table_privilege(
                    to_regclass('golden_player_prop_observations'), 'INSERT'
                ), false) AS writable
            """).fetchone()
        if not ready["writable"]:
            raise RuntimeError("Player prop storage unavailable")
    day=now.astimezone(timezone.utc).date().isoformat()
    slot,_=capture_slot(now)
    daily=market_keys(now)
    markets=(daily[0] if slot=="preview" else daily[1],)
    try:
        quota(target,[(f"golden-props-slot-{day}-{slot}",1),
                      (f"golden-props-{day}",2),(f"golden-props-{day[:7]}",62),
                      ("odds-"+day,15),("odds-"+day[:7],450)],len(markets))
    except ValueError:
        return 0
    response=requests.get(f"https://api.the-odds-api.com/v4/sports/basketball_nba/events/{event_id}/odds",
                          params=dict(apiKey=secret,regions="us",markets=",".join(markets),oddsFormat="decimal"),
                          timeout=(3,6),allow_redirects=False)
    if response.status_code!=200:
        return 0
    rows=aggregate(response.json(),event_id,game,markets,now)
    return store(target,event_id,game,now,rows)

