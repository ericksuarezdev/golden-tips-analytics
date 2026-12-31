"""Season boundary, no destructive purge, and historical model inputs."""
import json
import os
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import patch

from app.db import db_session
from golden_data import bot_training as bot, detail_stats as detail
from golden_data import nba_play_context as plays, reference_history as ref, trends
from golden_data.history_window import history_start, nba_seasons

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 29, 12, tzinfo=timezone.utc)


class HistoryWindowTests(unittest.TestCase):
    def test_season_rollover_and_other_sports(self):
        self.assertEqual(history_start(date(2026, 12, 29), "nba"), date(2024, 7, 1))
        self.assertEqual(history_start(date(2027, 6, 30), "nba"), date(2024, 7, 1))
        self.assertEqual(history_start(date(2027, 7, 1), "nba"), date(2025, 7, 1))
        self.assertEqual(nba_seasons(date(2026,12,29)),["2026-27","2025-26","2024-25"])
        self.assertEqual(nba_seasons(date(2027,6,30)),["2026-27","2025-26","2024-25"])
        self.assertEqual(nba_seasons(date(2027,7,1)),["2027-28","2026-27","2025-26"])
        self.assertEqual(history_start(date(2028, 2, 29), "football"), date(2023, 2, 28))
        self.assertEqual(history_start(date(2026, 12, 29), "football"), date(2021, 12, 29))
        for sport in ("nhl", "nfl", "euroleague"):
            self.assertEqual(history_start(date(2026, 12, 29), sport), date(2024, 7, 1))
            self.assertEqual(history_start(date(2027, 2, 1), sport), date(2024, 7, 1))
            self.assertEqual(history_start(date(2027, 7, 1), sport), date(2025, 7, 1))
        for sport in ("mlb", "tennis", "table_tennis"):
            self.assertEqual(history_start(date(2026, 12, 31), sport), date(2024, 1, 1))
            self.assertEqual(history_start(date(2027, 1, 1), sport), date(2025, 1, 1))
        # July 1 UTC is still June 30 in Colombia until 05:00 UTC.
        before = datetime(2027, 7, 1, 4, 59, tzinfo=timezone.utc)
        self.assertEqual(history_start(ref.today_local(before), "nba"), date(2024, 7, 1))
        self.assertEqual(detail.checked_day("2024-07-01", before, "nba"), date(2024, 7, 1))
        after = datetime(2027, 7, 1, 5, 0, tzinfo=timezone.utc)
        with self.assertRaises(ValueError):
            detail.checked_day("2024-07-01", after, "nba")

    def test_reference_import_and_model_training(self):
        def batch(day, season):
            payload = {"matches": [{"date": day, "team1": "A", "team2": "B", "score": [100, 90]}]}
            return ref.build("wiki-nba", "nba", season, json.dumps(payload).encode(),
                             "https://example.invalid", {}, NOW)
        self.assertEqual(batch("2024-06-30", "2023-24"), (None, []))
        self.assertEqual(len(batch("2024-07-01", "2024-25")[1]), 1)
        records = [
            ("wiki-nba", "nba", "nba", "old", "2024-06-30", "A", "B", 100, 90),
            ("wiki-nba", "nba", "nba", "new", "2024-07-01", "A", "B", 100, 90),
            ("openfootball-json", "football", "epl", "foot", "2023-05-01", "A", "B", 2, 1),
        ]
        report = bot.train(records, NOW)
        counts = {s["sport"]: s["games"] for s in report["scopes"]}
        self.assertEqual(counts, {"nba": 1, "football": 1})
        self.assertEqual(report["nba_window_start"], "2024-07-01")
        self.assertEqual(report["window_start"], "2021-12-29")
        self.assertEqual(bot.project_report(report, NOW)["games"], 2)
        report["nba_window_start"] = "2021-12-29"
        with self.assertRaises(ValueError):
            bot.project_report(report, NOW)

    def test_other_sport_training_windows(self):
        rows=[
            ("nflverse","nfl","nfl","old","2024-02-11","A","B",24,21),
            ("nflverse","nfl","nfl","new","2025-02-09","A","B",24,21),
            ("retrosheet","mlb","mlb","old","2023-09-01","A","B",3,1),
            ("retrosheet","mlb","mlb","new","2024-04-01","A","B",3,1),
        ]
        report=bot.train(rows,NOW)
        self.assertEqual({scope["sport"]:scope["games"] for scope in report["scopes"]},{"nfl":1,"mlb":1})
        self.assertEqual(bot.project_report(report,NOW)["games"],2)
        self.assertEqual(report["seasonal_windows"]["nfl"],"2024-07-01")
        self.assertEqual(report["seasonal_windows"]["mlb"],"2024-01-01")

    def test_trends_and_training_exclude_old_stored_data(self):
        with tempfile.TemporaryDirectory() as td:
            target = str(Path(td) / "db.sqlite")
            with db_session(target) as db:
                for name in ("provision_reference_history.sql", "provision_open_history.sql"):
                    for stmt in (ROOT / "scripts" / name).read_text().split(";"):
                        if stmt.strip():
                            db.execute(stmt)
                for day, season, home, source, sport, comp in (
                    ("2024-06-30", "2023-24", "Old team", "wiki-nba", "nba", "nba"),
                    ("2024-07-01", "2024-25", "A", "wiki-nba", "nba", "nba"),
                    ("2023-05-01", "2022-23", "Old football", "openfootball-json", "football", "epl"),
                ):
                    db.execute("INSERT INTO golden_reference_imports VALUES (?,?,?,?,?,?,?,?,?,?)",
                               (source, comp, season, day, "url", "license", "credit", "{}", 1, NOW.isoformat()))
                    db.execute("INSERT INTO golden_reference_finals VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                               (source, comp, season, sport, day, home, "B", 100, 90, None, None, day, NOW.isoformat()))
            cat = trends.catalog(target, "nba-history", "team", NOW)
            self.assertEqual(cat["seasons"], ["2024-25"])
            self.assertNotIn("Old team", {item["id"] for item in cat["entities"]})
            self.assertEqual(trends.base_rows(target, "nba-history", "team", "Old team", NOW), [])
            self.assertEqual(len(trends.base_rows(target, "epl-history", "team", "Old football", NOW)), 1)
            self.assertEqual(len(bot.db_records(target, NOW)), 2)
            with db_session(target) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM golden_reference_finals").fetchone()[0], 3)

    def test_old_detail_records_are_retained_but_not_selected(self):
        with tempfile.TemporaryDirectory() as td:
            target = str(Path(td) / "db.sqlite")
            detail.init_local(target)
            old = detail.game_record("dunkapi", "nba", "old", date(2024, 6, 30),
                                     "A", "B", 100, 90, {}, "url", "license", "rev", NOW)
            detail.save(target, [old], [])
            with patch.dict(os.environ, {"DUNKAPI_API_KEY": "test-only", "GOLDEN_DETAIL_DUNKAPI_FREE": "1"}):
                with patch.object(detail, "request_json") as request:
                    self.assertEqual(plays.daily(target, NOW), "unchanged")
                    request.assert_not_called()
            self.assertEqual(trends.base_rows(target, "nba-dunk", "team", "A", NOW), [])
            with db_session(target) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM golden_detail_games").fetchone()[0], 1)

    def test_legacy_training_cache_not_returned(self):
        with tempfile.TemporaryDirectory() as td:
            target = str(Path(td) / "db.sqlite")
            with db_session(target) as db:
                db.execute("CREATE TABLE model_cache(name TEXT PRIMARY KEY, updated TEXT, data TEXT)")
            raw=bot.train([("retrosheet","mlb","mlb","new","2024-04-01","A","B",3,1)],NOW)
            raw.pop("window_policy")
            bot.save_report(target,raw)
            self.assertIsNone(bot.read_report(target,NOW))

    def test_cached_report_not_reused_at_nba_rollover(self):
        before = datetime(2027, 6, 30, 20, tzinfo=timezone.utc)
        after = datetime(2027, 7, 1, 6, tzinfo=timezone.utc)
        record = ("wiki-nba", "nba", "nba", "old", "2024-07-01", "A", "B", 100, 90)
        with tempfile.TemporaryDirectory() as td:
            target = str(Path(td) / "db.sqlite")
            with db_session(target) as db:
                db.execute("CREATE TABLE model_cache(name TEXT PRIMARY KEY, updated TEXT, data TEXT)")
            bot.save_report(target, bot.train([record], before))
            self.assertEqual(bot.read_report(target, before)["games"], 1)
            self.assertIsNone(bot.read_report(target, after))


if __name__ == "__main__":
    unittest.main()
