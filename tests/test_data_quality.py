import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.db import db_session
from golden_data import data_quality as quality

NOW = datetime(2026,12,29,18,tzinfo=timezone.utc)


class DataQualityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.target = str(Path(self.tmp.name)/"quality.db")
        with db_session(self.target) as db:
            db.execute("CREATE TABLE golden_day_observations(source TEXT,league TEXT,kind TEXT,observed_at TEXT)")
            db.execute("CREATE TABLE golden_player_prop_observations(observed_at TEXT)")
            db.execute("CREATE TABLE golden_detail_runs(source TEXT,competition TEXT,cycle TEXT,state TEXT,game_count INTEGER,player_count INTEGER,observed_at TEXT)")
            db.execute("CREATE TABLE model_cache(name TEXT PRIMARY KEY,updated TEXT,data TEXT)")

    def day(self, report, league, kind):
        return next(c[kind] for c in report["day"] if c["league"]==league)

    def test_observation_source_age_and_true_empty(self):
        with db_session(self.target) as db:
            for source,league,kind,stamp in [
                ("the-odds-api","nba","scores",(NOW-timedelta(hours=48)).isoformat()),
                ("the-odds-api","nba","scores",(NOW-timedelta(hours=50)).isoformat()),
                ("the-odds-api","nba","odds",(NOW-timedelta(hours=1)).isoformat()),
                ("unreviewed","nba","scores",NOW.isoformat()),
                ("the-odds-api","unreviewed","scores",NOW.isoformat()),
                ("the-odds-api","nfl","scores",(NOW+timedelta(hours=1)).isoformat()),
                ("the-odds-api","nhl","scores","not a date"),
            ]:
                db.execute("INSERT INTO golden_day_observations VALUES(?,?,?,?)",(source,league,kind,stamp))
            db.execute("INSERT INTO golden_player_prop_observations VALUES(?)",(NOW.isoformat(),))
        report=quality.snapshot(self.target,NOW)
        self.assertEqual(len(report["day"]),9)
        self.assertEqual(self.day(report,"euroleague","scores")["state"],"empty")
        old=self.day(report,"nba","scores")
        self.assertEqual((old["count"],old["state"],old["age_hours"]),(2,"aged",48))
        self.assertEqual(old["last_local"],"2026-12-27 13:00")
        self.assertEqual(self.day(report,"nba","odds")["state"],"recent")
        self.assertEqual(self.day(report,"tennis","scores")["state"],"empty")
        self.assertEqual(self.day(report,"tennis","scores")["count"],0)
        self.assertEqual(self.day(report,"nfl","scores")["state"],"invalid")
        self.assertEqual(self.day(report,"nhl","scores")["state"],"invalid")
        self.assertEqual(report["props"]["count"],1)

    def test_nba_coverage_reports_actual_distinct_games_and_players_by_active_season(self):
        with db_session(self.target) as db:
            db.execute("CREATE TABLE golden_detail_games(source TEXT,competition TEXT,external_id TEXT,season TEXT,game_date TEXT)")
            db.execute("CREATE TABLE golden_detail_players(source TEXT,competition TEXT,external_id TEXT,player_id TEXT)")
            for row in [
                ("dunkapi","nba","g1","2026-27","2026-12-26"),
                ("dunkapi","nba","g2","2026-27","2026-12-27"),
                ("dunkapi","nba","g3","2026-27","2026-12-28"),
                ("dunkapi","nba","old","2023-24","2024-01-01"),
                ("dunkapi","nba","future","2026-27","2027-01-02"),
                ("other","nba","g1","2026-27","2026-12-26"),
                ("dunkapi","other","g1","2026-27","2026-12-26"),
                ("dunkapi","nba","hist","2025-26","2026-01-01"),
            ]: db.execute("INSERT INTO golden_detail_games VALUES(?,?,?,?,?)",row)
            for row in [
                ("dunkapi","nba","g1","p1"),("dunkapi","nba","g1","p2"),
                ("dunkapi","nba","g2","p1"),("other","nba","g3","p3"),
                ("dunkapi","other","g3","p4"),("dunkapi","nba","future","p5"),
                ("dunkapi","nba","old","p6"),("dunkapi","nba","hist","p7"),
            ]: db.execute("INSERT INTO golden_detail_players VALUES(?,?,?,?)",row)
        report=quality.snapshot(self.target,NOW)["nba_coverage"]
        self.assertEqual(report["state"],"available")
        self.assertEqual([r["season"] for r in report["seasons"]],["2026-27","2025-26"])
        first=report["seasons"][0]
        self.assertEqual(tuple(first[k] for k in ("games","detailed","player_rows","players")),(3,2,3,2))
        self.assertEqual(first["newest_game"],"2026-12-28")
        self.assertEqual(first["newest_player_game"],"2026-12-27")
        self.assertEqual(report["seasons"][1]["players"],1)
        self.assertNotIn("2024-25", [r["season"] for r in report["seasons"]])
        with db_session(self.target) as db: db.execute("DROP TABLE golden_detail_players")
        self.assertEqual(quality.snapshot(self.target,NOW)["nba_coverage"],{"state":"unavailable","seasons":[]})

    def test_tennis_tournaments_aggregated_only_when_reviewed(self):
        with db_session(self.target) as db:
            for source,key in (("the-odds-api","tennis_atp_us_open"),("the-odds-api","tennis_wta_us_open"),
                               ("the-odds-api","tennis_atp_aus_open_singles"),("other","tennis_atp_us_open")):
                db.execute("INSERT INTO golden_day_observations VALUES(?,?,?,?)",(source,key,"scores",NOW.isoformat()))
        report=quality.snapshot(self.target,NOW)
        self.assertEqual(self.day(report,"tennis","scores")["count"],2)
        self.assertEqual(self.day(report,"table_tennis","scores")["count"],0)

    def test_latest_cycle_per_collector_and_rotation(self):
        yesterday=NOW-timedelta(days=1)
        with db_session(self.target) as db:
            for source,league,stamp,state,games,players in [
                ("dunkapi","nba",yesterday,"failed",0,0),
                ("dunkapi","nba",NOW,"partial",2,40),
                ("dunkapi","nba-plays",NOW,"unchanged",0,0),
                ("strikerapi","epl",yesterday,"complete",1,20),
                ("strikerapi","laliga",NOW,"started",0,0),
                ("puck-nightly","nhl",NOW,"unexpected",5,8),
            ]:
                db.execute("INSERT INTO golden_detail_runs VALUES(?,?,?,?,?,?,?)",
                           (source,league,stamp.date().isoformat(),state,games,players,stamp.isoformat()))
        report=quality.snapshot(self.target,NOW)
        by_label={c["label"]:c for c in report["collectors"]}
        nba=by_label["DunkAPI · NBA"]
        self.assertEqual((nba["state"],nba["games"],nba["players"]),("partial",2,40))
        self.assertEqual(by_label["DunkAPI · jugadas"]["state"],"unchanged")
        self.assertEqual(by_label["StrikerAPI · fútbol"]["competition"],"laliga")
        self.assertEqual(by_label["StrikerAPI · fútbol"]["state"],"started")
        self.assertEqual(by_label["Puck Nightly · NHL"]["state"],"invalid")
        self.assertEqual(by_label["PuckAPI · NHL"]["state"],"not-recorded")

    def test_unavailable_layer_does_not_turn_into_zero_or_hide_other_layers(self):
        with db_session(self.target) as db:
            db.execute("DROP TABLE golden_day_observations")
            db.execute("INSERT INTO golden_player_prop_observations VALUES(?)",(NOW.isoformat(),))
            db.execute("INSERT INTO model_cache VALUES(?,?,?)",
                       ("golden-day-v1-nba-scores",NOW.isoformat(),"not inspected"))
            db.execute("INSERT INTO model_cache VALUES(?,?,?)",
                       ("golden-day-v1-nba-odds",(NOW-timedelta(hours=72)).isoformat(),"not inspected"))
        report=quality.snapshot(self.target,NOW)
        self.assertFalse(report["ledger_readable"])
        self.assertEqual(self.day(report,"nba","scores")["state"],"unavailable")
        self.assertIsNone(self.day(report,"nba","scores")["count"])
        self.assertEqual(report["props"]["count"],1)
        self.assertEqual(report["collectors"][0]["state"],"not-recorded")
        cache=next(c for c in report["cache"] if c["league"]=="nba")
        self.assertEqual(cache["scores"]["state"],"recent")
        self.assertEqual(cache["odds"]["state"],"aged")
        self.assertNotIn("count",cache["scores"])
        self.assertNotIn("not inspected",repr(report))
        disabled=quality.snapshot(self.target,NOW,available=False)
        self.assertEqual(disabled["props"]["state"],"unavailable")
        self.assertIsNone(disabled["props"]["count"])



