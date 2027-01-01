"""Reviewed CC BY 4.0 sample only. No paid rows or player identification."""
from collections import Counter
import csv
from datetime import date
import hashlib
import io
import math
import re

from app.db import db_session
from golden_data.history_window import history_start

REV = "9eba2ade435ce27b4f3dcbd5aafc6bfbcd52d534"
SHA = "bbb2ab531f269a1eafff89e240086a4d17999114b582825ba4338986c6770fde"
SOURCE = "https://github.com/lathise2025/table-tennis-elo-dataset/tree/"+REV


def parse(raw, today):
    if hashlib.sha256(raw).hexdigest() != SHA:
        raise ValueError("unreviewed sample")
    return validate(list(csv.DictReader(io.StringIO(raw.decode("utf-8")))), today)


def validate(rows, today):
    def key(r):
        return (r["date"],r["league"],*sorted((r["player_a"],r["player_b"])))
    pairs = Counter(map(key, rows))
    ids = set()
    for r in rows:
        mid, a, b = (r[k] for k in ("match_id","player_a","player_b"))
        if a == b or mid in ids or not all(re.fullmatch("[a-f0-9]{12}",x) for x in (mid,a,b)):
            raise ValueError("invalid identifiers")
        ids.add(mid)
        day = date.fromisoformat(r["date"])
        if not history_start(today,"table_tennis") <= day <= today or pairs[key(r)] != 1:
            continue
        x,y = int(r["sets_a"]), int(r["sets_b"])
        if min(x,y)<0 or x==y or max(x,y) not in (3,4):
            continue
        e,f,p = (float(r[k]) for k in ("elo_a_pre","elo_b_pre","p_model"))
        if r["winner"] != ("A" if x>y else "B") or not 0<=p<=1 or not all(map(math.isfinite,(e,f))):
            raise ValueError("invalid result")
        yield (mid,day.isoformat(),r["league"],a,b,x,y,e,f,p,REV)


def summary(target,today):
    with db_session(target) as db:
        return [dict(r) for r in db.execute("""
            SELECT league, COUNT(*) AS n, MIN(played) AS first_day, MAX(played) AS last_day,
                   SUM(CASE WHEN sets_a+sets_b=5 AND (sets_a=3 OR sets_b=3) THEN 1 ELSE 0 END) AS fifth,
                   SUM(CASE WHEN sets_a=3 OR sets_b=3 THEN 1 ELSE 0 END) AS best5
            FROM golden_tt_sample WHERE revision=? AND played BETWEEN ? AND ?
            GROUP BY league ORDER BY n DESC,league""",
            (REV,history_start(today,"table_tennis").isoformat(),today.isoformat())).fetchall()]
