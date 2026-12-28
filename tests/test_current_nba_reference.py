import json
import tempfile
import unittest
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

from app.db import db_session
from golden_data import reference_history as ref

NOW = datetime(2026,12,28,23,tzinfo=timezone.utc)
ROOT = Path(__file__).resolve().parents[1]

class CurrentNbaTests(unittest.TestCase):
    def snapshot(self):
        return json.loads((ROOT/"golden_data/nba-current-2027.json").read_text())

    def test_reviewed_snapshot_and_provenance(self):
        source = self.snapshot()
        self.assertEqual(sum(len(log["rows"]) for log in source["logs"].values()),949)
        matches, excluded = ref.current_nba_matches(source)
        self.assertEqual((len(matches),excluded),(461,16))
        self.assertEqual((min(m["date"] for m in matches),max(m["date"] for m in matches)),
                         ("2026-10-20","2026-12-27"))
        for m in matches:
            home,away = m["team1"],m["team2"]
            x,y = m["score"]
            self.assertIn([m["date"],away,x,y,False],source["logs"][home]["rows"])
            self.assertIn([m["date"],home,y,x,True],source["logs"][away]["rows"])
        manifest, rows = ref.current_nba_batch(NOW)
        self.assertEqual(manifest[:3],("wiki-nba","nba","2026-27"))
        self.assertEqual(manifest[5],ref.CCBYSA)
        self.assertEqual(len(json.loads(manifest[7])),30)
        self.assertEqual(len(rows),len(set(r[4:7] for r in rows)))
        self.assertEqual(len(rows),461)
        self.assertFalse(any(r[4]=="2026-12-11" and set(r[5:7])=={"Boston Celtics","San Antonio Spurs"} for r in rows))
        self.assertFalse(any(r[4]=="2026-11-28" and set(r[5:7])=={"Brooklyn Nets","Charlotte Hornets"} for r in rows))

    def test_fail_closed_for_invalid_or_partial_logs(self):
        for change in (
            lambda s:s.pop("license"),
            lambda s:s["revisions"].pop("Atlanta Hawks"),
            lambda s:s["logs"]["Atlanta Hawks"]["rows"].pop(),
            lambda s:s["logs"]["Atlanta Hawks"]["rows"].__setitem__(0,s["logs"]["Atlanta Hawks"]["rows"][1]),
            lambda s:s["logs"]["Atlanta Hawks"]["rows"][0].__setitem__(0,"2027-01-01"),
            lambda s:s["logs"]["Atlanta Hawks"]["rows"][0].__setitem__(4,"yes"),
        ):
            bad = self.snapshot()
            change(bad)
            with self.assertRaises(ValueError):
                ref.current_nba_matches(bad)

    def test_idempotent_insert_and_reject_changed_or_missing_final(self):
        manifest, rows = ref.current_nba_batch(NOW)
        with tempfile.TemporaryDirectory() as td:
            target = str(Path(td)/"ref.db")
            with db_session(target) as db:
                for stmt in (ROOT/"scripts/provision_reference_history.sql").read_text().split(";"):
                    if stmt.strip(): db.execute(stmt)
            self.assertEqual(ref.save(target,manifest,rows),461)
            self.assertEqual(ref.save(target,manifest,rows),461)
            matches, _ = ref.current_nba_matches(self.snapshot())
            revisions = json.loads(manifest[7])
            for incoming in (matches[1:],deepcopy(matches)):
                if len(incoming)==len(matches):
                    incoming[0]["score"][0]+=1
                m,r=ref.build("wiki-nba","nba","2026-27",ref.compact(incoming).encode(),manifest[4],revisions,NOW)
                with self.assertRaises(ValueError):
                    ref.save(target,m,r)
            with db_session(target) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) n FROM golden_reference_finals").fetchone()["n"],461)
                self.assertEqual(db.execute("SELECT COUNT(*) n FROM golden_reference_imports").fetchone()["n"],1)
                self.assertEqual(db.execute("SELECT COUNT(*) n FROM golden_reference_finals WHERE checksum=?",(manifest[3],)).fetchone()["n"],461)

if __name__=="__main__":
    unittest.main()
