"""NBA next-day calendar and pregame statistics; no provider/network calls."""
from datetime import datetime, timedelta, timezone
import unittest

from golden_data import multi_source as m

NOW=datetime(2027,1,1,3,tzinfo=timezone.utc)  # Dec 31 in Colombia

def fixture(home,away,hours=19,**kw):
    return dict(home=home,away=away,start=(NOW+timedelta(hours=hours)).isoformat(),
                home_key=home.lower().replace(" ","-"),away_key=away.lower().replace(" ","-"),
                status="upcoming",**kw)

class NextDay(unittest.TestCase):
    def test_coverage_union_retains_primary_and_no_synthetic_price(self):
        a=fixture("Houston Rockets","Dallas Mavericks",22)
        b=fixture("Utah Jazz","Boston Celtics",23)
        primary=[dict(a,market={"real":True}),dict(b,market={"real":True})]
        duplicate=dict(a,start=(m.dt(a["start"])-timedelta(minutes=10)).isoformat())
        extra=[fixture("Washington Wizards","San Antonio Spurs",19),
               fixture("Detroit Pistons","Orlando Magic",21),
               fixture("Toronto Raptors","Los Angeles Clippers",21),
               fixture("Milwaukee Bucks","Philadelphia 76ers",22)]
        result,_,used=m.supplement_matchday("nba",NOW,primary,[],{"games":[duplicate,b,*extra]})
        self.assertEqual(len(result),6)
        self.assertTrue(used)
        self.assertTrue(all(p in result for p in primary))
        self.assertEqual(sum(bool(p.get("market")) for p in result),2)
        self.assertEqual(sum(bool(p.get("supplemental")) for p in result),4)
        self.assertEqual(result[0]["when"][:10],"01/01/2027")

    def test_conflicts_unknown_identity_and_alias_are_not_added(self):
        primary=[fixture("LA Clippers","Orlando Magic")]
        same=fixture("Los Angeles Clippers","Orlando Magic",19.1)
        clash=fixture("Los Angeles Clippers","Boston Celtics")
        conflict1=fixture("Utah Jazz","Washington Wizards")
        conflict2=fixture("Utah Jazz","Atlanta Hawks",20)
        unknown=fixture("Mystery","Miami Heat")
        clean=fixture("Chicago Bulls","Detroit Pistons")
        self.assertEqual(m.missing_nba_fixtures(primary,[same,clash,conflict1,conflict2,unknown,clean]),[clean])
        self.assertEqual(m.missing_nba_fixtures([fixture("Mystery","Orlando Magic")],[clean]),[])

    def test_previous_games_only_and_missing_threes_not_zero(self):
        nxt=fixture("Houston Rockets","Dallas Mavericks")
        final=fixture("Houston Rockets","Dallas Mavericks",-20)
        final.update(status="finished",score=[110,100])
        p=dict(name="Observed Player",team=final["home"],team_key=final["home_key"],
               pts=20,reb=6,ast=7,minutes=30)
        final["box"]={"players":[p]}
        future=dict(nxt,status="finished",score=[120,100],box={"players":[dict(p,pts=100)]})
        result=m.nba_fixture_previews([nxt],{"games":[final,future],"captured":NOW.isoformat()},NOW)
        home,away=result[0]["player_preview"]
        self.assertEqual(home["scored"],110)
        self.assertEqual(home["allowed"],100)
        self.assertEqual(home["games"],1)
        self.assertEqual(home["players"][0]["pts"],20)
        self.assertEqual(home["players"][0]["minutes"],30)
        self.assertEqual(home["players"][0]["count"],1)
        self.assertIsNone(home["players"][0]["tpm"])
        self.assertEqual(away["total"],0)
        self.assertEqual(len(home["players"][0]["entity"]),24)
        self.assertNotIn("player_preview",nxt)
        self.assertNotIn("player_preview",m.nba_fixture_previews([nxt],None,NOW)[0])

    def test_duplicate_historical_schedule_conflict_excluded(self):
        upcoming=fixture("Houston Rockets","Dallas Mavericks")
        final=fixture("Houston Rockets","Dallas Mavericks",-20)
        final.update(status="finished",score=[110,100])
        final["box"]={"players":[dict(name="Observed Player",team=final["home"],team_key=final["home_key"],
                                     pts=20,reb=6,ast=7,minutes=30,tpm=2,tpa=8)]}
        conflict=dict(final,start=(m.dt(final["start"])+timedelta(minutes=10)).isoformat())
        preview=m.nba_fixture_previews([upcoming],{"games":[final,conflict]},NOW)[0]["player_preview"][0]
        self.assertEqual(preview["total"],0)
        self.assertEqual(preview["games"],0)
        preview=m.nba_fixture_previews([upcoming],{"games":[final,final]},NOW)[0]["player_preview"][0]
        self.assertEqual(preview["players"][0]["tpm"],2)
        self.assertEqual(preview["players"][0]["tpm_n"],1)
        self.assertEqual(preview["games"],1)

if __name__=="__main__":
    unittest.main()
