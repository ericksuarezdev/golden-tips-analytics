"""Cohort-level NBA shooting and verified advanced context, no network."""
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from golden_data import detail_stats as d, player_profiles as p


NOW=datetime(2026,12,29,12,tzinfo=timezone.utc)


def make_fixture(target, now=NOW):
    # Native IDs and explicit no-play flags from a synthetic saved box score.
    # The second game has no record for the absent player's minutes besides DNP.
    today=now.astimezone(ZoneInfo("America/Bogota")).date()
    for day, ident, mode, stats, event in (
        (today-timedelta(days=2),"with","with",
         {"minutes":30,"pts":18,"reb":6,"ast":2,"fgm":7,"fga":14,"tpm":2,"tpa":5,"ftm":2,"fta":2},
         {"zones":{"corner_3":{"made":2,"attempts":3},"above_break_3":{"made":0,"attempts":2},"midrange":{"made":5,"attempts":9}},"assists":{"peer":2},"rebound_context":{"paint":2}}),
        (today-timedelta(days=3),"without","without",
         {"minutes":34,"pts":20,"reb":8,"ast":3,"fgm":7,"fga":15,"tpm":3,"tpa":7,"ftm":3,"fta":4},
         {"zones":{"above_break_3":{"made":3,"attempts":7},"paint":{"made":4,"attempts":8}},"assists":{"other":3},"rebound_context":{"midrange":3}}),
        (today-timedelta(days=4),"unknown","unknown",
         {"minutes":22,"pts":9,"reb":3,"ast":0,"fgm":3,"fga":8,"tpm":None,"tpa":None},
         None),
    ):
        stats={k:v for k,v in stats.items() if v is not None}
        metrics={"home":{"pts":100},"away":{"pts":90}}
        if mode=="without":
            metrics["nba_dnp_v1"]=[{"id":"peer","name":"Peer Player","team":"Alpha"}]
        if event is not None:
            metrics["nba_events_v1"]={"star":event}
        g=d.game_record("dunkapi","nba",ident,day,"Alpha","Beta",100,90,metrics,
                        "https://dunkapi.com/docs/get-game","https://dunkapi.com/docs/usage-rights",ident,now)
        rows=[d.player_record(g,"star","Context Player","Alpha",stats,now)]
        if mode=="with":
            rows.append(d.player_record(g,"peer","Peer Player","Alpha",{"minutes":20,"pts":5},now))
        if mode=="without":
            rows.append(d.player_record(g,"other","Other Player","Alpha",{"minutes":24,"pts":9},now))
        d.save(target,[g],rows)


class ProfileContextTests(unittest.TestCase):
    def test_shooting_and_plays_partition_on_native_cohorts(self):
        with TemporaryDirectory() as root:
            target=str(Path(root)/"data.db")
            make_fixture(target)
            result=p.profile(target,"nba-dunk","star","pts","10","all","","",0,"peer",18.5,"over",NOW)
            self.assertEqual([result["groups"][k]["games"] for k in ("with","without","unknown")],[1,1,1])
            w,wo,u=(result["groups"][k] for k in ("with","without","unknown"))
            self.assertEqual(w["shooting"]["three"]["attempts_per_game"],5)
            self.assertEqual(wo["shooting"]["three"]["attempts_per_game"],7)
            self.assertEqual(u["shooting"]["three"]["games"],0)
            self.assertIsNone(u["shooting"]["three"]["attempts"])
            self.assertEqual(u["shooting"]["field"]["attempts"],8)
            self.assertEqual(w["events"]["zones"]["corner_3"],{"made":2,"attempts":3})
            self.assertNotIn("paint",w["events"]["zones"])
            self.assertEqual(wo["events"]["zones"]["above_break_3"],{"made":3,"attempts":7})
            self.assertNotIn("corner_3",wo["events"]["zones"])
            self.assertEqual(w["events"]["recipients"],{"peer":{"name":"Peer Player","count":2}})
            self.assertEqual(wo["events"]["recipients"],{"other":{"name":"Other Player","count":3}})
            self.assertEqual(w["events"]["rebounds_linked"],2)
            self.assertEqual(w["events"]["rebounds_total"],6)
            self.assertEqual(wo["events"]["rebounds_total"],8)
            self.assertEqual(u["events"]["shot_games"],0)
            self.assertEqual(u["events"]["assist_games"],0)
            self.assertEqual(result["all"]["shooting"]["three"]["games"],2)
            self.assertAlmostEqual(result["all"]["shooting"]["three"]["accuracy"],5/12)
            self.assertEqual(result["events"],result["all"]["events"])
            self.assertEqual(result["events"]["shot_games"],2)
            self.assertEqual(result["events"]["games"],3)
            self.assertEqual(result["events"]["rebounds_linked"],5)
            self.assertEqual(result["events"]["rebounds_total"],14)
            self.assertEqual(result["events"]["assists_total"],5)
            self.assertAlmostEqual(result["all"]["productivity"]["pts"]["per36"],36*47/86)
            self.assertEqual(result["all"]["productivity"]["pts"]["minutes"],86)
            self.assertAlmostEqual(w["productivity"]["pts"]["per36"],21.6)
            self.assertAlmostEqual(wo["productivity"]["pts"]["per36"],36*20/34)
            self.assertEqual(u["productivity"]["ast"]["per36"],0)
            self.assertIsNone(u["productivity"]["tpm"]["per36"])
            self.assertTrue(w["productivity"]["pts"]["small_sample"])
            limited=p.profile(target,"nba-dunk","star","pts","10","all","","",31,"peer",18.5,"over",NOW)
            self.assertEqual(limited["all"]["games"],1)
            self.assertEqual(limited["groups"]["with"]["events"]["shot_games"],0)
            self.assertEqual(limited["groups"]["without"]["events"]["shot_games"],1)
            self.assertEqual(limited["groups"]["with"]["productivity"]["pts"]["games"],0)
            self.assertEqual(limited["groups"]["without"]["productivity"]["pts"]["games"],1)

    def test_two_teammates_nine_disjoint_cells_and_filters(self):
        with TemporaryDirectory() as root:
            target=str(Path(root)/"pairs.db")
            today=NOW.astimezone(ZoneInfo("America/Bogota")).date()
            for i,key in enumerate(p.PAIR_KEYS):
                day=today-timedelta(days=i+1)
                status=key.removeprefix("pair_")
                metrics={"home":{"pts":100},"away":{"pts":90}}
                dnp=[{"id":pid,"name":pid,"team":"Alpha"} for pid,st in zip(("a","b"),status) if st=="a"]
                if dnp: metrics["nba_dnp_v1"]=dnp
                g=d.game_record("dunkapi","nba",key,day,"Alpha","Beta",100,90,metrics,
                                "https://dunkapi.com/docs/get-game","https://dunkapi.com/docs/usage-rights",key,NOW)
                star={"minutes":30,"reb":i}
                if key!="pair_uu": star["pts"]=i
                rows=[d.player_record(g,"star","Context Player","Alpha",star,NOW)]
                for pid,st in zip(("a","b"),status):
                    if st=="p": rows.append(d.player_record(g,pid,pid,"Alpha",{"minutes":20},NOW))
                d.save(target,[g],rows)
            def call(a="a",b="b",window="all"):
                return p.profile(target,"nba-dunk","star","pts",window,"all","","",0,a,3.5,"over",NOW,b)
            result=call()
            self.assertEqual(result["all"]["games"],9)
            self.assertEqual({k:v["games"] for k,v in result["pair_groups"].items()},dict.fromkeys(p.PAIR_KEYS,1))
            self.assertEqual([result["groups"][k]["games"] for k in ("with","without","unknown")],[1,5,3])
            self.assertEqual(result["pair_groups"]["pair_pp"]["summary"]["mean"],0)
            self.assertEqual(result["pair_groups"]["pair_pp"]["productivity"]["pts"]["per36"],0)
            self.assertIsNone(result["pair_groups"]["pair_uu"]["summary"]["mean"])
            self.assertIsNone(result["pair_groups"]["pair_uu"]["productivity"]["pts"]["minutes"])
            self.assertEqual(result["pair_groups"]["pair_uu"]["summary"]["observed"],0)
            self.assertEqual(result["pair_groups"]["pair_ap"]["series"][0]["value"],3)
            self.assertEqual(call("b","a")["pair_groups"]["pair_pa"]["series"][0]["value"],3)
            limited=call(window="5")
            self.assertEqual(sum(v["games"] for v in limited["pair_groups"].values()),5)
            self.assertEqual(limited["pair_groups"]["pair_uu"]["games"],0)
            self.assertIsNone(limited["pair_groups"]["pair_uu"]["productivity"]["pts"]["per36"])
            self.assertIsNone(call(b="")["pair_groups"])
            self.assertEqual(p.participation("a",{"a"},{"a"}),"u")
            self.assertEqual(p.participation("a",set(),set()),"u")

    def test_query_window_before_partition_and_unknown_exclusion(self):
        with TemporaryDirectory() as root:
            target=str(Path(root)/"query.db")
            today=NOW.astimezone(ZoneInfo("America/Bogota")).date()
            # L5 is selected before cohort partitioning. The sixth game must
            # not extend the "without" group, even though it has explicit DNP.
            cases=(("with",28),("with",30),("without",12),("without",22),("unknown",40),("without",50))
            for i,(status,points) in enumerate(cases):
                key=f"cohort-{i}"
                metrics={"home":{"pts":100},"away":{"pts":90}}
                if status=="without":
                    metrics["nba_dnp_v1"]=[{"id":"peer","name":"Peer Player","team":"Alpha"}]
                game=d.game_record("dunkapi","nba",key,today-timedelta(days=i+1),"Alpha","Beta",100,90,metrics,
                                   "https://dunkapi.com/docs/get-game","https://dunkapi.com/docs/usage-rights",key,NOW)
                rows=[d.player_record(game,"star","Context Player","Alpha",{"pts":points,"minutes":30},NOW)]
                if status=="with":
                    rows.append(d.player_record(game,"peer","Peer Player","Alpha",{"minutes":20},NOW))
                d.save(target,[game],rows)
            result=p.profile(target,"nba-dunk","star","pts","5","all","","",0,"peer",18.5,"over",NOW)
            self.assertEqual(result["all"]["summary"]["hits"],4)
            self.assertEqual(result["all"]["summary"]["resolved"],5)
            self.assertEqual(result["groups"]["unknown"]["games"],1)
            group=result["groups"]["without"]
            self.assertEqual((group["summary"]["hits"],group["summary"]["resolved"]),(1,2))
            self.assertEqual(group["summary"]["median"],17)
            self.assertEqual([r["value"] for r in group["series"]],[12,22])
            self.assertTrue(all(r["venue"]=="home" and r["opponent"]=="Beta" for r in group["series"]))

    def test_missing_and_zero_shooting_are_distinct(self):
        vals=p.shooting_summary([({}, "A", {"fgm":0,"fga":0,"tpm":0,"tpa":0}),
                                 ({}, "A", {"fgm":2,"fga":1,"tpm":1,"tpa":1})])
        self.assertEqual(vals["field"]["games"],1)
        self.assertEqual(vals["field"]["attempts_per_game"],0)
        self.assertIsNone(vals["field"]["accuracy"])
        self.assertEqual(vals["three"]["games"],2)
        self.assertEqual(vals["three"]["accuracy"],1)
        self.assertEqual(vals["free"]["games"],0)
        self.assertIsNone(vals["free"]["made_per_game"])

    def test_pooled_minutes_and_matched_stat_samples(self):
        rows=[({}, "A", p_) for p_ in (
            {"minutes":10,"pts":10,"reb":2,"ast":1},
            {"minutes":30,"pts":15,"reb":2}, # missing assists, not a PRA row
            {"minutes":20,"pts":0,"reb":0,"ast":0},
            {"minutes":25,"reb":4},         # missing points
            {"minutes":0,"pts":12},
            {"minutes":81,"pts":12},
            {"minutes":20,"pts":-1,"reb":3,"ast":2},
            {"minutes":20,"pts":2.5,"reb":1,"ast":1},
        )]
        data=p.productivity(rows)
        self.assertEqual(data["pts"]["games"],3)
        self.assertEqual(data["pts"]["minutes"],60)
        self.assertAlmostEqual(data["pts"]["per36"],15)
        self.assertAlmostEqual(data["pts"]["per_game"],25/3)
        self.assertEqual(data["pra"]["games"],2)
        self.assertEqual(data["pra"]["minutes"],30)
        self.assertAlmostEqual(data["pra"]["per36"],36*13/30)
        self.assertTrue(data["pts"]["small_sample"])
        self.assertEqual(data["tpm"]["games"],0)
        self.assertIsNone(data["tpm"]["per36"])
        full=p.productivity([({},"A",{"minutes":24,"pts":4})]*5)["pts"]
        self.assertFalse(full["small_sample"])
        self.assertAlmostEqual(full["per36"],6)

    def test_no_advanced_claim_in_recent_source_and_missing_receiver(self):
        row=({"id":"g","metrics":{"nba_events_v1":{"star":{"assists":{"unmapped":1},
              "rebound_context":{"paint":2}}}}},"A",{"reb":1})
        self.assertEqual(p.event_context([row],"nba-recent","star",{})["assist_games"],0)
        from collections import defaultdict
        result=p.event_context([row],"nba-dunk","star",defaultdict(list))
        self.assertEqual(result["assists_total"],1)
        self.assertEqual(result["unmapped_assists"],1)
        self.assertEqual(result["recipients"],{})
        self.assertEqual(result["rebound_games"],0)


if __name__=="__main__":
    unittest.main()
