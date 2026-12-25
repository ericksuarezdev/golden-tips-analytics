"""V10 engine, source-scoped data, commercial workflow and security."""
import re
import unittest
import tempfile
import os
from pathlib import Path
from datetime import datetime,timedelta,timezone,date
from unittest.mock import patch
from app import create_app
from app.db import db_session
from app.engine.match_model import observations,estimate,validation
from app.match_stats import normalize
from app.v10 import market_reference
from app.plans import today_co

class MatchModelTests(unittest.TestCase):
    def test_observation_and_no_future_leakage(self):
        t=datetime(2026,12,25,tzinfo=timezone.utc)
        rows=[]
        for i in range(70):
            start=t-timedelta(days=71-i)
            rows.append(dict(sport="football",league="League",source="sample",status="finished",home_team="A" if i%2 else "B",away_team="B" if i%2 else "A",home_score=i%3,away_score=(i+1)%3,start_time=start.isoformat(),result_observed_at=(start+timedelta(hours=3)).isoformat()))
        history,c=observations(rows,"football","League","sample")
        model=estimate(history,"football","A","B",t)
        self.assertEqual(model["status"],"experimental")
        self.assertAlmostEqual(sum(model["probabilities"].values()),1)
        self.assertEqual(validation(history,"football",t)["status"],"evaluated")
        extra={**rows[-1],"home_score":25}
        future={**rows[-1],"start_time":(t-timedelta(hours=1)).isoformat(),"result_observed_at":(t+timedelta(hours=2)).isoformat()}
        wrong={**future,"source":"other"}
        h,conflicts=observations(rows+[extra,future,wrong],"football","League","sample")
        self.assertEqual(conflicts,2)
        self.assertEqual(estimate(h,"football","A","B",t),estimate(history[:-1],"football","A","B",t))
        self.assertEqual(estimate(history,"football","A","C",t)["status"],"insufficient")
    def test_market_no_cross_region_or_future(self):
        t=datetime.now(timezone.utc); stamp=(t-timedelta(hours=1)).isoformat()
        r=lambda s,p,region="eu",time=stamp:dict(bookmaker="Book",region=region,market="h2h",point=None,captured_at=time,selection=s,decimal_odds=p)
        event=dict(sport="football",home_team="A",away_team="B")
        self.assertEqual(market_reference([r("A",2),r("B",3),r("Draw",3.2,"us")],event,t),[])
        data=market_reference([r("A",2),r("B",3),r("Draw",3.2),r("A",7,time=(t+timedelta(hours=1)).isoformat())],event,t)
        self.assertEqual(len(data),1)
        self.assertAlmostEqual(sum(data[0]["probabilities"].values()),1)
        self.assertEqual(data[0]["prices"]["home"],2)
    def test_explicit_metrics_only(self):
        e={"sport":"football","source":"api_football","home_team":"A","away_team":"B"}
        raw=[{"team":{"name":"A"},"statistics":[{"type":"Total Shots","value":11},{"type":"Ball Possession","value":"53%"},{"type":"expected_goals","value":None}]},{"team":{"name":"Unknown"},"statistics":[{"type":"Total Shots","value":99}]}]
        result=normalize(e,raw)
        self.assertEqual(result,{("home","shots"):11,("home","possession"):53})

class V10RoutesTests(unittest.TestCase):
    def setUp(self):
        self.env=patch.dict(os.environ,{"APP_PASSWORD":"test-admin-password-123","AUTO_SYNC":"0","LAUNCH_SPORTS":"football,nba"});self.env.start()
        self.tmp=tempfile.TemporaryDirectory()
        self.real=str(Path(self.tmp.name)/"real.db");self.demo=str(Path(self.tmp.name)/"demo.db")
        self.app=create_app({"TESTING":True,"COMMERCIAL_ENABLED":True,"PUBLIC_REAL_DATA":False,"SECRET_KEY":"test-secret","DATABASE_TARGET":self.real,"DEMO_TARGET":self.demo})
        self.admin=self.app.test_client();self.viewer=self.app.test_client();self.anon=self.app.test_client()
        self.post(self.admin,"/acceso",username="admin",password="test-admin-password-123")
        self.post(self.viewer,"/registro",username="modeluser",password="test-viewer-password-123",consent="yes")
        self.h={"X-Data-Mode":"demo"}
    def tearDown(self):self.tmp.cleanup();self.env.stop()
    def post(self,c,path,**fields):
        c.get("/inicio")
        with c.session_transaction() as s:token=s["csrf"]
        return c.post(path,data={"_csrf":token,**fields})
    def test_demo_model_and_profile(self):
        with db_session(self.demo) as c:
            rows=c.execute("SELECT id,sport FROM events WHERE external_id IN ('v10-football-95','v10-nba-95')").fetchall()
            player=c.execute("SELECT player,sport,metric,source FROM player_logs WHERE sport IN ('football','nba') LIMIT 1").fetchone()
        for r in rows:
            path="/api/v10/match/"+str(r["id"])
            self.assertEqual(self.viewer.get(path,headers=self.h).status_code,403)
            data=self.admin.get(path,headers=self.h).json
            self.assertEqual(data["model"]["status"],"experimental",data)
            self.assertEqual(data["validation"]["status"],"evaluated")
            self.assertTrue(data["statistics"])
            self.assertEqual(data["mode"],"demo")
        with db_session(self.real) as c:self.assertEqual(c.execute("SELECT COUNT(*) AS n FROM match_stats").fetchone()["n"],0)
        result=self.admin.get("/api/v10/player",query_string={"name":player["player"],"sport":player["sport"],"metric":player["metric"],"source":player["source"]},headers=self.h)
        self.assertEqual(result.status_code,200)
        self.assertGreater(result.json["summary"]["samples"],0)
    def test_request_and_confirm_once(self):
        self.assertEqual(self.post(self.viewer,"/solicitar-plan/standard").status_code,302)
        self.assertEqual(self.post(self.viewer,"/solicitar-plan/premium").status_code,302)
        with db_session(self.real) as c:
            rows=c.execute("SELECT * FROM commercial_plan_requests").fetchall();self.assertEqual(len(rows),1);rid=rows[0]["id"]
        path="/comercial/solicitudes/"+rid
        self.assertEqual(self.post(self.viewer,path,action="approved",payment_confirmed="yes").status_code,403)
        self.assertEqual(self.post(self.admin,path,action="approved").status_code,400)
        self.assertEqual(self.post(self.admin,path,action="approved",payment_confirmed="yes").status_code,302)
        self.assertEqual(self.post(self.admin,path,action="approved",payment_confirmed="yes").status_code,409)
        with db_session(self.real) as c:
            self.assertEqual(c.execute("SELECT plan FROM commercial_plan_grants").fetchone()["plan"],"standard")
            self.assertEqual(c.execute("SELECT COUNT(*) AS n FROM commercial_income").fetchone()["n"],1)
    def test_recovery_single_use(self):
        response=self.post(self.viewer,"/mi-cuenta/recuperacion",password="test-viewer-password-123")
        self.assertEqual(response.status_code,200)
        code=re.search(r'class="recovery-code">([^<]+)',response.get_data(as_text=True)).group(1)
        with db_session(self.real) as c:self.assertNotEqual(c.execute("SELECT code_hash FROM commercial_recovery").fetchone()["code_hash"],code)
        response=self.post(self.anon,"/recuperar",username="modeluser",code=code,new_password="new-password-secure-123")
        self.assertEqual(response.status_code,302)
        self.assertEqual(self.viewer.get("/mi-cuenta").status_code,403)
        self.assertEqual(self.post(self.anon,"/recuperar",username="modeluser",code=code,new_password="another-password-secure-123").status_code,400)
