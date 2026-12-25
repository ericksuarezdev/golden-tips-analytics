import os, sqlite3, tempfile, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from app import create_app
from app.db import db_session
from app.v4data import put_quote
from app.engine.walkforward import evaluate
from COPIA_COMPLETA import sqlite_backup

class V8Tests(unittest.TestCase):
    def setUp(self):
        self.patch=patch.dict(os.environ,{"APP_PASSWORD":"v8-test-password","AUTO_SYNC":"0"})
        self.patch.start(); self.temp=tempfile.TemporaryDirectory()
        root=Path(self.temp.name)
        self.real=str(root/"real.db");self.demo=str(root/"demo.db")
        self.app=create_app({"TESTING":True,"COMMERCIAL_ENABLED":True,"PUBLIC_REAL_DATA":False,
                             "SECRET_KEY":"v8-test-key","DATABASE_TARGET":self.real,"DEMO_TARGET":self.demo})
        self.c=self.app.test_client()
        self.c.get("/inicio")
        with self.c.session_transaction() as session: self.csrf=session["csrf"]
        self.c.post("/acceso",data={"username":"admin","password":"v8-test-password","_csrf":self.csrf})
        with self.c.session_transaction() as session: self.csrf=session["csrf"]
        self.headers={"X-Data-Mode":"real","X-CSRF-Token":self.csrf}
        self.now=datetime.now(timezone.utc)
    def tearDown(self):
        self.temp.cleanup();self.patch.stop()
    def add(self,source,home="Alpha",away="Beta",start=None,status="finished",score=(2,1),league="League"):
        start=start or self.now-timedelta(days=3)
        with db_session(self.real) as con:
            r=con.execute("INSERT INTO events(sport,league,home_team,away_team,start_time,status,source,home_score,away_score,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?) RETURNING id",
                          ("football",league,home,away,start.isoformat(),status,source,*score,(start+timedelta(hours=3)).isoformat())).fetchone()
            return r["id"]
    def get(self,url,**kw): return self.c.get("/api/v8"+url,headers=self.headers,**kw)
    def post(self,url,data): return self.c.post("/api/v8"+url,json=data,headers=self.headers)
    def test_link_and_unlink_preserves_rows(self):
        a=self.add("api_football");b=self.add("the_odds_api",start=self.now-timedelta(days=3)+timedelta(minutes=4))
        with db_session(self.real) as con:
            con.execute("INSERT INTO odds(event_id,bookmaker,market,selection,decimal_odds) VALUES(?,?,?,?,?)",(b,"test","h2h","Alpha",2.1))
        self.assertEqual(len(self.get("/reconciliation").json["candidates"]),1)
        self.assertEqual(self.post("/reconciliation/link",{"primary_id":a,"secondary_id":b,"note":"Test confirmed"}).status_code,201)
        self.assertEqual(self.post("/reconciliation/link",{"primary_id":b,"secondary_id":a,"note":"Cycle"}).status_code,409)
        detail=self.c.get(f"/api/analytics/event/{a}",headers=self.headers).json
        self.assertEqual(detail["related_events"][0]["id"],b)
        self.assertEqual(detail["related_events"][0]["odds"],1)
        self.assertEqual(self.post("/reconciliation/unlink",{"secondary_id":b}).status_code,200)
        with db_session(self.real) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) AS n FROM events").fetchone()["n"],2)
            self.assertEqual(con.execute("SELECT COUNT(*) AS n FROM odds").fetchone()["n"],1)
    def test_reconciliation_rejects_different_result_league_and_same_source(self):
        a=self.add("api_football")
        for b in [self.add("the_odds_api",score=(1,2)),self.add("other",league="Other"),self.add("api_football")]:
            self.assertEqual(self.post("/reconciliation/link",{"primary_id":a,"secondary_id":b,"note":"No match"}).status_code,400)
    def test_standings_scoped_and_deduplicated(self):
        self.add("api_football");self.add("api_football");self.add("the_odds_api",score=(0,2))
        self.add("api_football",home="Beta",away="Alpha",start=self.now-timedelta(days=2),score=(2,2))
        d=self.get("/standings",query_string={"sport":"football","league":"League","source":"api_football","from":(self.now-timedelta(days=10)).date().isoformat(),"to":self.now.date().isoformat()}).json
        self.assertEqual(d["used"],2);self.assertEqual(d["rows"][0]["points"],4);self.assertEqual(d["rows"][0]["games"],2)
        self.assertIn("No es la clasificación oficial",d["warning"])
    def test_quality_and_mode_isolation(self):
        a=self.add("api_football",score=(None,None))
        self.assertEqual(self.get("/quality").json["counts"]["final_missing_score"],1)
        r=self.c.get("/api/v8/quality",headers={"X-Data-Mode":"demo"})
        self.assertNotEqual(r.json["scanned"],1)
        client=self.app.test_client();client.get("/inicio")
        with client.session_transaction() as session:token=session["csrf"]
        self.assertEqual(client.post("/registro",data={"username":"testviewer","password":"viewer-password-long","consent":"yes","_csrf":token}).status_code,302)
        self.assertEqual(client.get("/api/v8/quality",headers={"X-Data-Mode":"demo"}).status_code,403)
        self.assertEqual(client.get("/api/v8/standings/options",headers={"X-Data-Mode":"demo"}).status_code,403)
        with db_session(self.real) as con:
            con.execute("INSERT INTO commercial_plan_grants VALUES(?,?,?,?)",("testviewer","standard","2099-12-31","test"))
        self.assertEqual(client.get("/api/v8/standings/options",headers={"X-Data-Mode":"demo"}).status_code,200)
        self.assertEqual(client.get("/api/v8/standings/options",headers={"X-Data-Mode":"real"}).status_code,403)
    def test_stale_prop_update_ignored(self):
        now=self.now.isoformat();prior=(self.now-timedelta(hours=1)).isoformat();start=(self.now+timedelta(days=1)).isoformat()
        row=("nba","Player","points","event",start,"Opponent","Book","us","over",20.5,2.0,now,now,"test")
        with db_session(self.real) as con:
            put_quote(con,row);stale=list(row);stale[10]=1.5;stale[11]=prior;put_quote(con,tuple(stale))
            self.assertEqual(con.execute("SELECT price FROM prop_quotes").fetchone()["price"],2.0)
    def test_full_backup_no_overwrite(self):
        self.add("manual");dest=Path(self.temp.name)/"full.db"
        sqlite_backup(self.real,dest)
        with sqlite3.connect(dest) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM events").fetchone()[0],1)
            self.assertIsNotNone(con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='commercial_users'").fetchone())
        with self.assertRaises(ValueError):sqlite_backup(self.real,dest)
    def test_walkforward_availability_and_conflicting_duplicates(self):
        base=datetime(2025,1,1,tzinfo=timezone.utc)
        rows=[]
        for i in range(70):
            t=base+timedelta(days=i)
            rows.append(dict(sport="football",league="L",home_team="A",away_team="B",status="finished",start_time=t.isoformat(),updated_at=(t+timedelta(hours=2)).isoformat(),home_score=2,away_score=i%3))
        result=evaluate(rows)
        self.assertEqual(result["sports"][0]["status"],"evaluated")
        self.assertGreaterEqual(result["sports"][0]["samples"],20)
        duplicate=dict(rows[0],home_score=0,away_score=3)
        out=evaluate(rows+[duplicate])
        self.assertEqual(out["excluded"]["conflicting_duplicates"],2)
        # If all final results arrive after every match, none are known at kickoff.
        delayed=[dict(r,updated_at=(base+timedelta(days=100)).isoformat()) for r in rows]
        self.assertEqual(evaluate(delayed)["sports"][0]["samples"],0)
    def test_health_and_v8_assets(self):
        self.assertEqual(self.c.get("/api/health").json["release"],"11.0.0")
        with self.c.get("/static/v8.js") as r:self.assertEqual(r.status_code,200)
        self.assertEqual(self.c.get("/api/").status_code,200)
        self.assertEqual(self.get("/walkforward").status_code,200)

if __name__=="__main__": unittest.main()
