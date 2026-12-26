"""Import OpenFootball-shaped JSON from a locally obtained, reviewed dataset."""
import argparse
import hashlib
import json
from datetime import date, datetime, timezone
from pathlib import Path
from app.db import db_session
from golden_data import initialize

def key(*parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()

def import_file(target, path, source, competition, season, *, refresh=False):
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    matches = raw if isinstance(raw, list) else raw.get("matches") if isinstance(raw, dict) else None
    if not isinstance(matches, list):
        raise ValueError("Expected a matches array")
    observed = datetime.now(timezone.utc).isoformat()
    with db_session(target) as con:
        if not con.execute("SELECT source_id FROM gd_sources WHERE source_id=? AND approved=1", (source,)).fetchone():
            raise ValueError("Source not approved")
        comp = con.execute("SELECT sport FROM gd_competitions WHERE competition_id=?", (competition,)).fetchone()
        postseason = source.startswith("wikipedia-nba-")
        if postseason != (competition == "nba-playoffs"):
            raise ValueError("Invalid postseason source")
        sport = "nba" if source == "538-nba" or source.startswith("wiki-regular-") or postseason else "football"
        if not comp or comp["sport"] != sport:
            raise ValueError("Invalid competition for source")
        con.execute("INSERT INTO gd_seasons VALUES (?,?) ON CONFLICT DO NOTHING", (competition, season))
        seen = set()
        for m in matches:
            home, away = m["team1"].strip(), m["team2"].strip()
            day = date.fromisoformat(m["date"]).isoformat()
            if not home or not away or home.casefold() == away.casefold():
                raise ValueError("Invalid teams")
            ids = [key(sport, source, n.casefold()) for n in (home, away)]
            external = key(competition, season, day, *ids)
            if external in seen:
                raise ValueError("Duplicate match in input")
            seen.add(external)
            score_data = m.get("score")
            score = score_data if isinstance(score_data, list) else (score_data or {}).get("ft")
            if score is not None and (not isinstance(score, list) or len(score)!=2 or any(type(x) is not int or x<0 for x in score)):
                raise ValueError("Invalid full-time score")
            for team_id, name in zip(ids, (home, away)):
                con.execute("INSERT INTO gd_teams VALUES (?,?,?) ON CONFLICT DO NOTHING", (team_id,sport,name))
            con.execute(
                "INSERT INTO gd_matches (source_id,external_id,competition_id,season,home_id,away_id,match_date,status,home_score,away_score,observed_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(source_id,external_id) DO UPDATE SET "
                "status=excluded.status,home_score=excluded.home_score,away_score=excluded.away_score,observed_at=excluded.observed_at "
                "WHERE excluded.status='finished' OR gd_matches.status<>'finished'",
                (source,external,competition,season,*ids,day,"finished" if score is not None else ("scheduled" if day >= datetime.now(timezone.utc).date().isoformat() else "unknown"),
                 *(score if score is not None else (None,None)),observed))
        if refresh:
            if not seen:
                raise ValueError("Empty season")
            # A moved fixture gets a new date-based ID. Retain the old row for
            # provenance, but never advertise both dates as active.
            con.execute("UPDATE gd_matches SET status='superseded' WHERE source_id=? AND competition_id=? AND season=? AND observed_at<>? AND status IN ('scheduled','unknown')",
                        (source, competition, season, observed))
    return len(seen)

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for name in ("database","file","source","competition","season"):
        p.add_argument("--"+name, required=True)
    a = p.parse_args()
    initialize(a.database)
    print(import_file(a.database,a.file,a.source,a.competition,a.season), "records processed")
