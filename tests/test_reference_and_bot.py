import json
from copy import deepcopy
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
    start=date(2025,7,1)
    return [("wiki-nba","nba","nba",str(i),(start+timedelta(days=i//3)).isoformat(),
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
            result=bot.read_report(target,now=NOW)
            self.assertNotIn("model",result["scopes"][0])
            self.assertEqual(result["games"],1300)

    def test_projection_allowlists_model_and_nested_fields(self):
        raw=bot.train(records(),NOW)
        raw["private_extra"]="not returned"
        raw["scopes"][0]["private_extra"]="not returned"
        raw["scopes"][0]["metrics"]["private_extra"]="not returned"
        raw["scopes"][0]["metrics"]["calibration"][0]["private_extra"]="not returned"
        result=bot.project_report(raw,NOW+timedelta(days=3),updated=raw["trained_at"])
        self.assertTrue(result["report_age_warning"])
        self.assertEqual(result["report_age_hours"],72)
        self.assertEqual(result["games"],1300)
        self.assertNotIn("model",result["scopes"][0])
        self.assertNotIn("private_extra",json.dumps(result))
        self.assertEqual(result["scopes"][0]["coverage_age_days"],
                         (ref.today_local(NOW+timedelta(days=3))-date.fromisoformat(raw["scopes"][0]["last_day"])).days)

    def test_projection_rejects_inconsistent_metrics_and_samples(self):
        raw=bot.train(records(),NOW)
        for change in (
            lambda x:x.update(games=x["games"]+1),
            lambda x:x["scopes"][0].update(status="insufficient"),
            lambda x:x["scopes"][0]["metrics"].update(brier=float("nan")),
            lambda x:x["scopes"][0]["metrics"].update(brier_improvement=.99),
            lambda x:x["scopes"][0]["metrics"]["calibration"][0].update(n=1),
            lambda x:x["scopes"][0]["metrics"]["calibration"][0].update(frequency=0.000001),
            lambda x:x["scopes"][0].update(validation_from=x["scopes"][0]["fitted_until"]),
            lambda x:x["scopes"][0].update(source="unreviewed"),
            lambda x:x["scopes"].append(deepcopy(x["scopes"][0])),
        ):
            bad=deepcopy(raw);change(bad)
            with self.assertRaises(ValueError):bot.project_report(bad,NOW)
        with self.assertRaises(ValueError):bot.project_report(raw,NOW-timedelta(seconds=1))
        with self.assertRaises(ValueError):bot.project_report(raw,NOW,updated=(NOW-timedelta(seconds=1)).isoformat())

    def test_calibration_diagnostics_from_existing_aggregate(self):
        raw=bot.measure([(0.1,0.5,0),(0.1,0.5,1),(0.6,0.5,1),(0.9,0.5,1)])
        metrics=bot._project_metrics(raw,4)
        self.assertEqual(len(metrics["calibration"]),3)
        self.assertAlmostEqual(metrics["calibration_error"],.325)
        self.assertAlmostEqual(metrics["calibration_bias"],-.325)
        self.assertAlmostEqual(metrics["brier_skill"],(raw["baseline_brier"]-raw["brier"])/raw["baseline_brier"])
        self.assertAlmostEqual(metrics["calibration"][0]["gap"],-.4)
        self.assertNotIn("calibration_error",raw)
        perfect=bot._project_metrics(bot.measure([(1.,1.,1)]),1)
        self.assertEqual(perfect["calibration_error"],0.)
        self.assertIsNone(perfect["brier_skill"])

    def test_projection_keeps_insufficient_scope_without_claiming_evaluation(self):
        raw=bot.train(records()[:8],NOW)
        result=bot.project_report(raw,NOW)
        self.assertEqual(result["scopes"][0]["status"],"insufficient")
        self.assertIsNone(result["scopes"][0]["metrics"])
        self.assertIsNone(result["scopes"][0]["coverage_age_days"])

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
