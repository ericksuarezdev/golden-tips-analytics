"""Actual standalone routing and privacy checks; all fixtures are synthetic."""
import os
import runpy
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from werkzeug.test import Client
from werkzeug.wrappers import Response
from app.db import db_session, init_db
from test_personal_access import PASSWORD, authorization

ROOT=Path(__file__).resolve().parents[1]
API="/api/analytics/signals/journal"


class SignalJournalPortalTests(unittest.TestCase):
    def setUp(self):
        self.env=patch.dict(os.environ,{"GOLDEN_PERSONAL_MODE":"1","APP_PASSWORD":PASSWORD})
        self.env.start();self.addCleanup(self.env.stop)
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.target=str(Path(self.temp.name)/"journal.db")
        init_db(self.target)
        self.client=Client(runpy.run_path(str(ROOT/"run.py"))["app"],Response)
        self.headers={"Authorization":authorization()}
        self.now=datetime.now(timezone.utc)
        with db_session(self.target) as con:
            self.event=con.execute("""INSERT INTO events(sport,league,home_team,away_team,start_time,
                source,external_id,status,updated_at) VALUES(?,?,?,?,?,?,?,?,?) RETURNING id""",
                ("nba","Synthetic","Test Home","Test Away",(self.now+timedelta(hours=2)).isoformat(),
                 "espn_nba","synthetic-journal","STATUS_SCHEDULED",self.now.isoformat())).fetchone()["id"]
        self.payload=dict(event_id=self.event,model_version="test-v1",
            trained_until=(self.now-timedelta(days=1)).isoformat(),selection="home",probability=.61,
            quote_source="Synthetic",odds_observed_at=self.now.isoformat(),market_odds=[1.9,1.9],
            authorized_use=True,authorization_ref="Synthetic fixture")
        self.target_patch=patch("signal_portal._journal_target",return_value=self.target)
        self.target_patch.start();self.addCleanup(self.target_patch.stop)

    def test_anonymous_private_routes_denied(self):
        for url in ("/signals/journal/","/signals/journal.js",API,API+"/events",API+"/metrics"):
            self.assertEqual(self.client.get(url).status_code,401)
        self.assertEqual(self.client.post(API,json=self.payload).status_code,401)
        self.assertEqual(self.client.post(API+"/settle",json={"forecast_id":"x"}).status_code,401)

    def test_private_pages_and_persistent_journal(self):
        for url in ("/signals/journal/","/signals/journal.js"):
            response=self.client.get(url,headers=self.headers)
            try:
                self.assertEqual(response.status_code,200)
                self.assertIn("no-store",response.headers["Cache-Control"])
                self.assertIn("frame-ancestors 'none'",response.headers["Content-Security-Policy"])
            finally:
                response.close()
        schedule=self.client.get(API+"/events",headers=self.headers).json
        self.assertEqual(schedule["events"][0]["event_id"],self.event)
        self.assertEqual(self.client.get(API,headers=self.headers).json["total"],0)
        result=self.client.post(API,json=self.payload,headers=self.headers)
        self.assertEqual(result.status_code,201)
        self.assertEqual(result.json["status"],"recorded")
        self.assertEqual(self.client.post(API,json=self.payload,headers=self.headers).status_code,409)
        self.assertEqual(self.client.get(API,headers=self.headers).json["total"],1)
        metric=self.client.get(API+"/metrics?sport=nba&model_version=test-v1",headers=self.headers).json
        self.assertEqual(metric["states"]["pending"],1)
        self.assertIsNone(metric["metrics"])
        self.assertEqual(self.client.post(API+"/settle",json={"forecast_id":result.json["forecast_id"]},
                                         headers=self.headers).status_code,409)

    def test_origin_demo_and_fake_result_rejected(self):
        for extra in ({"Sec-Fetch-Site":"cross-site"},{"Origin":"https://unrelated.example"}):
            r=self.client.post(API,json=self.payload,headers={**self.headers,**extra})
            self.assertEqual(r.status_code,403)
        self.assertEqual(self.client.post(API,json=self.payload,headers={**self.headers,"X-Data-Mode":"demo"}).status_code,400)
        self.assertEqual(self.client.get(API,headers={**self.headers,"X-Data-Mode":"demo"}).status_code,400)
        self.assertEqual(self.client.post(API,json={**self.payload,"outcome":1},headers=self.headers).status_code,400)
        self.assertEqual(self.client.post(API+"/settle",json={"forecast_id":"x","outcome":1},headers=self.headers).status_code,400)
        self.assertEqual(self.client.get(API,headers=self.headers).json["total"],0)

    def test_nba_market_audit_is_private_and_fail_closed(self):
        url="/signals/training/nba-market-audit"
        self.assertEqual(self.client.get(url).status_code,401)
        page=self.client.get("/signals/training/",headers=self.headers)
        try:
            self.assertEqual(page.status_code,200)
            self.assertIn(b'id="audit-content"',page.data)
        finally:
            page.close()
        with patch.dict(os.environ,DATABASE_URL="",GOLDEN_DAY_DATABASE_URL=""):
            self.assertEqual(self.client.get(url,headers=self.headers).status_code,503)
        with patch.dict(os.environ,DATABASE_URL="postgresql://synthetic/canonical"), patch(
                "golden_data.nba_market_audit.read_report",return_value={"status":"insufficient","counts":{"matched":0}}) as audit:
            response=self.client.get(url,headers=self.headers)
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.json["status"],"insufficient")
            self.assertIn("no-store",response.headers["Cache-Control"])
            audit.assert_called_once_with("postgresql://synthetic/canonical")
            self.assertEqual(response.json["source_mode"],"direct_ledger")

    def test_nba_market_aggregate_only_for_expected_unavailable_ledger(self):
        url="/signals/training/nba-market-audit"
        target="postgresql://synthetic/canonical"
        cache="postgresql://synthetic/cache"
        class LedgerMissing(Exception):
            sqlstate="42P01"
        class LedgerDenied(Exception):
            sqlstate="42501"
        for failure in (LedgerMissing(),LedgerDenied()):
            with patch.dict(os.environ,DATABASE_URL=target,GOLDEN_DAY_DATABASE_URL=cache), \
                 patch("golden_data.nba_market_audit.read_report",side_effect=failure), \
                 patch("golden_data.nba_market_audit.read_owner_snapshot",return_value={"status":"insufficient","source_mode":"owner_aggregate_cache"}) as aggregate:
                self.assertEqual(self.client.get(url).status_code,401)
                response=self.client.get(url,headers=self.headers)
                self.assertEqual(response.status_code,200)
                self.assertEqual(response.json["source_mode"],"owner_aggregate_cache")
                self.assertIn("no-store",response.headers["Cache-Control"])
                aggregate.assert_called_once_with(cache)
        with patch.dict(os.environ,DATABASE_URL=target,GOLDEN_DAY_DATABASE_URL=cache), \
             patch("golden_data.nba_market_audit.read_report",side_effect=RuntimeError("connection failure")), \
             patch("golden_data.nba_market_audit.read_owner_snapshot") as aggregate:
            self.assertEqual(self.client.get(url,headers=self.headers).status_code,503)
            aggregate.assert_not_called()
        with patch.dict(os.environ,DATABASE_URL="",GOLDEN_DAY_DATABASE_URL=cache), \
             patch("golden_data.nba_market_audit.read_owner_snapshot",return_value=None):
            result=self.client.get(url,headers=self.headers)
            self.assertEqual(result.status_code,200)
            self.assertEqual(result.json["status"],"pending")
            self.assertNotIn("metrics",result.json)


    def test_no_database_fallback_and_legacy_mode(self):
        self.target_patch.stop()
        with patch.dict(os.environ,{"DATABASE_URL":""}):
            self.assertEqual(self.client.get(API,headers=self.headers).status_code,503)
        with patch.dict(os.environ,{"GOLDEN_PERSONAL_MODE":"0"}):
            legacy=Client(runpy.run_path(str(ROOT/"run.py"))["app"],Response)
            self.assertEqual(legacy.get("/signals/journal/").status_code,404)
            self.assertNotEqual(legacy.post(API,json=self.payload).status_code,201)


if __name__=="__main__":
    unittest.main()

