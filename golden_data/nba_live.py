"""On-demand, private provisional lines. Never write them to historical tables."""
from datetime import datetime, timezone
import re
from threading import Lock
from time import monotonic

from app.db import db_session
from golden_data import detail_stats as detail

_lock = Lock()
_cache = {}


def reserve_live(target, now):
    # 13 daily archive credits x 31 days + 44 live <= 450 shared.
    month, day = now.strftime("%Y-%m"), now.strftime("%Y-%m-%d")
    with db_session(target) as db:
        for period, cap in ((month, detail.MONTHLY_CREDIT_LIMIT),
                            (month+"-live", 44), (day+"-live", 6)):
            if not db.execute("""INSERT INTO golden_detail_quota(source,period,used)
                    VALUES('dunkapi',?,2) ON CONFLICT(source,period) DO UPDATE
                    SET used=golden_detail_quota.used+2
                    WHERE golden_detail_quota.used+2<=? RETURNING used""",
                    (period, cap)).fetchone():
                raise LiveLimit()


class LiveLimit(Exception):
    pass


def age(stamp, now):
    if not isinstance(stamp, str):
        return None
    try:
        elapsed = (now-datetime.fromisoformat(stamp.replace("Z","+00:00"))).total_seconds()
        return int(max(0, elapsed)) if elapsed >= -30 else None
    except (ValueError, TypeError, OverflowError):
        return None


def count(value, limit=300):
    return value if type(value) is int and 0 <= value <= limit else None


def player(row, teams):
    if not isinstance(row, dict) or row.get("status") == "not_in_game":
        return None
    name = row.get("name") or row.get("player_name") or row.get("player")
    team = row.get("team")
    if not isinstance(name, str) or not name.strip() or team not in teams:
        return None
    stats = row.get("stats") if isinstance(row.get("stats"), dict) else row
    minutes = stats.get("minutes", stats.get("min"))
    if isinstance(minutes, str) and re.fullmatch(r"[0-9]{1,2}:[0-5][0-9]", minutes):
        m, s = map(int, minutes.split(":"))
        minutes = round(m+s/60, 1)
    if type(minutes) not in (int, float) or not 0 <= minutes <= 95:
        minutes = None
    line = {k: count(stats.get(k, stats.get(alias)), 150) for k, alias in
            (("pts","points"),("reb","rebounds"),("ast","assists"),
             ("tpm","fg3m"),("pf","fouls"))}
    for made,attempts,key in (("fgm","fga","field"),("tpm","tpa","three"),("ftm","fta","free")):
        m=count(stats.get(made,stats.get("fg3m") if key=="three" else None))
        a=count(stats.get(attempts,stats.get("fg3a") if key=="three" else None))
        if m is not None and a is not None and m<=a:
            line[key]=[m,a]
        elif key=="three" and a is not None and m is not None:
            line["tpm"]=None
    if all(v is None for v in line.values()):
        return None
    return dict(line, name=name.strip()[:80], team=team, minutes=minutes)


def normalize(payload, now, requested=None):
    if not isinstance(payload.get("games"), list):
        raise ValueError("unknown response")
    games = []
    for g in payload["games"][:24]:
        if not isinstance(g, dict) or g.get("status") != "live":
            continue
        gid = str(g.get("game_id", ""))
        if not re.fullmatch("[0-9]{1,18}", gid) or (requested and gid != requested):
            continue
        sides = [g.get(k) for k in ("away","home")]
        if not all(isinstance(t, dict) for t in sides):
            continue
        teams = [t.get("team") for t in sides]
        if teams[0] == teams[1] or not all(isinstance(t,str) and re.fullmatch("[A-Z]{2,4}", t) for t in teams):
            continue
        stamp = g.get("data_as_of")
        seconds = age(stamp, now)
        if seconds is None or seconds > 600:
            continue
        box = g.get("live_box") or {}
        lines, captured = [], None
        if isinstance(box,dict) and box.get("stage") == "live":
            then = box.get("captured_at")
            delta = age(then, now)
            rows = box.get("players")
            if delta is not None and delta <= 600 and isinstance(rows,list):
                captured = then
                lines = [p for r in rows[:50] if (p := player(r,teams))]
        clock = g.get("clock")
        if not isinstance(clock,str) or not re.fullmatch(r"(?:[0-9]|0[0-9]|1[01]):[0-5][0-9]|12:00",clock):
            clock = None
        games.append(dict(id=gid, teams=teams, scores=[count(t.get("score")) for t in sides],
                          period=count(g.get("period"),15), clock=clock, stamp=stamp,
                          captured=captured, players=lines, withheld=g.get("live_box_withheld") is True))
    return games


def read(target, gid=None):
    with _lock:
        now = datetime.now(timezone.utc)
        for key in (gid, None):
            cached = _cache.get(key)
            if cached and monotonic()-cached[0] < 30:
                games = []
                for g in cached[1]:
                    if (gid and gid != g["id"]) or age(g["stamp"],now)>600:
                        continue
                    if g["captured"] and age(g["captured"],now)>600:
                        g = dict(g, players=[], captured=None)
                    games.append(g)
                if key == gid or any(g["players"] for g in games):
                    return games
        args = {"include_players": True}
        if gid:
            args["game_id"] = gid
        data = detail.request_json(target,"dunkapi","get_live_scores",args,2,now)
        now = datetime.now(timezone.utc)
        games = normalize(data,now,gid)
        # Cache only the allowlisted fields, never the original provider body.
        _cache.clear()
        _cache[gid] = (monotonic(), games)
        return games
