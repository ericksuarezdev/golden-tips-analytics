"""Prospective journal: shared backend contract on SQLite and PostgreSQL."""
import os
import tempfile
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from app.db import db_session, init_db
from app.engine.signal_journal import (
    SETTLEMENTS, JournalConflict, ResultUnavailable, available_events,
    journal_metrics, journal_summary, record_forecast, settle_forecast,
)

NOW = datetime(2026,12,27,20,0,tzinfo=timezone.utc)
START = NOW + timedelta(hours=2)
RESULT = START + timedelta(hours=2)
LATER = RESULT + timedelta(minutes=10)


class JournalContract:
    def event(self, sport="football", **changes):
        base = dict(sport=sport,league="Synthetic",home_team="Test Home",away_team="Test Away",
            start_time=START.isoformat(),source="api_football" if sport=="football" else "espn_nba",
            external_id=uuid.uuid4().hex,status="NS" if sport=="football" else "STATUS_SCHEDULED",
            updated_at=(NOW-timedelta(minutes=5)).isoformat(),home_score=None,away_score=None,
            result_observed_at=None)
        base.update(changes)
        cols=list(base)
        with db_session(self.target) as con:
            return con.execute("INSERT INTO events("+",".join(cols)+") VALUES ("+
                ",".join("?" for _ in cols)+") RETURNING id",tuple(base.values())).fetchone()["id"]

    def payload(self,event_id,sport="football",**changes):
        data=dict(event_id=event_id,model_version="test-v1",
            trained_until=(NOW-timedelta(days=1)).isoformat(),selection="home",probability=.6,
            quote_source="synthetic-fixture",odds_observed_at=(NOW-timedelta(minutes=5)).isoformat(),
            market_odds=[2.,3.,4.] if sport=="football" else [1.9,1.9],
            authorized_use=True,authorization_ref="Synthetic test; no external data")
        data.update(changes)
        return data

    def final(self,event_id,sport="football",**changes):
        data=dict(status="FT" if sport=="football" else "status_final",
                  home_score=2 if sport=="football" else 110,away_score=1 if sport=="football" else 100,
                  result_observed_at=RESULT.isoformat())
        data.update(changes)
        with db_session(self.target) as con:
            con.execute("UPDATE events SET "+",".join(k+"=?" for k in data)+" WHERE id=?",
                        (*data.values(),event_id))

    def test_empty_read_does_not_create_journal(self):
        self.assertEqual(journal_summary(self.target,now=NOW)["total"],0)
        self.assertIsNone(journal_metrics(self.target,sport="football",model_version="test-v1",now=NOW)["metrics"])
        # Subsequent first valid write initializes the journal.
        e=self.event()
        self.assertEqual(record_forecast(self.target,self.payload(e),now=NOW)["status"],"recorded")

    def test_server_timestamp_and_immutable_duplicate(self):
        e=self.event()
        p=self.payload(e)
        a=record_forecast(self.target,p,now=NOW)
        self.assertEqual(a["forecast_at"],NOW.isoformat())
        self.assertEqual(a["qualification"],"not_certified")
        with self.assertRaises(JournalConflict):
            record_forecast(self.target,{**p,"probability":.99},now=NOW+timedelta(minutes=1))
        records=journal_summary(self.target,now=NOW)["records"]
        self.assertEqual(len(records),1)
        self.assertAlmostEqual(records[0]["probability"],.6)
        for key,value in (("forecast_at",(NOW-timedelta(days=1)).isoformat()),("outcome",1)):
            data={**p,key:value,"model_version":"another"}
            with self.assertRaises(ValueError):
                record_forecast(self.target,data,now=NOW)

    def test_fixture_time_identity_and_freshness(self):
        for changes in ({"start_time":(NOW-timedelta(minutes=1)).isoformat()},
                        {"start_time":(NOW+timedelta(days=8)).isoformat()},
                        {"updated_at":(NOW-timedelta(days=3)).isoformat()},
                        {"updated_at":None},{"status":"FT"},{"home_score":0},
                        {"source":"the_odds_api"},{"external_id":None}):
            e=self.event(**changes)
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                record_forecast(self.target,self.payload(e),now=NOW)
        good=self.event()
        options=available_events(self.target,now=NOW)["events"]
        self.assertEqual([x["event_id"] for x in options],[good])

    def test_requires_explicit_permissions_complete_odds_and_prior_model(self):
        e=self.event()
        p=self.payload(e)
        for changes in ({"authorized_use":False},{"authorized_use":1},{"authorization_ref":""},
                        {"market_odds":[2,3]},{"market_odds":[2,3,1]},
                        {"market_odds":[2,3,float("nan")]},{"selection":"bad"},
                        {"trained_until":NOW.isoformat()},
                        {"odds_observed_at":(NOW+timedelta(seconds=1)).isoformat()},
                        {"odds_observed_at":(NOW-timedelta(days=2)).isoformat()},
                        {"probability":True}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                record_forecast(self.target,{**p,**changes},now=NOW)

    def test_result_only_from_observed_final_and_metrics(self):
        e=self.event()
        a=record_forecast(self.target,self.payload(e,selection="away"),now=NOW)
        key=a["forecast_id"]
        with self.assertRaises(ResultUnavailable):
            settle_forecast(self.target,key,now=LATER)
        self.final(e,result_observed_at=None)
        with self.assertRaises(ResultUnavailable):
            settle_forecast(self.target,key,now=LATER)
        self.final(e)
        self.assertEqual(journal_summary(self.target,now=LATER)["records"][0]["state"],"ready_to_settle")
        self.assertEqual(settle_forecast(self.target,key,now=LATER)["outcome"],0)
        self.assertEqual(settle_forecast(self.target,key,now=LATER)["status"],"already_settled")
        result=journal_metrics(self.target,sport="football",model_version="test-v1",now=LATER)
        self.assertEqual(result["states"]["settled"],1)
        self.assertEqual(result["metrics"]["status"],"insufficient_sample")
        self.assertAlmostEqual(result["metrics"]["model_brier"],.36)

    def test_corrections_excluded_preserve_original(self):
        e=self.event()
        a=record_forecast(self.target,self.payload(e),now=NOW)
        self.final(e)
        settle_forecast(self.target,a["forecast_id"],now=LATER)
        self.final(e,home_score=1,away_score=2,
                   result_observed_at=(RESULT+timedelta(minutes=2)).isoformat())
        with self.assertRaises(JournalConflict):
            settle_forecast(self.target,a["forecast_id"],now=LATER)
        result=journal_metrics(self.target,sport="football",model_version="test-v1",now=LATER)
        self.assertEqual(result["states"]["review_required"],1)
        self.assertIsNone(result["metrics"])
        with db_session(self.target) as con:
            historic=con.execute(f"SELECT outcome,home_score,away_score FROM {SETTLEMENTS}").fetchone()
            self.assertEqual((historic["outcome"],historic["home_score"],historic["away_score"]),(1,2,1))

    def test_reschedule_extra_time_and_nba_tie_not_scored(self):
        f=self.event()
        a=record_forecast(self.target,self.payload(f),now=NOW)
        self.final(f,status="AET")
        with self.assertRaises(ResultUnavailable):
            settle_forecast(self.target,a["forecast_id"],now=LATER)
        self.final(f,start_time=(START+timedelta(hours=1)).isoformat())
        with self.assertRaises(JournalConflict):
            settle_forecast(self.target,a["forecast_id"],now=LATER)
        n=self.event("nba")
        b=record_forecast(self.target,self.payload(n,"nba",selection="away"),now=NOW)
        self.final(n,"nba",home_score=100,away_score=100)
        with self.assertRaises(ResultUnavailable):
            settle_forecast(self.target,b["forecast_id"],now=LATER)
        self.final(n,"nba")
        self.assertEqual(settle_forecast(self.target,b["forecast_id"],now=LATER)["outcome"],0)

    def test_group_by_model_and_sport(self):
        e=self.event()
        p=self.payload(e)
        a=record_forecast(self.target,p,now=NOW)
        b=record_forecast(self.target,{**p,"model_version":"other-model"},now=NOW)
        self.final(e)
        settle_forecast(self.target,a["forecast_id"],now=LATER)
        self.assertEqual(journal_metrics(self.target,sport="football",model_version="test-v1",now=LATER)["metrics"]["samples"],1)
        self.assertEqual(journal_metrics(self.target,sport="football",model_version="other-model",now=LATER)["states"]["ready_to_settle"],1)
        self.assertIsNone(journal_metrics(self.target,sport="nba",model_version="test-v1",now=LATER)["metrics"])


class SQLiteJournalTests(JournalContract,unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.target=str(Path(self.temp.name)/"journal.db")
        init_db(self.target)


@unittest.skipUnless(os.getenv("GTA_TEST_POSTGRES_URL"),"Isolated PostgreSQL test URL required.")
class PostgreSQLJournalTests(JournalContract,unittest.TestCase):
    def setUp(self):
        import psycopg
        from psycopg import sql
        url=os.environ["GTA_TEST_POSTGRES_URL"]
        schema="gta_journal_test_"+uuid.uuid4().hex
        root=psycopg.connect(url,autocommit=True)
        self.addCleanup(root.close)
        root.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        self.addCleanup(root.execute,sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
        u=urlsplit(url)
        params=dict(parse_qsl(u.query));params["options"]="-csearch_path="+schema
        self.target=urlunsplit((u.scheme,u.netloc,u.path,urlencode(params),u.fragment))
        init_db(self.target)


if __name__=="__main__":
    unittest.main()
