"""Regression tests for the private, attributed matchday bridge."""
import os
import sqlite3
import subprocess
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from flask import Flask

from golden_data.matchday_reference import read_references, reference_finals


class ReferenceHistoryTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = str(Path(self.temp.name) / "reference.db")
        with sqlite3.connect(self.db) as con:
            con.executescript("""
                CREATE TABLE golden_reference_finals (
                  source TEXT, competition TEXT, sport TEXT, season TEXT,
                  game_date TEXT, home_team TEXT, away_team TEXT,
                  home_score INTEGER, away_score INTEGER, checksum TEXT);
                CREATE TABLE golden_reference_imports (
                  source TEXT, competition TEXT, season TEXT, checksum TEXT,
                  attribution TEXT, source_url TEXT, license_url TEXT);
            """)
        self.today = date(2026, 12, 30)

    def game(self, day, season, home="Boston Celtics", away="Chicago Bulls",
             scores=(111, 98), source="wiki-nba", league="nba", sport="nba",
             checksum="ok", attributed=True):
        with sqlite3.connect(self.db) as con:
            con.execute("INSERT INTO golden_reference_finals VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (source, league, sport, season, day, home, away, *scores, checksum))
            license_url = ("https://creativecommons.org/licenses/by-sa/4.0/" if sport == "nba"
                           else "https://creativecommons.org/publicdomain/zero/1.0/")
            if attributed and not con.execute(
                "SELECT 1 FROM golden_reference_imports WHERE source=? AND competition=? AND season=? AND checksum=?",
                (source, league, season, checksum)).fetchone():
                con.execute("INSERT INTO golden_reference_imports VALUES (?,?,?,?,?,?,?)",
                            (source, league, season, checksum, "Reviewed source",
                             "https://example.org/score-archive", license_url))

    def test_nba_cutoff_attribution_source_and_fixture_date(self):
        self.game("2026-12-27", "2026-27")
        self.game("2025-12-27", "2025-26")
        self.game("2024-12-27", "2024-25")
        self.game("2024-06-30", "2023-24")
        self.game("2026-12-30", "2026-27")
        self.game("2026-12-28", "2026-27", checksum="missing", attributed=False)
        self.game("2026-12-29", "2026-27", source="unapproved")
        self.game("2026-12-25", "2026-27", league="nba-playoffs")
        self.game("2026-12-26", "2026-27", scores=(100, 100))
        result = read_references(self.db, "nba", self.today, self.today)
        self.assertEqual([g["day"] for g in result["matches"]],
                         ["2026-12-27", "2025-12-27", "2024-12-27"])
        self.assertEqual(result["window"]["seasons"], ["2026-27", "2025-26", "2024-25"])
        self.assertIn("Reviewed source", result["credits"][0])
        self.assertEqual(result["status"], "available")

    def test_football_window_and_zero(self):
        self.game("2021-12-29", "2021-22", source="openfootball-json", league="epl", sport="football", scores=(0, 0))
        self.game("2021-12-30", "2021-22", source="openfootball-json", league="epl", sport="football", scores=(0, 0))
        self.game("2026-12-31", "2026-27", source="openfootball-json", league="epl", sport="football", scores=(1, 0))
        result = read_references(self.db, "epl", date(2027, 1, 1), self.today)
        self.assertEqual([(g["day"], g["hg"], g["ag"]) for g in result["matches"]],
                         [("2021-12-30", 0, 0)])
        self.assertEqual(read_references(self.db, "laliga", self.today, self.today)["status"], "empty")

    def test_route_is_private_and_rejects_invalid_input(self):
        app=Flask(__name__)
        app.add_url_rule("/references", view_func=reference_finals)
        with patch.dict(os.environ, {"GOLDEN_PERSONAL_MODE":"0","RENDER":"false"}):
            self.assertEqual(app.test_client().get("/references?league=nba&before=2026-12-30").status_code,404)
        with patch.dict(os.environ, {"GOLDEN_PERSONAL_MODE":"1","RENDER":"false",
                                    "GOLDEN_DAY_DATABASE_URL":"","DATABASE_URL":""}):
            self.assertEqual(app.test_client().get("/references?league=other&before=2026-12-30").status_code,400)
            self.assertEqual(app.test_client().get("/references?league=nba&before=20261230").status_code,400)
            self.assertEqual(app.test_client().get("/references?league=nba&before=2026-12-30").status_code,503)


class ReferenceReconciliationTest(unittest.TestCase):
    def test_exact_duplicates_conflicts_dates_and_aliases(self):
        script = (Path(__file__).resolve().parents[1] / "public" / "matchday.js").read_text()
        alias = script[script.index("  const aliases ="):script.index("  function node(parent")]
        helper = script[script.index("  function reconcileGames"):script.index("  async function history")]
        assertion = r"""
const assert=require("node:assert/strict");
const row=(day,home,away,hg,ag)=>({day,home,away,hg,ag,status:"finished"});
const e=(m,reference=false)=>({match:m,year:"2026-27",reference});
const data=reconcileGames([
 e(row("2026-12-27","LA Clippers","Chicago Bulls",100,98)),
 e(row("2026-12-27","Los Angeles Clippers","Chicago Bulls",100,98),true),
 e(row("2026-12-25","Boston Celtics","Chicago Bulls",105,99)),
 e(row("2026-12-25","Boston Celtics","Chicago Bulls",104,99),true),
 e(row("2026-12-25","Boston Celtics","Chicago Bulls",105,99)),
 e(row("2026-12-24","Boston Celtics","New York Knicks",101,100)),
 e(row("2026-12-24","New York Knicks","Boston Celtics",100,101),true),
 e(row("2026-12-30","Boston Celtics","Chicago Bulls",101,99),true),
 e(row("2024-06-30","Boston Celtics","Chicago Bulls",101,99),true)
],true,"2026-12-30","2024-07-01");
assert.equal(data.games.length,1);
assert.equal(data.referenceCount,1);
assert.equal(data.games[0].h,"los angeles clippers");
assert.equal(data.conflicts,2);
"""
        subprocess.run(["node", "-e", alias + "\n" + helper + "\n" + assertion], check=True)


if __name__ == "__main__":
    unittest.main()
