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
        row = con.execute("SELECT approved FROM gd_sources WHERE source_id = ?", (SOURCE,)).fetchone()
        if not row or not row["approved"]:
            raise PermissionError("Source requires explicit license review before synchronization")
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
