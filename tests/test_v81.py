import os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from app import create_app
from app.db import db_session
from app.automation import bootstrap_odds, probe_odds, probe_football
from app.player_stats import normalize, ingest
from app.professional import result_observed_at

class V81Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.env=patch.dict(os.environ,{"APP_PASSWORD":"safe-test-password","AUTO_SYNC":"0","API_FOOTBALL_KEY":"FOOTBALL_TEST_SECRET","THE_ODDS_API_KEY":"ODDS_TEST_SECRET"})
        self.env.start()
        self.real=str(Path(self.tmp.name)/"real.db")
        self.demo=str(Path(self.tmp.name)/"demo.db")
        self.app=create_app({"TESTING":True,"COMMERCIAL_ENABLED":True,"DATABASE_TARGET":self.real,"DEMO_TARGET":self.demo,"SECRET_KEY":"test"})
        self.client=self.app.test_client()
        self.client.get("/inicio")
        with self.client.session_transaction() as s:token=s["csrf"]
        self.client.post("/acceso",data={"username":"admin","password":"safe-test-password","_csrf":token})
        with self.client.session_transaction() as s:self.headers={"X-CSRF-Token":s["csrf"],"X-Data-Mode":"real"}
        self.event=dict(external_id="101",home_team="Home",away_team="Away",start_time="2026-11-01T18:00:00+00:00",source="espn_nfl")
        self.nfl={"boxscore":{"players":[{"team":{"displayName":"Home"},"statistics":[{"name":"passing","labels":["YDS","TD","INT"],"athletes":[{"athlete":{"displayName":"QB"},"stats":["252","2","0"]}]},{"name":"rushing","labels":["YDS","TD"],"athletes":[{"athlete":{"displayName":"QB"},"stats":["-3","0"]}]}]}]}}
    def tearDown(self):self.env.stop();self.tmp.cleanup()
    def test_operations_read_only_secret_free_and_real_scope(self):
        with db_session(self.real) as con:
            con.execute("INSERT INTO events(sport,league,home_team,away_team,source) VALUES('nfl','NFL','Home','Away','espn_nfl')")
            con.execute("INSERT INTO quota_usage VALUES(?,?)",("odds-2020-01-01",99))
        with patch("app.providers.base.BaseProvider.get",side_effect=AssertionError("external call")):
            res=self.client.get("/api/v8/operations",headers={"X-Data-Mode":"demo"})
        self.assertEqual(res.status_code,200)
        self.assertEqual(res.json["mode"],"real")
        self.assertEqual(sum(x["events"] for x in res.json["coverage"]),1)
        self.assertNotIn(b"TEST_SECRET",res.data)
        self.assertEqual(res.json["database"],"sqlite")
        c=self.app.test_client();c.get("/inicio")
        with c.session_transaction() as s:t=s["csrf"]
        c.post("/registro",data={"username":"viewer81","password":"viewer-test-password","consent":"yes","_csrf":t})
        self.assertEqual(c.get("/api/v8/operations",headers={"X-Data-Mode":"demo"}).status_code,403)
        self.assertEqual(c.get("/api/v8/player-stats",headers={"X-Data-Mode":"demo"}).status_code,403)
        with db_session(self.real) as con:
            con.execute("INSERT INTO commercial_plan_grants VALUES(?,?,?,?)",("viewer81","standard","2099-12-31","test"))
        self.assertEqual(c.get("/api/v8/player-stats",headers={"X-Data-Mode":"demo"}).status_code,200)
        self.assertEqual(c.get("/api/v8/player-stats",headers={"X-Data-Mode":"real"}).status_code,403)
    def test_nfl_metrics_and_negative_yards(self):
        rows=normalize("nfl",self.nfl,self.event)
        self.assertEqual({r[2]:r[-2] for r in rows},{"passing_yards":252,"passing_touchdowns":2,"interceptions_thrown":0,"rushing_yards":-3,"rushing_touchdowns":0})
    def test_nhl_mlb_football_missing_fields(self):
        nhl={"playerByGameStats":{"homeTeam":{"forwards":[{"name":{"default":"A"},"goals":1,"assists":0,"sog":4}],"goalies":[{"name":{"default":"B"},"saves":20}]}}}
        self.assertEqual({r[2]:r[-2] for r in normalize("nhl",nhl,self.event)},{"goals":1,"assists":0,"shots":4,"saves":20})
        mlb={"teams":{"home":{"players":{"ID1":{"person":{"fullName":"A"},"stats":{"batting":{"hits":2,"rbi":0},"pitching":{"strikeOuts":5}}}}}}}
        self.assertEqual({r[2]:r[-2] for r in normalize("mlb",mlb,self.event)},{"hits":2,"rbi":0,"strikeouts":5})
        ft=[{"team":{"name":"Home"},"players":[{"player":{"name":"A"},"statistics":[{"games":{"minutes":90},"goals":{"total":1,"assists":None},"shots":{"total":4}}]}]}]
        self.assertEqual({r[2]:r[-2] for r in normalize("football",ft,self.event)},{"goals":1,"shots":4})
    def test_ingest_final_only_idempotent_and_filter(self):
        with db_session(self.real) as con:
            for eid,status in (("101","status_final"),("102","status_in_progress")):
                con.execute("INSERT INTO events(sport,league,home_team,away_team,start_time,status,source,external_id,home_score,away_score) VALUES(?,?,?,?,?,?,?,?,?,?)",("nfl","NFL","Home","Away",self.event["start_time"],status,"espn_nfl",eid,21,17))
        with patch("app.player_stats.PublicSportsProvider.event_statistics",return_value=self.nfl) as remote:
            ingest(self.app,"nfl");ingest(self.app,"nfl")
            remote.assert_called_once_with("nfl","101")
        res=self.client.get("/api/v8/player-stats?sport=nfl&q=QB&metric=rushing_yards",headers=self.headers)
        self.assertEqual(res.json["rows"][0]["value"],-3)
        self.assertEqual(len(res.json["rows"]),1)
        self.assertEqual(self.client.get("/api/v8/player-stats?sport=wrong",headers=self.headers).status_code,400)
    def test_provider_probes_and_bounded_pass(self):
        with patch("app.providers.football_api.APIFootballProvider._request",return_value=[]):
            self.assertIn("respondida",probe_football(self.app))
        with patch("app.providers.odds_api.TheOddsAPIProvider.get_sports",return_value=[]):
            self.assertIn("0 deportes",probe_odds(self.app))
        with patch("app.automation.schedule_odds",return_value="ok") as call:
            bootstrap_odds(self.app);self.assertEqual(call.call_count,3)
    def test_observed_timestamp_retained_and_corrected(self):
        old={"status":"finished","home_score":2,"away_score":1,"updated_at":"2026-11-02T00:00:00Z","result_observed_at":"2026-11-01T23:00:00Z"}
        now="2026-11-03T00:00:00Z"
        self.assertEqual(result_observed_at(old,"finished",2,1,now),old["result_observed_at"])
        self.assertEqual(result_observed_at(old,"finished",1,1,now),now)
        self.assertIsNone(result_observed_at(old,"scheduled",2,1,now))
        self.assertIsNone(result_observed_at(old,"finished",2,None,now))
    def test_partial_final_not_combined_with_live(self):
        fixture=dict(self.event,sport="nfl",league="NFL",status="status_in_progress",home_score=20,away_score=10)
        for row in (fixture,dict(fixture,status="status_final",home_score=21,away_score=None)):
            with patch("app.routes.PUBLIC_SPORTS.events",return_value=[row]):
                self.assertEqual(self.client.post("/api/providers/nfl/events/sync?date=2026-11-01",headers=self.headers).status_code,200)
        with db_session(self.real) as con:
            row=con.execute("SELECT * FROM events WHERE external_id='101'").fetchone()
            self.assertIsNone(row["home_score"]);self.assertIsNone(row["away_score"]);self.assertIsNone(row["result_observed_at"])

if __name__=="__main__":unittest.main()
