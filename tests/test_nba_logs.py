import json
import os
from datetime import date,datetime,timezone,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch,MagicMock
from app.db import db_session
from golden_data import nba_logs as n
from golden_data.multi_source import init_cache

NOW=datetime(2027,1,1,18,tzinfo=timezone.utc)
GAME=dict(game_id="123",season=2027,season_type="regular",date="2026-12-28",home=True,
          player_id="17",opponent="BOS",did_not_play=False,minutes=28,pts=12,reb=6,ast=0,
          fgm=5,fga=9,tpm=1,tpa=4,ftm=1,fta=2,tov=1,starter=True)
DATA=dict(player_id="17",games=[GAME,dict(GAME,game_id="124",did_not_play=True,
                                           reason="private")],count=2)

class Logs(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db=str(Path(tmp.name)/"test.db")
        n.d.init_local(self.db)
        init_cache(self.db)

    def test_checks(self):
        def read(x):
            return n.normalize(x,"17",date(2024,7,1),NOW.date())
        result=read(DATA)
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]["ast"],0)
        self.assertEqual(result[0]["to"],1)
        for bad in (dict(DATA,player_id="18"),dict(DATA,count=9),
                    dict(DATA,games=[GAME,dict(GAME,reb=7)]),
                    dict(DATA,games=[dict(GAME,pts=99)],count=1)):
            with self.assertRaises(ValueError):
                read(bad)

    def test_budget(self):
        for i in range(6):
            n.reserve(self.db,NOW+timedelta(days=i))
        with self.assertRaises(n.Limit):n.reserve(self.db,NOW+timedelta(days=6))
        with db_session(self.db) as db:
            self.assertEqual(db.execute("SELECT used FROM golden_detail_quota WHERE period='2027-01'").fetchone()[0],30)

    @patch.dict(os.environ,DUNKAPI_API_KEY="synthetic",GOLDEN_DETAIL_DUNKAPI_FREE="1")
    @patch("golden_data.detail_stats.requests.post")
    def test_daily(self,post):
        g=n.d.game_record("dunkapi","nba","123",date(2026,12,28),"AAA","BOS",100,90,{},"u","l","r",NOW)
        n.d.save(self.db,[g],[n.d.player_record(g,"17","Player","AAA",dict(minutes=28),NOW)])
        response=MagicMock(status_code=200)
        response.iter_content.return_value=[json.dumps(dict(data=DATA)).encode()]
        post.return_value.__enter__.return_value=response
        n.daily(self.db,NOW)
        n.daily(self.db,NOW)
        self.assertEqual(post.call_count,1)
        self.assertNotIn("private",str(n.read(self.db,"17",NOW.date())))
        self.assertEqual(n.read(self.db,"17",NOW.date())["games"][0]["pts"],12)
        self.assertIsNone(n.read(self.db,"17",date(2031,1,1)))
