import os
import unittest
from uuid import uuid4
import psycopg
from psycopg import sql
from golden_data.recover_jornada import restore,extract


def fixture():
    return {"version":4,"tables":{
        "quota_usage":[{"period":"journey-2026-12","used":9}],
        "model_cache":[{"name":"golden-day-v1-epl-odds","updated":"2026-12-26T10:01:00Z","data":"{}"},
                       {"name":"private-test"}],
        "events":[{"id":1}]}}


class Recovery(unittest.TestCase):
    def test_rejects_old_or_invalid(self):
        for key in ("quota_usage","model_cache"):
            doc=fixture()
            doc["tables"][key]=[]
            with self.assertRaises(ValueError):
                extract(doc)

    @unittest.skipUnless(os.getenv("GTA_TEST_POSTGRES_URL"), "Requires disposable PostgreSQL")
    def test_isolated_postgres(self):
        schema="recovery_"+uuid4().hex
        with psycopg.connect(os.environ["GTA_TEST_POSTGRES_URL"]) as conn:
            with conn.transaction(force_rollback=True):
                conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
                conn.execute(sql.SQL("SET LOCAL search_path TO {}").format(sql.Identifier(schema)))
                self.assertEqual(restore(conn,fixture()),(1,1))
                with self.assertRaises(psycopg.errors.DuplicateTable):
                    with conn.transaction():
                        restore(conn,fixture())
                self.assertEqual(conn.execute("SELECT used FROM quota_usage").fetchone()[0],9)
                self.assertEqual(conn.execute("SELECT count(*) FROM model_cache").fetchone()[0],1)
            self.assertIsNone(conn.execute("SELECT to_regnamespace(%s)",(schema,)).fetchone()[0])
