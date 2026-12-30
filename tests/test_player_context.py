import unittest
from datetime import datetime, timezone, timedelta

from golden_data import multi_source as m

NOW = datetime(2026, 12, 30, 12, tzinfo=timezone.utc)


def game(days, side="home", **stats):
    p = dict(name="Player", team="A", team_key="a", minutes=24,
             pts=12, reb=4, ast=3, fgm=3, fga=8, tpm=None, tpa=None)
    p.update(stats)
    return dict(start=(NOW-timedelta(days=days)).isoformat(), status="finished",
                home="A" if side=="home" else "B",
                away="B" if side=="home" else "A",
                home_key="a" if side=="home" else "b",
                away_key="b" if side=="home" else "a",
                box=dict(players=[p]))


class PlayerContext(unittest.TestCase):
    def test_locality_filter_before_window(self):
        games = [game(1, "away", pts=25), game(2, pts=10), game(3, pts=14)]
        row = m.trend_rows(games, 1, "home", NOW)[0]
        self.assertEqual((row["count"], row["pts"]), (1, 10))
        self.assertEqual(row["games"][0]["opponent"], "B")
        self.assertEqual(row["games"][0]["venue"], "home")
        self.assertRegex(row["games"][0]["day"], r"^\d{2}/\d{2}/2026$")
        self.assertEqual(m.trend_rows(games, 5, "away", NOW)[0]["pts"], 25)

    def test_unknown_venue_is_not_inferred(self):
        g = game(1)
        del g["home_key"]
        self.assertEqual(m.trend_rows([g], now=NOW)[0]["games"][0]["venue"], "unknown")
        self.assertEqual(m.trend_rows([g], venue="home", now=NOW), [])

    def test_final_only_no_future_dnp_or_incomplete(self):
        live = dict(game(2), status="live")
        upcoming = dict(game(3), status="upcoming")
        valid = game(1, pts=0)
        games = [valid, game(-1), live, upcoming, game(4, minutes=0),
                 game(5, pts=None), game(6, ast=float("nan"))]
        row = m.trend_rows(games, 10, now=NOW)[0]
        self.assertEqual((row["count"], row["pts"]), (1, 0))
        self.assertIsNone(row["shooting"][1]["pct"])

    def test_duplicate_and_conflicting_match(self):
        a, b = game(1), game(2)
        conflict = game(2, pts=50)
        row = m.trend_rows([a, a, b, conflict], 10, now=NOW)[0]
        self.assertEqual((row["count"], row["pts"]), (1, 12))
        self.assertEqual(row, m.trend_rows([conflict, b, a, a], 10, now=NOW)[0])

    def test_duplicate_player_and_empty_comparison(self):
        a = game(1)
        p = a["box"]["players"][0]
        a["box"]["players"].append(dict(p))
        self.assertEqual(m.trend_rows([a], now=NOW)[0]["count"], 1)
        a["box"]["players"].append(dict(p, pts=99))
        self.assertEqual(m.trend_rows([a], now=NOW), [])
        self.assertEqual(m.comparison([dict(games=[])], "a", "b")["roster"], [])
        self.assertIsNone(m.comparison([], "a", "b")["pair"])

    def test_comparison_stable_and_missing_shooting(self):
        a, b = game(1), game(2)
        b["box"]["players"][0].update(name="Other", pts=20)
        rows = m.trend_rows([a,b], now=NOW)
        left, right = [key for key, _ in m.comparison(rows, "", "")["roster"]]
        compared = m.comparison(rows[::-1], left, right)
        self.assertEqual({p["name"] for p in compared["pair"]}, {"Player", "Other"})
        self.assertIsNone(compared["pair"][0]["shooting"][1]["pct"])


if __name__ == "__main__":
    unittest.main()
