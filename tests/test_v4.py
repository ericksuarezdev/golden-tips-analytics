import unittest,tempfile,os,gzip,json,base64
from pathlib import Path
from unittest.mock import patch
from datetime import datetime,timezone,timedelta
from app import create_app
from app.db import db_session
from app.v4data import quota,put_log,put_quote,alert
from app.engine.intelligence import ratings_and_validation,prop_summary,monte_carlo
from app.automation import claim,finish,ingest_nba,schedule_props,football_availability

class V4Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.target=str(Path(self.tmp.name)/"real.db")
        self.app=create_app({"TESTING":True,"DATABASE_TARGET":self.target,"DEMO_TARGET":str(Path(self.tmp.name)/"demo.db")})
        self.c=self.app.test_client()
    def tearDown(self): self.tmp.cleanup()
    def get(self,path,**kw): return self.c.get("/api/v4"+path,**kw)
    def post(self,path,d,**kw): return self.c.post("/api/v4"+path,json=d,**kw)
    def test_demo_props_and_real_isolation(self):
        self.assertEqual(self.get("/props").json["props"],[])
        d=self.get("/props?window=5",headers={"X-Data-Mode":"demo"}).json
        self.assertGreater(len(d["props"]),3)
        self.assertEqual(d["props"][0]["stats"]["samples"],5)
        self.assertEqual(d["props"][0]["source"],"demo")
    def test_import_and_data_cutoff(self):
        now=datetime.now(timezone.utc); future=(now+timedelta(days=1)).isoformat()
        csv="sport,player,metric,game_id,played_at,opponent,team,minutes,value\n"
        csv+=f"nba,Player,points,1,{now.isoformat()},R,T,32,20\n"
        csv+=f"nba,Player,points,2,{(now+timedelta(days=2)).isoformat()},R,T,32,99\n"
        self.assertEqual(self.post("/import/player-logs",{"csv":csv}).json["imported"],2)
        with db_session(self.target) as con:
            put_quote(con,("nba","Player","points","e1",future,"R","Book","us","over",15.5,1.9,now.isoformat(),now.isoformat(),"test"))
        q=self.get("/props?window=5").json["props"][0]
        self.assertEqual(q["stats"]["samples"],1);self.assertEqual(q["stats"]["hits"],1)
        self.assertEqual(q["stats"]["average"],20)
    def test_manual_quotes_are_not_verified_feeds(self):
        now=datetime.now(timezone.utc);future=(now+timedelta(days=1)).isoformat()
        csv="sport,player,metric,event_key,start_time,opponent,bookmaker,region,side,line,price,updated\n"
        csv+=f"nhl,Example,goals,abc,{future},Opponent,Rushbet,CO,over,0.5,1.8,{now.isoformat()}\n"
        self.assertEqual(self.post("/import/prop-quotes",{"csv":csv}).json["imported"],1)
        q=self.get("/props?sport=nhl").json["props"][0]
        self.assertEqual(q["source"],"csv_manual");self.assertIn("declarada",q["region"]);self.assertIn("importada",q["bookmaker"])
    def test_football_availability_provider_mock(self):
        data=[{"player":{"name":"Example","type":"Questionable","reason":"Reported injury"},"team":{"name":"Club"},"fixture":{"id":12,"date":"2026-01-01"}}]
        with patch("app.providers.football_api.APIFootballProvider._request",return_value=data):
            self.assertIn("1 registros",football_availability(self.app))
        self.assertEqual(self.get("/availability").json["items"][0]["source"],"api_football_injuries")
    def test_push_and_monte_carlo(self):
        d=prop_summary([{"value":10},{"value":11},{"value":9}],10,"over")
        self.assertEqual(d["pushes"],1);self.assertEqual(d["rate"],.5)
        a=monte_carlo(1.4,1.1);b=monte_carlo(1.4,1.1)
        self.assertEqual(a,b);self.assertAlmostEqual(a["home"]+a["draw"]+a["away"],1)
        self.assertEqual(self.post("/simulation",{"home":-1,"away":1}).status_code,400)
    def test_quota_atomic_lease(self):
        quota(self.target,[("day",2),("month",10)],2)
        with self.assertRaises(ValueError): quota(self.target,[("month",10),("day",2)],1)
        with db_session(self.target) as c: self.assertEqual(c.execute("SELECT used FROM quota_usage WHERE period='month'").fetchone()["used"],2)
        self.assertTrue(claim(self.target,"test",100));self.assertFalse(claim(self.target,"test",100))
    def test_backup_and_admin_roles(self):
        with patch.dict(os.environ,{"APP_PASSWORD":"administrator-test"}):
            auth=lambda u,p:{"Authorization":"Basic "+base64.b64encode(f"{u}:{p}".encode()).decode()}
            admin=auth("admin","administrator-test")
            r=self.post("/accounts",{"username":"reader","role":"viewer","password":"reader-password-123"},headers=admin)
            self.assertEqual(r.status_code,200)
            reader=auth("reader","reader-password-123")
            self.assertEqual(self.get("/props",headers=reader).status_code,200)
            self.assertEqual(self.post("/simulation",{"home":1,"away":1},headers=reader).status_code,403)
            self.assertEqual(self.get("/accounts",headers=reader).status_code,403)
            self.assertEqual(self.post("/backup",{},headers=admin).status_code,200)
            data=json.loads(gzip.decompress(self.get("/backup/download",headers=admin).data))
            self.assertEqual(data["version"],4);self.assertNotIn("accounts",data["tables"])
    def test_alert_for_price_movement(self):
        now=datetime.now(timezone.utc); args=["nba","Player","points","e1",(now+timedelta(days=1)).isoformat(),"R","Book","us","over",12.5,1.9,now.isoformat(),now.isoformat(),"test"]
        with db_session(self.target) as c:
            put_quote(c,args); args[10]=2.1; args[12]=(now+timedelta(minutes=1)).isoformat();put_quote(c,args)
            self.assertEqual(c.execute("SELECT COUNT(*) AS n FROM alerts").fetchone()["n"],1)
            self.assertEqual(c.execute("SELECT COUNT(*) AS n FROM prop_history").fetchone()["n"],2)
    def test_chronological_training(self):
        rows=[]
        for i in range(85):
            rows.append(dict(id=i,sport="nba",start_time=(datetime(2020,1,1,tzinfo=timezone.utc)+timedelta(days=i)).isoformat(),home_team="A",away_team="B",is_final=True,home_score=80+(i%3)*20,away_score=90))
        r=ratings_and_validation(rows)
        self.assertEqual(r["events_used"],85);self.assertEqual(r["models"][0]["status"],"evaluated")
        self.assertGreaterEqual(r["models"][0]["test"],10)
    def test_espn_boxscore_ingestion_mock(self):
        with db_session(self.target) as c:
            c.execute("INSERT INTO events(sport,league,home_team,away_team,start_time,status,source,external_id,home_score,away_score) VALUES(?,?,?,?,?,?,?,?,?,?)",("nba","NBA","A","B","2025-01-01T00:00:00+00:00","status_final","espn_nba","1",100,90))
        data={"boxscore":{"players":[{"team":{"displayName":"A"},"statistics":[{"labels":["MIN","PTS","REB","AST","3PT"],"athletes":[{"athlete":{"displayName":"Player"},"stats":["30","20","8","4","3-7"]}]}]}]}}
        with patch("app.automation.PUBLIC.event_statistics",return_value=data):
            self.assertIn("9 estadísticas",ingest_nba(self.app))
        p=self.get("/players").json["players"]
        self.assertTrue(any(x["metric"]=="pra" and x["average"]==32 for x in p))
        self.assertTrue(any(x["metric"]=="three_attempts" and x["average"]==7 for x in p))
    def test_props_provider_mock(self):
        now=datetime.now(timezone.utc);future=(now+timedelta(days=1)).isoformat()
        with db_session(self.target) as c:
            c.execute("INSERT INTO events(sport,league,home_team,away_team,start_time,status,source,external_id) VALUES(?,?,?,?,?,?,?,?)",("nba","NBA","A","B",future,"scheduled","the_odds_api","abc"))
        data={"bookmakers":[{"key":"book","title":"Book","markets":[{"key":"player_points","last_update":now.isoformat(),"outcomes":[{"description":"Player","name":"Over","point":20.5,"price":1.9}]}]}]}
        with patch("app.automation.TheOddsAPIProvider._request",return_value=data):
            self.assertIn("1 líneas",schedule_props(self.app))
        q=self.get("/props").json["props"][0]; self.assertEqual(q["region"],"us");self.assertEqual(q["line"],20.5)

if __name__=="__main__": unittest.main()
