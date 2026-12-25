"""Integration smoke test against an isolated PostgreSQL schema; opt-in by URL."""
import os, tempfile, unittest, uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit,urlunsplit,parse_qsl,urlencode
from app import create_app
from app.db import db_session
from app.v4data import snapshot

@unittest.skipUnless(os.getenv("GTA_TEST_POSTGRES_URL"),"Requires isolated PostgreSQL integration database.")
class PostgresTests(unittest.TestCase):
    def test_postgres_migration_and_real_data(self):
        import psycopg
        from psycopg import sql
        url=os.environ["GTA_TEST_POSTGRES_URL"]
        schema="gta_test_"+uuid.uuid4().hex
        with psycopg.connect(url,autocommit=True) as root:
            root.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            try:
                u=urlsplit(url)
                query=dict(parse_qsl(u.query));query["options"]="-csearch_path="+schema
                scoped=urlunsplit((u.scheme,u.netloc,u.path,urlencode(query),u.fragment))
                with tempfile.TemporaryDirectory() as td, patch.dict(os.environ,{"APP_PASSWORD":"postgres-test-passphrase","AUTO_SYNC":"0"}):
                    cfg={"TESTING":True,"COMMERCIAL_ENABLED":True,"SECRET_KEY":"local-test-key","DATABASE_TARGET":scoped,"DEMO_TARGET":str(Path(td)/"demo.db")}
                    app=create_app(cfg)
                    # Verify idempotent migrations in the same schema.
                    app=create_app(cfg)
                    now=datetime.now(timezone.utc);start=(now-timedelta(days=2)).isoformat()
                    with db_session(scoped) as con:
                        ids=[]
                        for src in ("api_football","the_odds_api"):
                            ids.append(con.execute("INSERT INTO events(sport,league,home_team,away_team,start_time,status,source,home_score,away_score,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?) RETURNING id",("football","Test","Local","Visitante",start,"finished",src,2,1,now.isoformat())).fetchone()["id"])
                    c=app.test_client();c.get("/inicio")
                    with c.session_transaction() as s: token=s["csrf"]
                    self.assertEqual(c.post("/acceso",data={"username":"admin","password":"postgres-test-passphrase","_csrf":token}).status_code,302)
                    with c.session_transaction() as s:token=s["csrf"]
                    headers={"X-Data-Mode":"real","X-CSRF-Token":token}
                    self.assertEqual(c.get("/api/analytics/overview",headers=headers).json["total_events"],2)
                    self.assertEqual(c.get("/api/v8/reconciliation",headers=headers).status_code,200)
                    self.assertEqual(c.post("/api/v8/reconciliation/link",json={"primary_id":ids[0],"secondary_id":ids[1],"note":"integration test"},headers=headers).status_code,201)
                    self.assertEqual(c.get(f"/api/analytics/event/{ids[0]}",headers=headers).json["related_events"][0]["id"],ids[1])
                    self.assertEqual(c.get("/api/v8/quality",headers=headers).status_code,200)
                    self.assertEqual(c.get("/api/v8/standings",query_string={"sport":"football","league":"Test","source":"api_football","from":(now-timedelta(days=5)).date().isoformat(),"to":now.date().isoformat()},headers=headers).json["used"],1)
                    # Exercise operations aggregates, native TIMESTAMPTZ odds and player rows.
                    with db_session(scoped) as con:
                        con.execute("INSERT INTO odds(event_id,bookmaker,market,selection,decimal_odds) VALUES(?,?,?,?,?)",(ids[0],"CI","h2h","Local",1.9))
                        con.execute("INSERT INTO player_logs VALUES(?,?,?,?,?,?,?,?,?,?)",("football","Test player","goals","1",start,"Visitante","Local",90,1,"api_football"))
                    d=c.get("/api/v8/operations",headers=headers).json
                    self.assertEqual(d["database"],"postgresql")
                    football=next(r for r in d["coverage"] if r["sport"]=="football")
                    self.assertEqual((football["events"],football["odds"],football["player_rows"]),(2,1,1))
                    self.assertIsNotNone(football["last_odds"])
                    self.assertEqual(len(c.get("/api/v8/player-stats?sport=football",headers=headers).json["rows"]),1)
                    # Exercise worker's parameterized LIKE expressions on PostgreSQL.
                    from app.player_stats import ingest
                    with db_session(scoped) as con:
                        con.execute("INSERT INTO events(sport,league,home_team,away_team,start_time,status,source,external_id,home_score,away_score) VALUES(?,?,?,?,?,?,?,?,?,?)",("nfl","NFL","A","B",start,"status_final","espn_nfl","42",21,14))
                    payload={"boxscore":{"players":[{"team":{"displayName":"A"},"statistics":[{"name":"passing","labels":["YDS"],"athletes":[{"athlete":{"displayName":"QB"},"stats":["250"]}]}]}]}}
                    with patch("app.player_stats.PublicSportsProvider.event_statistics",return_value=payload) as provider:
                        self.assertIn("1 observaciones",ingest(app,"nfl"))
                        ingest(app,"nfl");provider.assert_called_once_with("nfl","42")
                    self.assertEqual(c.get("/api/v8/player-stats?sport=nfl",headers=headers).json["rows"][0]["value"],250)
                    from app.team_logos import remember
                    with db_session(scoped) as con:
                        remember(con,"nfl","A","https://a.espncdn.com/i/teamlogos/a.png","espn_nfl")
                    catalog=c.get("/api/v8/team-catalog?sport=nfl&q=A",headers=headers).json
                    self.assertEqual(catalog["rows"][0]["name"],"A")
                    self.assertEqual(c.get("/api/v8/player-stats?sport=nfl",headers=headers).json["rows"][0]["team_logo"],catalog["rows"][0]["logo_url"])
                    self.assertGreater(snapshot(scoped)["bytes"],0)
                    self.assertEqual(c.get("/calidad").status_code,200)
                    # V9: grant storage, account expiry and launch filtering on PostgreSQL.
                    viewer=app.test_client();viewer.get("/inicio")
                    with viewer.session_transaction() as ss: vtoken=ss["csrf"]
                    self.assertEqual(viewer.post("/registro",data={"username":"postgresfan","password":"postgres-private-test-password","consent":"yes","_csrf":vtoken}).status_code,302)
                    self.assertEqual(viewer.get("/informe.csv").status_code,403)
                    expires=(now+timedelta(days=3)).date().isoformat()
                    self.assertEqual(c.post("/comercial",data={"action":"user-plan","username":"postgresfan","plan":"premium","expires":expires,"_csrf":token}).status_code,302)
                    self.assertEqual(viewer.get("/informe.csv").status_code,200)
                    view_headers={"X-Data-Mode":"demo"}
                    self.assertTrue(viewer.get("/api/events",headers=view_headers).json["events"])
                    self.assertLessEqual({e["sport"] for e in viewer.get("/api/events",headers=view_headers).json["events"]},{"football","nba"})
                    self.assertEqual(viewer.get("/api/v8/walkforward",headers=view_headers).status_code,200)
                    self.assertEqual(viewer.get("/api/v8/walkforward",headers={"X-Data-Mode":"real"}).status_code,403)
                    with db_session(scoped) as con: con.execute("UPDATE commercial_plan_grants SET expires='2000-01-01' WHERE username='postgresfan'")
                    self.assertEqual(viewer.get("/informe.csv").status_code,403)
            finally:
                root.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
