import json
import os
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch, MagicMock

from golden_data import nba_live as live
from app.db import db_session


class LiveTests(TestCase):
    def setUp(self):
        live._cache.clear()
        self.addCleanup(live._cache.clear)
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = str(Path(tmp.name)/"live.db")
        live.detail.init_local(self.db)
        self.now = datetime.now(timezone.utc)
        self.game = dict(status="live", game_id="42", period=1, clock="03:30",
                         away=dict(team="AAA", score=0), home=dict(team="BBB", score=9),
                         data_as_of=self.now.isoformat(),
                         live_box=dict(stage="live", captured_at=self.now.isoformat(),
                                       players=[dict(name="Test",team="AAA",pts=0,pf=None,
                                                     minutes="02:30",secret="hidden")]))

    def test_partial_and_old(self):
        data = dict(games=[self.game])
        row = live.normalize(data,self.now)[0]["players"][0]
        self.assertEqual(row["pts"],0)
        self.assertIsNone(row["pf"])
        self.assertNotIn("secret",row)
        self.assertEqual(row["minutes"],2.5)
        self.assertFalse(live.normalize(data,self.now,"7"))
        self.game["live_box"]["players"]="[3 items]"
        self.assertFalse(live.normalize(data,self.now)[0]["players"])
        self.game["data_as_of"]="2020-01-01T00:00:00+00:00"
        self.assertFalse(live.normalize(data,self.now))

    def test_budgets_rollback(self):
        for _ in range(3):
            live.reserve_live(self.db,self.now)
        with self.assertRaises(live.LiveLimit):
            live.reserve_live(self.db,self.now)
        live.detail.reserve(self.db,"dunkapi",self.now,10)
        live.detail.reserve(self.db,"dunkapi",self.now,2)
        with db_session(self.db) as db:
            self.assertEqual(db.execute("SELECT used FROM golden_detail_quota WHERE period=?",
                                        (self.now.strftime("%Y-%m"),)).fetchone()[0],18)

    @patch.dict(os.environ, DUNKAPI_API_KEY="test", GOLDEN_DETAIL_DUNKAPI_FREE="1")
    @patch("golden_data.detail_stats.requests.post")
    def test_cache(self,post):
        response = MagicMock(status_code=200)
        response.iter_content.return_value=[json.dumps({"data":{"games":[self.game]}}).encode()]
        post.return_value.__enter__.return_value=response
        games = live.read(self.db)
        self.assertEqual(games,live.read(self.db,"42"))
        self.assertEqual(post.call_count,1)
        self.assertEqual(post.call_args.kwargs["json"],{"include_players":True})
        self.assertTrue(post.call_args.args[0].endswith("/v1/get_live_scores"))
