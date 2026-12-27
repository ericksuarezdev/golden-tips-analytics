import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from app.db import db_session
from golden_data.props_daily import capture
from golden_data.replay_jornada import replay


class ReplayTests(unittest.TestCase):
    def test_original_time_and_deduplication(self):
        now = datetime(2026, 12, 27, tzinfo=timezone.utc)
        played = (now - timedelta(hours=3)).isoformat()
        game = dict(start=played, home="A", away="B", score=[88, 93])
        with tempfile.TemporaryDirectory() as tmp:
            target = str(Path(tmp) / "test.db")
            with db_session(target) as db:
                db.execute("CREATE TABLE model_cache(name TEXT PRIMARY KEY, updated TEXT, data TEXT)")
                for key, hours in (("nba-scores", 1), ("unknown-scores", 2),
                                   ("epl-scores", 240), ("laliga-scores", -1)):
                    db.execute("INSERT INTO model_cache VALUES (?,?,?)",
                               ("golden-day-v1-" + key, (now-timedelta(hours=hours)).isoformat(),
                                json.dumps({"id": game})))
                db.execute("INSERT INTO model_cache VALUES (?,?,?)",
                           ("golden-day-v1-nba-odds", now.isoformat(), "bad"))
            self.assertEqual(replay(target, now), (1, 1))
            self.assertEqual(replay(target, now), (0, 1))
            with db_session(target) as db:
                rows = db.execute("SELECT * FROM golden_day_observations").fetchall()
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["observed_at"], (now-timedelta(hours=1)).isoformat())

    @patch("golden_data.props_daily.choose_event", return_value=(0, "id", {}))
    @patch("golden_data.props_daily.db_session")
    @patch("requests.get")
    @patch("app.v4data.quota")
    def test_block_unwritable_props(self, quota, get, session, choose):
        db = session.return_value.__enter__.return_value
        db.execute.return_value.fetchone.return_value = {"writable": False}
        with self.assertRaisesRegex(RuntimeError, "storage unavailable"):
            capture("postgresql://example", "unused", {}, datetime.now(timezone.utc))
        quota.assert_not_called()
        get.assert_not_called()

    @unittest.skipUnless(os.getenv("GTA_TEST_POSTGRES_URL"), "CI database only")
    def test_postgres_schema(self):
        path = Path(__file__).resolve().parents[1] / "scripts/provision_jornada_history.sql"
        with db_session(os.environ["GTA_TEST_POSTGRES_URL"]) as db:
            for _ in range(2):
                for statement in path.read_text(encoding="utf-8").split(";"):
                    if statement.strip() and statement.strip() != "COMMIT":
                        db.execute(statement)
            for table in ("golden_day_observations", "golden_player_prop_observations"):
                self.assertIsNotNone(db.execute("SELECT to_regclass(?) AS t", (table,)).fetchone()["t"])
            db.rollback()
