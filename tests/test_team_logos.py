"""Tests run on synthetic provider responses; no private API keys or real network."""
import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from app import create_app
from app.db import db_session
from app.team_logos import image_url, catalog_rows, store_catalog, remember
from app.providers.public_sports import PublicSportsProvider
from app.schemas.normalizer import normalize_football_fixture

LAL="https://a.espncdn.com/i/teamlogos/nba/500/lal.png"
DEN="https://a.espncdn.com/i/teamlogos/nba/500/den.png"
BAD="https://example.com/not-a-provider.png"

def catalog():
    return {"sports":[{"leagues":[{"teams":[{"team":{"displayName":"Los Angeles Lakers","shortDisplayName":"Lakers","abbreviation":"LAL","logos":[{"href":LAL}]}},{"team":{"displayName":"Denver Nuggets","shortDisplayName":"Nuggets","abbreviation":"DEN","logos":[{"href":DEN}]}}]}]}]}

class TeamLogos(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.target=str(Path(self.tmp.name)/"real.db")
        self.app=create_app({"TESTING":True,"DATABASE_TARGET":self.target,"DEMO_TARGET":str(Path(self.tmp.name)/"demo.db")})
        self.c=self.app.test_client()
    def tearDown(self): self.tmp.cleanup()
    def test_image_hosts(self):
        self.assertEqual(image_url(LAL),LAL)
        for u in [BAD,"https://a.espncdn.com.evil.com/a.png","http://a.espncdn.com/x.png","https://evil@a.espncdn.com/x","javascript:alert(1)"]:
            self.assertIsNone(image_url(u))
    def test_espn_fixture_and_status(self):
        r=PublicSportsProvider._espn_competition({"id":"100","date":"2026-12-23T00:00:00Z","status":{"type":{"name":"STATUS_HALFTIME","state":"in"}},"competitors":[{"homeAway":"home","team":{"displayName":"Los Angeles Lakers","logo":LAL},"score":"55"},{"homeAway":"away","team":{"displayName":"Denver Nuggets","logos":[{"href":DEN}]},"score":"53"}]},"nba","nba")
        self.assertEqual(r["home_logo"],LAL)
        self.assertEqual(r["away_logo"],DEN)
        self.assertEqual(r["status"],"status_in_progress")
    def test_football_logo(self):
        r=normalize_football_fixture({"fixture":{"id":12},"teams":{"home":{"name":"Club A","logo":"https://media.api-sports.io/football/teams/1.png"},"away":{"name":"Club B","logo":"https://media.api-sports.io/football/teams/2.png"}}})
        self.assertIn("api-sports.io",r["home_logo"])
    def test_catalog_existing_events(self):
        with db_session(self.target) as con:
            con.execute("INSERT INTO events(sport,league,home_team,away_team,start_time,status,source,external_id) VALUES(?,?,?,?,?,?,?,?)",("nba","NBA","Los Angeles Lakers","DEN","2026-12-23T00:00:00Z","scheduled","espn_nba","101"))
            store_catalog(con,catalog_rows(catalog(),"nba"))
        result=self.c.get("/api/analytics/overview").json["events"][0]
        self.assertEqual(result["home_logo"],LAL);self.assertEqual(result["away_logo"],DEN)
        result=self.c.get("/api/analytics/event/"+str(result["id"])).json["event"]
        self.assertEqual(result["home_logo"],LAL)
        demo=self.c.get("/api/analytics/overview",headers={"X-Data-Mode":"demo"}).json["events"]
        self.assertTrue(all(e["home_logo"] is None for e in demo))
    def test_sync_updates_logo_and_preserves_when_missing(self):
        entry={"external_id":"123","sport":"nba","league":"NBA","home_team":"Los Angeles Lakers","away_team":"Denver Nuggets","source":"espn_nba","start_time":"2026-12-23T00:00:00Z","status":"scheduled","home_logo":LAL,"away_logo":DEN}
        with patch("app.routes.PUBLIC_SPORTS.events",return_value=[entry]):
            r=self.c.post("/api/providers/nba/events/sync?date=2026-12-23",json={})
            self.assertEqual(r.status_code,200)
        entry.pop("home_logo")
        with patch("app.routes.PUBLIC_SPORTS.events",return_value=[entry]):
            r=self.c.post("/api/providers/nba/events/sync?date=2026-12-23",json={})
            self.assertEqual(r.status_code,200)
        self.assertEqual(self.c.get("/api/analytics/overview").json["events"][0]["home_logo"],LAL)
    def test_ambiguous_short_names_excluded(self):
        data=catalog()
        for entry in data["sports"][0]["leagues"][0]["teams"]: entry["team"]["shortDisplayName"]="Same"
        self.assertNotIn("same",[x[1] for x in catalog_rows(data,"nba")])
    def test_manual_catalog_and_quota(self):
        with patch("app.automation.PublicSportsProvider.team_catalog",return_value=catalog_rows(catalog(),"nba")):
            r=self.c.post("/api/v4/logos/refresh",json={});self.assertEqual(r.status_code,200)
            self.assertEqual(r.json["status"],"ok")
            self.assertEqual(self.c.post("/api/v4/logos/refresh",json={}).json["status"],"limited")
        self.assertEqual(self.c.post("/api/v4/logos/refresh",json={},headers={"X-Data-Mode":"demo"}).status_code,400)

if __name__=="__main__": unittest.main()
