import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from app import create_app
from app.engine.advanced import poisson_match, elo_match, normal_margin, calibration

class GoldenTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        root=Path(self.tmp.name)
        self.app=create_app({"TESTING":True,"DATABASE_TARGET":str(root/"real.db"),"DEMO_TARGET":str(root/"demo.db")})
        self.c=self.app.test_client()
        self.demo={"X-Data-Mode":"demo"}
    def tearDown(self):
        self.tmp.cleanup()
    def post(self,path,body,demo=False):
        return self.c.post("/api"+path,json=body,headers=self.demo if demo else {})
    def get(self,path,demo=False):
        return self.c.get("/api"+path,headers=self.demo if demo else {})
    def create(self):
        r=self.post("/events",{"sport":"football","league":"Lab","home_team":"A","away_team":"B","start_time":"2099-01-01T00:00:00Z"})
        self.assertEqual(r.status_code,201)
        return r.json["id"]
    def test_health_and_dashboard(self):
        self.assertEqual(self.get("/health").json["version"],"4.0.0")
        with self.c.get("/api/") as r: self.assertEqual(r.status_code,200)
        with self.c.get("/static/dashboard.js") as r: self.assertEqual(r.status_code,200)
    def test_modes_are_isolated(self):
        self.assertEqual(self.get("/analytics/overview").json["total_events"],0)
        demo=self.get("/analytics/overview",True).json
        self.assertGreater(demo["total_events"],0)
        self.assertEqual(len(demo["coverage"]),6)
        self.create()
        self.assertEqual(self.get("/analytics/overview").json["total_events"],1)
        self.assertEqual(self.get("/analytics/overview",True).json["total_events"],demo["total_events"])
    def test_score_capture_and_prediction(self):
        eid=self.create()
        r=self.post("/odds",{"event_id":eid,"market":"totals","point":2.5,"selection":"Over","decimal_odds":1.8,"bookmaker":"Test"})
        self.assertEqual(r.status_code,201)
        r=self.post("/analytics/predictions",{"event_id":eid,"label":"A gana","model":"Manual","probability":.6})
        self.assertEqual(r.status_code,201)
        pid=r.json["id"]
        self.assertEqual(self.post(f"/analytics/predictions/{pid}/resolve",{"outcome":1}).status_code,200)
        self.assertEqual(self.post(f"/analytics/predictions/{pid}/resolve",{"outcome":0}).status_code,404)
        self.assertEqual(self.post(f"/analytics/event/{eid}/result",{"home_score":2,"away_score":0}).status_code,200)
        d=self.get(f"/analytics/event/{eid}").json
        self.assertTrue(d["event"]["is_final"])
        self.assertEqual(d["latest_odds"][0]["point"],2.5)
        self.assertAlmostEqual(self.get("/analytics/predictions").json["metrics"]["brier_score"],.16)
        self.assertEqual(self.post("/analytics/predictions",{"event_id":eid,"label":"late","model":"Manual","probability":.6}).status_code,400)
    def test_validation(self):
        self.assertEqual(self.post("/events",["invalid"]).status_code,400)
        self.assertEqual(self.post("/analytics/model/poisson",{"home":-1,"away":3}).status_code,400)
        self.assertEqual(self.post("/analytics/market",{"probability":1.5,"odds":2}).status_code,400)
        self.assertEqual(self.post("/analytics/calibration",{"predictions":[{"probability":.5,"outcome":.5}]}).status_code,400)
        self.assertEqual(self.post("/analytics/margin",{"odds":[1,2]}).status_code,400)
        self.assertEqual(self.post("/odds",{"event_id":self.create(),"market":"totals","selection":"Over","decimal_odds":2}).status_code,400)
    def test_models(self):
        p=poisson_match(1.5,1.1)
        self.assertAlmostEqual(p["home_win"]+p["draw"]+p["away_win"],1,places=10)
        self.assertEqual(poisson_match(0,0)["draw"],1)
        self.assertAlmostEqual(elo_match(1500,1500)["home_win"],.5)
        self.assertAlmostEqual(normal_margin(0,10)["above"],.5)
        self.assertAlmostEqual(calibration([{"probability":.8,"outcome":1}])["brier_score"],.04)
        d=self.post("/analytics/margin",{"odds":[2,2]}).json
        self.assertAlmostEqual(sum(d["normalized"]),1)
        self.assertEqual(d["overround"],0)
    def test_csv_import_atomic_idempotent_export(self):
        header="external_id,sport,league,home_team,away_team,start_time,status,home_score,away_score\n"
        row="abc,football,Lab,A,B,2025-01-01T00:00:00Z,finished,2,1\n"
        self.assertEqual(self.post("/analytics/import/events",{"csv":header+row}).json["inserted"],1)
        self.assertEqual(self.post("/analytics/import/events",{"csv":header+row}).json["updated"],1)
        bad="def,football,Lab,C,D,2025-01-01T00:00:00Z,finished,3,2\n"+"err,football,Lab,A,B,bad,finished,1,1\n"
        self.assertEqual(self.post("/analytics/import/events",{"csv":header+bad}).status_code,400)
        self.assertEqual(self.get("/analytics/overview").json["total_events"],1)
        self.assertIn(b"abc",self.get("/analytics/export/events").data)
    def test_public_sync_update_mock(self):
        item={"sport":"nba","league":"NBA","home_team":"A","away_team":"B","start_time":"2025-01-01T00:00:00Z","status":"STATUS_FINAL","source":"espn_nba","external_id":"123","home_score":100,"away_score":90}
        with patch("app.routes.PUBLIC_SPORTS.events",return_value=[item]):
            self.assertEqual(self.post("/providers/nba/events/sync?date=2025-01-01",{}).json["inserted"],1)
        changed=dict(item,home_score=102)
        with patch("app.routes.PUBLIC_SPORTS.events",return_value=[changed]):
            self.assertEqual(self.post("/providers/nba/events/sync?date=2025-01-01",{}).json["already_existing_updated"],1)
        self.assertEqual(self.get("/analytics/overview").json["events"][0]["home_score"],102)
        self.assertEqual(self.get("/analytics/overview").json["total_events"],1)
    def test_odds_sync_mock_and_nhl_mapping(self):
        event={"sport":"icehockey_nhl","league":"NHL","home_team":"A","away_team":"B","start_time":"2099-01-01T00:00:00Z","source":"the_odds_api","external_id":"od1"}
        odds={"external_event_id":"od1","bookmaker":"Test","market":"totals","selection":"Over","decimal_odds":2.0,"point":5.5}
        with patch("app.routes.provider_service.odds_events",return_value={"events":[event],"odds":[odds]}):
            for _ in range(2):
                self.assertEqual(self.post("/providers/odds/icehockey_nhl/sync",{}).status_code,200)
        d=self.get("/analytics/overview").json
        self.assertEqual(d["total_events"],1)
        self.assertEqual(d["odds_count"],2)
        self.assertEqual(d["events"][0]["sport"],"nhl")
    def test_missing_keys_and_demo_network_block(self):
        with patch.dict(os.environ,{"THE_ODDS_API_KEY":"","ODDS_API_KEY":"","API_FOOTBALL_KEY":""}):
            self.assertEqual(self.get("/providers/odds/sports").status_code,503)
            self.assertEqual(self.get("/providers/football/fixtures?date=2025-01-01").status_code,503)
        self.assertEqual(self.get("/providers/nba/events?date=2025-01-01",True).status_code,400)
    def test_form_before_kickoff(self):
        csv="sport,league,home_team,away_team,start_time,status,home_score,away_score\nfootball,Lab,A,B,2025-01-01T00:00:00Z,finished,2,0\nfootball,Lab,A,C,2025-03-01T00:00:00Z,finished,0,3\nfootball,Lab,A,D,2025-02-01T00:00:00Z,scheduled,,\n"
        self.assertEqual(self.post("/analytics/import/events",{"csv":csv}).status_code,200)
        ev=next(e for e in self.get("/analytics/overview").json["events"] if e["away_team"]=="D")
        f=self.get("/analytics/event/"+str(ev["id"])).json["forms"][0]
        self.assertEqual(f["samples"],1)
        self.assertEqual(f["avg_for"],2)
    def test_password(self):
        with patch.dict(os.environ,{"APP_PASSWORD":"private-demo-test"}):
            self.assertEqual(self.c.get("/api/analytics/overview").status_code,401)
            self.assertEqual(self.c.get("/api/health").status_code,200)
            self.assertEqual(self.c.get("/api/analytics/overview",auth=("x","private-demo-test")).status_code,200)

if __name__=="__main__": unittest.main()
