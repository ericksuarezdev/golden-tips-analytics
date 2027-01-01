from datetime import date, timedelta
import json
import unittest

from golden_data import player_profiles as profiles, nba_play_context as plays, nba_live


class PatternTests(unittest.TestCase):
    def test_only_past_team_games(self):
        start=date(2026,11,1)
        dates=[start+timedelta(days=i) for i in range(7)]
        index={"A":dict.fromkeys(dates,90),"B":dict.fromkeys(dates,100)}
        index["B"][dates[-1]]=180
        raw=[(dict(day=d.isoformat(),home_key="A",away_key="B",id=str(i),season="2026-27",
                   home="A",away="B",score=[100,90]),"A",
              dict(pts=i,minutes=24 if i==6 else 30,starter=i%2==0,fgm=2,fga=5,tpm=1,tpa=2))
             for i,d in enumerate(dates)]
        enriched=profiles.enrich(raw[::-1],index)
        group=profiles.group(enriched[::-1],"pts",3,"over","nba-recent","a",{})
        data=group["patterns"]
        self.assertEqual(data["allowed5"],100)
        self.assertEqual(data["similar"]["observed"],1)
        self.assertEqual(data["back_to_back"]["observed"],6)
        self.assertEqual(data["starting"]["observed"],4)
        self.assertEqual(data["bench"]["observed"],3)
        self.assertEqual(data["spread"],2)
        self.assertEqual((data["drops"],data["drop_games"]),(1,2))
        self.assertEqual(data["three"]/data["field"],0.4)
        self.assertAlmostEqual(group["productivity"]["pts"]["per_minute"],21/204)
        self.assertIsNone(enriched[4][0]["allowed5"])

    def test_rotations_require_participants_and_role(self):
        players=[dict(player_id=k,team="A",metrics=json.dumps({"starter":k=="a","ast":0}))
                 for k in ("a","b")]
        play=dict(game_id="1",seq=1,period=1,clock_seconds=250,type_id=584,player_id="a",player2_id="b")
        result=plays.normalize("1",dict(plays=[play],count=1),players)
        self.assertEqual(result["a"]["first_q1_change"],250)
        players[1]["team"]="B"
        result=plays.normalize("1",dict(plays=[play],count=1),players)
        self.assertNotIn("first_q1_change",result["a"])

    def test_shots(self):
        row=nba_live.player(dict(name="A",team="AAA",fgm=1,fga=0,ftm=0,fta=0,fg3m=2,fg3a=3),["AAA","BBB"])
        self.assertNotIn("field",row)
        self.assertEqual(row["free"],[0,0])
        self.assertEqual(row["three"],[2,3])
