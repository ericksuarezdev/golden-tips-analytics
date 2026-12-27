import os
import unittest
from unittest.mock import patch
from werkzeug.test import Client
from run import app
from golden_data.cup_data import baseline, parse_text, validate
from golden_data.cups import additions, summary


class Cups(unittest.TestCase):
    def test_coverage_and_filters(self):
        data = baseline()
        self.assertEqual(sum(map(len, data.values())), 1443)
        client = Client(app)
        with patch.dict(os.environ, RENDER="false"):
            for key, rows in data.items():
                page = client.get("/copas/", query_string={"edicion":key})
                self.assertEqual(page.status_code, 200)
                self.assertEqual(page.data.count(b'class="game"'), len(rows))
                self.assertIn("form-action 'self'", page.headers["Content-Security-Policy"])
                self.assertIn(b"OpenFootball", page.data)
                self.assertEqual(b"Cobertura parcial" in page.data, key in {"lib2026", "sud2025"})
            page = client.get("/copas/?edicion=mundial&equipo=Spain")
            self.assertEqual(page.data.count(b'class="game"'), sum("Spain" in r[1:3] for r in data["mundial"]))
            self.assertEqual(client.get("/copas/?edicion=bad").status_code,404)
            self.assertEqual(client.get("/copas/?equipo=bad").status_code,404)
            self.assertEqual(client.post("/copas/").status_code,405)

    def test_ninety_minutes(self):
        rows = list(parse_text("  Sat May 30 2026\n    18:00  A (FRA) v B (ENG) 4-3 pen. 1-1 a.e.t. (1-1, 0-1)"))
        self.assertEqual(rows[0][3:5], [1,1])
        self.assertEqual(baseline()["mundial"][0][3:5], [0,0])
        self.assertEqual(summary(rows + [["2026-05-01","B","C",3,0,True]]),summary(rows))

    def test_preserve_results(self):
        old=baseline()["lib2026"]
        self.assertFalse(additions(old,old))
        extra=["2026-08-01","A","B",1,2,False]
        self.assertEqual(additions(old,old+[extra]),[tuple(extra)])
        with self.assertRaises(ValueError):
            additions(old,old[1:])
        with self.assertRaises(ValueError):
            validate("lib2026",old+[old[0]])
        with self.assertRaises(ValueError):
            validate("lib2026",old+[["2099-01-01","A","B",1,2,False]])

    def test_fallback(self):
        with patch.dict(os.environ, RENDER="true", GOLDEN_DAY_DATABASE_URL="test"), \
                patch("golden_data.cups.connect",side_effect=RuntimeError("private-error")):
            page=Client(app).get("/copas/")
            self.assertNotIn(b"private-error",page.data)
            self.assertIn(b"Archivo local",page.data)
            self.assertEqual(page.data.count(b'class="game"'),126)
