"""Load reviewed, revision-pinned tournament scores into Golden Data."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from app.db import db_session
from golden_data import initialize
from golden_data.cup_data import ADDITIONAL_CUPS, baseline, source_url
from golden_data.import_json import import_file


def seed_additional_cups(target):
    """Only factual 90-minute scores. Keep revoked sources disabled."""
    initialize(target)
    data = baseline()
    counts = {}
    for edition, (competition, season) in ADDITIONAL_CUPS.items():
        source = "openfootball-cup-" + edition
        with db_session(target) as db:
            db.execute(
                "INSERT INTO gd_sources VALUES (?,?,?,?,?,1) ON CONFLICT DO NOTHING",
                (source, source_url(edition), "CC0-1.0", source_url(edition, True), "2026-12-26"))
            if not db.execute("SELECT 1 FROM gd_sources WHERE source_id=? AND approved=1", (source,)).fetchone():
                continue
        # Administrative awards are not actual sporting scores.
        matches = [dict(date=d, team1=h, team2=a, score=[x,y])
                   for d,h,a,x,y,awarded in data[edition] if not awarded]
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "edition.json"
            path.write_text(json.dumps(matches, ensure_ascii=False), encoding="utf8")
            counts[edition] = import_file(target, path, source, competition, season)
    return counts
