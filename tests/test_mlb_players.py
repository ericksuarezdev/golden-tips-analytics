import csv, io, json, tempfile, unittest, zipfile
from datetime import datetime, timezone
from pathlib import Path
from app.db import db_session
from golden_data import open_history
from golden_data import mlb_players as m
from scripts.probe_retrosheet_csv import IDENTITY,METRICS

NOW=datetime(2026,12,29,tzinfo=timezone.utc)
STORED={"20260401-BOS-0":("BOS","NYA",3,2,"2026-04-01")}

def raw():
    blob=io.BytesIO()
    with zipfile.ZipFile(blob,"w") as z:
        z.writestr("gameinfo.csv","gid,visteam,hometeam,date,number,gametype,vruns,hruns\nBOS202604010,NYA,BOS,20260401,0,regular,2,3\n")
        z.writestr("allplayers.csv","id,team,first,last,season\nexample01,BOS,Example,Player,2026\n")
        for role,metrics in METRICS.items():
            buf=io.StringIO()
            w=csv.DictWriter(buf,fieldnames=IDENTITY+metrics)
            w.writeheader()
            row=dict(zip(IDENTITY,["BOS202604010","example01","BOS","value","2026-04-01","regular","NYA"]))
            row.update({key:"0" for key in metrics})
            row[metrics[0]]=""
            w.writerow(row);w.writerow(dict(row,stattype="official"))
            z.writestr(role+".csv",buf.getvalue())
    return blob.getvalue()

class MLBPlayerTests(unittest.TestCase):
    def test_exact_game_match_and_merge_two_roles(self):
        rows=m.parse(raw(),2026,NOW.date(),STORED)
        self.assertEqual(len(rows),1)
        row=next(iter(rows.values()))
        self.assertEqual(row["name"],"Example Player")
        self.assertEqual(row["metrics"]["b_h"],0)
        self.assertEqual(row["metrics"]["p_k"],0)
        self.assertNotIn("b_pa",row["metrics"])
        with self.assertRaises(ValueError):
            m.parse(raw(),2026,NOW.date(),{"20260401-BOS-0":("BOS","NYA",99,2,"2026-04-01")})
    def test_sqlite_persistence_and_idempotence(self):
        with tempfile.TemporaryDirectory() as d:
            target=str(Path(d)/"mlb.db")
            open_history.init_local(target);m.init_local(target)
            with db_session(target) as db:
                db.execute("INSERT INTO golden_open_games VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                    ("retrosheet","20260401-BOS-0","mlb",2026,"2026-04-01","REG","BOS","NYA",3,2,"{}",NOW.isoformat()))
            self.assertEqual(m.import_year(target,2026,NOW,lambda _year:raw()),1)
            self.assertEqual(m.import_year(target,2026,NOW,lambda _year:raw()),0)
            self.assertEqual(m.coverage(target,NOW.date())[2026]["player_games"],1)
            with db_session(target) as db:
                row=db.execute("SELECT metrics FROM golden_mlb_player_games").fetchone()
                self.assertEqual(json.loads(row["metrics"])["p_k"],0)
