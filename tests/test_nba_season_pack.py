import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from app.db import db_session
from golden_data import nba_season_pack as p
class SeasonPackTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.target=str(Path(self.tmp.name)/"sample.db")
        with db_session(self.target) as db:
            db.execute("CREATE TABLE model_cache(name TEXT PRIMARY KEY,updated TEXT NOT NULL,data TEXT NOT NULL)")
    def test_manifest_and_partial_chunks(self):
        self.assertEqual(p.summary(self.target),{"state":"not-recorded"})
        key=p.PREFIX+"-players-00"
        row=dict(player="Jóse Example",team="Team A",position="G",games=20,minutes=400,ppg=10,rpg=4,apg=3,mpg=20,tpm=12,tpa=38,stl=8,blk=2,oreb=10,dreb=70,fgm=80,fga=150)
        blob=p.canonical([row])
        manifest=dict(archive_sha256=p.SHA256,counts=p.COUNTS,source=p.SOURCE,parts={key:hashlib.md5(blob.encode(),usedforsecurity=False).hexdigest()})
        with db_session(self.target) as db:
            db.execute("INSERT INTO model_cache VALUES (?,?,?)",(p.PREFIX+"-manifest","2027-01-01",p.canonical(manifest)))
        with self.assertRaises(ValueError): p.summary(self.target)
        with db_session(self.target) as db:
            db.execute("INSERT INTO model_cache VALUES (?,?,?)",(key,"2027-01-01",blob))
        self.assertEqual(p.summary(self.target)["state"],"available")
        self.assertEqual(p.lookup(self.target,"jose team",manifest)[0]["player"],"Jóse Example")
        self.assertEqual(p.lookup(self.target,"different",manifest),[])
        self.assertEqual(p.lookup(self.target,"j",manifest),[])
        with db_session(self.target) as db: db.execute("UPDATE model_cache SET data=? WHERE name=?",("[]",key))
        with self.assertRaises(ValueError): p.lookup(self.target,"jose",manifest)
    def test_no_wrong_season_tied_game_or_unreviewed_zip(self):
        row=dict(league="nba",season="2026",date="2025-10-21",stage="regular",home_team="A",away_team="B",home_score="100",away_score="99",periods="4")
        self.assertEqual(p.normalize("games",row)["score"],[100,99])
        with self.assertRaises(ValueError): p.normalize("games",dict(row,away_score="100"))
        with self.assertRaises(ValueError): p.normalize("games",dict(row,season="2025"))
        path=Path(self.tmp.name)/"invalid.zip";path.write_bytes(b"bad")
        with self.assertRaises(ValueError): p.parse(path)
