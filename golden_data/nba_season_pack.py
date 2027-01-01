"""Immutable, private DunkAPI season sample; never player-game logs.
Only the reviewed provider ZIP is admitted. All values are source-separated
season aggregates or game finals; no data is exported or written to GitHub.
"""
from collections import Counter
import csv
from datetime import date, datetime, timezone
import hashlib
import io
import json
import math
from pathlib import Path
import zipfile

PREFIX="gd-dunkapi-season-pack-v1-nba-2025-26"
SHA256="f6a47deebbde038c0e9a1fe1c02575186ffd4aa27fd041e958a5cecc7c202f41"
SOURCE="https://sportsdatahq.com/data/dunkapi"
LICENSE="https://huggingface.co/datasets/sportsdatahq/basketball-nba-wnba-ncaa-2025-26/blob/main/DATA-LICENSE.md"
CREDIT="Data: DunkAPI (dunkapi.com)"
COUNTS={"games":1322,"players":661,"standings":30,"teams":30,"xpts":522}
STAGES={"regular":1230,"playoffs":85,"play-in":6,"cup final":1}
PLAYER_COUNTS=("games","starts","minutes","pts","reb","oreb","dreb","ast","stl","blk","tov","pf","fgm","fga","tpm","tpa","ftm","fta")
TEAM_COUNTS=("games","points","rebounds","assists","steals","blocks","turnovers","fgm","fga","tpm","tpa","ftm","fta")
STAND_COUNTS=("conference_rank","games","wins","losses","home_wins","home_losses","away_wins","away_losses","conf_wins","conf_losses","points_for","points_against")

def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",",":"), allow_nan=False)

def integer(value, lo=0, hi=100000):
    if not isinstance(value,str) or not value or not value.lstrip("-").isdigit():
        raise ValueError("invalid integer")
    n=int(value)
    if not lo<=n<=hi: raise ValueError("invalid integer range")
    return n

def decimal(value, lo=0, hi=100000):
    n=float(value)
    if not math.isfinite(n) or not lo<=n<=hi: raise ValueError("invalid decimal range")
    return n

def label(value):
    if not isinstance(value,str) or not 1<=len(value)<=120 or not value.isprintable() or value.strip()!=value:
        raise ValueError("invalid label")
    return value

def normalize(kind,row):
    if row.get("league")!="nba" or row.get("season")!="2026":
        raise ValueError("wrong sample scope")
    if kind=="games":
        day=date.fromisoformat(row["date"])
        if not date(2025,10,21)<=day<=date(2026,6,13) or row["stage"] not in STAGES:
            raise ValueError("wrong game season or stage")
        home,away=label(row["home_team"]),label(row["away_team"])
        h,a=integer(row["home_score"],1,300),integer(row["away_score"],1,300)
        if home==away or h==a: raise ValueError("invalid final")
        return dict(day=day.isoformat(),stage=row["stage"],home=home,away=away,score=[h,a],periods=integer(row["periods"],4,12))
    team=label(row["team"])
    if kind=="players":
        out=dict(player=label(row["player"]),team=team,position=label(row["position"]))
        out.update({k:integer(row[k]) for k in PLAYER_COUNTS})
        out.update({k:decimal(row[k],0,100) for k in ("ppg","rpg","apg","mpg")})
        if (not 1<=out["games"]<=110 or out["starts"]>out["games"] or
            out["fgm"]>out["fga"] or out["tpm"]>min(out["tpa"],out["fgm"]) or out["ftm"]>out["fta"] or
            out["pts"]!=2*out["fgm"]+out["tpm"]+out["ftm"] or out["reb"]!=out["oreb"]+out["dreb"]):
            raise ValueError("inconsistent player totals")
        for avg,total in (("ppg","pts"),("rpg","reb"),("apg","ast"),("mpg","minutes")):
            if abs(out[avg]-out[total]/out["games"])>.051: raise ValueError("inconsistent player average")
        return out
    if kind=="teams":
        out=dict(team=team,**{k:integer(row[k]) for k in TEAM_COUNTS})
        out.update(ppg=decimal(row["ppg"],0,300),elo_end_of_season=decimal(row["elo_end_of_season"]))
        if not 82<=out["games"]<=110 or out["points"]!=2*out["fgm"]+out["tpm"]+out["ftm"]:
            raise ValueError("inconsistent team totals")
        return out
    if kind=="standings":
        out=dict(team=team,conference=label(row["conference"]),**{k:integer(row[k]) for k in STAND_COUNTS})
        out.update(win_pct=decimal(row["win_pct"],0,1),point_diff=integer(row["point_diff"],-10000,10000))
        if (out["games"]!=82 or out["wins"]+out["losses"]!=82 or
            out["home_wins"]+out["away_wins"]!=out["wins"] or out["home_losses"]+out["away_losses"]!=out["losses"] or
            out["points_for"]-out["points_against"]!=out["point_diff"]):
            raise ValueError("inconsistent standings")
        return out
    if kind=="xpts":
        out=dict(player=label(row["player"]),team=team,shots=integer(row["shots"]),
                 three_point_attempts=integer(row["three_point_attempts"]))
        for k in ("expected_points","actual_points","expected_points_per_shot","points_per_shot","points_over_expected"):
            out[k]=decimal(row[k],-10000 if k=="points_over_expected" else 0)
        if out["shots"]<out["three_point_attempts"] or abs(out["actual_points"]-out["expected_points"]-out["points_over_expected"])>.15:
            raise ValueError("inconsistent expected points")
        return out
    raise ValueError("unsupported sample table")

def parse(path):
    raw=Path(path).read_bytes()
    if len(raw)>5_000_000 or hashlib.sha256(raw).hexdigest()!=SHA256:
        raise ValueError("unreviewed or changed sample")
    data={}
    with zipfile.ZipFile(io.BytesIO(raw)) as pack:
        if "DunkAPI Sample Data Licence" not in pack.read("DATA-LICENSE.md").decode():
            raise ValueError("missing reviewed license")
        for kind,count in COUNTS.items():
            member=f"dunkapi-nba-2026-{kind}.csv"
            info=pack.getinfo(member)
            if info.file_size>1_000_000: raise ValueError("unexpected file size")
            rows=[normalize(kind,row) for row in csv.DictReader(io.StringIO(pack.read(member).decode("utf-8")))]
            keys=[(r["day"],r["home"],r["away"]) if kind=="games" else (r["player"],r["team"]) if kind in ("players","xpts") else (r["team"],) for r in rows]
            if len(rows)!=count or len(set(keys))!=count: raise ValueError("missing or duplicate rows")
            data[kind]=rows
    if Counter(r["stage"] for r in data["games"])!=STAGES: raise ValueError("invalid stage counts")
    teams={r["team"] for r in data["teams"]}
    if len(teams)!=30 or {r["team"] for r in data["standings"]}!=teams: raise ValueError("invalid team scope")
    if any(r["team"] not in teams for kind in ("players","xpts") for r in data[kind]): raise ValueError("unknown team")
    if any(r["home"] not in teams or r["away"] not in teams for r in data["games"]): raise ValueError("unknown fixture team")
    return data

def bundle(data, crosscheck=None):
    chunks={}
    for kind,rows in data.items():
        for i in range(0,len(rows),100):
            chunks[f"{PREFIX}-{kind}-{i//100:02d}"]=canonical(rows[i:i+100])
    # Counts of names are not stable globally unique player IDs.
    summary={"source":SOURCE,"license":LICENSE,"credit":CREDIT,"season":"2025-26","archive_sha256":SHA256,
             "counts":dict(COUNTS),"stages":dict(STAGES),"distinct_names":len({r["player"].casefold() for r in data["players"]}),
             "first_game":min(r["day"] for r in data["games"]),"last_game":max(r["day"] for r in data["games"]),
             "parts":{k:hashlib.md5(v.encode(),usedforsecurity=False).hexdigest() for k,v in chunks.items()},
             "crosscheck":crosscheck or None,
             "top_players":[{k:r[k] for k in ("player","team","games","ppg","rpg","apg","mpg")}
                            for r in sorted((r for r in data["players"] if r["games"]>=20),key=lambda r:(-r["ppg"],r["player"]))[:8]]}
    return chunks,summary

def summary(target):
    # A published manifest exists only after all chunks have been verified;
    # check the actual presence and count of every referenced chunk.
    from app.db import db_session
    with db_session(target) as db:
        m=db.execute("SELECT data,updated FROM model_cache WHERE name=?",(PREFIX+"-manifest",)).fetchone()
        if m is None: return {"state":"not-recorded"}
        s=json.loads(m["data"])
        if s.get("archive_sha256")!=SHA256 or s.get("counts")!=COUNTS or s.get("source")!=SOURCE:
            raise ValueError("invalid season pack manifest")
        if not isinstance(s.get("parts"),dict) or not s["parts"]: raise ValueError("missing sample chunks")
        rows=db.execute("SELECT name FROM model_cache WHERE name LIKE ?",(PREFIX+"-%",)).fetchall()
        if {r["name"] for r in rows}!={PREFIX+"-manifest",*s["parts"]}: raise ValueError("sample chunks missing or unexpected")
    return dict(s,state="available",observed_at=m["updated"])

def player_rows(target, query, manifest):
    """Validated season records; never infer a cross-team identity."""
    import unicodedata
    from app.db import db_session
    def fold(s):
        return "".join(c for c in unicodedata.normalize("NFKD",s.casefold()) if not unicodedata.combining(c))
    query=query.strip()[:80]
    wanted={k:v for k,v in manifest["parts"].items() if k.startswith(PREFIX+"-players-")}
    if not wanted: raise ValueError("missing player chunks")
    marks=",".join("?" for _ in wanted)
    with db_session(target) as db:
        chunks=db.execute("SELECT name,data FROM model_cache WHERE name IN ("+marks+")",tuple(wanted)).fetchall()
    if {r["name"] for r in chunks}!=set(wanted): raise ValueError("missing player chunks")
    result=[]
    for r in chunks:
        if hashlib.md5(r["data"].encode(),usedforsecurity=False).hexdigest()!=wanted[r["name"]]:
            raise ValueError("sample checksum mismatch")
        for player in json.loads(r["data"]):
            if all(token in fold(player["player"]+" "+player["team"]) for token in fold(query).split()):
                result.append({k:player[k] for k in ("player","team","position","games","minutes","ppg","rpg","apg","mpg","tpm","tpa","stl","blk","oreb","dreb","fgm","fga")})
    return sorted(result,key=lambda x:(x["player"].casefold(),x["team"]))


def lookup(target, query, manifest):
    """Private legacy bounded search."""
    if len(query.strip())<2: return []
    return player_rows(target, query, manifest)[:20]
