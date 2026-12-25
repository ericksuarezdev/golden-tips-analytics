import tempfile,os,unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from app import create_app
from app.db import db_session,init_db
from app.professional import local_day, day_bounds, normalize_time,state_of,safe_score,query_schedule,historical
from app.automation import backfill
from app.engine.intelligence import ratings_and_validation

class V6Tests(unittest.TestCase):
    def setUp(self):
        self.env=patch.dict(os.environ,{"APP_PASSWORD":"test-admin-private-long","AUTO_SYNC":"0"})
        self.env.start();self.temp=tempfile.TemporaryDirectory();r=Path(self.temp.name)
        self.app=create_app({"TESTING":True,"COMMERCIAL_ENABLED":True,"DATABASE_TARGET":str(r/"real.db"),"DEMO_TARGET":str(r/"demo.db"),"SECRET_KEY":"test-secret","PUBLIC_REAL_DATA":False})
        self.c=self.app.test_client()
        self.real=self.app.config["DATABASE_TARGET"];self.demo=self.app.config["DEMO_TARGET"]
    def tearDown(self): self.temp.cleanup();self.env.stop()
    def post(self,path,fields):
        self.c.get("/inicio")
        with self.c.session_transaction() as s: token=s["csrf"]
        return self.c.post(path,data={**fields,"_csrf":token})
    def login(self):
        self.assertEqual(self.post("/acceso",{"username":"admin","password":"test-admin-private-long"}).status_code,302)
    def test_timezone_and_states(self):
        self.assertEqual(normalize_time("2026-12-23T23:30:00-05:00"),"2026-12-24T04:30:00+00:00")
        self.assertEqual(day_bounds(local_day())[0][11:16],"05:00")
        self.assertEqual(state_of("status_final_ot"),"finished")
        self.assertEqual(state_of("Final/OT"),"finished")
        self.assertEqual(state_of("Postponed"),"cancelled")
        self.assertEqual(state_of("CRIT"),"live")
        self.assertEqual(state_of("unknown-new-status"),"unknown")
        self.assertIsNone(safe_score(float("nan")))
    def test_new_views_and_filters(self):
        self.assertEqual(self.c.get("/inicio").status_code,200)
        self.assertEqual(self.c.get("/explorar?day=invalid").status_code,400)
        self.assertEqual(self.c.get("/explorar?day=9999-12-31").status_code,400)
        self.assertEqual(self.c.get("/partido/99999999999999999999").status_code,404)
        r=self.c.get("/explorar?sport=football&day=all&q=Atl%C3%A9tico&status=finished")
        self.assertEqual(r.status_code,200);self.assertIn("Atlético".encode(),r.data)
        self.assertNotIn(b"Capital Comets",r.data)
        self.assertIn(b"API Partner",self.c.get("/desarrolladores").data)
        self.assertEqual(self.c.get("/video").status_code,302)
        self.assertEqual(self.c.get("/calidad").status_code,403)
    def test_favorite_persistence_and_removal(self):
        with db_session(self.demo) as con: eid=con.execute("SELECT id FROM events WHERE sport='football'").fetchone()["id"]
        self.assertEqual(self.post("/registro",{"username":"fanv6","password":"long-private-pwd","consent":"yes"}).status_code,302)
        self.assertEqual(self.post(f"/favorito/{eid}",{"context":"match"}).status_code,302)
        with db_session(self.real) as con: self.assertEqual(con.execute("SELECT COUNT(*) AS n FROM commercial_favorites").fetchone()["n"],1)
        self.assertEqual(self.c.get(f"/partido/{eid}").status_code,200)
        self.post("/mi-cuenta/eliminar",{"password":"long-private-pwd"})
        with db_session(self.real) as con: self.assertEqual(con.execute("SELECT COUNT(*) AS n FROM commercial_favorites").fetchone()["n"],0)
    def test_admin_demo_block_and_csrf_unicode(self):
        self.login()
        self.assertEqual(self.c.get("/calidad").status_code,200)
        self.assertEqual(self.c.get("/video").status_code,200)
        self.assertEqual(self.c.get("/api/providers/football/fixtures",headers={"X-Data-Mode":"demo"}).status_code,400)
        self.assertEqual(self.c.post("/comercial",data={"_csrf":"ñ"}).status_code,403)
        self.assertEqual(self.c.post("/comercial",data={"_csrf":"invalid"},headers={"Sec-Fetch-Site":"cross-site"}).status_code,403)
    def test_final_result_survives_stale_sync(self):
        self.login()
        with self.c.session_transaction() as s: token=s["csrf"]
        headers={"X-CSRF-Token":token,"X-Data-Mode":"real"}
        fixture={"external_id":"x","source":"espn_nba","sport":"nba","league":"NBA","home_team":"A","away_team":"B","start_time":"2026-11-30T20:00:00-05:00","status":"status_final","home_score":110,"away_score":99}
        with patch("app.routes.PUBLIC_SPORTS.events",return_value=[fixture]):
            r=self.c.post("/api/providers/nba/events/sync?date=2026-11-30",headers=headers);self.assertEqual(r.status_code,200)
        with patch("app.routes.PUBLIC_SPORTS.events",return_value=[dict(fixture,status="scheduled",home_score=None,away_score=None)]):
            self.assertEqual(self.c.post("/api/providers/nba/events/sync?date=2026-11-30",headers=headers).status_code,200)
        with db_session(self.real) as con:
            row=con.execute("SELECT * FROM events WHERE external_id='x'").fetchone()
            self.assertEqual(row["home_score"],110);self.assertEqual(row["status"],"status_final");self.assertEqual(row["start_time"],"2026-12-01T01:00:00+00:00")
    def test_same_day_distinct_matches_and_missing_date(self):
        events=[dict(id=i,sport="mlb",home_team="A",away_team="B",start_time=f"2026-12-20T{h:02}:00:00+00:00",is_final=True,home_score=4,away_score=3) for i,h in enumerate((10,15),1)]
        self.assertEqual(ratings_and_validation(events)["events_used"],2)
        self.assertEqual(historical(self.demo,{"start_time":None}),([],[]))
    def test_migrate_utc_non_destructive(self):
        with db_session(self.real) as con:
            con.execute("DELETE FROM app_migrations WHERE name='utc_events_v6'")
            con.execute("INSERT INTO events(sport,league,home_team,away_team,start_time,status,source) VALUES('nba','NBA','A','B','2026-12-23T23:00:00-05:00','scheduled','manual')")
        init_db(self.real);init_db(self.real)
        with db_session(self.real) as con:
            r=con.execute("SELECT start_time FROM events").fetchone()
            self.assertEqual(r["start_time"],"2026-12-24T04:00:00+00:00")
    def test_backfill_failed_day_retry(self):
        with patch.dict(os.environ,{"API_FOOTBALL_KEY":"mock"}):
            with patch("app.automation.route_call",side_effect=ValueError("failed")):
                with self.assertRaises(ValueError): backfill(self.app)
        with db_session(self.real) as con:
            self.assertIsNone(con.execute("SELECT data FROM model_cache WHERE name='history_day_v6:football'").fetchone())
        with patch("app.automation.route_call",return_value={"received":1}): backfill(self.app)
        with db_session(self.real) as con:
            self.assertEqual(con.execute("SELECT data FROM model_cache WHERE name='history_day_v6:nba'").fetchone()["data"],"1")
