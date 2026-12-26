"""Exercise the real gzip CLI on a fresh, disposable GitHub Actions database."""
import gzip
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

from golden_data.matchday import refresh, reserve


@unittest.skipUnless(os.getenv("GITHUB_ACTIONS") == "true" and os.getenv("GTA_TEST_POSTGRES_URL"),
                     "Requires the local CI PostgreSQL service")
class JornadaCommand(unittest.TestCase):
    def test_restore_and_reopen(self):
        source = os.environ["GTA_TEST_POSTGRES_URL"]
        params = conninfo_to_dict(source)
        self.assertEqual((params.get("host"), params.get("dbname")), ("127.0.0.1", "gta_ci"))
        name = "jornada_test_" + uuid4().hex
        url = urlsplit(source)._replace(path="/" + name).geturl()
        self.assertEqual(conninfo_to_dict(url), dict(params, dbname=name))
        with psycopg.connect(source, autocommit=True) as admin:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
            try:
                with tempfile.TemporaryDirectory() as tmp:
                    self.exercise(url, Path(tmp) / "synthetic.json.gz")
            finally:
                admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))

    def exercise(self, url, path):
        now = datetime(2026, 12, 26, 16, tzinfo=timezone.utc)
        tables = {
            "quota_usage": [{"period": "odds-2026-12", "used": 450}],
            "model_cache": [{"name": "golden-day-v1-epl-odds",
                             "updated": now.isoformat(), "data": '{"synthetic": {}}'},
                            {"name": "unrelated"}],
            "events": [{"id": 42}],
        }

        def run(*args):
            with gzip.open(path, "wt", encoding="utf-8") as stream:
                json.dump({"version": 4, "tables": tables}, stream)
            return subprocess.run(
                [sys.executable, "-m", "golden_data.recover_jornada", str(path), *args],
                env=dict(os.environ, GOLDEN_RESTORE_URL=url, DATABASE_URL=""),
                capture_output=True, timeout=25,
            )

        def public_tables():
            with psycopg.connect(url) as db:
                return {r[0] for r in db.execute(
                    "SELECT tablename FROM pg_tables WHERE schemaname='public'")}

        self.assertEqual(run().returncode, 0)
        self.assertEqual(public_tables(), set())
        # Duplicate key fails after table creation and quota insertion.
        tables["model_cache"].append(tables["model_cache"][0])
        self.assertNotEqual(run("--apply").returncode, 0)
        self.assertEqual(public_tables(), set())
        tables["model_cache"].pop()
        self.assertEqual(run("--apply").returncode, 0)
        self.assertEqual(public_tables(), {"quota_usage", "model_cache"})
        tables["quota_usage"][0]["used"] = 0
        self.assertNotEqual(run("--apply").returncode, 0)
        with patch("golden_data.matchday.requests.get") as http:
            self.assertEqual(refresh(url, "synthetic", "epl", "odds", now),
                             (now, {"synthetic": {}}))
            http.assert_not_called()
        # The exhausted monthly budget must roll back all earlier increments.
        self.assertFalse(reserve(url, "nba", "scores", now))
        with psycopg.connect(url) as db:
            self.assertEqual(db.execute("SELECT period, used FROM quota_usage").fetchall(),
                             [("odds-2026-12", 450)])
            self.assertEqual(db.execute("SELECT name FROM model_cache").fetchall(),
                             [("golden-day-v1-epl-odds",)])
