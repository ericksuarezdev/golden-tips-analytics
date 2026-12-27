"""Golden Lab unit tests, isolated from Flask and external providers."""
from datetime import datetime, timedelta, timezone
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[1] / "app" / "engine" / "signal_lab.py"
spec = spec_from_file_location("golden_signal_lab_test", path)
lab = module_from_spec(spec)
spec.loader.exec_module(lab)

BASE = datetime(2026, 12, 1, tzinfo=timezone.utc)
AS_OF = "2026-12-27T00:00:00Z"


def row(event_id="one", probability=.8, outcome=1, days=0):
    t = BASE + timedelta(days=days)
    iso = lambda delta: (t + delta).isoformat()
    return {"event_id": event_id, "source": "test-fixture", "probability": probability,
            "outcome": outcome, "trained_until": iso(timedelta(hours=-2)),
            "forecast_at": iso(timedelta()),
            "odds_observed_at": iso(timedelta(minutes=-3)),
            "event_start": iso(timedelta(hours=1)),
            "result_observed_at": iso(timedelta(hours=4)),
            "market_odds": [1.9, 1.9], "selection_index": 0}


class SignalLabTests(unittest.TestCase):
    def evaluate(self, rows):
        return lab.evaluate_signal_history(rows, sport="nba", market="binary_test",
                                           model_version="synthetic", as_of=AS_OF)

    def test_metrics_and_market_benchmark(self):
        result = self.evaluate([row(), row("two", .2, 0, 1)])
        self.assertAlmostEqual(result["model_brier"], .04)
        self.assertAlmostEqual(result["market_brier"], .25)
        self.assertAlmostEqual(result["brier_improvement_vs_market"], .21)
        self.assertEqual(result["samples"], 2)
        self.assertEqual(result["status"], "insufficient_sample")
        self.assertEqual(result["qualification"], "not_certified")

    def test_all_errors_are_counted(self):
        result = self.evaluate([row(), row("two", .8, 0, 1)])
        self.assertAlmostEqual(result["model_brier"], .34)
        self.assertEqual(result["observed_frequency"], .5)

    def test_rejects_duplicate_events(self):
        with self.assertRaises(ValueError):
            self.evaluate([row(), row()])

    def test_rejects_postevent_forecast(self):
        r = row()
        r["forecast_at"] = r["result_observed_at"]
        with self.assertRaises(ValueError):
            self.evaluate([r])

    def test_rejects_leaky_training_cutoff(self):
        r = row()
        r["trained_until"] = r["forecast_at"]
        with self.assertRaises(ValueError):
            self.evaluate([r])

    def test_rejects_unavailable_or_stale_odds(self):
        for quote_time in ("2026-12-01T01:00:00Z", "2026-11-29T00:00:00Z", None):
            r = row()
            r["odds_observed_at"] = quote_time
            with self.assertRaises(ValueError):
                self.evaluate([r])

    def test_rejects_unresolved_or_future_results(self):
        for value in (None, "2026-12-28T00:00:00Z"):
            r = row()
            r["result_observed_at"] = value
            with self.assertRaises(ValueError):
                self.evaluate([r])

    def test_rejects_naive_timestamp(self):
        r = row()
        r["forecast_at"] = "2026-12-01T00:00:00"
        with self.assertRaises(ValueError):
            self.evaluate([r])

    def test_rejects_void_and_nonbinary_outcomes(self):
        for value in ("void", None, True, .5, 2):
            r = row(outcome=value)
            with self.assertRaises(ValueError):
                self.evaluate([r])

    def test_rejects_incomplete_or_bad_market(self):
        for odds in ([2], [1.9, 1], [float("nan"), 1.9], [True, 1.9], [2, 2, 2, 2]):
            r = row()
            r["market_odds"] = odds
            with self.assertRaises(ValueError):
                self.evaluate([r])

    def test_three_way_no_vig_probability(self):
        r = row()
        r["market_odds"] = [2, 3, 4]
        r["selection_index"] = 1
        p = (1 / 3) / (1 / 2 + 1 / 3 + 1 / 4)
        self.assertAlmostEqual(self.evaluate([r])["market_brier"], (p - 1) ** 2)

    def test_rejects_nonfinite_or_boolean_probability(self):
        for p in (float("inf"), float("nan"), True, -.1, 1.1):
            with self.assertRaises(ValueError):
                self.evaluate([row(probability=p)])

    def test_chronological_sort_and_calibration_bins(self):
        result = self.evaluate([row("two", 1, 1, 1), row("one", 0, 0)])
        self.assertLess(result["first_forecast"], result["last_forecast"])
        self.assertEqual([b["lower"] for b in result["calibration"]], [0, .9])

    def test_minimum_sample_does_not_certify_signals(self):
        result = self.evaluate([row(str(i)) for i in range(lab.MIN_SAMPLE)])
        self.assertEqual(result["status"], "evaluated")
        self.assertEqual(result["qualification"], "not_certified")

    def test_provenance_is_required(self):
        r = row()
        del r["source"]
        with self.assertRaises(ValueError):
            self.evaluate([r])


if __name__ == "__main__":
    unittest.main()
