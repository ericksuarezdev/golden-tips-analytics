import datetime as dt, json, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from intelligence.models import (
    poisson,
    simulate,
    ev,
    basketball,
    replay,
    metrics,
    point_in_time,
)
from intelligence.catalog import parse_txt
from intelligence.ingest import sync


class Methods(unittest.TestCase):
    def test_distribution(self):
        for rho in [0, -0.07]:
            p = poisson(1.4, 1.4, rho)
            self.assertAlmostEqual(sum(p), 1)
            self.assertAlmostEqual(p[0], p[2])
        self.assertGreater(poisson(1, 1, -0.07)[1], poisson(1, 1)[1])
        with self.assertRaises(ValueError):
            poisson(1, 1, 2)

    def test_mc(self):
        self.assertEqual(simulate([0.5, 0.5]), simulate([0.5, 0.5]))
        self.assertAlmostEqual(ev(0.5, 2), 0)
        with self.assertRaises(ValueError):
            ev(0.2, float("inf"))

    def test_metrics(self):
        self.assertEqual(metrics([([0.5, 0.5], 1)])["brier"], 0.5)
        self.assertEqual(metrics([([0, 1], 1)])["log_loss"], 0)

    def test_batch(self):
        rows = [(d, "X", "Y", 1, 0) for d in range(100)]
        self.assertFalse(replay(rows + [(99, "X", "Y", 0, 1)])[1])
        self.assertEqual(replay(rows + [(100, "X", "Y", 0, 1)])[1]["base"]["n"], 1)

    def test_nba(self):
        self.assertEqual(basketball(100, 90, 100, 48, 20, 36, 15, 5)["net"], 10)
        with self.assertRaises(ValueError):
            basketball(1, 2, 0, 48, 1, 2, 1, 1)
        self.assertEqual(
            len(
                replay([(i, "X", "Y", 101, 100) for i in range(135)], True)[0].forecast(
                    "X", "Y"
                )[0]["calibrated"]
            ),
            2,
        )

    def test_penalty(self):
        raw, n = parse_txt("Mon Jan 1\n A v B 4-2 pen. (1-1, 0-0)", 2024)
        self.assertEqual(n, 1)
        self.assertFalse(json.loads(raw)["matches"])



class Store(unittest.TestCase):
    def test_store(self):
        import psycopg
        from app import create_app

        dsn = os.getenv("DI_TEST_EMPTY")
        if not dsn and os.getenv("GITHUB_ACTIONS") == "true" and os.getenv("GTA_TEST_POSTGRES_URL"):
            from psycopg.conninfo import conninfo_to_dict, make_conninfo
            from uuid import uuid4
            service = os.environ["GTA_TEST_POSTGRES_URL"]
            params = conninfo_to_dict(service)
            self.assertEqual((params["host"], params["dbname"]), ("127.0.0.1", "gta_ci"))
            # The workflow discards this local service container at the end of the job.
            name = "di_test_" + uuid4().hex
            with psycopg.connect(service, autocommit=True) as admin:
                admin.execute(psycopg.sql.SQL("CREATE DATABASE {}").format(psycopg.sql.Identifier(name)))
            dsn = make_conninfo(service, dbname=name)
        if not dsn:
            self.skipTest("Needs disposable empty PostgreSQL")
        with psycopg.connect(dsn, autocommit=True) as db:
            self.assertIsNone(db.execute("SELECT to_regnamespace('di')").fetchone()[0])
            for _ in range(2):
                db.execute(Path("intelligence/schema.sql").read_text())
            day = dt.date(2024, 1, 1)
            rows = [
                dict(
                    date=str(day + dt.timedelta(days=i)),
                    team1="X",
                    team2="Y",
                    score=[1, 0],
                )
                for i in range(135)
            ]

            def load():
                return sync(
                    db,
                    "en.1",
                    2024,
                    json.dumps(dict(matches=rows)).encode(),
                    dt.date(2025, 1, 1),
                )

            self.assertEqual(load(), 135)
            self.assertEqual(load(), 0)
            rows[0]["score"] = [2, 1]
            self.assertEqual(load(), 1)
            rows[-1]["score"] = [-1, 0]
            self.assertIsNone(load())
            self.assertEqual(
                db.execute("select count(*) from di.results").fetchone()[0], 136
            )
            self.assertFalse(point_in_time(db, "en.1", dt.date(2025, 1, 1)))
            self.assertEqual(
                db.execute(
                    "select error from di.runs order by id desc limit 1"
                ).fetchone()[0],
                "ValueError",
            )
            from intelligence.daily import journal

            today = dt.datetime.now(dt.timezone.utc).date()
            tomorrow = today + dt.timedelta(days=1)
            recent = [
                dict(
                    date=str(today - dt.timedelta(days=i)),
                    team1="X",
                    team2="Y",
                    score=[1, 0],
                )
                for i in range(1, 136)
            ]
            year = (today - dt.timedelta(days=135)).year
            # Pick a season covering both history and the next fixture.
            if tomorrow.year > year + 1:
                year += 1
            self.assertEqual(
                sync(
                    db, "de.1", year, json.dumps(dict(matches=recent)).encode(), today
                ),
                135,
            )
            doc = dict(matches=[dict(date=str(tomorrow), team1="X", team2="Y")])
            self.assertEqual(journal(db, "de.1", year, doc, today, "fixture"), 3)
            self.assertEqual(journal(db, "de.1", year, doc, today, "fixture"), 0)
            doc["matches"][0]["score"] = [0, 1]
            self.assertEqual(
                sync(
                    db,
                    "de.1",
                    year,
                    json.dumps(doc).encode(),
                    tomorrow + dt.timedelta(days=1),
                ),
                1,
            )
            with tempfile.TemporaryDirectory() as tmp, patch.dict(
                os.environ, APP_PASSWORD="local-test-only"
            ):
                app = create_app(
                    dict(
                        TESTING=True,
                        DI_DSN=dsn,
                        DATABASE_TARGET=tmp + "/a.db",
                        DEMO_TARGET=tmp + "/b.db",
                    )
                )
                client = app.test_client()
                prefix = "/api/intelligence/v1/"
                self.assertEqual(client.get(prefix + "coverage").status_code, 401)

                def get(path, **kw):
                    return client.get(
                        prefix + path, auth=("admin", "local-test-only"), **kw
                    )

                self.assertEqual(get("coverage").status_code, 200)
                self.assertEqual(
                    get("coverage", headers={"X-Data-Mode": "demo"}).status_code, 403
                )
                teams = get("en.1/teams").json["items"]
                self.assertEqual(
                    get(
                        "en.1/forecast", query_string=dict(home=teams[0], away=teams[1])
                    ).status_code,
                    200,
                )
                self.assertEqual(get("nba/forecast?home=X&away=Y").status_code, 422)
                db.execute(
                    "update di.sources set allow_results=false where id='openfootball'"
                )
                self.assertIsNone(load())
                self.assertFalse(get("en.1/teams").json["items"])


class OpenData(unittest.TestCase):
    def test_rollover(self):
        data, _ = parse_txt(
            "Tue Sep 16 2025\n A v B 2-0\nTue Jan 20 2026\n A v C 1-0\nWed Jan 21\n B v C 1-1",
            2025,
        )
        self.assertEqual(json.loads(data)["matches"][-1]["date"], "2026-01-21")

    def test_copa_extra_time(self):
        data, n = parse_txt("Sun Jul 14\n Argentina 1-0 Colombia @ Miami", 2024, "copa")
        self.assertEqual(n, 1)

    def test_wikidata(self):
        teams = json.loads(Path("intelligence/nba.json").read_text())
        self.assertEqual(len(set(teams.values())), 30)
        self.assertTrue(all(k.startswith("Q") and k[1:].isdigit() for k in teams))

    def test_closed_provider(self):
        with self.assertRaises(ValueError):
            sync(None, "nba", 2026, b"{}", dt.date.today())

    def test_license_change(self):
        from intelligence.daily import snapshot

        with patch("subprocess.check_output", side_effect=[b"abc", b"changed"]):
            with self.assertRaises(PermissionError):
                snapshot(Path("."), False)
