import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import create_app
from app.db import db_session
from golden_data.bootstrap import seed
from golden_data.import_json import import_file


class ArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        cls.target = str(cls.root / "archive.db")
        env = patch.dict(os.environ, GOLDEN_DATA_PRODUCTION_DB=cls.target,
                         GOLDEN_DATA_LAB_DB=str(cls.root / "lab.db"),
                         APP_PASSWORD="test-password-only", AUTO_SYNC="0")
        env.start()
        cls.addClassCleanup(env.stop)
        seed(cls.target)
        cls.client = create_app(dict(
            TESTING=True, COMMERCIAL_ENABLED=True, PUBLIC_REAL_DATA=False, PUBLIC_ARCHIVE=True,
            DATABASE_TARGET=str(cls.root / "app.db"),
            DEMO_TARGET=str(cls.root / "demo.db"))).test_client()
        cls.auth = ("admin", "test-password-only")

    def get(self, url):
        return self.client.get("/api/golden-data/" + url, auth=self.auth)

    def test_access(self):
        path = "/api/golden-data/seasons"
        self.assertEqual(self.client.get(path).status_code, 401)
        self.assertEqual(self.client.get(path, auth=("reader", self.auth[1])).status_code, 401)
        self.assertEqual(self.client.get(path, auth=self.auth, headers={"X-Data-Mode":"demo"}).status_code, 403)
        self.assertIn(b"seasons.js", self.client.get("/api/", auth=self.auth).data)

    def test_archive_does_not_unlock_provider_data(self):
        c = self.client.application.test_client()
        c.get("/registro")
        with c.session_transaction() as sess:
            token = sess["csrf"]
        res = c.post("/registro", data=dict(username="archiveuser", password="test-only-private",
                                            consent="yes", _csrf=token))
        self.assertEqual(res.status_code, 302)
        headers = {"X-Data-Mode": "archive"}
        self.assertEqual(c.get("/api/golden-data/seasons", headers=headers).status_code, 200)
        for path in ("golden-data/players", "analytics/overview", "v4/backup/download"):
            self.assertEqual(c.get("/api/" + path, headers=headers).status_code, 403)

    def test_coverage_and_validation(self):
        seed(self.target)
        from datetime import datetime
        from zoneinfo import ZoneInfo
        from golden_data.history_window import nba_seasons, history_start
        payload=self.get("seasons").json
        today=datetime.now(ZoneInfo("America/Bogota")).date()
        self.assertEqual(payload["nba_window"],{"start":history_start(today,"nba").isoformat(),"seasons":nba_seasons(today)})
        groups = payload["seasons"]
        self.assertEqual(len(groups), 36)
        self.assertEqual(sum(r["total"] for r in groups), 17711)
        data = self.get("season?league=epl&season=2024-25").json
        finals = [m for m in data["matches"] if m["status"] == "finished"]
        self.assertEqual(sum(t["played"] for t in data["teams"]), 2 * len(finals))
        self.assertEqual(data["model"]["status"], "evaluated")
        self.assertGreaterEqual(data["model"]["test"], 10)
        self.assertEqual(self.get("season?league=nba&season=2020-21").status_code, 404)

    def test_playoffs(self):
        for season, count in (("2021-22",87), ("2022-23",84), ("2023-24",82), ("2024-25",84), ("2025-26",85)):
            data = self.get("season?league=nba-playoffs&season="+season).json
            self.assertEqual(len(data["matches"]), count)
            self.assertEqual(len(data["teams"]), 16)
            self.assertEqual(sum(t["points"] for t in data["teams"]), count)
            self.assertIn("CC BY-SA 4.0", data["credit"])
            self.assertIn("oldid=", data["credit"])
            self.assertTrue(data["players"])
            self.assertTrue(all(len(p)==9 for p in data["players"]))

    def test_regular_seasons(self):
        for year, count in enumerate((1202,1206,1221,1228,1214),2021):
            season = f"{year}-{(year+1)%100}"
            data = self.get("season?league=nba&season="+season).json
            self.assertEqual(len(data["matches"]),count)
            self.assertEqual(len(data["teams"]),30)
            self.assertEqual(len(data["revisions"]),30)
            self.assertTrue(all(t["played"]<=82 for t in data["teams"]))
            self.assertEqual(sum(t["points"] for t in data["teams"]),count)
            self.assertTrue(data["players"])
            self.assertTrue(all(len(p)==9 and 0<p[-1]<=82 for p in data["players"]))
            self.assertIn("CC BY-SA",data["credit"])

    def test_player_coverage(self):
        nba = self.get("season?league=nba&season=2014-15").json
        self.assertEqual(len(nba["players"]), 575)
        self.assertEqual(sum(t["points"] for t in nba["teams"]), 1230)
        self.assertIn("CC BY 4.0", nba["credit"])
        epl = self.get("season?league=epl&season=2025-26").json
        self.assertEqual(len(epl["players"]), 283)
        self.assertTrue(all(p[2] >= p[3] for p in epl["players"]))

    def test_revocation_survives_restart(self):
        with db_session(self.target) as con:
            con.execute("UPDATE gd_sources SET approved=0")
        try:
            seed(self.target)
            self.assertEqual(self.get("seasons").json["seasons"], [])
            self.assertEqual(self.get("season?league=epl&season=2024-25").status_code, 404)
        finally:
            with db_session(self.target) as con:
                con.execute("UPDATE gd_sources SET approved=1")

    def test_reschedule_and_rollback(self):
        from golden_data.approved_sources import register_openfootball
        target = str(self.root / "schedule.db")
        register_openfootball(target)
        path = self.root / "test.json"
        def refresh(day):
            path.write_text(json.dumps([dict(team1="A",team2="B",date=day)]))
            import_file(target,path,"openfootball-json","epl","test",refresh=True)
        refresh("2099-01-01")
        refresh("2099-01-02")
        with self.assertRaises(ValueError):
            refresh("bad")
        with db_session(target) as con:
            rows = con.execute("SELECT match_date FROM gd_matches WHERE status='scheduled'").fetchall()
            self.assertEqual([r["match_date"] for r in rows], ["2099-01-02"])
