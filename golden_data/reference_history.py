"""Import reviewed, source-separated final scores; never download unreviewed feeds."""
import argparse
import gzip
import hashlib
import json
import logging
import os
import re
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from golden_data.history_window import history_start

ROOT = Path(__file__).resolve().parent
PIN = "d2e7f3a19cc33c927bc094a6206e6251475cfa20"
BASE = "https://raw.githubusercontent.com/openfootball/football.json/"
PINNED_LEAGUES = {"laliga":"es.1", "eredivisie":"nl.1", "primeira":"pt.1", "epl":"en.1",
           "championship":"en.2", "bundesliga":"de.1", "serie-a":"it.1", "ligue-1":"fr.1"}
# Calendar seasons and supplementary files reviewed separately from the legacy pin.
EXTRA = {"brasileirao":"br.1", "segunda":"es.2", "bundesliga-2":"de.2",
         "belgium":"be.1", "turkey":"tr.1"}
LEAGUES = {**PINNED_LEAGUES, **EXTRA}
CC0 = "https://creativecommons.org/publicdomain/zero/1.0/"
CCBYSA = "https://creativecommons.org/licenses/by-sa/4.0/"
FOOT_CREDIT = "OpenFootball · CC0 1.0 · marcadores y fechas normalizados"
NBA_CREDIT = "Colaboradores de Wikipedia en inglés · datos adaptados CC BY-SA 4.0 · fechas, equipos y marcadores normalizados"
LOG = logging.getLogger(__name__)
IMPORT_COLS = ("source","competition","season","checksum","source_url","license_url","attribution",
               "revisions","row_count","observed_at")
FINAL_COLS = ("source","competition","season","sport","game_date","home_team","away_team","home_score",
              "away_score","home_half","away_half","checksum","observed_at")


def today_local(now):
    return now.astimezone(ZoneInfo("America/Bogota")).date()


def cutoff(day):
    return history_start(day, "football")


def seasons(day):
    current = day.year if day.month >= 7 else day.year-1
    return [f"{y}-{str(y+1)[-2:]}" for y in range(current-5,current+1)]


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",",":"), sort_keys=True, allow_nan=False)


def pair(value, maximum):
    if not isinstance(value,list) or len(value)!=2 or any(type(n) is not int or not 0<=n<=maximum for n in value):
        raise ValueError("invalid score")
    return tuple(value)


def team(value):
    if not isinstance(value,str) or not 1<=len(value.strip())<=120 or not value.isprintable():
        raise ValueError("invalid team")
    return value.strip()


def build(source, competition, season, raw, url, revisions, now):
    """Validate all finals, exclude scheduled/out-of-window, reject conflicts."""
    today = today_local(now)
    sport = "football" if source == "openfootball-json" else "nba"
    if source not in ("openfootball-json","wiki-nba"):
        raise ValueError("unapproved source")
    if sport=="football" and competition not in LEAGUES or sport=="nba" and competition not in ("nba","nba-playoffs"):
        raise ValueError("unapproved competition")
    calendar = competition == "brasileirao"
    if not re.fullmatch(r"20\d\d-\d\d" if not calendar else r"20\d\d",season):
        raise ValueError("invalid season")
    year=int(season[:4])
    if not calendar and season[-2:]!=str(year+1)[-2:]:
        raise ValueError("invalid season")
    payload=json.loads(raw)
    matches=payload["matches"] if isinstance(payload,dict) else payload
    if not isinstance(matches,list) or len(matches)>2000:
        raise ValueError("invalid matches")
    checksum=hashlib.sha256(raw).hexdigest()
    at=now.astimezone(timezone.utc).isoformat()
    finals={}
    for item in matches:
        if not isinstance(item,dict):
            raise ValueError("invalid match")
        d=date.fromisoformat(item["date"])
        if calendar and d.year != year:
            raise ValueError("calendar season mismatch")
        if not calendar and not date(year,7,1)<=d<date(year+1,9,1):
            raise ValueError("season/date mismatch")
        if not history_start(today, sport)<=d<=today or not item.get("score"):
            continue
        home,away=team(item["team1"]),team(item["team2"])
        if home.casefold()==away.casefold():
            raise ValueError("same team")
        score=item["score"]
        half=(None,None)
        if isinstance(score,dict):
            if not score.get("ft"):
                continue
            h,a=pair(score["ft"],40 if sport=="football" else 300)
            if score.get("ht") is not None:
                half=pair(score["ht"],40)
                if half[0]>h or half[1]>a:
                    raise ValueError("inconsistent half")
        else:
            h,a=pair(score,40 if sport=="football" else 300)
        if sport=="nba" and h==a:
            raise ValueError("tied NBA final")
        key=(d.isoformat(),home,away)
        row=(source,competition,season,sport,*key,h,a,*half,checksum,at)
        if key in finals and finals[key]!=row:
            raise ValueError("conflicting duplicate")
        finals[key]=row
    if not finals:
        return None,[]
    credit,license_url=(FOOT_CREDIT,CC0) if sport=="football" else (NBA_CREDIT,CCBYSA)
    manifest=(source,competition,season,checksum,url,license_url,credit,compact(revisions),len(finals),at)
    return manifest,list(finals.values())


def local_batches(directory, now):
    for season in seasons(today_local(now)):
        for comp, filename in PINNED_LEAGUES.items():
            path=Path(directory)/season/(filename+".json")
            if path.exists():
                url=BASE+PIN+"/"+season+"/"+filename+".json"
                yield build("openfootball-json",comp,season,path.read_bytes(),url,{"git_revision":PIN},now)


def current_nba_matches(snapshot):
    """Reconcile the reviewed 2026–27 regular-season team logs, not their standings.
    One exact reciprocal observation from each team is required; do not impute.
    """
    if (snapshot.get("license") != CCBYSA or
        snapshot.get("revision_url_prefix") != "https://en.wikipedia.org/w/index.php?oldid=" or
        snapshot.get("attribution") != "English Wikipedia contributors; changes: game dates, team names, final scores and home/away normalized"):
        raise ValueError("missing current NBA licensing or attribution")
    if snapshot.get("season") != "2026-27":
        raise ValueError("invalid current NBA season")
    end = date.fromisoformat(snapshot["as_of"])
    if not date(2026,10,20) <= end <= date(2027,4,30):
        raise ValueError("invalid current NBA snapshot date")
    teams = set(json.loads((ROOT.parent/"tools"/"teams.json").read_text()))
    if len(teams) != 30 or set(snapshot["logs"]) != teams or set(snapshot["revisions"]) != teams:
        raise ValueError("incomplete current NBA provenance")
    if any(not isinstance(v,str) or not re.fullmatch(r"[1-9][0-9]{5,}",v)
           for v in snapshot["revisions"].values()) or len(set(snapshot["revisions"].values())) != 30:
        raise ValueError("invalid current NBA revisions")
    observations = defaultdict(list)
    for name, log in snapshot["logs"].items():
        wins, losses = log["wins"], log["losses"]
        if any(type(n) is not int or n < 0 for n in (wins, losses)) or not 1 <= wins+losses <= 82:
            raise ValueError("invalid NBA record count")
        if not isinstance(log["rows"],list) or len(log["rows"]) != wins+losses:
            raise ValueError("incomplete current NBA team log")
        seen = set()
        for day, other, x, y, away in log["rows"]:
            d = date.fromisoformat(day)
            if not date(2026,10,20) <= d <= end or other not in teams or other == name:
                raise ValueError("invalid current NBA game")
            if not all(type(n) is int and 0 < n <= 300 for n in (x,y)) or x == y or type(away) is not bool:
                raise ValueError("invalid current NBA final")
            key = (day,*sorted((name,other)))
            if key in seen:
                raise ValueError("duplicate current NBA team observation")
            seen.add(key)
            # The 2026 NBA Cup championship does not count toward the regular season.
            if day == "2026-12-11" and set(key[1:]) == {"Boston Celtics","San Antonio Spurs"}:
                continue
            observations[key].append((name,other,x,y,away))
    matches = []
    excluded = 0
    for (day,*_), rows in sorted(observations.items()):
        if len(rows) != 2:
            excluded += 1
            continue
        a,b = rows
        if b != (a[1],a[0],a[3],a[2],not a[4]):
            excluded += 1
            continue
        home, away = (b,a) if a[4] else (a,b)
        matches.append(dict(date=day,team1=home[0],team2=away[0],score=[home[2],away[2]]))
    return matches,excluded


def current_nba_batch(now):
    snapshot = json.loads((ROOT/"nba-current-2027.json").read_text())
    matches, _ = current_nba_matches(snapshot)
    revisions = {name:"https://en.wikipedia.org/w/index.php?oldid="+rev
                 for name,rev in snapshot["revisions"].items()}
    return build("wiki-nba","nba",snapshot["season"],compact(matches).encode(),
                 "https://en.wikipedia.org/wiki/2026%E2%80%9327_NBA_season",revisions,now)


def nba_batches(now):
    files=[("nba",json.loads(gzip.decompress((ROOT/"nba.json.gz").read_bytes()))),
           ("nba-playoffs",json.loads((ROOT/"postseason.json").read_bytes()))]
    earliest=history_start(today_local(now), "nba").year
    for comp,data in files:
        for year,part in data.items():
            if int(year)-1<earliest:
                continue
            season=f"{int(year)-1}-{year[-2:]}"
            if comp=="nba":
                matches=[dict(date=d,team1=h,team2=a,score=[x,y]) for d,h,a,x,y in part["games"]]
                revisions={name:"https://en.wikipedia.org/w/index.php?oldid="+revision for name,revision in part["revisions"].items()}
                url=f"https://en.wikipedia.org/wiki/{int(year)-1}%E2%80%93{year[-2:]}_NBA_season"
            else:
                matches=part["matches"]
                url="https://en.wikipedia.org/w/index.php?oldid="+part["revision"]
                revisions={"playoffs":url}
            yield build("wiki-nba",comp,season,compact(matches).encode(),url,revisions,now)
    yield current_nba_batch(now)


def save(target, manifest, rows):
    from app.db import db_session, is_postgres
    if not rows:
        return 0
    current_nba = manifest[:3] == ("wiki-nba","nba","2026-27")
    def existing(db):
        return {(r["game_date"],r["home_team"],r["away_team"]):(r["home_score"],r["away_score"])
                for r in db.execute("""SELECT game_date,home_team,away_team,home_score,away_score
                    FROM golden_reference_finals WHERE source=? AND competition=? AND season=?""",
                    manifest[:3]).fetchall()}
    with db_session(target) as db:
        if current_nba:
            incoming = {(r[4],r[5],r[6]):(r[7],r[8]) for r in rows}
            old = existing(db)
            if any(incoming.get(key) != score for key,score in old.items()):
                raise ValueError("current NBA historical correction requires review")
        db.execute("INSERT INTO golden_reference_imports ("+",".join(IMPORT_COLS)+") VALUES ("+
                   ",".join("?" for _ in IMPORT_COLS)+") ON CONFLICT DO NOTHING",manifest)
        step=350 if is_postgres(target) else 65
        pk=FINAL_COLS[:3]+FINAL_COLS[4:7]
        change=",".join(f"{c}=excluded.{c}" for c in FINAL_COLS if c not in pk)
        for i in range(0,len(rows),step):
            batch=rows[i:i+step]
            sql="INSERT INTO golden_reference_finals ("+",".join(FINAL_COLS)+") VALUES "+",".join(
                "("+",".join("?" for _ in FINAL_COLS)+")" for _ in batch)
            action = " DO NOTHING" if current_nba else (
                " DO UPDATE SET "+change+" WHERE golden_reference_finals.observed_at<=excluded.observed_at")
            db.execute(sql+" ON CONFLICT ("+",".join(pk)+")"+action,
                       tuple(v for r in batch for v in r))
        if current_nba and existing(db) != incoming:
            raise ValueError("current NBA persistence conflict")
    return len(rows)


def update_football(target, now, read):
    """Reviewed source only; current season daily, missing past seasons backfill.
    The upstream license must match the reviewed, bundled CC0 license byte-for-byte.
    """
    from app.db import db_session
    rev=json.loads(read("https://api.github.com/repos/openfootball/football.json/commits/master",5_000_000))["sha"]
    if not re.fullmatch(r"[0-9a-f]{40}",rev):
        raise ValueError("invalid revision")
    if read(BASE+rev+"/LICENSE.md",50_000)!=(ROOT/"data/LICENSE.md").read_bytes():
        raise ValueError("license changed")
    all_seasons=seasons(today_local(now))
    with db_session(target) as db:
        stored={(r["competition"],r["season"]) for r in db.execute(
            "SELECT DISTINCT competition,season FROM golden_reference_imports WHERE source='openfootball-json'").fetchall()}
    today = today_local(now)
    for comp,filename in LEAGUES.items():
        years = all_seasons
        if comp == "brasileirao":
            years = [str(y) for y in range(max(2025,cutoff(today).year),today.year+1)]
        elif comp in EXTRA and comp != "bundesliga-2":
            years = [s for s in all_seasons if s >= "2024-25"]
        for season in years:
            if season != years[-1] and (comp,season) in stored:
                continue
            url=BASE+rev+"/"+season+"/"+filename+".json"
            try:
                raw=read(url,2_000_000)
                with db_session(target) as db:
                    old=db.execute("""SELECT game_date AS day,home_team AS home,away_team AS away,
                      home_score AS hg,away_score AS ag FROM golden_reference_finals
                      WHERE source='openfootball-json' AND competition=? AND season=?""",(comp,season)).fetchall()
                manifest,rows=build("openfootball-json",comp,season,raw,url,{"git_revision":rev},now)
                incoming={(r[4],r[5],r[6]):(r[7],r[8]) for r in rows}
                # Prevent upstream corrections/removals/re-dates from silently
                # rewriting previously recorded finals. Review them separately.
                if any(incoming.get((r["day"],r["home"],r["away"]))!=(r["hg"],r["ag"]) for r in old
                       if r["day"]>=cutoff(today_local(now)).isoformat()):
                    raise ValueError("historical correction requires review")
                if rows:
                    with db_session(target) as db:
                        previous=db.execute("""SELECT 1 FROM golden_reference_imports
                            WHERE source=? AND competition=? AND season=? AND checksum=?""",manifest[:4]).fetchone()
                    if not previous:
                        save(target,manifest,rows)
            except Exception as exc:
                LOG.warning("Reference %s %s: %s",comp,season,type(exc).__name__)


def sync():
    from app.db import is_postgres
    if os.getenv("RENDER")!="true" or os.getenv("GOLDEN_REFERENCE_HISTORY","1")!="1":
        return
    target=os.getenv("GOLDEN_DAY_DATABASE_URL") or os.getenv("DATABASE_URL","")
    if not is_postgres(target):
        return
    from app.db import db_session
    from golden_data.public_update import read
    now=datetime.now(timezone.utc)
    # The reviewed, bundled NBA reference snapshots are independent of the
    # network. Seed missing revisions; a provider outage cannot block them.
    with db_session(target) as db:
        known={(r["source"],r["competition"],r["season"],r["checksum"]) for r in db.execute(
            "SELECT source,competition,season,checksum FROM golden_reference_imports WHERE source='wiki-nba'").fetchall()}
    for manifest,rows in nba_batches(now):
        if rows and manifest[:4] not in known:
            try:
                save(target,manifest,rows)
            except ValueError as exc:
                if manifest[:3] != ("wiki-nba","nba","2026-27"):
                    raise
                LOG.warning("Current NBA snapshot refused: %s",type(exc).__name__)
    update_football(target,now,read)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--local-football",type=Path,required=True)
    p.add_argument("--export",type=Path,help="Private normalized import file; no credentials")
    p.add_argument("--persist",action="store_true",help="Write validated batches to DATABASE_URL; provision schema first")
    args=p.parse_args()
    if not args.export and not args.persist:
        p.error("--export or --persist is required")
    now=datetime.now(timezone.utc)
    batches=[(m,r) for m,r in (*local_batches(args.local_football,now),*nba_batches(now)) if r]
    if args.export:
        args.export.write_text(compact(batches),encoding="utf8")
    if args.persist:
        from app.db import is_postgres
        target=os.getenv("GOLDEN_DAY_DATABASE_URL") or os.getenv("DATABASE_URL","")
        if not is_postgres(target):
            p.error("PostgreSQL DATABASE_URL required for persistence")
        for manifest,rows in batches:
            save(target,manifest,rows)
    print(compact({"batches":len(batches),"rows":sum(len(r) for _,r in batches)}))


if __name__=="__main__":
    main()
