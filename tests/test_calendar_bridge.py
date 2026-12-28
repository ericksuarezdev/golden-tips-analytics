"""Calendar bridge contract using synthetic private observations, no network."""
import json
import os
import tempfile
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from app.db import db_session, init_db
from app.engine.signal_journal import available_events, record_forecast, JournalConflict
from golden_data.calendar_bridge import (STATUS_KEY, RECEIPT_PREFIX, CalendarLedgerMissing,
    _record_status, publish_receipt, read_candidates, read_receipt_candidates,
    reconcile, reconcile_entries, sync)
from golden_data.market_journal import SCHEMA, save_capture

NOW = datetime(2026, 12, 28, 18, tzinfo=timezone.utc)
OBS = NOW - timedelta(hours=2)
START = NOW + timedelta(days=1)


class CalendarContract:
    def setup_tables(self):
        with db_session(self.target) as db:
            db.execute(SCHEMA)
            db.execute("CREATE TABLE model_cache (name TEXT PRIMARY KEY,updated TEXT,data TEXT)")

    def observation(self, key, league="nba", observed=OBS, start=START,
                    kind="odds", home="Home", away="Away", cache=True):
        observed = observed.isoformat() if isinstance(observed, datetime) else observed
        start = start.isoformat() if isinstance(start, datetime) else start
        with db_session(self.target) as db:
            db.execute("""INSERT INTO golden_day_observations
                (source,league,kind,external_id,observed_at,start_time,home_team,away_team,payload)
                VALUES ('the-odds-api',?,?,?,?,?,?,?,'{}')""",
                (league, kind, key, observed, start, home, away))
            if cache:
                db.execute("""INSERT INTO model_cache VALUES (?,?, '{}')
                     ON CONFLICT(name) DO UPDATE SET updated=excluded.updated""",
                     ("golden-day-v1-"+league+"-odds",observed))

    def events(self):
        with db_session(self.target) as db:
            return [dict(r) for r in db.execute("SELECT * FROM events ORDER BY external_id").fetchall()]

    def test_current_source_scoped_calendar_and_idempotence(self):
        self.observation("a")
        self.observation("b", league="epl")
        self.observation("c", league="laliga")
        report = reconcile(self.target,self.target,NOW)
        self.assertEqual(report["inserted"],3)
        rows = self.events()
        self.assertEqual([r["league"] for r in rows],["NBA","EPL","La Liga - Spain"])
        for row in rows:
            self.assertEqual(row["source"],"the_odds_api")
            self.assertEqual(row["updated_at"],OBS.isoformat())
            self.assertIsNone(row["home_score"])
            self.assertIsNone(row["result_observed_at"])
        self.assertEqual(reconcile(self.target,self.target,NOW)["unchanged"],3)
        self.assertEqual(len(self.events()),3)
        options=available_events(self.target,now=NOW)
        self.assertEqual(options["events"],[])
        self.assertEqual(options["calendar_only"],{"football":2,"nba":1})
        with self.assertRaises(JournalConflict):
            record_forecast(self.target,dict(event_id=rows[0]["id"],model_version="test",
                trained_until=(NOW-timedelta(days=2)).isoformat(),selection="home",probability=.6,
                quote_source="test",odds_observed_at=OBS.isoformat(),market_odds=[1.8,2.1],
                authorized_use=True,authorization_ref="Synthetic test"),now=NOW)

    def test_observation_freshness_and_cache_revision(self):
        self.observation("stale-batch")
        self.observation("current",observed=OBS+timedelta(minutes=1))
        self.observation("already-started",observed=OBS+timedelta(minutes=1),start=NOW)
        self.observation("future",observed=NOW+timedelta(minutes=1),league="epl")
        self.observation("too-old",observed=NOW-timedelta(hours=37),league="laliga")
        candidates,rejected=read_candidates(self.target,NOW)
        self.assertEqual([r["external_id"] for r in candidates],["current"])
        self.assertEqual(rejected,3)
        # A newer cache with no eligible records must not revive older rows.
        with db_session(self.target) as db:
            db.execute("UPDATE model_cache SET updated=? WHERE name='golden-day-v1-nba-odds'",(NOW.isoformat(),))
        self.assertEqual(read_candidates(self.target,NOW)[0],[])

    def test_scores_invalid_dates_and_ambiguous_ids_not_copied(self):
        self.observation("same",league="nba")
        self.observation("same",league="epl")
        self.observation("final",kind="scores",start=NOW-timedelta(hours=12))
        self.observation("bad",start="2026-12-29T10:00:00")
        self.observation("wrong-region",league="nhl")
        candidates,rejected=read_candidates(self.target,NOW)
        self.assertEqual(candidates,[])
        self.assertEqual(rejected,3)
        self.assertEqual(reconcile(self.target,self.target,NOW)["inserted"],0)

    def test_never_change_results_or_conflicting_identity(self):
        self.observation("a")
        self.observation("b")
        reconcile(self.target,self.target,NOW)
        with db_session(self.target) as db:
            db.execute("UPDATE events SET status='status_final',home_score=110,away_score=100,result_observed_at=? WHERE external_id='a'",(NOW.isoformat(),))
            db.execute("UPDATE events SET home_team='Other' WHERE external_id='b'")
        self.observation("a",observed=OBS+timedelta(minutes=5))
        self.observation("b",observed=OBS+timedelta(minutes=5))
        self.assertEqual(reconcile(self.target,self.target,NOW)["conflicts"],2)
        a,b=self.events()
        self.assertEqual((a["home_score"],a["away_score"],a["status"]),(110,100,"status_final"))
        self.assertEqual(b["home_team"],"Other")
        self.assertEqual(a["updated_at"],OBS.isoformat())

    def test_existing_legacy_id_refreshed_only_with_real_later_timestamp(self):
        self.observation("a")
        reconcile(self.target,self.target,NOW)
        with db_session(self.target) as db:
            db.execute("UPDATE events SET updated_at=NULL WHERE external_id='a'")
        self.assertEqual(reconcile(self.target,self.target,NOW)["refreshed"],1)
        self.observation("a",observed=OBS+timedelta(minutes=10))
        self.assertEqual(reconcile(self.target,self.target,NOW)["refreshed"],1)
        self.assertEqual(self.events()[0]["updated_at"],(OBS+timedelta(minutes=10)).isoformat())
        with db_session(self.target) as db:
            db.execute("UPDATE model_cache SET updated=?",(OBS.isoformat(),))
        self.assertEqual(reconcile(self.target,self.target,NOW)["unchanged"],1)

    def test_private_production_guard(self):
        with patch("golden_data.calendar_bridge.reconcile") as action, \
                patch("golden_data.calendar_bridge._record_status") as recorder:
            for env in ({"RENDER":"false","GOLDEN_PERSONAL_MODE":"1","GOLDEN_CALENDAR_BRIDGE":"1"},
                        {"RENDER":"true","GOLDEN_PERSONAL_MODE":"0","GOLDEN_CALENDAR_BRIDGE":"1"},
                        {"RENDER":"true","GOLDEN_PERSONAL_MODE":"1","GOLDEN_CALENDAR_BRIDGE":"0"},
                        {"RENDER":"true","GOLDEN_PERSONAL_MODE":"1","GOLDEN_CALENDAR_BRIDGE":"1",
                         "DATABASE_URL":"","GOLDEN_DAY_DATABASE_URL":""}):
                with patch.dict(os.environ,env,clear=True):
                    self.assertIsNone(sync())
            action.assert_not_called()
            recorder.assert_not_called()

    def test_private_sync_uses_existing_canonical_database_not_capture_role(self):
        with patch("golden_data.calendar_bridge.reconcile") as action, \
                patch("golden_data.calendar_bridge._record_status") as recorder, patch.dict(os.environ,{
                "RENDER":"true","GOLDEN_PERSONAL_MODE":"1","GOLDEN_CALENDAR_BRIDGE":"1",
                "DATABASE_URL":"postgresql://synthetic/canonical",
                "GOLDEN_DAY_DATABASE_URL":"postgresql://synthetic/insert_only"},clear=True):
            action.return_value=dict(eligible=0,inserted=0,refreshed=0,unchanged=0,conflicts=0,rejected=0)
            sync()
            self.assertEqual(action.call_args.args[:2],("postgresql://synthetic/canonical","postgresql://synthetic/canonical"))
            self.assertEqual([call.args[2] for call in recorder.call_args_list], ["started", "no_candidates"])
            self.assertTrue(all(call.args[0] == "postgresql://synthetic/insert_only" for call in recorder.call_args_list))
            self.assertEqual(recorder.call_args_list[0].args[1], recorder.call_args_list[1].args[1])

    def test_status_preserves_newer_execution_and_contains_only_aggregates(self):
        _record_status(self.target, NOW, "started")
        counts = dict(eligible=2, inserted=1, refreshed=1, unchanged=0,
                      conflicts=0, rejected=0, private_payload="must not persist")
        _record_status(self.target, NOW, "ok", counts)
        _record_status(self.target, NOW-timedelta(seconds=1), "error", error_type="RuntimeError")
        with db_session(self.target) as db:
            row = db.execute("SELECT updated,data FROM model_cache WHERE name=?", (STATUS_KEY,)).fetchone()
        report = json.loads(row["data"])
        self.assertEqual(report["state"], "ok")
        self.assertEqual(report["counts"], {key:value for key,value in counts.items() if key!="private_payload"})
        self.assertEqual(row["updated"], NOW.isoformat(timespec="microseconds"))
        self.assertNotIn("private_payload", row["data"])
        self.assertNotIn("error_type", report)
        self.assertIn("finished_at", report)

    def test_status_distinguishes_missing_canonical_and_reconcile_error(self):
        env = {"RENDER":"true", "GOLDEN_PERSONAL_MODE":"1",
               "GOLDEN_DAY_DATABASE_URL":"postgresql://synthetic/cache", "DATABASE_URL":""}
        with patch("golden_data.calendar_bridge._record_status") as recorder, \
                patch("golden_data.calendar_bridge.reconcile") as action, patch.dict(os.environ,env,clear=True):
            self.assertIsNone(sync())
            self.assertEqual(recorder.call_args_list[-1].args[2], "missing_canonical")
            action.assert_not_called()
        env["DATABASE_URL"]="postgresql://synthetic/canonical"
        with patch("golden_data.calendar_bridge._record_status") as recorder, \
                patch("golden_data.calendar_bridge.reconcile", side_effect=RuntimeError("private DSN")), \
                patch.dict(os.environ,env,clear=True):
            with self.assertRaises(RuntimeError):
                sync()
            self.assertEqual(recorder.call_args_list[-1].args[2:5], ("error", None, "RuntimeError"))
            self.assertNotIn("private DSN", str(recorder.call_args_list))

    def test_status_failure_does_not_block_reconciliation(self):
        env = {"RENDER":"true", "GOLDEN_PERSONAL_MODE":"1",
               "DATABASE_URL":"postgresql://synthetic/canonical"}
        counts = dict(eligible=1, inserted=1, refreshed=0, unchanged=0, conflicts=0, rejected=0)
        with patch("golden_data.calendar_bridge._record_status", side_effect=RuntimeError("private DSN")), \
                patch("golden_data.calendar_bridge.reconcile", return_value=counts) as action, \
                patch.dict(os.environ,env,clear=True), self.assertLogs("golden_data.calendar_bridge") as logs:
            self.assertEqual(sync(), counts)
            action.assert_called_once()
            self.assertNotIn("private DSN", " ".join(logs.output))

    def cache_revision(self, league, observed=OBS):
        with db_session(self.target) as db:
            db.execute("""INSERT INTO model_cache(name,updated,data) VALUES (?,?,'{}')
                ON CONFLICT(name) DO UPDATE SET updated=excluded.updated""",
                ("golden-day-v1-"+league+"-odds",observed.isoformat()))

    def game(self):
        return dict(home="Home",away="Away",start=START.isoformat(),
            market=dict(count=2,oldest=OBS.isoformat(),rows=[
                dict(label="Home",price=1.9,avg=1.8,probability=.5,book="Private Book"),
                dict(label="Away",price=2.1,avg=2.0,probability=.5,book="Private Book")]),
            raw_secret="never persist this")

    def test_post_commit_receipt_identity_only_and_current_revision(self):
        self.cache_revision("nba")
        self.assertEqual(save_capture(self.target,"nba","odds",OBS,{"a":self.game()},calendar_receipt=True),1)
        with db_session(self.target) as db:
            receipt=db.execute("SELECT data FROM model_cache WHERE name=?",(RECEIPT_PREFIX+"nba",)).fetchone()["data"]
            ledger=db.execute("SELECT COUNT(*) AS n FROM golden_day_observations").fetchone()["n"]
        self.assertEqual(ledger,1)
        self.assertEqual(set(json.loads(receipt)["games"][0]),{"external_id","home_team","away_team","start_time"})
        self.assertNotIn("Private Book",receipt)
        self.assertNotIn("market",receipt)
        self.assertEqual(save_capture(self.target,"nba","odds",OBS,{"a":self.game()},calendar_receipt=True),0)
        entries,rejected,matched=read_receipt_candidates(self.target,NOW)
        self.assertEqual((len(entries),rejected,matched),(1,0,1))
        self.assertEqual(entries[0]["updated_at"],OBS.isoformat())
        self.assertEqual(reconcile_entries(self.target,entries,rejected)["inserted"],1)
        self.assertEqual(reconcile_entries(self.target,entries,rejected)["unchanged"],1)
        self.cache_revision("nba",OBS+timedelta(minutes=1))
        self.assertEqual(read_receipt_candidates(self.target,NOW),([],0,0))

    def test_ledger_rollback_never_publishes_receipt(self):
        self.cache_revision("nba")
        bad=self.game();del bad["start"]
        with self.assertRaises(KeyError):
            save_capture(self.target,"nba","odds",OBS,{"a":self.game(),"bad":bad},calendar_receipt=True)
        with db_session(self.target) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) AS n FROM golden_day_observations").fetchone()["n"],0)
            self.assertIsNone(db.execute("SELECT name FROM model_cache WHERE name=?",(RECEIPT_PREFIX+"nba",)).fetchone())

    def test_empty_current_receipt_and_ambiguous_identity_fail_closed(self):
        for league in ("nba","epl","laliga"):
            self.cache_revision(league)
        self.assertEqual(save_capture(self.target,"laliga","odds",OBS,{},calendar_receipt=True),0)
        for league in ("nba","epl"):
            save_capture(self.target,league,"odds",OBS,{"same":self.game()},calendar_receipt=True)
        self.assertEqual(read_receipt_candidates(self.target,NOW),([],2,3))
        self.cache_revision("nba",OBS+timedelta(minutes=1))
        # An older worker cannot revive a stale receipt.
        publish_receipt(self.target,"nba",OBS,[{"external_id":"stale","home_team":"A","away_team":"B","start_time":START.isoformat()}])
        entries,rejected,matched=read_receipt_candidates(self.target,NOW)
        self.assertEqual((len(entries),rejected,matched),(1,0,2))
        self.assertEqual(entries[0]["league"],"EPL")

    def test_receipt_failure_preserves_committed_ledger(self):
        self.cache_revision("nba")
        with patch("golden_data.calendar_bridge.publish_receipt",side_effect=RuntimeError("private DSN")), \
                self.assertLogs("golden_data.market_journal") as logs:
            self.assertEqual(save_capture(self.target,"nba","odds",OBS,{"a":self.game()},calendar_receipt=True),1)
            self.assertNotIn("private DSN"," ".join(logs.output))
        self.assertEqual(read_receipt_candidates(self.target,NOW),([],0,0))
        self.assertEqual(len(read_candidates(self.target,NOW)[0]),1)

    def test_fallback_uses_only_receipt_and_canonical_events_target(self):
        env={"RENDER":"true","GOLDEN_PERSONAL_MODE":"1",
             "DATABASE_URL":"postgresql://synthetic/canonical","GOLDEN_DAY_DATABASE_URL":"postgresql://synthetic/capture"}
        counts=dict(eligible=1,inserted=1,refreshed=0,unchanged=0,conflicts=0,rejected=0)
        with patch.dict(os.environ,env,clear=True), patch("golden_data.calendar_bridge.reconcile",side_effect=CalendarLedgerMissing()), \
                patch("golden_data.calendar_bridge.read_receipt_candidates",return_value=([{"synthetic":True}],0,1)) as reader, \
                patch("golden_data.calendar_bridge.reconcile_entries",return_value=counts) as writer, \
                patch("golden_data.calendar_bridge._record_status") as recorder:
            self.assertEqual(sync(),counts)
            self.assertEqual(reader.call_args.args[0],env["GOLDEN_DAY_DATABASE_URL"])
            self.assertEqual(writer.call_args.args[0],env["DATABASE_URL"])
            self.assertEqual(recorder.call_args.args[2],"partial_receipts")
            self.assertEqual(recorder.call_args.kwargs,dict(source_mode="receipt",matched_scopes=1))
        with patch.dict(os.environ,env,clear=True), patch("golden_data.calendar_bridge.reconcile",side_effect=RuntimeError("write failed")), \
                patch("golden_data.calendar_bridge.read_receipt_candidates") as reader,patch("golden_data.calendar_bridge._record_status"):
            with self.assertRaises(RuntimeError):
                sync()
            reader.assert_not_called()

    def test_waiting_receipt_is_not_reported_as_success(self):
        env={"RENDER":"true","GOLDEN_PERSONAL_MODE":"1",
             "DATABASE_URL":"postgresql://synthetic/canonical","GOLDEN_DAY_DATABASE_URL":"postgresql://synthetic/capture"}
        with patch.dict(os.environ,env,clear=True),patch("golden_data.calendar_bridge.reconcile",side_effect=CalendarLedgerMissing()), \
                patch("golden_data.calendar_bridge.read_receipt_candidates",return_value=([],0,0)), \
                patch("golden_data.calendar_bridge._record_status") as recorder:
            self.assertEqual(sync()["eligible"],0)
            self.assertEqual(recorder.call_args.args[2],"waiting_receipt")

    def test_only_missing_read_relation_triggers_special_exception(self):
        class MissingRelation(RuntimeError):
            sqlstate="42P01"
        class PermissionFailure(RuntimeError):
            sqlstate="42501"
        with patch("golden_data.calendar_bridge.db_session",side_effect=MissingRelation()):
            with self.assertRaises(CalendarLedgerMissing):
                read_candidates("synthetic",NOW)
        with patch("golden_data.calendar_bridge.db_session",side_effect=PermissionFailure()):
            with self.assertRaises(PermissionFailure):
                read_candidates("synthetic",NOW)


class SQLiteCalendarTests(CalendarContract,unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.target=str(Path(self.temp.name)/"test.db")
        init_db(self.target)
        self.setup_tables()


@unittest.skipUnless(os.getenv("GTA_TEST_POSTGRES_URL"),"Isolated PostgreSQL test URL required.")
class PostgreSQLCalendarTests(CalendarContract,unittest.TestCase):
    def setUp(self):
        import psycopg
        from psycopg import sql
        url=os.environ["GTA_TEST_POSTGRES_URL"]
        schema="calendar_test_"+uuid.uuid4().hex
        with psycopg.connect(url,autocommit=True) as con:
            con.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        def cleanup():
            with psycopg.connect(url,autocommit=True) as con:
                con.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
        self.addCleanup(cleanup)
        parts=urlsplit(url)
        query=parse_qsl(parts.query,keep_blank_values=True)
        query.append(("options","-csearch_path="+schema))
        self.target=urlunsplit(parts._replace(query=urlencode(query)))
        init_db(self.target)
        self.setup_tables()

    def test_real_split_postgres_schema_receipt_to_canonical_events(self):
        """Simulate separate configured databases with real SQLSTATE and transactions."""
        import psycopg
        from psycopg import sql
        url=os.environ["GTA_TEST_POSTGRES_URL"]
        schema="calendar_canonical_"+uuid.uuid4().hex
        with psycopg.connect(url,autocommit=True) as con:
            con.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        def cleanup():
            with psycopg.connect(url,autocommit=True) as con:
                con.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
        self.addCleanup(cleanup)
        parts=urlsplit(url)
        query=parse_qsl(parts.query,keep_blank_values=True)
        query.append(("options","-csearch_path="+schema))
        canonical=urlunsplit(parts._replace(query=urlencode(query)))
        init_db(canonical)  # events exists; intentionally no Jornada tables
        current=datetime.now(timezone.utc)
        observed=current-timedelta(minutes=10)
        start=current+timedelta(days=1)
        self.cache_revision("nba",observed)
        game=self.game();game["start"]=start.isoformat();game["market"]["oldest"]=observed.isoformat()
        self.assertEqual(save_capture(self.target,"nba","odds",observed,{"split":game},calendar_receipt=True),1)
        with patch.dict(os.environ,{"RENDER":"true","GOLDEN_PERSONAL_MODE":"1",
                         "DATABASE_URL":canonical,"GOLDEN_DAY_DATABASE_URL":self.target},clear=True):
            self.assertEqual(sync()["inserted"],1)
            self.assertEqual(sync()["unchanged"],1)
        with db_session(canonical) as db:
            row=db.execute("SELECT * FROM events WHERE external_id='split'").fetchone()
            self.assertEqual(row["source"],"the_odds_api")
            self.assertEqual(row["updated_at"],observed.isoformat())
            self.assertIsNone(row["home_score"])
        with db_session(self.target) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) AS n FROM events").fetchone()["n"],0)
            state=json.loads(db.execute("SELECT data FROM model_cache WHERE name=?",(STATUS_KEY,)).fetchone()["data"])
        self.assertEqual((state["state"],state["source_mode"],state["matched_scopes"]),("partial_receipts","receipt",1))


if __name__=="__main__":
    unittest.main()


