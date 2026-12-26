"""Explicit sync of reviewed OpenFootball JSON datasets; no paid API."""
import argparse
import tempfile
from pathlib import Path
from urllib.request import urlopen
from urllib.error import HTTPError, URLError
import time
from datetime import datetime, timezone
from app.db import db_session
from golden_data import initialize
from golden_data.import_json import import_file

SOURCE = "openfootball-json"
BASE = "https://raw.githubusercontent.com/openfootball/football.json/master/"
LEAGUES = {"laliga":"es.1","eredivisie":"nl.1","primeira":"pt.1","epl":"en.1", "championship":"en.2", "bundesliga":"de.1",
           "serie-a":"it.1", "ligue-1":"fr.1"}
SEASONS = ("2024-25","2025-26","2026-27")

def download(url):
    for attempt in range(4):
        time.sleep(1 if attempt == 0 else 2 ** attempt)
        try:
            with urlopen(url, timeout=30) as response:
                return response.read(5_000_001)
        except HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or attempt == 3:
                raise
        except URLError:
            if attempt == 3:
                raise

def sync(target, seasons=SEASONS):
    initialize(target)
    with db_session(target) as con:
        row = con.execute("SELECT approved FROM gd_sources WHERE source_id = ?", (SOURCE,)).fetchone()
        if not row or not row["approved"]:
            raise PermissionError("Source requires explicit license review before synchronization")
    failures = []
    for season in seasons:
        for competition, filename in LEAGUES.items():
            url = BASE + season + "/" + filename + ".json"
            try:
                data = download(url)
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
