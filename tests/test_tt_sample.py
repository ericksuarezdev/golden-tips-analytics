from datetime import date
from pathlib import Path
import tempfile
import unittest

from app.db import db_session
from golden_data import tt_sample as tt


class TTTests(unittest.TestCase):
    def test_partial_and_repeated(self):
        today = date(2027,1,1)
        row = dict(match_id="a"*12,player_a="c"*12,player_b="d"*12,
                   league="Test",date="2026-10-01",winner="B",sets_a=2,sets_b=3,
                   elo_a_pre="1500",elo_b_pre="1510",p_model="0.48")
        self.assertFalse(list(tt.validate([row,dict(row,match_id="e"*12)],today)))
        self.assertFalse(list(tt.validate([dict(row,sets_a=0,sets_b=1)],today)))
        with self.assertRaises(ValueError):
            list(tt.validate([dict(row,winner="A")],today))
        with self.assertRaises(ValueError):
            list(tt.parse(b"other",today))
        with tempfile.TemporaryDirectory() as tmp:
            target=str(Path(tmp)/"test.db")
            with db_session(target) as db:
                db.execute((Path(__file__).parents[1]/"scripts/provision_tt_sample.sql").read_text())
                db.execute("INSERT INTO golden_tt_sample VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                           (*next(tt.validate([row],today)),today.isoformat()))
            self.assertEqual(tt.summary(target,today)[0]["fifth"],1)
            self.assertFalse(tt.summary(target,date(2029,1,1)))
