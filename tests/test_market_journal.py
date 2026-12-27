import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.db import db_session
from golden_data.market_journal import save_capture

class MarketJournalTests(unittest.TestCase):
    def test_capture_idempotence_and_history(self):
        now = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)
        odds = dict(home="A", away="B", start=(now+timedelta(hours=5)).isoformat(),
                    market=dict(count=2, oldest=now.isoformat(), rows=[
                        dict(label="Local", price=2.1, avg=2.0, probability=0.5, book="Book A", delta=5),
                        dict(label="Visitante", price=2.0, avg=1.9, probability=0.5, book="Book B")]),
                    raw_secret="never save this")
        score = dict(home="A",away="B",start=odds["start"],score=[110,98])
        with tempfile.TemporaryDirectory() as tmp:
            db = str(Path(tmp) / "journal.db")
            self.assertEqual(save_capture(db,"nba","odds",now,{"game":odds}),1)
            self.assertEqual(save_capture(db,"nba","odds",now,{"game":odds}),0)
            self.assertEqual(save_capture(db,"nba","odds",now+timedelta(hours=2),{"game":odds}),1)
            self.assertEqual(save_capture(db,"nba","scores",now+timedelta(days=1),{"game":score,"future":{**score,"score":None}}),1)
            with db_session(db) as con:
                rows=con.execute("SELECT * FROM golden_day_observations ORDER BY observed_at").fetchall()
                self.assertEqual(len(rows),3)
                self.assertEqual(json.loads(rows[-1]["payload"]),{"score":[110,98]})
                self.assertEqual(json.loads(rows[0]["payload"])["region"],"us")
                self.assertNotIn("raw_secret",rows[0]["payload"])
                self.assertNotIn("delta",rows[0]["payload"])
                self.assertEqual(rows[0]["source"],"the-odds-api")

    def test_rejects_unusable_price_capture(self):
        now=datetime(2026,12,26,12,tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            db=str(Path(tmp)/"journal.db")
            self.assertEqual(save_capture(db,"epl","odds",now,{"future":{"market":None}}),0)
            self.assertEqual(save_capture(db,"epl","odds",now,{"bad":{"market":{"count":1}}}),0)
            with db_session(db) as con:
                self.assertEqual(con.execute("SELECT COUNT(*) AS n FROM golden_day_observations").fetchone()["n"],0)
