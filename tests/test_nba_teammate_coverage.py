"""NBA context coverage is based on the selected metric and explicit participation."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from golden_data import detail_stats as d, player_profiles as p
NOW=datetime(2026,12,29,12,tzinfo=timezone.utc)


class TeammateCoverageTests(unittest.TestCase):
    def test_profile_suggestion_prefers_balanced_known_metric_samples(self):
        with TemporaryDirectory() as root:
            target=str(Path(root)/"coverage.db")
            for i in range(14):
                gid=f"coverage-{i:02}"
                metrics={"home":{"pts":100},"away":{"pts":90}}
                # Balanced is explicitly present 6, absent 6, unknown 2.
                # Frequent plays all 14 (not enough absent games).
                dnp=[]
                if 6<=i<12:
                    dnp.append({"id":"balanced","name":"Balanced","team":"Alpha"})
                # Last observation conflicts, so it remains unknown.
                if i==13:
                    dnp.append({"id":"balanced","name":"Balanced","team":"Alpha"})
                if dnp:
                    metrics["nba_dnp_v1"]=dnp
                g=d.game_record("dunkapi","nba",gid,NOW.date()-timedelta(days=i+1),
                    "Alpha","Beta",100,90,metrics,"https://dunkapi.com/docs/get-game",
                    "https://dunkapi.com/docs/usage-rights",gid,NOW)
                stats={"minutes":30,"ast":2,"to":3}
                # Missing points on a known absence: cannot count for PTS.
                if i!=6:
                    stats["pts"]=20+i
                rows=[d.player_record(g,"star","Star","Alpha",stats,NOW),
                      d.player_record(g,"frequent","Frequent","Alpha",{"minutes":35},NOW)]
                if i<6 or i==13:
                    rows.append(d.player_record(g,"balanced","Balanced","Alpha",{"minutes":25},NOW))
                d.save(target,[g],rows)
            def profile(metric="pts",window="all",line=20.5):
                return p.profile(target,"nba-dunk","star",metric,window,"all","","",0,"",line,"over",NOW)
            result=profile()
            options={x["id"]:x for x in result["teammates"]}
            self.assertEqual(options["balanced"]["coverage"],
                             {"with":6,"without":5,"unknown":2,"missing_metric":1})
            self.assertEqual(options["balanced"]["minutes_mean"],25)
            self.assertEqual(options["frequent"]["coverage"]["without"],0)
            self.assertEqual(result["suggested_teammate"]["id"],"balanced")
            self.assertEqual(profile(line=100)["suggested_teammate"]["id"],"balanced")
            self.assertEqual(profile("ast")["suggested_teammate"]["coverage"]["without"],6)
            self.assertIsNone(profile(window="5")["suggested_teammate"])
            self.assertEqual(result["all"]["productivity"]["tov"]["per36"],3.6)
            self.assertEqual(result["all"]["productivity"]["tov"]["games"],14)

    def test_turnover_rate_does_not_treat_missing_or_conflict_as_zero(self):
        rows=[({},"A",stat) for stat in (
            {"minutes":30,"to":3}, {"minutes":30,"tov":0},
            {"minutes":30,"to":2,"tov":1}, {"minutes":30},
            {"minutes":30,"to":-1},
        )]
        self.assertEqual(p.productivity(rows)["tov"]["games"],2)
        self.assertAlmostEqual(p.productivity(rows)["tov"]["per36"],1.8)

if __name__=="__main__":
    unittest.main()
