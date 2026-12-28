"""Historical pregame market baseline; no provider/network calls."""
import json
import os
import tempfile
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import patch

from app.db import db_session
from golden_data.nba_market_audit import (report,read_report,read_owner_snapshot,
    validate_owner_snapshot,OWNER_CACHE_KEY)

NOW=datetime(2026,12,28,18,tzinfo=timezone.utc)
START=NOW-timedelta(hours=5)


def row(key,kind,*,start=START,observed=None,home="Home",away="Away",p=.6,score=(110,100),oldest=None,source="the-odds-api",league="nba"):
    if observed is None:
        observed=start-timedelta(hours=2) if kind=="odds" else start+timedelta(hours=3)
    if kind=="scores":
        payload={"score":list(score)}
    else:
        payload={"market":"h2h","region":"us","count":3,"oldest":(oldest if oldest is not None else observed-timedelta(minutes=10)).isoformat(),
                 "rows":[{"label":"Local","probability":p},{"label":"Visitante","probability":1-p}]}
    return dict(source=source,league=league,kind=kind,external_id=key,home_team=home,away_team=away,
                start_time=start.isoformat(),observed_at=observed.isoformat(),payload=json.dumps(payload))


class NBAAuditTests(unittest.TestCase):
    def test_exact_and_bounded_shift_real_order(self):
        a=[row("same","odds"),row("same","scores"),row("shift","odds",p=.7),
           row("shift","scores",start=START+timedelta(minutes=4),score=(100,110))]
        res=report(a,NOW);c=res["counts"]
        self.assertEqual((c["matched"],c["exact_start"],c["minor_shift"]),(2,1,1))
        self.assertEqual(res["status"],"insufficient")
        self.assertAlmostEqual(res["metrics"]["brier"],((.6-1)**2+.7**2)/2)
        self.assertEqual(res["qualification"],"market_baseline_only")
        self.assertNotIn("Synthetic",json.dumps(res))
        self.assertNotIn("external_id",json.dumps(res))

    def test_choose_before_earliest_tipoff_and_not_later_quote(self):
        early=row("x","odds",start=START+timedelta(minutes=3),p=.52)
        late=row("x","odds",start=START+timedelta(minutes=3),observed=START+timedelta(minutes=1),p=.99)
        final=row("x","scores",start=START)
        res=report([early,late,final],NOW)
        self.assertEqual(res["counts"]["matched"],1)
        self.assertAlmostEqual(res["metrics"]["brier"],(1-.52)**2)
        res=report([late,final],NOW)
        self.assertEqual(res["counts"]["temporal_conflicts"],1)
        self.assertIsNone(res["metrics"])

    def test_conflicting_identity_final_and_large_shift_quarantined(self):
        rows=[row("team","odds"),row("team","scores",home="Different"),
              row("time","odds"),row("time","scores",start=START+timedelta(minutes=6)),
              row("score","odds"),row("score","scores"),row("score","scores",observed=START+timedelta(hours=4),score=(100,110))]
        c=report(rows,NOW)["counts"]
        self.assertEqual((c["identity_conflicts"],c["result_conflicts"],c["matched"]),(2,1,0))

    def test_invalid_market_timestamps_and_tied_final_excluded(self):
        rows=[row("tie","odds"),row("tie","scores",score=(100,100)),
              row("zero","odds"),row("zero","scores",score=(0,110)),
              row("stale-quote","odds",oldest=START-timedelta(days=1)),row("stale-quote","scores"),
              row("bad-time","odds"),row("bad-time","scores")]
        rows[-2]["observed_at"]="2026-12-28T14:00:00"
        c=report(rows,NOW)["counts"]
        self.assertEqual((c["invalid_events"],c["invalid_records"],c["matched"]),(4,4,0))

    def test_missing_future_outside_scope_and_duplicate_id(self):
        odds=row("paired","odds");final=row("paired","scores")
        res=report([odds,odds,final,final,row("no-final","odds"),row("no-quote","scores"),
                    row("future","scores",start=NOW,observed=NOW+timedelta(hours=1)),
                    row("other","scores",league="epl"),row("outside","scores",source="different"),
                    row("old","scores",start=NOW-timedelta(days=100))],NOW)
        c=res["counts"]
        self.assertEqual((c["unique_ids"],c["matched"],c["no_pregame"],c["no_final"]),(3,1,1,1))

    def test_conflicting_latest_consensus_rejected(self):
        rows=[row("x","odds",p=.6),row("x","odds",p=.7),row("x","scores")]
        self.assertEqual(report(rows,NOW)["counts"]["temporal_conflicts"],1)

    def test_final_must_follow_latest_recorded_start(self):
        rows=[row("x","odds",start=START+timedelta(minutes=4)),row("x","scores",observed=START+timedelta(minutes=2))]
        self.assertEqual(report(rows,NOW)["counts"]["temporal_conflicts"],1)

    def test_limit_returns_no_truncated_metrics(self):
        with patch("golden_data.nba_market_audit.MAX_ROWS",1):
            res=report([row("a","odds"),row("a","scores")],NOW)
        self.assertEqual(res["status"],"limited")
        self.assertIsNone(res["metrics"])

    def test_read_report_uses_only_private_ledger_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            target=str(Path(tmp)/"audit.db")
            with db_session(target) as con:
                con.execute("""CREATE TABLE golden_day_observations(source TEXT,league TEXT,kind TEXT,
                  external_id TEXT,start_time TEXT,observed_at TEXT,home_team TEXT,away_team TEXT,payload TEXT)""")
                for r in (row("a","odds"),row("a","scores"),row("b","odds",league="epl"),row("b","scores",league="epl")):
                    fields=("source","league","kind","external_id","start_time","observed_at","home_team","away_team","payload")
                    con.execute("INSERT INTO golden_day_observations VALUES (?,?,?,?,?,?,?,?,?)",tuple(r[f] for f in fields))
            result=read_report(target,NOW)
            self.assertEqual(result["counts"]["matched"],1)
            self.assertEqual(result["counts"]["observations"],2)
            self.assertNotIn("Home",json.dumps(result))


class OwnerSnapshotTests(unittest.TestCase):
    def sample(self):
        return report([row("same","odds"),row("same","scores")],NOW)

    def test_fresh_aggregate_has_no_event_details(self):
        data=self.sample()
        result=validate_owner_snapshot(data,NOW.isoformat(),NOW+timedelta(hours=1))
        self.assertEqual(result["counts"]["matched"],1)
        self.assertEqual(result["status"],"insufficient")
        self.assertEqual(result["source_mode"],"owner_aggregate_cache")
        self.assertNotIn("external_id",json.dumps(result))

    def test_stale_future_or_mismatched_stamp_rejected(self):
        data=self.sample()
        for updated,now in ((NOW,NOW+timedelta(hours=37)),
                            (NOW,NOW-timedelta(seconds=1)),
                            (NOW+timedelta(seconds=1),NOW)):
            with self.subTest(updated=updated,now=now), self.assertRaises(ValueError):
                validate_owner_snapshot(data,updated,now)

    def test_untrusted_cache_contract_and_metrics_rejected(self):
        for mutation in (
            lambda d: d.update(status="evaluated"),
            lambda d: d.update(extra_event="Synthetic"),
            lambda d: d["counts"].update(matched=2),
            lambda d: d["metrics"].update(brier=float("nan")),
            lambda d: d.update(warning="untrusted text"),
            lambda d: d["metrics"].update(raw_odds=[2.0,1.5]),
            lambda d: d.update(status="limited"),
        ):
            data=self.sample();mutation(data)
            with self.assertRaises(ValueError):
                validate_owner_snapshot(data,NOW,NOW)

    def test_cache_absent_invalid_or_stale_does_not_return_metrics(self):
        with tempfile.TemporaryDirectory() as tmp:
            target=str(Path(tmp)/"cache.db")
            with db_session(target) as con:
                con.execute("CREATE TABLE model_cache(name TEXT PRIMARY KEY,updated TEXT,data TEXT)")
            self.assertIsNone(read_owner_snapshot(target,NOW))
            with db_session(target) as con:
                con.execute("INSERT INTO model_cache VALUES (?,?,?)",
                    (OWNER_CACHE_KEY,NOW.isoformat(),json.dumps(self.sample())))
            self.assertEqual(read_owner_snapshot(target,NOW)["counts"]["matched"],1)
            self.assertIsNone(read_owner_snapshot(target,NOW+timedelta(hours=37)))
            with db_session(target) as con:
                con.execute("UPDATE model_cache SET data=? WHERE name=?",('{"unexpected":true}',OWNER_CACHE_KEY))
            self.assertIsNone(read_owner_snapshot(target,NOW))


@unittest.skipUnless(os.getenv("GTA_TEST_POSTGRES_URL"),"Isolated PostgreSQL test URL required.")
class OwnerSQLTests(unittest.TestCase):
    def test_sql_matches_python_reference_and_rejects_invalid_records(self):
        import psycopg
        rows=[
            row("exact","odds",p=.4),row("exact","scores"),
            row("shift","odds"),row("shift","scores",start=START+timedelta(minutes=4)),
            row("team","odds"),row("team","scores",home="Different"),
            row("late","odds",start=START+timedelta(minutes=4),observed=START+timedelta(minutes=1)),
            row("late","scores"),row("no-final","odds"),row("no-quote","scores"),
            row("conflict","odds"),row("conflict","scores"),
            row("conflict","scores",observed=START+timedelta(hours=4),score=(100,110)),
            row("tie","odds"),row("tie","scores",score=(100,100)),
            row("badjson","odds"),row("badjson","scores"),
            row("bad-time","odds"),row("bad-time","scores"),
            row("other","scores",league="epl"),
            row("out-of-window","scores",start=NOW-timedelta(days=100)),
            row("future","scores",start=NOW,observed=NOW+timedelta(hours=1))]
        rows[-6]["payload"]="{not-json"
        rows[-5]["observed_at"]="bad-time"
        rows.append(row("","odds"))
        expected=report(rows,NOW)
        fields=("source","league","kind","external_id","start_time","observed_at","home_team","away_team","payload")
        sql=(Path(__file__).resolve().parents[1]/"scripts"/"nba_market_owner_report.sql").read_text()
        sql=sql.replace("statement_timestamp()","'2026-12-28T18:00:00+00:00'::timestamptz")
        with psycopg.connect(os.environ["GTA_TEST_POSTGRES_URL"]) as conn:
            conn.execute("CREATE TEMP TABLE golden_day_observations ("+",".join(f+" text" for f in fields)+")")
            with conn.cursor() as cursor:
                cursor.executemany("INSERT INTO golden_day_observations VALUES ("+",".join(["%s"]*len(fields))+")",
                    [tuple(r[f] for f in fields) for r in rows])
            actual=conn.execute(sql).fetchone()[0]
        self.assertEqual(actual["counts"],expected["counts"])
        self.assertEqual(actual["status"],expected["status"])
        for k,v in expected["metrics"].items():
            self.assertAlmostEqual(actual["metrics"][k],v,places=10)
        self.assertEqual(validate_owner_snapshot(actual,actual["as_of"],NOW)["source_mode"],"owner_aggregate_cache")


if __name__=="__main__":
    unittest.main()
