import unittest
from datetime import datetime, timezone

from golden_data import reference_history as ref
from golden_data import bot_training as bot


class CalendarTests(unittest.TestCase):
    def test_calendar_competition(self):
        now = datetime(2027,1,1,12,tzinfo=timezone.utc)
        def build(year, league="brasileirao"):
            return ref.build("openfootball-json",league,year,
                b'[{"date":"2026-01-28","team1":"A","team2":"B","score":[0,0]}]',
                "https://example.invalid",{},now)
        manifest, rows = build("2026")
        self.assertEqual(manifest[5],ref.CC0)
        self.assertEqual(rows[0][7:11],(0,0,None,None))
        for season, league in [("2025","brasileirao"),("2025-26","brasileirao"),
                               ("2026","epl"),("2026","other")]:
            with self.assertRaises(ValueError):
                build(season,league)
        records = [bot.reference_record(dict(zip(ref.FINAL_COLS,r))) for r in rows]
        report = bot.project_report(bot.train(records,now),now)
        self.assertEqual(report["scopes"][0]["competition"],"brasileirao")
