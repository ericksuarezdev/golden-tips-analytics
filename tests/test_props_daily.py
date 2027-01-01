import tempfile
import unittest
from unittest.mock import patch
from datetime import datetime,timedelta,timezone
from pathlib import Path
from app.db import db_session
from golden_data.props_daily import aggregate, choose_event, market_keys, store, MARKETS, ROTATION, capture_slot, CORE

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



    def test_evening_preview_prefers_tomorrow_colombia(self):
        now=datetime(2027,1,1,0,30,tzinfo=timezone.utc) # Dec 31 19:30
        tonight={**self.game,"start":(now+timedelta(hours=2)).isoformat()}
        tomorrow={**self.game,"start":(now+timedelta(hours=24)).isoformat()}
        slot,day=capture_slot(now)
        self.assertEqual((slot,str(day)),("preview","2027-01-01"))
        self.assertEqual(choose_event({"a"*32:tonight,"b"*32:tomorrow},now)[1],"b"*32)
        self.assertIsNone(choose_event({"a"*32:tonight},now))

    def test_preview_and_matchday_are_distinct_in_same_utc_day(self):
        preview=datetime(2027,1,1,4,tzinfo=timezone.utc)
        morning=datetime(2027,1,1,15,tzinfo=timezone.utc)
        afternoon=datetime(2027,1,1,18,tzinfo=timezone.utc)
        self.assertEqual(capture_slot(preview),capture_slot(morning))
        self.assertEqual(capture_slot(afternoon)[0],"matchday")
        self.assertEqual(capture_slot(afternoon)[1],capture_slot(preview)[1])
        self.assertEqual(market_keys(preview)[0],"player_points")
        self.assertNotEqual(*market_keys(preview))
        for i in range(112):
            a,b=market_keys(preview+timedelta(days=i))
            self.assertEqual(a,"player_points")
            self.assertIn(b,MARKETS)
            self.assertNotEqual(a,b)

    def test_afternoon_market_prioritizes_core_with_broad_rotation(self):
        days=[self.now+timedelta(days=i) for i in range(112)]
        secondary=[market_keys(day)[1] for day in days]
        self.assertGreater(sum(m in CORE for m in secondary),80)
        self.assertTrue(set(MARKETS)-{"player_points"} <= set(secondary))

    def test_capture_spends_at_most_one_credit_per_slot(self):
        import sys
        import types
        from golden_data.props_daily import capture
        first=datetime(2027,1,1,2,tzinfo=timezone.utc)
        second=datetime(2027,1,1,18,tzinfo=timezone.utc)
        game={**self.game,"start":(second+timedelta(hours=5)).isoformat()}
        counts={}
        reservations=[]
        def quota(target,limits,cost):
            self.assertEqual(cost,1)
            self.assertIn(("odds-2027-01",450),limits)
            self.assertIn(("golden-props-2027-01-01",2),limits)
            if any(counts.get(k,0)+cost>n for k,n in limits):
                raise ValueError("quota")
            for k,n in limits:
                counts[k]=counts.get(k,0)+cost
            reservations.append(limits)
        calls=[]
        def get(url,**kw):
            calls.append(kw["params"]["markets"])
            return types.SimpleNamespace(status_code=200,json=lambda:{"id":self.event,
                "sport_key":"basketball_nba","home_team":"A","away_team":"B",
                "commence_time":game["start"],"bookmakers":[]})
        with tempfile.TemporaryDirectory() as tmp, patch.dict(sys.modules,{
            "app.v4data":types.SimpleNamespace(quota=quota),
            "requests":types.SimpleNamespace(get=get)
        }):
            db=str(Path(tmp)/"test.db")
            for now in (first,first+timedelta(minutes=5),second,second+timedelta(minutes=5)):
                capture(db,"test-secret",{self.event:game},now)
        self.assertEqual(calls,list(market_keys(first)))
        self.assertEqual(len(reservations),2)
        self.assertEqual(counts["golden-props-2027-01-01"],2)

    def test_current_lines_filter_exact_fixture_and_freshness(self):
        from golden_data.trends import current_props
        rows=aggregate(self.data,self.event,self.game,("player_points",),self.now)
        with tempfile.TemporaryDirectory() as tmp:
            db=str(Path(tmp)/"test.db")
            store(db,self.event,self.game,self.now,rows)
            other={**self.game,"start":(self.now+timedelta(hours=29)).isoformat()}
            store(db,"b"*32,other,self.now,rows)
            self.assertEqual(len(current_props(db,self.now)),2)
            selected=current_props(db,self.now,("A","B",self.game["start"]))
            self.assertEqual(len(selected),1)
            self.assertEqual(selected[0]["line"],20.5)
            self.assertEqual(selected[0]["over"],2.0)
            self.assertEqual(current_props(db,self.now,("B","A",self.game["start"])),[])
            self.assertEqual(current_props(db,self.now,("A","B",(self.now+timedelta(hours=6)).isoformat())),[])
            self.assertEqual(current_props(db,self.now+timedelta(hours=13),("A","B",other["start"])),[])
            with self.assertRaises(ValueError):
                current_props(db,self.now,("A","",""))
