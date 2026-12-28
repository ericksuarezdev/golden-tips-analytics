import os
import copy
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from werkzeug.test import Client
from app.db import db_session
from golden_data.matchday import add_movement, cards, compare, normalize, refresh, reserve
from golden_data.public_update import validate
from run import app


class Journey(unittest.TestCase):
    def setUp(self):
        supplemental = patch.dict(os.environ, GOLDEN_SUPPLEMENTAL="0")
        supplemental.start()
        self.addCleanup(supplemental.stop)
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db=tmp.name+"/control.db"
        with db_session(self.db) as db:
            db.execute("CREATE TABLE quota_usage(period TEXT PRIMARY KEY,used INTEGER)")
            db.execute("CREATE TABLE model_cache(name TEXT PRIMARY KEY,updated TEXT,data TEXT)")
        self.now=datetime(2026,12,26,9,tzinfo=timezone.utc)
        self.game=dict(id="internal",sport_key="soccer_epl",home_team="A",away_team="B",
                       commence_time=(self.now+timedelta(hours=18)).isoformat(),
                       bookmakers=[dict(key=str(i),title="Book "+str(i),
                         last_update=self.now.isoformat(),markets=[dict(key="h2h",outcomes=[
                         dict(name="A",price=p),dict(name="Draw",price=3),dict(name="B",price=4)])])
                         for i,p in enumerate([1.9,2.1])])

    def test_prices_and_expiry(self):
        m=compare(self.game,self.now,False)
        self.assertEqual(m["rows"][0]["price"],2.1)
        self.assertAlmostEqual(sum(r["probability"] for r in m["rows"]),1)
        data=normalize([self.game],"epl","odds",self.now)
        empty=(None,{})
        self.assertNotIn("market",cards(empty,(self.now,data),self.now+timedelta(hours=13))[0][0])
        self.assertFalse(cards(empty,(self.now,data),self.now+timedelta(hours=18))[0])
        self.game["bookmakers"].pop()
        self.assertIsNone(compare(self.game,self.now,False))

    def test_nba_and_results(self):
        self.game["sport_key"]="basketball_nba"
        for book in self.game["bookmakers"]:
            book["markets"][0]["outcomes"].pop(1)
        self.assertEqual(len(compare(self.game,self.now,True)["rows"]),2)
        self.game.update(completed=True,scores=[{"name":"B","score":"96"},{"name":"A","score":"110"}],
                         commence_time=(self.now-timedelta(hours=5)).isoformat())
        scores=normalize([self.game],"nba","scores",self.now)
        self.assertEqual(scores["internal"]["score"],[110,96])
        self.assertFalse(normalize([self.game],"epl","scores",self.now))

    def test_limits(self):
        for key in ("nba","epl","laliga"):
            self.assertTrue(reserve(self.db,key,"odds",self.now))
            self.assertFalse(reserve(self.db,key,"odds",self.now))
            self.assertTrue(reserve(self.db,key,"odds",self.now+timedelta(hours=6)))
            self.assertTrue(reserve(self.db,key,"scores",self.now))
            self.assertFalse(reserve(self.db,key,"scores",self.now+timedelta(hours=6)))
        with db_session(self.db) as db:
            self.assertEqual(db.execute("SELECT used FROM quota_usage WHERE period='odds-2026-12'").fetchone()["used"],12)

    @patch("golden_data.matchday.requests.get")
    def test_cache(self,get):
        get.return_value.status_code=200
        get.return_value.json.return_value=[self.game]
        data=refresh(self.db,"test-key","epl","odds",self.now)
        self.assertEqual(data,refresh(self.db,"test-key","epl","odds",self.now))
        self.assertEqual(get.call_count,1)
        get.return_value.status_code=429
        self.assertEqual(data,refresh(self.db,"test-key","epl","odds",self.now+timedelta(hours=12)))
        self.assertEqual(get.call_count,2)

    @patch("golden_data.matchday.requests.get")
    def test_private_capture_writes_receipt_without_extra_provider_calls(self,get):
        from golden_data.calendar_bridge import read_receipt_candidates
        get.return_value.status_code=200
        get.return_value.json.return_value=[self.game]
        with patch.dict(os.environ,GOLDEN_PERSONAL_MODE="1"):
            refresh(self.db,"test-key","epl","odds",self.now)
            refresh(self.db,"test-key","epl","odds",self.now)
        self.assertEqual(get.call_count,1)
        entries,rejected,matched=read_receipt_candidates(self.db,self.now+timedelta(minutes=1))
        self.assertEqual((len(entries),rejected,matched),(1,0,1))
        self.assertEqual(entries[0]["external_id"],"internal")

    def test_public(self):
        c=Client(app)
        with patch.dict(os.environ,RENDER="false"):
            self.assertEqual(c.get("/jornada/?liga=bad").status_code,404)
            self.assertEqual(c.post("/jornada/").status_code,405)
            self.assertIn(b"Sin captura",c.get("/jornada/").data)
        now=datetime.now(timezone.utc)
        self.game["commence_time"]=(now+timedelta(hours=6)).isoformat()
        self.game["home_team"]="<script>alert(1)</script>"
        for b in self.game["bookmakers"]:
            b["last_update"]=now.isoformat()
            b["markets"][0]["outcomes"][0]["name"]=self.game["home_team"]
        sample=normalize([self.game],"epl","odds",now)
        with patch.dict(os.environ,RENDER="true",DATABASE_URL="postgresql://test",THE_ODDS_API_KEY="private-test-key"), patch("golden_data.matchday.refresh",side_effect=[(now,sample),(None,{})]):
            page=c.get("/jornada/").data
            self.assertIn(b"2.10",page)
            self.assertNotIn(b"<script>",page)
            self.assertNotIn(b"private-test-key",page)
            self.assertNotIn(b"internal",page)

    def test_refresh_guard(self):
        day=self.now.date()
        old=[dict(home="A",away="B",hg=1,ag=0,day=day.isoformat())]
        m=dict(team1="A",team2="B",date=day.isoformat(),score={"ft":[1,0]})
        validate(old,[m],day)
        for bad in ([],[dict(m,score=[0,0])],[dict(m,score=None)],[dict(m,team1="X")],[m,m]):
            with self.assertRaises(ValueError):
                validate(old,bad,day)

    def test_freshness_labels(self):
        from golden_data.matchday import freshness
        self.assertIn("Sin captura",freshness(None,self.now,12))
        self.assertEqual(freshness(self.now,self.now,12),"Consulta disponible")
        self.assertIn("Pendiente",freshness(self.now-timedelta(hours=13),self.now,12))
        self.assertIn("no vigente",freshness(self.now-timedelta(hours=37),self.now,12))

    def test_independent_failure(self):
        with patch.dict(os.environ,RENDER="true",DATABASE_URL="postgresql://test",THE_ODDS_API_KEY="private-test-key"), patch("golden_data.matchday.refresh",side_effect=[ValueError("private-test-key"),(datetime.now(timezone.utc),{})]):
            page=Client(app).get("/jornada/").data
            self.assertIn(b"Sin captura",page)
            self.assertIn(b"Consulta disponible",page)
            self.assertNotIn(b"private-test-key",page)

    def test_jornada_destination_and_rollback(self):
        for override, expected in [("postgresql://new", "postgresql://new"), ("", "postgresql://old")]:
            with self.subTest(override=override), patch.dict(
                os.environ, RENDER="true", DATABASE_URL="postgresql://old",
                GOLDEN_DAY_DATABASE_URL=override, GOLDEN_DAY="1", THE_ODDS_API_KEY="test"
            ), patch("golden_data.matchday.refresh", return_value=(None, {})) as refresh_mock:
                response = Client(app).get("/jornada/")
                self.assertEqual(response.status_code, 200)
                self.assertEqual([call.args[0] for call in refresh_mock.call_args_list], [expected, expected])
                self.assertNotIn(b"postgresql://", response.data)

    @patch("golden_data.matchday.requests.get")
    def test_market_movement(self, get):
        get.return_value.status_code=200
        get.return_value.json.return_value=[self.game]
        first=refresh(self.db,"test","epl","odds",self.now)
        self.assertNotIn("compared_at",first[1]["internal"]["market"])
        later=self.now+timedelta(hours=11)
        for book in self.game["bookmakers"]:
            book["last_update"]=later.isoformat()
            book["markets"][0]["outcomes"][0]["price"]=1.5
        second=refresh(self.db,"test","epl","odds",later)
        market=second[1]["internal"]["market"]
        self.assertGreater(market["rows"][0]["delta"],0)
        self.assertLess(market["rows"][1]["delta"],0)
        self.assertEqual(second,refresh(self.db,"test","epl","odds",later))
        self.assertEqual(get.call_count,2)
        with patch.dict(os.environ, RENDER="true", DATABASE_URL="postgresql://test", THE_ODDS_API_KEY="test"), \
                patch("golden_data.matchday.refresh", side_effect=[second,(None,{})]), \
                patch("golden_data.matchday.datetime", wraps=datetime) as clock:
            clock.now.return_value=later
            page=Client(app).get("/jornada/").data
            self.assertIn(b"Cambio desde",page)
            self.assertEqual(page.count(b" pp</small>"),3)

    def test_no_unrelated_movement(self):
        original=normalize([self.game],"epl","odds",self.now)
        for field in ("home","away","start","market"):
            changed=copy.deepcopy(original)
            changed["internal"][field]=None
            add_movement(changed,(self.now,original),self.now+timedelta(hours=10))
            self.assertEqual(changed["internal"]["market"],original["internal"]["market"] if field!="market" else None)
        add_movement(original,(self.now,original),self.now+timedelta(hours=37))
        self.assertNotIn("compared_at",original["internal"]["market"])

    def test_nba_movement_two_outcomes(self):
        self.game["sport_key"]="basketball_nba"
        for book in self.game["bookmakers"]:
            book["markets"][0]["outcomes"].pop(1)
        baseline=normalize([self.game],"nba","odds",self.now)
        later=self.now+timedelta(hours=10)
        self.game["bookmakers"][0]["markets"][0]["outcomes"][0]["price"]=2.5
        current=normalize([self.game],"nba","odds",later)
        add_movement(current,(self.now,baseline),later)
        local, visitor=current["internal"]["market"]["rows"]
        self.assertLess(local["delta"],0)
        self.assertEqual(local["delta"],-visitor["delta"])


