import argparse
import tempfile
from pathlib import Path
from urllib.request import urlopen
from app.db import db_session
from golden_data import initialize
from golden_data.import_json import import_file

URL = "https://raw.githubusercontent.com/openfootball/worldcup.json/master/2026/worldcup.json"
SOURCE = "openfootball-worldcup"

def sync(target):
    initialize(target)
    with db_session(target) as con:
        con.execute("INSERT INTO gd_sources (source_id,source_url,license_name,license_url,reviewed_at,approved) VALUES (?,?,?,?,?,?) ON CONFLICT DO NOTHING",
                    (SOURCE,"https://github.com/openfootball/worldcup.json","Public domain (declared)",
                     "https://github.com/openfootball/worldcup.json#readme","2026-12-25",1))
    with urlopen(URL,timeout=30) as response:
        data = response.read(5_000_001)
    if len(data)>5_000_000:
        raise ValueError("Dataset too large")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/"worldcup.json"
        path.write_bytes(data)
        return import_file(target,path,SOURCE,"world-cup","2026")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--database",required=True)
    args = parser.parse_args()
    print(sync(args.database),"records processed")
