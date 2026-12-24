import os,tempfile,unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from app import create_app
from app.automation import history_targets
from app.db import db_session
from app.player_stats import normalize
from app.providers.base import ProviderError
from app.providers.public_sports import PublicSportsProvider
from app.team_logos import catalog_rows,remember
from app.v4data import put_log

LOGO="https://a.espncdn.com/i/teamlogos/test.png"
PHOTO="https://a.espncdn.com/i/headshots/test.png"
def match(sport="football",description="Final"):
    teams=[{"homeAway":"home","team":{"displayName":"Alpha","logo":LOGO},"score":"2"},
           {"homeAway":"away","team":{"displayName":"Beta"},"score":"1"}]
    if sport=="tennis":
        teams=[{"athlete":{"displayName":"Alpha","headshot":{"href":PHOTO}},"linescores":[{"value":6},{"value":7}]},
               {"athlete":{"displayName":"Beta"},"linescores":[{"value":4},{"value":5}]}]
    return {"id":"123","date":"2026-12-21T20:00Z","competitors":teams,
            "status":{"type":{"name":"STATUS_FINAL","completed":True,"description":description}}}

class V82Tests(unittest.TestCase):
    def test_soccer_allowlist_and_score(self):
        p=PublicSportsProvider()
        with patch.object(p,"_get_dict",return_value={"events":[{"competitions":[match()]}]}) as fetch:
            row=p.soccer_events("eng.1","2026-12-20","2026-12-24")[0]
            self.assertEqual(row["source"],"espn_football")
            self.assertEqual(row["league"],"Premier League")
            self.assertEqual(row["home_score"],2)
            self.assertEqual(row["home_logo"],LOGO)
            self.assertEqual(fetch.call_args.args[1]["dates"],"20261220-20261224")
            with self.assertRaises(ProviderError):p.soccer_events("../other","2026-12-20")
            with self.assertRaises(ProviderError):p.soccer_events("eng.1","2026-12-01","2026-12-24")
            self.assertEqual(fetch.call_count,1)
    def test_tennis_valid_sets_and_exclusions(self):
        a=match("tennis")
        row=PublicSportsProvider._espn_competition(a,"tennis","atp","Tournament")
        self.assertEqual((row["home_score"],row["away_score"],row["tennis_games"]),(2,0,(13,9)))
        for description in ("Retired","Walkover"):
            row=PublicSportsProvider._espn_competition(match("tennis",description),"tennis","atp")
            self.assertIsNone(row["home_score"])
            self.assertEqual(row["status"],"cancelled")
        a["competitors"][0]["linescores"][1]["value"]=3
        self.assertIsNone(PublicSportsProvider._espn_competition(a,"tennis","atp")["home_score"])
        p=PublicSportsProvider()
        with patch.object(p,"_get_dict",return_value={"events":[{"name":"Tournament","groupings":[{"grouping":{"displayName":"Men's Doubles"},"competitions":[match("tennis")]}]}]}):
            self.assertEqual(p.events("tennis","2026-12-21"),[])
    def test_player_observed_not_substitute(self):
        ev={"source":"espn_football","home_team":"Alpha","away_team":"Beta","external_id":"123","start_time":"2026-12-21T20:00Z"}
        data={"rosters":[{"team":{"displayName":"Alpha"},"roster":[
            {"athlete":{"displayName":"Starter"},"starter":True,"stats":[{"name":"totalGoals","value":0},{"name":"totalShots","value":2}]},
            {"athlete":{"displayName":"Bench"},"starter":False,"stats":[{"name":"totalGoals","value":0}]}
        ]}]}
        self.assertEqual({(r[1],r[2],r[-2]) for r in normalize("football",data,ev)},{("Starter","goals",0),("Starter","shots",2)})
    def test_catalog_and_seasonal_range(self):
        data={"sports":[{"leagues":[{"teams":[{"team":{"displayName":"Alpha United","shortDisplayName":"United","logo":LOGO}}]}]}]}
        self.assertEqual(catalog_rows(data,"football"),[("football","alpha united","Alpha United",LOGO,"espn_catalog")])
        start,end,_=history_targets("mlb",date(2026,12,24))[0]
        self.assertEqual((start,end),("2026-09-20","2026-09-26"))
    def test_real_catalog_players_and_sync(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"APP_PASSWORD":"v82-test-password","AUTO_SYNC":"0"}):
            real=str(Path(tmp)/"real.db")
            app=create_app({"TESTING":True,"COMMERCIAL_ENABLED":True,"DATABASE_TARGET":real,"DEMO_TARGET":str(Path(tmp)/"demo.db"),"SECRET_KEY":"test"})
            c=app.test_client();c.get("/inicio")
            with c.session_transaction() as s:csrf=s["csrf"]
            c.post("/acceso",data={"username":"admin","password":"v82-test-password","_csrf":csrf})
            with c.session_transaction() as s:headers={"X-CSRF-Token":s["csrf"],"X-Data-Mode":"real"}
            row=PublicSportsProvider._espn_competition(match(),"football","eng.1")
            with patch("app.routes.PUBLIC_SPORTS.soccer_events",return_value=[row]):
                self.assertEqual(c.post("/api/providers/football/events/sync?provider=espn&league=eng.1&date=2026-12-21",headers=headers).status_code,200)
            with db_session(real) as con:
                eid=con.execute("SELECT id FROM events WHERE external_id='123'").fetchone()["id"]
                put_log(con,"football","Starter","shots","123","2026-12-21T20:00Z","Beta","Alpha",90,2,"espn_football")
                con.execute("INSERT INTO player_profiles VALUES(?,?,?,?,?,?)",("football","Starter","espn_football",PHOTO,"Alpha","2026-12-21"))
            d=c.get("/api/v8/team-catalog?sport=football",headers=headers).json
            self.assertEqual(d["total"],1);self.assertEqual(d["rows"][0]["logo_url"],LOGO)
            d=c.get("/api/v8/player-stats?event_id="+str(eid),headers=headers).json
            self.assertEqual(d["rows"][0]["headshot"],PHOTO)
            self.assertEqual(d["rows"][0]["team_logo"],LOGO)
            self.assertEqual(c.get("/api/v8/player-stats?page=-1",headers=headers).status_code,400)
            self.assertEqual(c.get("/api/v8/team-catalog?sport=football",headers={"X-Data-Mode":"demo"}).json["total"],0)
