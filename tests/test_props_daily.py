import tempfile
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from app.db import db_session
from golden_data.props_daily import aggregate, choose_event, market_keys, store, MARKETS, ROTATION

class DailyPropsTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,26,12,tzinfo=timezone.utc)
        self.event="a"*32
        self.game=dict(home="A",away="B",start=(self.now+timedelta(hours=5)).isoformat())
        self.data=dict(id=self.event,sport_key="basketball_nba",home_team="A",away_team="B",
                       commence_time=self.game["start"],bookmakers=[])
        for i in range(2):
            self.data["bookmakers"].append(dict(key=str(i),title="Book "+str(i),last_update=self.now.isoformat(),markets=[
                 dict(key="player_points",outcomes=[
                     dict(description="Player A",name="Over",point=20.5,price=1.9+i*0.1),
                     dict(description="Player A",name="Under",point=20.5,price=1.95)])]))
    def test_consensus_and_private_history(self):
        rows=aggregate(self.data,self.event,self.game,("player_points",),self.now)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["book_count"],2)
        self.assertEqual(rows[0]["over_price"],2.0)
        self.assertTrue(0<rows[0]["over_probability"]<1)
        with tempfile.TemporaryDirectory() as tmp:
            db=str(Path(tmp)/"test.db")
            self.assertEqual(store(db,self.event,self.game,self.now,rows),1)
            self.assertEqual(store(db,self.event,self.game,self.now,rows),0)
            with db_session(db) as con:
                self.assertEqual(con.execute("SELECT COUNT(*) AS n FROM golden_player_prop_observations").fetchone()["n"],1)
    def test_rotation_budget_and_coverage(self):
        self.assertEqual(len(MARKETS),29)
        self.assertEqual(set(MARKETS),{key for day in ROTATION for key in day})
        self.assertTrue(all(len(day)==2 and len(set(day))==2 for day in ROTATION))

    def test_select_and_validate(self):
        self.assertEqual(choose_event({self.event:self.game},self.now)[1],self.event)
        self.assertIsNone(choose_event({"bad/id":self.game},self.now))
        self.assertIsNone(choose_event({self.event:{**self.game,"start":self.now.isoformat()}},self.now))
        self.assertEqual(len(market_keys(self.now)),2)
        self.data["bookmakers"].pop()
        self.assertFalse(aggregate(self.data,self.event,self.game,("player_points",),self.now))
        with self.assertRaises(ValueError):
            aggregate({**self.data,"id":"wrong"},self.event,self.game,("player_points",),self.now)
