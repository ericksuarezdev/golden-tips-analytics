"""Explicit sync of reviewed OpenFootball JSON datasets; no paid API."""
import argparse
import tempfile
from pathlib import Path
from urllib.request import urlopen
from datetime import datetime, timezone
from app.db import db_session
from golden_data import initialize
from golden_data.import_json import import_file

SOURCE = "openfootball-json"
BASE = "https://raw.githubusercontent.com/openfootball/football.json/master/"
LEAGUES = {"epl":"en.1", "championship":"en.2", "bundesliga":"de.1",
           "serie-a":"it.1", "ligue-1":"fr.1"}
SEASONS = ("2023-24","2024-25","2025-26","2026-27")

def sync(target):
    initialize(target)
    with db_session(target) as con:
        con.execute("INSERT INTO gd_sources (source_id,source_url,license_name,license_url,reviewed_at,approved) VALUES (?,?,?,?,?,?) ON CONFLICT DO NOTHING",
                    (SOURCE,"https://github.com/openfootball/football.json","CC0-1.0",
                     "https://github.com/openfootball/football.json#license",
                     "2026-12-25",1))
    failures = []
    for season in SEASONS:
        for competition, filename in LEAGUES.items():
            url = BASE + season + "/" + filename + ".json"
            try:
                with urlopen(url, timeout=30) as response:
                    data = response.read(5_000_001)
                if len(data)>5_000_000:
                    raise ValueError("Dataset exceeds size limit")
                with tempfile.TemporaryDirectory() as tmp:
                    path = Path(tmp)/"matches.json"
                    path.write_bytes(data)
                    count = import_file(target,path,SOURCE,competition,season)
                print(competition,season,count,"processed")
            except Exception as exc:
                failures.append((competition,season,str(exc)))
                print("FAILED",competition,season,str(exc))
    return failures

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--database",required=True)
    args = parser.parse_args()
    raise SystemExit(1 if sync(args.database) else 0)
