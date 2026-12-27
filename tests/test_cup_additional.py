"""Pinned open-data import integration tests, no network or provider keys."""
import tempfile
import unittest
from pathlib import Path
from app.db import db_session
from golden_data.cup_data import baseline, is_partial, source_url
from golden_data.seed_cups import seed_additional_cups

EXPECTED = {"sud2024": 157, "sud2025": 64, "uel2024-25": 189, "euro2024": 51}

class AdditionalCupTests(unittest.TestCase):
    def test_snapshot(self):
        data = baseline()
        for edition, count in EXPECTED.items():
            self.assertEqual(len(data[edition]), count)
            self.assertEqual(is_partial(edition, data[edition]), edition == "sud2025")
            self.assertNotIn("/blob/master/", source_url(edition))
        self.assertEqual(sum(EXPECTED.values()), 461)

    def test_database_idempotence_and_revocation(self):
        with tempfile.TemporaryDirectory() as directory:
            db_path = str(Path(directory) / "golden-data.db")
            self.assertEqual(seed_additional_cups(db_path), EXPECTED)
            self.assertEqual(seed_additional_cups(db_path), EXPECTED)
            with db_session(db_path) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) AS n FROM gd_matches").fetchone()["n"], 461)
                self.assertEqual(db.execute("SELECT COUNT(*) AS n FROM gd_sources WHERE approved=1 AND license_name='CC0-1.0'").fetchone()["n"], 4)
                db.execute("UPDATE gd_sources SET approved=0 WHERE source_id='openfootball-cup-sud2025'")
            self.assertNotIn("sud2025", seed_additional_cups(db_path))
            with db_session(db_path) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) AS n FROM gd_matches m JOIN gd_sources s ON s.source_id=m.source_id WHERE s.approved=1").fetchone()["n"], 397)
