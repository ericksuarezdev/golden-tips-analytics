"""Seed a dedicated Golden Data database with the reviewed CC0 snapshot."""
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from app.db import db_session
from golden_data.approved_sources import register_openfootball
from golden_data.environments import targets
from golden_data.import_json import import_file


def seed(target):
    register_openfootball(target)
    data = Path(__file__).with_name("data") / "openfootball.json.gz"
    groups = json.loads(gzip.decompress(data.read_bytes()))
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "matches.json"
        for group, matches in groups.items():
            league, season = group.split("/")
            with db_session(target) as con:
                if con.execute("SELECT 1 FROM gd_matches WHERE source_id=? AND competition_id=? AND season=? LIMIT 1",
                               ("openfootball-json", league, season)).fetchone():
                    continue
            path.write_text(json.dumps(matches), encoding="utf8")
            print(group, import_file(target, path, "openfootball-json", league, season))


if __name__ == "__main__":
    seed(targets()["production"])
