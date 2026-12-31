"""Private Retrosheet MLB player box scores, season-batched and verified.

No raw file or play-by-play persistence. A complete game identity/score match
to the existing authorized regular-season archive is mandatory before storing.
"""
import csv
import hashlib
import io
import logging
import os
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from app.db import db_session, is_postgres
from golden_data.open_history import code, compact, cutoff
from scripts.probe_retrosheet_csv import (METRICS, IDENTITY, MAX_ROWS, MAX_ZIP,
    csv_member, fetch, game_index, integer, normalized_date, season_url)

LOG = logging.getLogger(__name__)
SOURCE = "retrosheet"
LICENSE = "https://www.retrosheet.org/downloads/csvdownloads.html"
NOTICE = "The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at 20 Sunset Rd., Newark, DE 19711."
# Below the verified 1 GiB project cap; preserve room for other collectors.
BRANCH_BUDGET = 600_000_000
ESTIMATED_BYTES_PER_ROW = 1000

def init_local(target):
    if is_postgres(target): return
    with db_session(target) as db:
        schema=(Path(__file__).parents[1]/"scripts/provision_mlb_players.sql").read_text()
        for statement in schema.split(";"):
            if statement.strip(): db.execute(statement)

def name_index(archive,year):
    names={}
    with archive.open(csv_member(archive,"allplayers",year)) as f, io.TextIOWrapper(f,encoding="utf-8-sig",newline="") as stream:
        reader=csv.DictReader(stream)
        # The annual subset may omit the redundant season column; the
        # independently verified gameinfo dates and per-game identities still
        # enforce the season. The master CSV documents a season column.
        if not {"id","team","first","last"}.issubset(reader.fieldnames or ()):
            raise ValueError("allplayers schema differs: "+",".join(reader.fieldnames or ()))
        for row in reader:
            if "season" in row and int(row["season"])!=year: raise ValueError("allplayers season mismatch")
            key=(code(row["id"]),code(row["team"]))
            name=f'{row["first"]} {row["last"]}'.strip()
            if not name or len(name)>120 or not name.isprintable(): raise ValueError("invalid player display name")
            if key in names and names[key]!=name: raise ValueError("conflicting player display name")
            names[key]=name
    return names

def parse(raw,year,today,stored):
    """stored maps Golden game IDs to tuples (home, away, home_score, away_score, date).
    Fail shut on any active-window record mismatch; no fuzzy joins or guesses.
    """
    if len(raw)>MAX_ZIP: raise ValueError("archive too large")
    players={}
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if len(archive.infolist())>30: raise ValueError("too many archive members")
        eligible={gid:r for gid,r in game_index(archive,year).items() if cutoff(today,"mlb")<=normalized_date(r[5])<=today}
        expected={g[0]:g[1:6] for g in eligible.values()}
        if not expected or expected!=stored: raise ValueError("gameinfo does not exactly match stored regular-season scores")
        names=name_index(archive,year)
        for role,fields in METRICS.items():
            seen=set()
            with archive.open(csv_member(archive,role,year)) as f, io.TextIOWrapper(f,encoding="utf-8-sig",newline="") as stream:
                reader=csv.DictReader(stream)
                if not set(IDENTITY+fields).issubset(reader.fieldnames or ()): raise ValueError("stat schema differs")
                for n,row in enumerate(reader,1):
                    if n>MAX_ROWS: raise ValueError("season row cap")
                    if None in row or any(row.get(k) is None for k in IDENTITY+fields): raise ValueError("malformed record")
                    if row["stattype"]!="value" or row["gametype"]!="regular": continue
                    day=normalized_date(row["date"])
                    if not cutoff(today,"mlb")<=day<=today: continue
                    g=eligible.get(row["gid"])
                    if g is None or g[5]!=day.isoformat() or (row["team"],row["opp"]) not in ((g[1],g[2]),(g[2],g[1])): raise ValueError("player game mismatch")
                    pid,team=code(row["id"]),code(row["team"])
                    key=(g[0],pid,team)
                    if key in seen: raise ValueError("duplicate value player-game identity")
                    seen.add(key)
                    name=names.get((pid,team))
                    if name is None: raise ValueError("missing roster identity")
                    vals={}
                    for f in fields:
                        value=integer(row[f])
                        if value is not None: vals[f]=value
                    if not vals: continue
                    record=players.setdefault(key,{"name":name,"metrics":{}})
                    record["metrics"].update(vals)
    if not players: raise ValueError("no player rows")
    return players

def stored_games(db,year,today):
    return {r["external_id"]:(r["home_team"],r["away_team"],r["home_score"],r["away_score"],r["game_date"])
            for r in db.execute("""SELECT external_id,home_team,away_team,home_score,away_score,game_date
                 FROM golden_open_games WHERE source='retrosheet' AND sport='mlb' AND phase='REG'
                 AND season=? AND game_date BETWEEN ? AND ?""",(year,cutoff(today,"mlb").isoformat(),today.isoformat())).fetchall()}

def import_year(target,year,now,reader=fetch):
    today=now.date()
    with db_session(target) as db:
        db.execute("SELECT source FROM golden_mlb_player_games LIMIT 0")
        stored=stored_games(db,year,today)
        if not stored: raise ValueError("no stored games for season")
    raw=reader(year)
    checksum=hashlib.sha256(raw).hexdigest()
    players=parse(raw,year,today,stored)
    rows=[(SOURCE,gid,pid,p["name"],team,compact(p["metrics"]),now.isoformat()) for (gid,pid,team),p in players.items()]
    with db_session(target) as db:
        if is_postgres(target):
            if not db.execute("SELECT pg_try_advisory_xact_lock(832029) AS locked").fetchone()["locked"]: raise ValueError("MLB import already active")
            current=int(db.execute("SELECT COALESCE(sum(pg_database_size(datname)),0) AS n FROM pg_database").fetchone()["n"])
            if current+len(rows)*ESTIMATED_BYTES_PER_ROW>BRANCH_BUDGET: raise ValueError("conservative storage budget")
        if stored_games(db,year,today)!=stored: raise ValueError("stored games changed during download")
        existing=db.execute("SELECT checksum FROM golden_open_imports WHERE source=? AND kind=? AND season=?",(SOURCE,"mlb-players",year)).fetchone()
        if existing and existing["checksum"]==checksum:
            return 0
        step=400 if is_postgres(target) else 100
        for start in range(0,len(rows),step):
            batch=rows[start:start+step]
            placeholders=",".join("(?,?,?,?,?,?,?)" for _ in batch)
            db.execute(f"""INSERT INTO golden_mlb_player_games(source,external_id,player_id,player_name,team,metrics,observed_at)
                VALUES {placeholders} ON CONFLICT(source,external_id,player_id,team) DO UPDATE SET
                player_name=excluded.player_name,metrics=excluded.metrics,observed_at=excluded.observed_at
                WHERE golden_mlb_player_games.observed_at<=excluded.observed_at AND
                (golden_mlb_player_games.metrics<>excluded.metrics OR golden_mlb_player_games.player_name<>excluded.player_name)""",
                tuple(x for row in batch for x in row))
        db.execute("""INSERT INTO golden_open_imports VALUES(?,?,?,?,?,?,?,?)
          ON CONFLICT(source,kind,season) DO UPDATE SET source_url=excluded.source_url,
          license_url=excluded.license_url,checksum=excluded.checksum,row_count=excluded.row_count,observed_at=excluded.observed_at
          WHERE golden_open_imports.observed_at<=excluded.observed_at""",(SOURCE,"mlb-players",year,season_url(year),LICENSE,checksum,len(rows),now.isoformat()))
    return len(rows)

def coverage(target,today):
    with db_session(target) as db:
        rows=db.execute("""SELECT g.season,COUNT(*) AS player_games,COUNT(DISTINCT p.player_id) AS players,
                 COUNT(DISTINCT p.external_id) AS games_with_players,MAX(p.observed_at) AS observed_at
                 FROM golden_mlb_player_games p JOIN golden_open_games g ON p.source=g.source AND p.external_id=g.external_id
                 WHERE g.sport='mlb' AND g.game_date BETWEEN ? AND ? GROUP BY g.season""",
                 (cutoff(today,"mlb").isoformat(),today.isoformat())).fetchall()
    return {r["season"]:dict(r) for r in rows}

def sync():
    target=os.getenv("GOLDEN_DAY_DATABASE_URL") or os.getenv("DATABASE_URL","")
    # Explicit feature gate until schema, storage and runtime validation.
    if os.getenv("RENDER")!="true" or os.getenv("GOLDEN_MLB_PLAYER_ARCHIVE","0")!="1" or not is_postgres(target): return
    now=datetime.now(timezone.utc)
    with db_session(target) as db:
        db.execute("SELECT source FROM golden_mlb_player_games LIMIT 0")
        row=db.execute("""SELECT MAX(g.season) AS season FROM golden_open_games g
                    WHERE g.source='retrosheet' AND g.phase='REG' AND g.game_date BETWEEN ? AND ?
                    AND NOT EXISTS(SELECT 1 FROM golden_open_imports i WHERE i.source=g.source AND i.kind='mlb-players' AND i.season=g.season)""",
                    (cutoff(now.date(),"mlb").isoformat(),now.date().isoformat())).fetchone()
    if not row or row["season"] is None: return
    from app.v4data import quota
    try: quota(target,[("mlb-players-"+now.date().isoformat(),1)],1)
    except ValueError: return
    count=import_year(target,int(row["season"]),now)
    LOG.info("Golden MLB archive player rows %s",count)
