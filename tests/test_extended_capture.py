import os
import tempfile
import unittest
from unittest.mock import patch
from datetime import datetime, timedelta, timezone
from itertools import combinations
from pathlib import Path
from app.db import db_session
from golden_data import extended_capture as ext

NOW = datetime(2026,12,27,12,tzinfo=timezone.utc)

def event():
    return dict(id="A",sport_key="americanfootball_nfl",completed=True,
                home_team="Home",away_team="Away",commence_time=(NOW-timedelta(days=1)).isoformat(),
                scores=[dict(name="Away",score="7"),dict(name="Home",score="21")])


class CaptureTests(unittest.TestCase):
    def setUp(self):
        tmp=self.enterContext(tempfile.TemporaryDirectory())
        self.target=str(Path(tmp)/"test.db")
        schema=(Path(__file__).resolve().parents[1]/"scripts/provision_extended_capture.sql").read_text()
        with db_session(self.target) as db:
            db.executescript(schema.replace("public.",""))
            db.execute("CREATE TABLE quota_usage(period TEXT PRIMARY KEY,used INTEGER)")

    def test_three_day_window_conflicts_missing_and_future(self):
        game=event()
        self.assertEqual(ext.finals([game,game],"nfl",NOW)["A"]["score"],[21,7])
        self.assertFalse(ext.finals([game],"mlb",NOW))
        self.assertFalse(ext.finals([game,dict(game,home_team="Away",away_team="Home")],"nfl",NOW))
        for change in (dict(completed=False),dict(scores=[]),
                       dict(commence_time=(NOW-timedelta(days=4)).isoformat()),
                       dict(commence_time=(NOW+timedelta(hours=1)).isoformat())):
            self.assertFalse(ext.finals([dict(game,**change)],"nfl",NOW))

    @patch("golden_data.extended_capture.requests.get")
    def test_budget_and_storage(self,get):
        get.return_value.status_code=200
        get.return_value.json.return_value=[event()]
        for i in range(2):
            ext.score_batch(self.target,"nfl",NOW+timedelta(seconds=i),"unused")
        self.assertEqual(get.call_count,1)
        with db_session(self.target) as db:
            self.assertEqual(db.execute("SELECT count(*) n FROM golden_day_observations").fetchone()["n"],1)
            self.assertEqual(db.execute("SELECT used FROM quota_usage WHERE period='odds-2026-12'").fetchone()["used"],2)

    def test_rotation(self):
        days=[ext.order(NOW.date()+timedelta(days=i),ext.LEAGUES) for i in range(len(ext.LEAGUES))]
        for sport in ext.LEAGUES:
            self.assertEqual(sum(sport in day for day in days),2)
        self.assertEqual(ext.order(NOW.date(),["mlb"]),["mlb"])
        for size in range(1,len(ext.LEAGUES)+1):
            for active in combinations(ext.LEAGUES,size):
                for i in range(8):
                    rounds=[ext.order(NOW.date()+timedelta(days=i+j),active) for j in range(2)]
                    self.assertTrue(all(len(r)<=2 for r in rounds))
                    self.assertEqual(set().union(*rounds),set(active))

    @patch("golden_data.extended_capture.requests.get")
    def test_euroleague_distinct_scores_same_budget(self,get):
        game=dict(event(),sport_key="basketball_euroleague",
                  scores=[dict(name="Away",score="81"),dict(name="Home",score="88")])
        self.assertEqual(ext.finals([game],"euroleague",NOW)["A"]["score"],[88,81])
        self.assertFalse(ext.finals([game],"nfl",NOW))
        self.assertFalse(ext.finals([dict(game,sport_key="basketball_nba")],"euroleague",NOW))
        self.assertFalse(ext.finals([dict(game,scores=[dict(name="Away",score="81"),dict(name="Home",score="81")])],
                                    "euroleague",NOW))
        get.return_value.status_code=200
        get.return_value.json.return_value=[game]
        ext.score_batch(self.target,"euroleague",NOW,"unused")
        ext.score_batch(self.target,"euroleague",NOW+timedelta(seconds=1),"unused")
        self.assertEqual(get.call_count,1)
        self.assertIn("/basketball_euroleague/scores/",get.call_args.args[0])
        with db_session(self.target) as db:
            row=db.execute("SELECT league,kind,payload FROM golden_day_observations").fetchone()
            self.assertEqual((row["league"],row["kind"]),("euroleague","scores"))
            self.assertIn("[88, 81]",row["payload"])
            self.assertEqual(db.execute("SELECT used FROM quota_usage WHERE period='odds-2026-12'").fetchone()["used"],2)

    @patch("golden_data.extended_capture.requests.get")
    def test_partial_capture_does_not_claim_complete(self,get):
        good=event()
        bad=dict(good,id="B",scores=[])
        scheduled=dict(good,id="C",completed=False,scores=None)
        self.assertEqual(ext.assessed_finals([good,good,scheduled],"nfl",NOW)[1],0)
        self.assertEqual(ext.assessed_finals([good,dict(good,home_team="Away",away_team="Home")],"nfl",NOW),({},1))
        get.return_value.status_code=200
        get.return_value.json.return_value=[good,bad,scheduled]
        ext.score_batch(self.target,"nfl",NOW,"unused")
        with db_session(self.target) as db:
            row=db.execute("SELECT state,eligible,inserted FROM golden_capture_runs").fetchone()
            self.assertEqual((row["state"],row["eligible"],row["inserted"]),("partial",1,1))
            self.assertEqual(db.execute("SELECT count(*) n FROM golden_day_observations").fetchone()["n"],1)

    def test_tennis_uses_only_spare_slots(self):
        from golden_data.tennis_scores import TENNIS_SCORE_KEYS
        eligible=list(TENNIS_SCORE_KEYS[:3])
        for size in range(5):
            for active_core in combinations(ext.LEAGUES,size):
                for i in range(6):
                    day=NOW.date()+timedelta(days=i)
                    selected=ext.score_order(day,list(active_core)+eligible+["tennis_atp_fake"])
                    core=ext.order(day,active_core)
                    self.assertEqual(selected[:len(core)],core)
                    self.assertLessEqual(len(selected),2)
                    self.assertEqual(len(selected),2)
                    self.assertNotIn("tennis_atp_fake",selected)
        # When only one core league is active, each of three eligible
        # tournaments gets a spare slot over three consecutive days.
        selected=set().union(*(ext.score_order(NOW.date()+timedelta(days=i),["mlb"]+eligible)
                              for i in range(3)))
        self.assertEqual(selected,{"mlb",*eligible})

    @patch("golden_data.extended_capture.requests.get")
    def test_tennis_source_key_and_budget(self,get):
        tournament="tennis_atp_us_open"
        game=dict(event(),sport_key=tournament,scores=[dict(name="Home",score="3"),dict(name="Away",score="1")])
        get.return_value.status_code=200
        get.return_value.json.return_value=[game]
        with self.assertRaises(ValueError):
            ext.score_batch(self.target,"tennis_atp_aus_open_singles",NOW,"unused")
        get.assert_not_called()
        self.assertEqual(ext.finals([game],tournament,NOW)["A"]["score"],[3,1])
        self.assertFalse(ext.finals([dict(game,sport_key="tennis_wta_us_open")],tournament,NOW))
        ext.score_batch(self.target,tournament,NOW,"unused")
        ext.score_batch(self.target,tournament,NOW+timedelta(seconds=1),"unused")
        get.assert_called_once()
        self.assertIn("/tennis_atp_us_open/scores/",get.call_args.args[0])
        with db_session(self.target) as db:
            row=db.execute("SELECT league,kind FROM golden_day_observations").fetchone()
            self.assertEqual((row["league"],row["kind"]),(tournament,"scores"))
            self.assertEqual(db.execute("SELECT used FROM quota_usage WHERE period='odds-2026-12'").fetchone()["used"],2)

    @patch("golden_data.extended_capture.requests.get")
    def test_catalog_tennis_allowlist(self,get):
        get.return_value.status_code=200
        get.return_value.json.return_value=[
            {"key":"baseball_mlb","active":True},
            {"key":"tennis_atp_us_open","active":True},
            {"key":"tennis_wta_us_open","active":False},
            {"key":"tennis_atp_aus_open_singles","active":True},
        ]
        self.assertEqual(ext.active_leagues("unused"),["mlb","tennis_atp_us_open"])

    def test_euroleague_three_season_window(self):
        from golden_data.history_window import history_start
        self.assertEqual(str(history_start(NOW.date(),"euroleague")),"2024-07-01")
        self.assertEqual(str(history_start(NOW.date(),"football")),"2021-12-27")
        self.assertEqual(str(history_start(NOW.date().replace(year=2027,month=6,day=30),"euroleague")),"2024-07-01")
        self.assertEqual(str(history_start(NOW.date().replace(year=2027,month=7,day=1),"euroleague")),"2025-07-01")

    def test_editions_dates_and_deduplication(self):
        def claim(day):
            return [dict(mainsnak=dict(datavalue=dict(value=dict(precision=11,time="+"+day+"T00:00:00Z"))))]
        key="Q135443554"
        row=dict(id=key,claims={"P580":claim("2026-06-29"),"P582":claim("2026-07-12")})
        for i in range(2):
            ext.editions(self.target,"tennis",NOW+timedelta(seconds=i),{key:row})
        with db_session(self.target) as db:
            self.assertEqual(db.execute("SELECT count(*) n FROM golden_competition_editions").fetchone()["n"],1)
        row["claims"]["P580"]+=claim("2026-06-30")
        self.assertIsNone(ext.claim_day(row,"P580"))

    def test_old_edition_not_ingested(self):
        def claim(day):
            return [dict(mainsnak=dict(datavalue=dict(value=dict(precision=11,time="+"+day+"T00:00:00Z"))))]
        key=ext.SERIES["tennis"][1].split()[0]
        row=dict(id=key,claims={"P580":claim("2023-06-29"),"P582":claim("2023-07-12")})
        ext.editions(self.target,"tennis",NOW,{key:row})
        with db_session(self.target) as db:
            self.assertEqual(db.execute("SELECT count(*) n FROM golden_competition_editions").fetchone()["n"],0)

    @patch("golden_data.extended_capture.requests.get")
    def test_disabled(self,get):
        with patch.dict(os.environ,RENDER="true",GOLDEN_EXTENDED="0"):
            ext.sync()
        get.assert_not_called()

    def test_wimbledon_qualifiers(self):
        def day(d):
            return {"datavalue":{"value":{"precision":11,"time":"+"+d+"T00:00:00Z"}}}
        dates={"P580":[day("2026-06-29")],"P582":[day("2026-07-12")]}
        entity={"id":"Q135443554","claims":{"P585":[{"qualifiers":dates}]}}
        ext.editions(self.target,"tennis",NOW,{"Q135443554":entity})
        with db_session(self.target) as db:
            self.assertEqual(db.execute("SELECT starts FROM golden_competition_editions").fetchone()["starts"],"2026-06-29")
        dates["P580"].append(day("2026-06-30"))
        self.assertIsNone(ext.claim_day(entity,"P580"))

    @patch("golden_data.extended_capture.requests.get")
    def test_separate_reservations(self, get):
        from app.v4data import quota
        quota(self.target,[("extended-run-"+NOW.date().isoformat(),1)],1)
        get.return_value.status_code=200
        get.return_value.json.return_value={"entities":{}}
        with patch.dict(os.environ,THE_ODDS_API_KEY="unused"):
            ext.sync_scores(self.target,NOW)
            ext.sync_editions(self.target,NOW)
            ext.sync_editions(self.target,NOW)
        get.assert_called_once()
        self.assertEqual(get.call_args.args[0],"https://www.wikidata.org/w/api.php")

