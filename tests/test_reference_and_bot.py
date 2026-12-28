import json
import os
from datetime import date,datetime,timedelta,timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from app.db import db_session
from golden_data import reference_history as ref
from golden_data import bot_training as bot
from werkzeug.test import Client
from werkzeug.wrappers import Response
from test_personal_access import PASSWORD,authorization

NOW=datetime(2026,12,28,1,tzinfo=timezone.utc)
ROOT=Path(__file__).resolve().parents[1]

def raw(rows):
    return json.dumps({"matches":rows}).encode()

def match(day="2026-09-08",score=None):
    return {"date":day,"team1":"A","team2":"B","score":score}

def batch(rows):
    return ref.build("openfootball-json","epl","2026-27",raw(rows),"https://example.invalid",{},NOW)

def records():
    start=date(2024,1,1)
    return [("wiki-nba","nba","nba",str(i),(start+timedelta(days=i//2)).isoformat(),
        ("A" if i%2 else "C"),("B" if i%2 else "D"),100+i%3,101)
        for i in range(1300)]

class ReferenceTests(unittest.TestCase):
    def test_only_completed_with_correct_half(self):
        manifest,rows=batch([match(score={"ft":[2,1],"ht":[1,0]}),match("2026-12-29",{"ft":[4,0]}),match("2026-09-30")])
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0][7:11],(2,1,1,0))
        self.assertEqual(manifest[5],ref.CC0)

    def test_bogota_window(self):
        self.assertEqual(ref.today_local(NOW),date(2026,12,27))
        self.assertEqual(ref.cutoff(ref.today_local(NOW)),date(2021,12,27))

    def test_conflicting_fixture_rejected(self):
        with self.assertRaises(ValueError):
            batch([match(score={"ft":[1,0]}),match(score={"ft":[0,1]})])
        with self.assertRaises(ValueError):
            batch([match(score={"ft":[1,0],"ht":[2,0]})])

    def test_idempotent_save_preserves_provenance(self):
        manifest,rows=batch([match(score={"ft":[2,1],"ht":[1,0]})])
        with tempfile.TemporaryDirectory() as td:
            target=str(Path(td)/"refs.db")
            with db_session(target) as db:
                for stmt in (ROOT/"scripts/provision_reference_history.sql").read_text().split(";"):
                    if stmt.strip(): db.execute(stmt)
            for _ in range(2): ref.save(target,manifest,rows)
            with db_session(target) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) n FROM golden_reference_finals").fetchone()["n"],1)
                self.assertEqual(db.execute("SELECT COUNT(*) n FROM golden_reference_imports").fetchone()["n"],1)
                self.assertEqual(db.execute("SELECT checksum FROM golden_reference_finals").fetchone()["checksum"],manifest[3])

class BotTests(unittest.TestCase):
    def test_split_and_frozen_model(self):
        r=records()
        report=bot.train(r,NOW)["scopes"][0]
        self.assertEqual(report["status"],"evaluated")
        self.assertGreaterEqual(report["validation_samples"],200)
        self.assertLess(report["fitted_until"],report["validation_from"])
        modified=[(*row[:-2],row[-1],row[-2]) if row[4]>=report["validation_from"] else row for row in r]
        after=bot.train(modified,NOW)["scopes"][0]
        self.assertEqual(report["model"]["coefficients"],after["model"]["coefficients"])
        self.assertEqual(report["model"]["baseline"],after["model"]["baseline"])
        self.assertEqual(report["training_samples"],after["training_samples"])
        self.assertNotEqual(report["metrics"]["brier"],after["metrics"]["brier"])

    def test_deterministic_and_conflicts(self):
        r=records()
        a=bot.train(r,NOW)
        b=bot.train(list(reversed(r))+[r[0]],NOW)
        self.assertEqual(a,b)
        with self.assertRaises(ValueError):
            bot.train(r+[(*r[0][:-2],130,100)],NOW)

    def test_read_report_never_returns_model_state(self):
        with tempfile.TemporaryDirectory() as td:
            target=str(Path(td)/"model.db")
            with db_session(target) as db:
                db.execute("CREATE TABLE model_cache(name TEXT PRIMARY KEY, updated TEXT NOT NULL, data TEXT NOT NULL)")
            bot.save_report(target,bot.train(records(),NOW))
            result=bot.read_report(target)
            self.assertNotIn("model",result["scopes"][0])
            self.assertEqual(result["games"],1300)

    def test_private_portal(self):
        import runpy
        with patch.dict(os.environ,{"GOLDEN_PERSONAL_MODE":"1","APP_PASSWORD":PASSWORD,
                                   "GOLDEN_DAY_DATABASE_URL":"postgresql://test.invalid/test"}):
            client=Client(runpy.run_path(str(ROOT/"run.py"))["app"],Response)
            for url in ("/signals/training/","/signals/training.js","/signals/training/status"):
                self.assertEqual(client.get(url).status_code,401)
            headers={"Authorization":authorization()}
            response=client.get("/signals/training/",headers=headers)
            self.assertEqual(response.status_code,200)
            response.close()
            with patch("golden_data.bot_training.read_report",return_value={"status":"experimental","scopes":[]}):
                response=client.get("/signals/training/status",headers=headers)
                self.assertEqual(response.status_code,200)
                self.assertIn("no-store",response.headers["Cache-Control"])
        with patch.dict(os.environ,{"GOLDEN_PERSONAL_MODE":"0"}):
            client=Client(runpy.run_path(str(ROOT/"run.py"))["app"],Response)
            self.assertEqual(client.get("/signals/training/").status_code,404)
