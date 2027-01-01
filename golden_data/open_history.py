"""Licensed, source-separated active-season archive, never a raw feed.

Retrosheet regular season: final scores and team box scores. nflverse:
regular season/postseason finals and per-game counting stats. Missing values
are omitted instead of zero-filled. No logos, odds, personal contact data
or player headshot URLs are downloaded into the database.
"""
import argparse
import csv
import gzip
import hashlib
import io
import json
import logging
import math
import os
import re
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

import requests

from app.db import db_session, is_postgres
from golden_data.history_window import history_start

LOG = logging.getLogger(__name__)
NFL = "https://github.com/nflverse/nflverse-data/releases/download/"
NFL_GAMES = NFL + "schedules/games.csv"
MLB = "https://www.retrosheet.org/gamelogs/"
LICENSES = {
    "nflverse": "https://nflverse.com/data.html#licensing",
    "retrosheet": "https://www.retrosheet.org/gamelogs/index.html",
}
CREDITS = {
    "nflverse": "nflverse · Lee Sharpe (calendario), nflfastR (estadísticas) · CC BY 4.0 · datos seleccionados y normalizados",
    "retrosheet": 'The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".',
}
COUNTS = (
    "completions", "attempts", "passing_yards", "passing_tds", "passing_interceptions",
    "sacks_suffered", "carries", "rushing_yards", "rushing_tds", "rushing_fumbles_lost",
    "receptions", "targets", "receiving_yards", "receiving_tds", "receiving_fumbles_lost",
    "def_tackles_solo", "def_tackle_assists", "def_sacks", "def_interceptions",
    "def_pass_defended", "fg_made", "fg_att", "pat_made", "pat_att", "punt_return_yards",
    "kickoff_return_yards", "penalties", "penalty_yards",
)
MLB_FIELDS = ("at_bats","hits","doubles","triples","home_runs","rbi","sacrifice_hits",
              "sacrifice_flies","hit_by_pitch","walks","intentional_walks","strikeouts",
              "stolen_bases","caught_stealing","grounded_double_plays","catcher_interference",
              "left_on_base","pitchers_used","earned_runs_individual","earned_runs_team",
              "wild_pitches","balks","putouts","assists","errors","passed_balls","double_plays","triple_plays")

def cutoff(today, sport="football"):
    return history_start(today, sport)

def compact(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False, allow_nan=False)

def number(value, low=0, high=10000):
    if value in ("", "NA", None):
        return None
    n = float(value)
    if not math.isfinite(n) or not low <= n <= high:
        raise ValueError("metric out of range")
    return int(n) if n.is_integer() else n

def score(value):
    n = number(value, 0, 300)
    if type(n) is not int:
        raise ValueError("missing or fractional final")
    return n

def code(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", value):
        raise ValueError("invalid source identifier")
    return value

def fetch(url, limit=12_000_000):
    # Only fixed URLs constructed by this module.
    with requests.get(url, stream=True, timeout=(5, 25),
                      headers={"User-Agent": "GoldenTipsAnalytics/1.0 (licensed archive)"}) as r:
        r.raise_for_status()
        u = urlparse(r.url)
        if u.scheme != "https" or u.hostname not in {
            "github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com",
            "github-releases.githubusercontent.com", "www.retrosheet.org", "retrosheet.org"
        }:
            raise ValueError("unexpected download location")
        out=bytearray()
        for block in r.iter_content(65536):
            out.extend(block)
            if len(out)>limit:
                raise ValueError("download too large")
        return bytes(out)

def nfl_games(raw, today):
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    required={"game_id","season","game_type","gameday","away_team","home_team","away_score","home_score"}
    if not required.issubset(reader.fieldnames or ()):
        raise ValueError("NFL schema changed")
    rows={}
    for r in reader:
        day=date.fromisoformat(r["gameday"])
        if not cutoff(today, "nfl") <= day <= today or r["game_type"] not in ("REG","WC","DIV","CON","SB"):
            continue
        if r["home_score"] in ("","NA") or r["away_score"] in ("","NA"):
            continue
        season=int(r["season"])
        if season not in (day.year, day.year-1):
            raise ValueError("season mismatch")
        first_season=cutoff(today,"nfl").year
        if not first_season <= season <= first_season+2:
            continue
        ident=code(r["game_id"])
        home,away=code(r["home_team"]),code(r["away_team"])
        if home==away or ident in rows:
            raise ValueError("duplicate/conflicting game")
        rows[ident]=("nflverse",ident,"nfl",season,day.isoformat(),r["game_type"],home,away,
                     score(r["home_score"]),score(r["away_score"]),compact({}))
    if not rows:
        raise ValueError("no eligible NFL finals")
    return rows

def mlb_games(raw, today, year):
    rows={}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        members=z.infolist()
        if len(members)!=1 or members[0].filename.lower()!=f"gl{year}.txt" or members[0].file_size>5_000_000:
            raise ValueError("unexpected Retrosheet ZIP")
        text=z.read(members[0]).decode("latin1")
    for r in csv.reader(io.StringIO(text)):
        if len(r)!=161:
            raise ValueError("Retrosheet field count changed")
        day=datetime.strptime(r[0],"%Y%m%d").date()
        if day.year!=year:
            raise ValueError("season mismatch")
        if not cutoff(today,"mlb")<=day<=today or r[14]=="T":
            continue
        away,home=code(r[3]),code(r[6])
        if r[1] not in ("0","1","2","3","A","B") or home==away:
            raise ValueError("invalid doubleheader/team")
        ident=f"{r[0]}-{home}-{r[1]}"
        if ident in rows:
            raise ValueError("duplicate Retrosheet game")
        if r[13] and datetime.strptime(r[13].split(",")[0],"%Y%m%d").date()>today:
            continue
        metrics={}
        for side,start in (("away",21),("home",49)):
            metrics[side]={k:v for k,x in zip(MLB_FIELDS,r[start:start+28])
                           if (v:=number(x)) is not None}
        rows[ident]=("retrosheet",ident,"mlb",year,day.isoformat(),"REG",home,away,
                     score(r[10]),score(r[9]),compact(metrics))
    if not rows:
        raise ValueError("no eligible MLB finals")
    return rows

def nfl_players(raw, games, season):
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:
        payload=f.read(24_000_001)
    if len(payload)>24_000_000:
        raise ValueError("expanded stats too large")
    reader=csv.DictReader(io.StringIO(payload.decode("utf-8-sig")))
    if not {"player_id","player_display_name","position","season","game_id","team","opponent_team",*COUNTS}.issubset(reader.fieldnames or ()):
        raise ValueError("NFL player schema changed")
    rows={}
    for r in reader:
        if int(r["season"])!=season:
            raise ValueError("season mismatch")
        game=games.get(r["game_id"])
        if not game:
            continue
        if game[3]!=season or (r["team"],r["opponent_team"]) not in ((game[6],game[7]),(game[7],game[6])):
            raise ValueError("player game identity mismatch")
        name=r["player_display_name"].strip()
        if not name or len(name)>120 or not name.isprintable() or not r["player_id"]:
            continue
        pid,team=code(r["player_id"]),code(r["team"])
        pos=code(r["position"]) if r["position"] not in ("","NA") else "unknown"
        vals={k:v for k in COUNTS if (v:=number(r[k], -1000 if "yards" in k else 0)) is not None}
        if not vals:
            continue
        key=(game[1],pid,team)
        row=("nflverse",game[1],pid,name,team,pos,compact(vals))
        if key in rows and rows[key]!=row:
            raise ValueError("conflicting player-game")
        rows[key]=row
    if not rows:
        raise ValueError("no validated player rows")
    return rows

def init_local(target):
    if is_postgres(target):
        return
    with db_session(target) as db:
        schema=(Path(__file__).parents[1]/"scripts/provision_open_history.sql").read_text()
        for statement in schema.split(";"):
            if statement.strip():
                db.execute(statement)

# Bounded multi-row SQL, atomic per source/season. No destructive deletes.
def save(target, source, kind, season, url, raw, rows, now):
    game=kind=="games"
    table="golden_open_games" if game else "golden_open_player_games"
    cols=("source,external_id,sport,season,game_date,phase,home_team,away_team,home_score,away_score,metrics,observed_at"
          if game else "source,external_id,player_id,player_name,team,position,metrics,observed_at").split(",")
    pk="source,external_id" if game else "source,external_id,player_id,team"
    changes=",".join(f"{c}=excluded.{c}" for c in cols if c not in pk.split(","))
    at=now.isoformat()
    values=[(*r,at) for r in rows]
    if not values:
        raise ValueError("empty batch")
    # SQLite 999 bind limit on older builds; PostgreSQL has a much larger limit.
    step=400 if is_postgres(target) else 70
    with db_session(target) as db:
        for start in range(0,len(values),step):
            b=values[start:start+step]
            placeholders=",".join("("+",".join("?" for _ in cols)+")" for _ in b)
            db.execute(f"INSERT INTO {table}({','.join(cols)}) VALUES {placeholders} ON CONFLICT({pk}) DO UPDATE SET {changes} WHERE {table}.observed_at<=excluded.observed_at",
                       tuple(x for row in b for x in row))
        db.execute("""INSERT INTO golden_open_imports VALUES (?,?,?,?,?,?,?,?)
            ON CONFLICT(source,kind,season) DO UPDATE SET source_url=excluded.source_url,
            license_url=excluded.license_url,checksum=excluded.checksum,row_count=excluded.row_count,
            observed_at=excluded.observed_at WHERE golden_open_imports.observed_at<=excluded.observed_at""",
            (source,kind,season,url,LICENSES[source],hashlib.sha256(raw).hexdigest(),len(values),at))
    return len(values)

def import_all(target, now, reader=fetch):
    init_local(target)
    today=now.date()
    with db_session(target) as db:
        batches={(r["source"],r["kind"],r["season"]):r["observed_at"]
                 for r in db.execute("SELECT source,kind,season,observed_at FROM golden_open_imports").fetchall()}
    def due(source,kind,year):
        old=batches.get((source,kind,year))
        return not old or (year>=today.year-1 and datetime.fromisoformat(old)+timedelta(days=7)<=now)
    done={}
    try:
        raw=reader(NFL_GAMES)
        games=nfl_games(raw,today)
        for year in sorted({g[3] for g in games.values()}):
            if due("nflverse","games",year):
                done[f"nfl-{year}"]=save(target,"nflverse","games",year,NFL_GAMES,raw,
                    [g for g in games.values() if g[3]==year],now)
            if due("nflverse","players",year):
                url=NFL+f"stats_player/stats_player_week_{year}.csv.gz"
                try:
                    stats=reader(url)
                    players=nfl_players(stats,games,year)
                    done[f"nfl-players-{year}"]=save(target,"nflverse","players",year,url,stats,players.values(),now)
                except Exception as exc:
                    LOG.warning("NFL player season %s: %s",year,type(exc).__name__)
    except Exception as exc:
        LOG.warning("NFL archive: %s",type(exc).__name__)
    for year in range(cutoff(today,"mlb").year,today.year+1):
        if not due("retrosheet","games",year):
            continue
        url=MLB+f"gl{year}.zip"
        try:
            raw=reader(url)
            games=mlb_games(raw,today,year)
            done[f"mlb-{year}"]=save(target,"retrosheet","games",year,url,raw,games.values(),now)
        except Exception as exc:
            LOG.warning("MLB archive season %s: %s",year,type(exc).__name__)
    return done

def sync():
    target=os.getenv("GOLDEN_DAY_DATABASE_URL") or os.getenv("DATABASE_URL","")
    if os.getenv("RENDER")!="true" or os.getenv("GOLDEN_OPEN_HISTORY","1")!="1" or not is_postgres(target):
        return
    now=datetime.now(timezone.utc)
    # Independent archive rotation; disabled until provisioned and activated.
    try:
        from golden_data.mlb_players import sync as sync_mlb_players
        sync_mlb_players()
    except Exception as exc:
        LOG.warning("MLB player archive sync: %s",type(exc).__name__)
    # Check schema/role before claiming budget or doing network requests.
    with db_session(target) as db:
        db.execute("SELECT source FROM golden_open_imports LIMIT 0")
    from app.v4data import quota
    try:
        quota(target,[("open-history-"+now.date().isoformat(),1)],1)
    except ValueError:
        return
    done=import_all(target,now)
    LOG.info("Golden open archive batches %s rows %s",len(done),sum(done.values()))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--database",required=True)
    args=p.parse_args()
    print(compact(import_all(args.database,datetime.now(timezone.utc))))

def coverage(target, today):
    """Private summary only, live sport-specific window (no destructive expiry)."""
    nfl_start=cutoff(today,"nfl")
    mlb_start=cutoff(today,"mlb")
    nfl_lower,mlb_lower,upper=nfl_start.isoformat(),mlb_start.isoformat(),today.isoformat()
    with db_session(target) as db:
        games=db.execute("""SELECT source,sport,season,COUNT(*) AS games,
                    MIN(game_date) AS first_day,MAX(game_date) AS last_day
                    FROM golden_open_games WHERE
                    ((sport='nfl' AND season BETWEEN ? AND ? AND game_date BETWEEN ? AND ?)
                     OR (sport='mlb' AND season BETWEEN ? AND ? AND game_date BETWEEN ? AND ?))
                    GROUP BY source,sport,season ORDER BY sport,season DESC""",
                    (nfl_start.year,nfl_start.year+2,nfl_lower,upper,mlb_start.year,today.year,mlb_lower,upper)).fetchall()
        players=db.execute("""SELECT g.season,COUNT(*) AS player_games,
                    COUNT(DISTINCT p.player_id) AS players
                    FROM golden_open_player_games p JOIN golden_open_games g
                    ON p.source=g.source AND p.external_id=g.external_id
                    WHERE g.sport='nfl' AND g.season BETWEEN ? AND ?
                    AND g.game_date BETWEEN ? AND ? GROUP BY g.season""",
                    (nfl_start.year,nfl_start.year+2,nfl_lower,upper)).fetchall()
        batches=db.execute("""SELECT source,kind,season,observed_at,row_count
                    FROM golden_open_imports WHERE
                    (source='nflverse' AND season BETWEEN ? AND ?)
                    OR (source='retrosheet' AND season BETWEEN ? AND ?)
                    ORDER BY observed_at DESC""",(nfl_start.year,nfl_start.year+2,mlb_start.year,today.year)).fetchall()
    return [dict(r) for r in games],{r["season"]:dict(r) for r in players},[dict(r) for r in batches]

def detail_coverage(target, today):
    """Count each licensed detail source independently in its active window.

    Keep partial/statistical games distinct from verified finals; a goalie or
    team-stat record does not establish a final score. The grouping of player
    games happens before joining, so games and roster counts cannot multiply.
    """
    starts = tuple(history_start(today,sport).isoformat() for sport in ("nba","nhl","football"))+(today.isoformat(),)
    with db_session(target) as db:
        rows = db.execute("""WITH eligible AS (
            SELECT source, competition, external_id, game_date, home_score, away_score, observed_at
            FROM golden_detail_games
            WHERE game_date BETWEEN CASE WHEN source='dunkapi' THEN ?
                WHEN source IN ('puckapi','puck-nightly') THEN ? ELSE ? END AND ?
        ), players AS (
            SELECT p.source,p.competition,p.external_id,COUNT(*) AS n
            FROM golden_detail_players p JOIN eligible g
            ON p.source=g.source AND p.competition=g.competition AND p.external_id=g.external_id
            GROUP BY p.source,p.competition,p.external_id
        )
        SELECT g.source,g.competition,COUNT(*) AS games,
            SUM(CASE WHEN g.home_score IS NOT NULL AND g.away_score IS NOT NULL THEN 1 ELSE 0 END) AS finals,
            SUM(CASE WHEN p.n IS NOT NULL THEN 1 ELSE 0 END) AS games_with_players,
            COALESCE(SUM(p.n),0) AS player_rows,MIN(g.game_date) AS first_day,
            MAX(g.game_date) AS last_day,MAX(g.observed_at) AS observed_at
        FROM eligible g LEFT JOIN players p
        ON p.source=g.source AND p.competition=g.competition AND p.external_id=g.external_id
        GROUP BY g.source,g.competition ORDER BY g.source,g.competition""", starts).fetchall()
    return [dict(r) for r in rows]


def page():
    from flask import abort, render_template, request
    from personal_access import personal_mode_enabled
    if not personal_mode_enabled():
        abort(404)
    from golden_data.reference_history import today_local
    from golden_data.data_quality import snapshot
    now=datetime.now(timezone.utc)
    today=today_local(now)
    target=os.getenv("GOLDEN_DAY_DATABASE_URL") or os.getenv("DATABASE_URL","")
    games,players,batches=[],{},[]
    error=False
    if is_postgres(target):
        try:
            games,players,batches=coverage(target,today)
        except Exception as exc:
            LOG.warning("Open archive coverage: %s",type(exc).__name__)
            error=True
    else:
        error=True
    from golden_data import tt_sample
    tt_rows = None
    if is_postgres(target):
        try:
            tt_rows = tt_sample.summary(target,today)
        except Exception as exc:
            LOG.warning("Table tennis sample unavailable: %s",type(exc).__name__)
    references, extras, details = [], {}, []
    mlb_players, mlb_error, mlb_notice = {}, True, ""
    euroleague_count = None
    ref_error = extra_error = detail_error = False
    if is_postgres(target):
        try:
            from golden_data.mlb_players import coverage as mlb_coverage, NOTICE
            mlb_players=mlb_coverage(target,today)
            mlb_error=False
            mlb_notice=NOTICE
        except Exception as exc:
            LOG.warning("MLB player coverage read: %s",type(exc).__name__)
        try:
            with db_session(target) as db:
                references = [dict(r) for r in db.execute("""SELECT source,sport,competition,COUNT(*) AS games,
                    COUNT(home_half) AS half_time,COUNT(DISTINCT season) AS seasons,MIN(game_date) AS first_day,
                    MAX(game_date) AS last_day FROM golden_reference_finals WHERE game_date BETWEEN ? AND ?
                    AND (sport<>'nba' OR game_date>=?)
                    GROUP BY source,sport,competition ORDER BY sport,competition""",
                    (cutoff(today).isoformat(),today.isoformat(),history_start(today,"nba").isoformat())).fetchall()]
        except Exception as exc:
            LOG.warning("Reference history read: %s",type(exc).__name__)
            ref_error=True
        try:
            details = detail_coverage(target,today)
        except Exception as exc:
            LOG.warning("Detail coverage read: %s",type(exc).__name__)
            detail_error=True
        try:
            with db_session(target) as db:
                euroleague_count=db.execute("""SELECT COUNT(DISTINCT external_id) AS n FROM golden_day_observations
                    WHERE source='the-odds-api' AND league='euroleague' AND kind='scores'
                    AND substr(start_time,1,10) BETWEEN ? AND ?""",
                    (history_start(today,"euroleague").isoformat(),today.isoformat())).fetchone()["n"]
        except Exception as exc:
            LOG.warning("EuroLeague archive coverage: %s",type(exc).__name__)
        try:
            with db_session(target) as db:
                extras["nhl"]=db.execute("""SELECT COUNT(DISTINCT external_id) AS n FROM golden_day_observations
                       WHERE source='the-odds-api' AND league='nhl' AND kind='scores'
                       AND substr(start_time,1,10) BETWEEN ? AND ?""",(cutoff(today,"nhl").isoformat(),today.isoformat())).fetchone()["n"]
                for row in db.execute("""SELECT sport,COUNT(*) AS n FROM golden_competition_editions
                       WHERE starts BETWEEN ? AND ? GROUP BY sport""",(cutoff(today,"tennis").isoformat(),today.isoformat())).fetchall():
                    extras[row["sport"]]=row["n"]
        except Exception as exc:
            LOG.warning("Coverage extras read: %s",type(exc).__name__)
            extra_error=True
    else:
        ref_error=extra_error=detail_error=True
    return render_template("open_history.html",games=games,players=players,batches=batches,
                           tt_rows=tt_rows,tt_source=tt_sample.SOURCE,
                           references=references,ref_error=ref_error,extras=extras,extra_error=extra_error,
                           details=details,detail_error=detail_error,euroleague_count=euroleague_count,
                           euroleague_start=history_start(today,"euroleague"),
                           mlb_players=mlb_players,mlb_error=mlb_error,mlb_notice=mlb_notice,
                           quality=snapshot(target,now,available=is_postgres(target),nba_player_query=request.args.get("nba_player","")),
                           error=error,start=cutoff(today),nba_start=history_start(today,"nba"),end=today,credits=CREDITS,licenses=LICENSES)



