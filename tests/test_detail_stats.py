import json
import tempfile
import unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
from golden_data import detail_stats as d, trends as t
from app.db import db_session

NOW=datetime(2026,12,28,tzinfo=timezone.utc)
G=b"game_id,date,game_type,home,away,home_xg,away_xg,home_score,away_score\ng1,2026-12-20,2,BOS,NYR,3.5,2.1,5,2\n"
P=("game_id,date,player_id,name,team,opponent,home,"+",".join(d.GOALIE)+",unblocked_shots_faced\n"
   "g1,2026-12-20,17,Player,BOS,NYR,true,2.1,1.1,1.3,-.5,.6,.2,27\n").encode()

class DetailTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.db=str(Path(self.temp.name)/"test.db")
        d.init_local(self.db)
    def tearDown(self):self.temp.cleanup()
    def test_open_source_projection_and_idempotency(self):
        g,p=d.puck_nightly(G,P,d.PIN,NOW)
        self.assertIsNone(g[0][7]);self.assertEqual(json.loads(g[0][9]),{"home":{"xg":3.5},"away":{"xg":2.1}})
        self.assertNotIn("unblocked_shots_faced",json.loads(p[0][6]))
        d.save(self.db,g,p);d.save(self.db,g,p)
        with db_session(self.db) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM golden_detail_games").fetchone()[0],1)
            self.assertEqual(db.execute("SELECT count(*) FROM golden_detail_players").fetchone()[0],1)
        cat=t.catalog(self.db,"nhl-xg","player",NOW)
        self.assertEqual(cat["entities"],[{"id":"17","label":"Player"}]);self.assertTrue(cat["partial"])
        r=t.analyze(self.db,"nhl-xg","player","17","gsax","game","5","all","","",.5,"over",NOW)
        self.assertEqual(r["rows"][0]["value"],1.1)
        r=t.analyze(self.db,"nhl-xg","match","BOS","xg","game","5","all","","",5.5,"over",NOW)
        self.assertAlmostEqual(r["rows"][0]["value"],5.6);self.assertEqual(r["rows"][0]["score"],[None,None])
        with self.assertRaises(ValueError):t.analyze(self.db,"nhl-xg","team","BOS","score","game","5","all","","",1,"over",NOW)
    def test_missing_or_wrong_identity(self):
        with self.assertRaises(ValueError):d.puck_nightly(G,P.replace(b"g1,2026-12-20",b"g1,2026-12-19"),d.PIN,NOW)
        with self.assertRaises(ValueError):d.puck_nightly(G+G.splitlines()[1]+b"\n",P,d.PIN,NOW)
    def test_quota_atomic_and_missing_key(self):
        with patch.dict("os.environ",{},clear=True):
            self.assertEqual(d.api_daily(self.db,"dunkapi","nba",NOW),"missing-key-or-free-confirmation")
            with self.assertRaises(PermissionError):d.request_json(self.db,"dunkapi","get_game",{},5,NOW)
        d.reserve(self.db,"dunkapi",NOW,5);d.reserve(self.db,"dunkapi",NOW,5);d.reserve(self.db,"dunkapi",NOW,2)
        with self.assertRaises(ValueError):d.reserve(self.db,"dunkapi",NOW,5)
        with db_session(self.db) as db:
            row=db.execute("SELECT used FROM golden_detail_quota WHERE source='dunkapi' AND period='2026-12'").fetchone()
            self.assertEqual(row[0],12)
    def test_nba_normalization_no_odds_or_dnp(self):
        payload={"game":{"game_id":"g1","status":"final","date":"2026-12-20","starts_at":"2026-12-20T00:00:00Z",
          "home":{"team_id":"1","name":"A","score":100},"away":{"team_id":"2","name":"B","score":90}},
          "team_stats":[{"team_id":"1","home":True,"pts":100,"ast":15},
                        {"team_id":"2","home":False,"pts":90,"ast":11}],
          "players":[{"player_id":"17","name":"Player","team_id":"1","did_not_play":False,"minutes":28,"pts":10,"tpm":2},
                     {"player_id":"18","name":"Did Not Play","team_id":"1","did_not_play":True,"minutes":0,"pts":0}],
          "odds":[{"price":2.0}]}
        g,p=d.normalize_api("dunkapi","nba",payload,NOW)
        self.assertEqual(len(p),1);self.assertEqual(json.loads(p[0][6]),{"minutes":28,"pts":10,"tpm":2})
        d.save(self.db,g,p)
        r=t.analyze(self.db,"nba-dunk","team","A","ast","game","5","all","","",12,"over",NOW)
        self.assertEqual(r["rows"][0]["value"],15)
        payload["team_stats"][0]["pts"]=99
        with self.assertRaises(ValueError):d.normalize_api("dunkapi","nba",payload,NOW)
    def test_puck_without_boxscore_not_used(self):
        payload={"game":{"id":"g","gameState":"FINAL","gameDate":"2026-12-20","homeTeam":"A","awayTeam":"B","homeScore":2,"awayScore":1}}
        with self.assertRaises(ValueError):d.normalize_api("puckapi","nhl",payload,NOW)
