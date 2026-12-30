import json
import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from golden_data import player_profiles as p
from golden_data import nba_play_context as e
from golden_data import trends as t
from golden_data.multi_source import comparison, trend_rows

NOW=datetime(2026,12,28,tzinfo=timezone.utc)

class PlayerProfilesTests(unittest.TestCase):
    def test_split_minimum_and_unknown(self):
        a={"name":"Saddiq Bey","team":"A","team_key":"a","minutes":30,"pts":20,"reb":6,"ast":2}
        b={"name":"Teammate","team":"A","team_key":"a","minutes":20,"pts":12}
        opponent=dict(b,team="B",team_key="b")
        def game(i,players,zero):
            return ({"id":str(i),"day":f"2026-12-{20+i}","season":"2026-27","home":"A","away":"B","home_key":"a","away_key":"b","score":[100,90],"box":{"players":players,"zero_minutes":zero}},"a",a)
        rows=[game(1,[a,b],[]),game(2,[a],[b]),game(3,[a,opponent],[])]
        with patch.object(t,"base_rows",return_value=rows):
            result=p.profile("unused","nba-recent",t.player_key(a),"pts","10","all","","",17,t.player_key(b),19.5,"over",NOW)
            self.assertEqual([result["groups"][k]["games"] for k in ("with","without","unknown")],[1,1,1])
            self.assertEqual(result["groups"]["with"]["stats"]["reb"]["mean"],6)
            self.assertIsNone(result["groups"]["with"]["stats"]["tpm"]["mean"])
            self.assertTrue(result["portrait"]["url"].endswith("bey.jpg"))
            self.assertNotIn(t.player_key(opponent),[x["id"] for x in result["teammates"]])
            self.assertEqual(result["events"]["shot_games"],0)
            result=p.profile("unused","nba-recent",t.player_key(a),"pts","10","all","","",31,"",19.5,"over",NOW)
            self.assertEqual(result["all"]["games"],0)
    def test_two_teammates_and_portrait_licenses(self):
        from pathlib import Path
        a={"name":"Saddiq Bey","team":"A","team_key":"a","minutes":28,"pts":15}
        b=dict(a,name="B")
        c=dict(a,name="C")
        def row(i,players,dnp):
            return ({"id":str(i),"day":f"2026-12-2{i}","season":"2026-27","home":"A","away":"B","home_key":"a","away_key":"b","score":[100,90],"box":{"players":players,"zero_minutes":dnp}},"a",a)
        rows=[row(1,[a,b,c],[]),row(2,[a,b],[c]),row(3,[a,b],[])]
        with patch.object(t,"base_rows",return_value=rows):
            r=p.profile("unused","nba-recent",t.player_key(a),"pts","10","all","","",17,t.player_key(b),9.5,"over",NOW,t.player_key(c))
            self.assertEqual([r["groups"][k]["games"] for k in ("with","without","unknown")],[1,1,1])
            with self.assertRaises(ValueError):p.profile("unused","nba-recent",t.player_key(a),"pts","10","all","","",17,t.player_key(b),9.5,"over",NOW,t.player_key(b))
        self.assertEqual(p.portrait("Luka Dončić")["license_url"],"https://creativecommons.org/licenses/by/4.0/")
        self.assertEqual(p.portrait("Cooper Flagg")["license_url"],"https://creativecommons.org/publicdomain/zero/1.0/")
        self.assertIsNone(p.portrait("Unknown Player"))
        self.assertGreaterEqual(len(p.PORTRAITS),30)
        for entry in p.PORTRAITS.values():
            self.assertTrue((Path(__file__).parents[1]/"public/portraits"/entry[0]).is_file())
    def test_plays_aggregate_and_incomplete(self):
        def roster(ident,stats):return {"player_id":ident,"team":"A","metrics":json.dumps(stats)}
        players=[roster("a",{"fga":1,"fgm":1,"tpa":1,"tpm":1,"ast":0,"reb":0}),
                 roster("b",{"fga":1,"fgm":0,"tpa":1,"tpm":0,"ast":1,"reb":0}),
                 roster("c",{"fga":0,"fgm":0,"tpa":0,"tpm":0,"ast":0,"reb":1})]
        def play(n,**kwargs):return dict(game_id="g",seq=n,period=1,**kwargs)
        plays=[play(1,player_id="a",player2_id="b",text="A makes three (assist: B)",shot={"points_attempted":3,"made":True,"zone":"corner_3"}),
               play(2,player_id="b",text="miss",shot={"points_attempted":3,"made":False,"zone":"above_break_3"}),
               play(3,player_id="c",type="Defensive Rebound")]
        payload={"plays":plays,"count":3,"next_offset":None}
        result=e.normalize("g",payload,players)
        self.assertEqual(result["a"]["zones"]["corner_3"],{"made":1,"attempts":1})
        self.assertEqual(result["b"]["assists"],{"a":1})
        self.assertEqual(result["c"]["rebound_context"],{"above_break_3":1})
        self.assertNotIn('"text"',json.dumps(result))
        with self.assertRaises(ValueError): e.normalize("g",dict(payload,next_offset=3),players)
        with self.assertRaises(ValueError): e.normalize("g",dict(payload,plays=plays+[plays[0]],count=4),players)
    def test_comparison_identity_sample(self):
        def player(name,team,points):
            return dict(name=name,team=team,team_key=team,pts=points,reb=4,ast=2,minutes=25)
        game={"start":"2026-12-27T02:00:00Z","status":"finished","home":"A","away":"B",
              "home_key":"A","away_key":"B","box":{"players":[player("Same","A",10),player("Same","B",20)]}}
        roster=trend_rows([game],5)
        choices=comparison(roster,"","")["roster"]
        self.assertEqual(len(choices),2)
        data=comparison(roster,choices[0][0],choices[1][0])
        self.assertEqual(len(data["stats"]),5)
        self.assertNotEqual(data["pair"][0]["team"],data["pair"][1]["team"])
