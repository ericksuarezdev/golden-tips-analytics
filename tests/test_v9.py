"""Launch plans, access control, expiry, advertising and sport scope, offline."""
import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch
from app import create_app
from app.db import db_session
from app.plans import today_co
from app.automation import schedule_odds

class LaunchTests(unittest.TestCase):
    def setUp(self):
        self.env=patch.dict(os.environ,{"APP_PASSWORD":"test-admin-password-123","AUTO_SYNC":"0","LAUNCH_SPORTS":"football,nba"})
        self.env.start()
        self.tmp=tempfile.TemporaryDirectory()
        self.real=str(Path(self.tmp.name)/"real.db")
        self.demo=str(Path(self.tmp.name)/"demo.db")
        self.app=create_app({"TESTING":True,"COMMERCIAL_ENABLED":True,"PUBLIC_REAL_DATA":False,"SECRET_KEY":"test-secret","DATABASE_TARGET":self.real,"DEMO_TARGET":self.demo})
        self.admin=self.app.test_client(); self.viewer=self.app.test_client(); self.anon=self.app.test_client()
        self.post(self.admin,"/acceso",{"username":"admin","password":"test-admin-password-123"})
        self.post(self.viewer,"/registro",{"username":"launchfan","password":"test-viewer-password-123","consent":"yes"})
        self.headers={"X-Data-Mode":"demo"}
        self.tomorrow=(date.fromisoformat(today_co())+timedelta(days=1)).isoformat()
    def tearDown(self):
        self.tmp.cleanup();self.env.stop()
    def post(self,c,path,fields):
        c.get("/inicio")
        with c.session_transaction() as s: token=s["csrf"]
        return c.post(path,data={"_csrf":token,**fields})
    def grant(self,plan):
        return self.post(self.admin,"/comercial",{"action":"user-plan","username":"launchfan","plan":plan,"expires":self.tomorrow})
    def test_plans_activation_expiration_and_security(self):
        page=self.anon.get("/planes")
        for label in ("Gratis","Estándar","Premium","9.900","19.900"):
            self.assertIn(label.encode(),page.data)
        self.assertEqual(self.viewer.get("/api/v4/props",headers=self.headers).status_code,403)
        self.assertEqual(self.viewer.get("/informe.csv").status_code,403)
        self.assertEqual(self.viewer.get("/video").location,"/planes")
        self.assertEqual(self.post(self.viewer,"/comercial",{"action":"user-plan","username":"launchfan","plan":"premium","expires":self.tomorrow}).status_code,403)
        self.assertEqual(self.admin.post("/comercial",data={"action":"user-plan","username":"launchfan","plan":"premium","expires":self.tomorrow}).status_code,403)
        self.assertEqual(self.grant("standard").status_code,302)
        self.assertEqual(self.viewer.get("/api/v4/props",headers=self.headers).status_code,200)
        self.assertEqual(self.viewer.get("/api/v8/walkforward",headers=self.headers).status_code,403)
        self.assertEqual(self.viewer.get("/informe.csv").status_code,403)
        self.assertEqual(self.grant("premium").status_code,302)
        self.assertEqual(self.viewer.get("/api/v8/walkforward",headers=self.headers).status_code,200)
        self.assertEqual(self.viewer.get("/video").status_code,200)
        self.assertIn(b"demo",self.viewer.get("/informe.csv").data)
        self.assertIn(b"Premium",self.viewer.get("/mi-cuenta").data)
        self.assertEqual(self.viewer.get("/api/v4/props",headers={"X-Data-Mode":"real"}).status_code,403)
        with db_session(self.real) as con:
            con.execute("UPDATE commercial_plan_grants SET expires='2000-01-01'")
        self.assertEqual(self.viewer.get("/informe.csv").status_code,403)
        self.assertEqual(self.grant("free").status_code,302)
        with db_session(self.real) as con:
            self.assertIsNone(con.execute("SELECT * FROM commercial_plan_grants").fetchone())
    def test_advertising_only_free_standard(self):
        self.assertEqual(self.post(self.admin,"/comercial",{"action":"sponsor","brand":"TESTBANNER","headline":"Test","description":"","destination":"https://example.com/","starts":"2020-01-01","ends":"2099-01-01"}).status_code,302)
        self.assertIn(b"TESTBANNER",self.anon.get("/inicio").data)
        self.assertIn(b"TESTBANNER",self.viewer.get("/api/").data)
        self.grant("standard");self.assertIn(b"TESTBANNER",self.viewer.get("/inicio").data)
        self.assertIn(b"TESTBANNER",self.viewer.get("/api/").data)
        self.grant("premium")
        with db_session(self.real) as con:
            before=con.execute("SELECT SUM(total) AS n FROM commercial_metrics WHERE metric='impression'").fetchone()["n"]
        self.assertNotIn(b"TESTBANNER",self.viewer.get("/inicio").data)
        self.assertNotIn(b"TESTBANNER",self.viewer.get("/api/").data)
        with db_session(self.real) as con:
            self.assertEqual(con.execute("SELECT SUM(total) AS n FROM commercial_metrics WHERE metric='impression'").fetchone()["n"],before)
    def test_scope_public_and_preserve_admin(self):
        with db_session(self.demo) as con:
            inactive=con.execute("SELECT id FROM events WHERE sport='nfl'").fetchone()["id"]
        self.assertEqual(self.anon.get("/explorar?sport=nfl").status_code,404)
        self.assertEqual(self.anon.get("/partido/"+str(inactive)).status_code,404)
        self.assertEqual(self.viewer.get("/api/analytics/event/"+str(inactive),headers=self.headers).status_code,404)
        events=self.viewer.get("/api/events",headers=self.headers).json["events"]
        self.assertTrue(events)
        self.assertLessEqual({x["sport"] for x in events},{"football","nba"})
        d=self.viewer.get("/api/analytics/overview",headers=self.headers).json
        self.assertEqual(d["total_events"],len(events));self.assertLessEqual({x["sport"] for x in d["coverage"]},{"football","nba"})
        self.assertEqual({x["id"] for x in self.viewer.get("/api/sports",headers=self.headers).json["sports"]},{"football","nba"})
        self.assertEqual(self.admin.get("/api/analytics/event/"+str(inactive),headers=self.headers).status_code,200)
        self.grant("premium")
        self.assertEqual(self.viewer.get("/api/v8/standings/options?sport=nfl",headers=self.headers).status_code,400)
        self.assertLessEqual({x["sport"] for x in self.viewer.get("/api/v8/standings/options",headers=self.headers).json["options"]},{"football","nba"})
        self.assertNotIn(b"nfl,",self.viewer.get("/informe.csv").data)
        self.assertIn(b"nfl",self.admin.get("/api/events",headers=self.headers).data)
    def test_odds_scheduler_launch_only(self):
        with patch("app.automation.route_call",return_value={"odds_snapshots_saved":1}) as call:
            for _ in range(6): schedule_odds(self.app)
        self.assertEqual({c.args[-1] for c in call.call_args_list},{"soccer_epl","basketball_nba","soccer_spain_la_liga"})

if __name__=="__main__": unittest.main()
