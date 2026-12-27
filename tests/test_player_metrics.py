import unittest
from golden_data.player_metrics import player_metrics, recent_summary

class PlayerMetricsTests(unittest.TestCase):
    def test_combinations(self):
        m = player_metrics(dict(pts=24, reb=12, ast=10, stl=1, blk=0))
        self.assertEqual(m['pra'], 46)
        self.assertEqual(m['pr'], 36)
        self.assertEqual(m['pa'], 34)
        self.assertEqual(m['ra'], 22)
        self.assertTrue(m['double_double'])
        self.assertTrue(m['triple_double'])

    def test_efficiency(self):
        m = player_metrics(dict(pts=20, fgm=8, fga=16, fg3m=2, fta=4, ast=6, tov=2))
        self.assertAlmostEqual(m['ts_pct'], 100*20/(2*(16+.44*4)))
        self.assertAlmostEqual(m['efg_pct'], 56.25)
        self.assertEqual(m['ast_tov'], 3)

    def test_missing(self):
        m = player_metrics(dict(pts=20))
        self.assertIsNone(m['pra'])
        self.assertIsNone(m['double_double'])
        self.assertIsNone(m['ts_pct'])

    def test_zero_denominator(self):
        m = player_metrics(dict(pts=0, fgm=0, fga=0, fg3m=0, fta=0, ast=0, tov=0))
        self.assertIsNone(m['ts_pct'])
        self.assertIsNone(m['efg_pct'])
        self.assertIsNone(m['ast_tov'])

    def test_recent(self):
        result = recent_summary([{'pts':20}, {}, {'pts':10}], 'pts', 5)
        self.assertEqual(result, dict(games=3, observed=2, average=15, minimum=10, maximum=20))

    def test_invalid_window(self):
        with self.assertRaises(ValueError):
            recent_summary([], 'pts', 3)
