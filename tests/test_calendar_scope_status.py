"""Scope-specific canonical calendar telemetry; local synthetic DB only."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.db import db_session, init_db
from golden_data.calendar_bridge import STATUS_KEY, SCOPES, reconcile_entries, _record_status


class CalendarScopeStatusTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.target = str(Path(directory.name) / "canonical.db")
        init_db(self.target)
        with db_session(self.target) as db:
            db.execute("CREATE TABLE model_cache(name TEXT PRIMARY KEY, updated TEXT, data TEXT)")
        self.now = datetime(2026, 12, 31, 23, tzinfo=timezone.utc)

    def fixture(self, scope, event_id):
        sport, league = SCOPES[scope]
        return dict(sport=sport, league=league, external_id=event_id, home_team="Home",
                    away_team="Away", start_time=(self.now+timedelta(days=1)).isoformat(),
                    updated_at=self.now.isoformat())

    def status(self):
        with db_session(self.target) as db:
            row = db.execute("SELECT data FROM model_cache WHERE name=?", (STATUS_KEY,)).fetchone()
        return json.loads(row["data"])

    def test_insert_refresh_unchanged_conflicts_and_empty_scope(self):
        a, b = self.fixture("nba", "a"), self.fixture("epl", "b")
        initial = reconcile_entries(self.target, [a, b], 2)
        self.assertEqual(initial["scope_counts"]["nba"]["inserted"], 1)
        self.assertEqual(initial["scope_counts"]["epl"]["inserted"], 1)
        self.assertEqual(initial["scope_counts"]["laliga"]["eligible"], 0)
        b["updated_at"] = (self.now+timedelta(minutes=5)).isoformat()
        c = self.fixture("nba", "c")
        conflict = dict(a, home_team="Different")
        report = reconcile_entries(self.target, [a, b, c, conflict], 1)
        nba = report["scope_counts"]["nba"]
        self.assertEqual(nba, dict(eligible=3, inserted=1, refreshed=0, unchanged=1, conflicts=1))
        self.assertEqual(report["scope_counts"]["epl"]["refreshed"], 1)
        self.assertEqual(report["rejected"], 1)
        self.assertNotIn("rejected", nba)
        _record_status(self.target, self.now, "ok", report, source_mode="receipt", matched_scopes=2)
        status = self.status()
        self.assertEqual(status["scope_counts"], report["scope_counts"])
        self.assertEqual(status["counts"]["eligible"], 4)
        self.assertNotIn("external_id", json.dumps(status))
        self.assertNotIn("Different", json.dumps(status))

    def test_scope_counts_require_complete_consistent_breakdown(self):
        report = reconcile_entries(self.target, [self.fixture("nba", "a")], 0)
        report["scope_counts"]["nba"]["secret"] = "not operational metadata"
        report["scope_counts"]["unknown"] = {"eligible": 100}
        _record_status(self.target, self.now, "ok", report)
        self.assertNotIn("secret", json.dumps(self.status()))
        self.assertNotIn("unknown", self.status()["scope_counts"])
        report["scope_counts"]["nba"]["inserted"] = 2
        _record_status(self.target, self.now, "ok", report)
        self.assertNotIn("scope_counts", self.status())
        self.assertEqual(self.status()["counts"]["inserted"], 1)

    def test_empty_reconciliation_preserves_zero_counts(self):
        report = reconcile_entries(self.target, [], 3)
        self.assertEqual(report["rejected"], 3)
        self.assertTrue(all(all(n == 0 for n in row.values()) for row in report["scope_counts"].values()))
        _record_status(self.target, self.now, "no_candidates", report, source_mode="ledger")
        self.assertEqual(self.status()["scope_counts"], report["scope_counts"])


if __name__ == "__main__":
    unittest.main()
