import json
import tempfile
import unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path
from unittest.mock import patch, MagicMock
from golden_data import detail_stats as d, trends as t
from golden_data import nba_play_context as plays
from app.db import db_session

NOW=datetime(2026,12,28,tzinfo=timezone.utc)
G=b"game_id,date,game_type,home,away,home_xg,away_xg,home_score,away_score\ng1,2026-12-20,2,BOS,NYR,3.5,2.1,5,2\n"
P=("game_id,date,player_id,name,team,opponent,home,"+",".join(d.GOALIE)+",unblocked_shots_faced\n"
   "g1,2026-12-20,17,Player,BOS,NYR,true,2.1,1.1,1.3,-.5,.6,.2,27\n").encode()

class DetailTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.db=str(Path(self.temp.name)/"test.db")
        d.init_local(self.db)
    def tearDown(self):self.temp.cleanup()
    def test_open_source_projection_and_idempotency(self):
        g,p=d.puck_nightly(G,P,d.PIN,NOW)
        self.assertIsNone(g[0][7]);self.assertEqual(json.loads(g[0][9]),{"home":{"xg":3.5},"away":{"xg":2.1}})
        self.assertNotIn("unblocked_shots_faced",json.loads(p[0][6]))
        d.save(self.db,g,p);d.save(self.db,g,p)
        with db_session(self.db) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM golden_detail_games").fetchone()[0],1)
            self.assertEqual(db.execute("SELECT count(*) FROM golden_detail_players").fetchone()[0],1)
        cat=t.catalog(self.db,"nhl-xg","player",NOW)
        self.assertEqual(cat["entities"],[{"id":"17","label":"Player"}]);self.assertTrue(cat["partial"])
        r=t.analyze(self.db,"nhl-xg","player","17","gsax","game","5","all","","",.5,"over",NOW)
        self.assertEqual(r["rows"][0]["value"],1.1)
        r=t.analyze(self.db,"nhl-xg","match","BOS","xg","game","5","all","","",5.5,"over",NOW)
        self.assertAlmostEqual(r["rows"][0]["value"],5.6);self.assertEqual(r["rows"][0]["score"],[None,None])
        with self.assertRaises(ValueError):t.analyze(self.db,"nhl-xg","team","BOS","score","game","5","all","","",1,"over",NOW)
    def test_missing_or_wrong_identity(self):
        with self.assertRaises(ValueError):d.puck_nightly(G,P.replace(b"g1,2026-12-20",b"g1,2026-12-19"),d.PIN,NOW)
        with self.assertRaises(ValueError):d.puck_nightly(G+G.splitlines()[1]+b"\n",P,d.PIN,NOW)
    def test_quota_atomic_and_missing_key(self):
        with patch.dict("os.environ",{},clear=True):
            self.assertEqual(d.api_daily(self.db,"dunkapi","nba",NOW),"missing-key-or-free-confirmation")
            with self.assertRaises(PermissionError):d.request_json(self.db,"dunkapi","get_game",{},5,NOW)
        d.reserve(self.db,"dunkapi",NOW,5);d.reserve(self.db,"dunkapi",NOW,5);d.reserve(self.db,"dunkapi",NOW,2)
        with self.assertRaises(ValueError):d.reserve(self.db,"dunkapi",NOW,5)
        with db_session(self.db) as db:
            row=db.execute("SELECT used FROM golden_detail_quota WHERE source='dunkapi' AND period='2026-12'").fetchone()
            self.assertEqual(row[0],12)
    def test_nba_normalization_no_odds_or_dnp(self):
        payload={"game":{"game_id":"g1","status":"final","date":"2026-12-20","starts_at":"2026-12-20T00:00:00Z",
          "home":{"team_id":"1","name":"A","score":100},"away":{"team_id":"2","name":"B","score":90}},
          "team_stats":[{"team_id":"1","home":True,"pts":100,"ast":15},
                        {"team_id":"2","home":False,"pts":90,"ast":11}],
          "players":[{"player_id":"17","name":"Player","team_id":"1","did_not_play":False,"minutes":28,"pts":10,"tpm":2},
                     {"player_id":"18","name":"Did Not Play","team_id":"1","did_not_play":True,"minutes":0,"pts":0}],
          "odds":[{"price":2.0}]}
        g,p=d.normalize_api("dunkapi","nba",payload,NOW)
        self.assertEqual(len(p),1);self.assertEqual(json.loads(p[0][6]),{"minutes":28,"pts":10,"tpm":2})
        d.save(self.db,g,p)
        r=t.analyze(self.db,"nba-dunk","team","A","ast","game","5","all","","",12,"over",NOW)
        self.assertEqual(r["rows"][0]["value"],15)
        payload["team_stats"][0]["pts"]=99
        with self.assertRaises(ValueError):d.normalize_api("dunkapi","nba",payload,NOW)
    def test_puck_without_boxscore_not_used(self):
        payload={"game":{"id":"g","gameState":"FINAL","gameDate":"2026-12-20","homeTeam":"A","awayTeam":"B","homeScore":2,"awayScore":1}}
        with self.assertRaises(ValueError):d.normalize_api("puckapi","nhl",payload,NOW)

    def nba_fixture(self,gid,day="2026-12-26"):
        game={"game_id":gid,"status":"final","date":day,"starts_at":day+"T02:00:00Z",
              "home":{"team_id":"1","name":"A","score":100},
              "away":{"team_id":"2","name":"B","score":90}}
        return {"game":game,"team_stats":[{"team_id":"1","home":True,"pts":100,"ast":15},
                       {"team_id":"2","home":False,"pts":90,"ast":11}],
                "players":[{"player_id":"17","name":"Player","team_id":"1","did_not_play":False,"minutes":28,"pts":10}],
                "odds":[{"price":2.0}]}

    def test_dunk_list_saves_all_finals_then_upgrades_two_details(self):
        fixtures=[self.nba_fixture("g1"),self.nba_fixture("g2"),self.nba_fixture("g3","2026-12-22")]
        listed={"games":[f["game"] for f in fixtures],"next_offset":None}
        with patch.dict("os.environ",{"DUNKAPI_API_KEY":"test","GOLDEN_DETAIL_DUNKAPI_FREE":"1"}), \
                patch.object(d,"request_json",side_effect=[listed,*fixtures[:2]]) as req:
            self.assertEqual(d.api_daily(self.db,"dunkapi","nba",NOW),"partial")
            self.assertEqual([c.args[2] for c in req.call_args_list],["list_games","get_game","get_game"])
            self.assertEqual(sum(c.args[4] for c in req.call_args_list),12)
            self.assertEqual(req.call_args_list[0].args[3]["from"],"2026-12-21")
            self.assertEqual(d.api_daily(self.db,"dunkapi","nba",NOW),"already-attempted")
            self.assertEqual(req.call_count,3)
        with db_session(self.db) as db:
            rows=db.execute("SELECT external_id,metrics,source_url FROM golden_detail_games ORDER BY external_id").fetchall()
            self.assertEqual(len(rows),3)
            self.assertEqual(json.loads(rows[0]["metrics"])["home"]["ast"],15)
            self.assertEqual(rows[2]["source_url"],d.DUNK_SUMMARY_URL)
            self.assertEqual(json.loads(rows[2]["metrics"]),{})
            self.assertEqual(db.execute("SELECT count(*) FROM golden_detail_players").fetchone()[0],2)
            self.assertEqual(tuple(db.execute("SELECT game_count,player_count FROM golden_detail_runs").fetchone()),(2,2))
        raw=t.base_rows(self.db,"nba-dunk","team","A",NOW)
        self.assertEqual(len(raw),3)
        self.assertEqual([r["value"] for r in t.result_rows(raw,"score","game","team","nba")],[100,100,100])
        self.assertEqual([r["value"] for r in t.result_rows(raw,"ast","game","team","nba")],[15,15,None])

        later=NOW+timedelta(days=1)
        with patch.dict("os.environ",{"DUNKAPI_API_KEY":"test","GOLDEN_DETAIL_DUNKAPI_FREE":"1"}), \
                patch.object(d,"request_json",side_effect=[listed,fixtures[2]]) as req:
            self.assertEqual(d.api_daily(self.db,"dunkapi","nba",later),"complete")
            self.assertEqual(req.call_count,2)
            self.assertEqual(req.call_args_list[1].args[3]["game_id"],"g3")
        with db_session(self.db) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM golden_detail_games").fetchone()[0],3)
            self.assertEqual(db.execute("SELECT count(*) FROM golden_detail_players").fetchone()[0],3)
            self.assertEqual(db.execute("SELECT count(*) FROM golden_detail_games WHERE source_url=?",(d.DUNK_SUMMARY_URL,)).fetchone()[0],0)
            self.assertEqual(db.execute("SELECT metrics FROM golden_detail_games WHERE external_id='g1'").fetchone()[0],rows[0]["metrics"])

    def test_nba_prefers_newest_list_and_rejects_conflict_without_wasting_second_slot(self):
        old=self.nba_fixture("old","2026-12-22")
        recent=self.nba_fixture("recent","2026-12-27")
        middle=self.nba_fixture("middle","2026-12-25")
        bad=self.nba_fixture("recent","2026-12-26") # real ID, mismatched date
        listed={"games":[old["game"],middle["game"],recent["game"]]}
        with patch.dict("os.environ",{"DUNKAPI_API_KEY":"test","GOLDEN_DETAIL_DUNKAPI_FREE":"1"}), \
                patch.object(d,"request_json",side_effect=[listed,bad,middle]) as req:
            self.assertEqual(d.api_daily(self.db,"dunkapi","nba",NOW),"partial")
            self.assertEqual([c.args[3]["game_id"] for c in req.call_args_list[1:]],["recent","middle"])
            self.assertEqual(sum(c.args[4] for c in req.call_args_list),12)
        with db_session(self.db) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM golden_detail_games").fetchone()[0],3)
            self.assertEqual(db.execute("SELECT count(*) FROM golden_detail_players").fetchone()[0],1)
            self.assertEqual(db.execute("SELECT source_url FROM golden_detail_games WHERE external_id='recent'").fetchone()[0],d.DUNK_SUMMARY_URL)
            self.assertEqual(db.execute("SELECT source_url FROM golden_detail_games WHERE external_id='middle'").fetchone()[0],"https://dunkapi.com/docs/get-game")

    def test_nba_score_only_day_preserves_detail_and_budget(self):
        existing=self.nba_fixture("existing","2026-12-26")
        new=self.nba_fixture("new","2026-12-27")
        games,players=d.normalize_api("dunkapi","nba",existing,NOW-timedelta(hours=1))
        d.save(self.db,games,players)
        d.reserve(self.db,"dunkapi",NOW,10)
        def request(target,source,endpoint,args,cost,now):
            self.assertEqual(endpoint,"list_games")
            d.reserve(target,source,now,cost)
            return {"games":[existing["game"],new["game"]]}
        with patch.dict("os.environ",{"DUNKAPI_API_KEY":"test","GOLDEN_DETAIL_DUNKAPI_FREE":"1"}), \
                patch.object(d,"request_json",side_effect=request) as req:
            # Even if a late box-score job asks for details, the 10 credits
            # previously spent on advanced plays make only the list affordable.
            self.assertEqual(d.api_daily(self.db,"dunkapi","nba",NOW),"partial")
            self.assertEqual(req.call_count,1)
            self.assertEqual(d.api_daily(self.db,"dunkapi","nba",NOW,detail_limit=0),"already-attempted")
        with db_session(self.db) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM golden_detail_games").fetchone()[0],2)
            self.assertEqual(db.execute("SELECT count(*) FROM golden_detail_players").fetchone()[0],1)
            self.assertEqual(json.loads(db.execute("SELECT metrics FROM golden_detail_games WHERE external_id='existing'").fetchone()[0])["home"]["ast"],15)
            self.assertEqual(db.execute("SELECT used FROM golden_detail_quota WHERE period='2026-12-28-credits'").fetchone()[0],12)
        self.assertEqual(d.nba_recent_detail_count(self.db,NOW),1)

    def test_nba_daily_prefers_boxscores_until_coverage_floor_and_keeps_scores_with_advanced(self):
        with patch.object(plays,"due",return_value=True),patch.object(plays,"daily",return_value="complete") as advanced,patch.object(d,"api_daily",return_value="partial") as boxes:
            self.assertEqual(d.nba_daily(self.db,NOW),"partial")
            advanced.assert_not_called()
            boxes.assert_called_once_with(self.db,"dunkapi","nba",NOW)
        for i in range(d.NBA_DETAIL_FLOOR):
            g,p=d.normalize_api("dunkapi","nba",self.nba_fixture("g"+str(i)),NOW)
            d.save(self.db,g,p)
        self.assertEqual(d.nba_recent_detail_count(self.db,NOW),d.NBA_DETAIL_FLOOR)
        with patch.object(plays,"due",return_value=True),patch.object(plays,"daily",return_value="complete") as advanced,patch.object(d,"api_daily",return_value="partial") as boxes:
            self.assertEqual(d.nba_daily(self.db,NOW),"partial")
            advanced.assert_called_once_with(self.db,NOW)
            boxes.assert_called_once_with(self.db,"dunkapi","nba",NOW,detail_limit=0)
        with patch.object(plays,"due",return_value=True),patch.object(plays,"daily",return_value="unchanged"),patch.object(d,"api_daily",return_value="partial") as boxes:
            d.nba_daily(self.db,NOW)
            boxes.assert_called_once_with(self.db,"dunkapi","nba",NOW,detail_limit=2)

    def test_dunk_finals_survive_detail_failure_and_plays_skip_summary(self):
        fixture=self.nba_fixture("g1")
        with patch.dict("os.environ",{"DUNKAPI_API_KEY":"test","GOLDEN_DETAIL_DUNKAPI_FREE":"1"}), \
                patch.object(d,"request_json",side_effect=[{"games":[fixture["game"]]},ValueError("provider error")]):
            self.assertEqual(d.api_daily(self.db,"dunkapi","nba",NOW),"failed")
        with db_session(self.db) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM golden_detail_games").fetchone()[0],1)
            self.assertEqual(db.execute("SELECT count(*) FROM golden_detail_players").fetchone()[0],0)
        with patch.dict("os.environ",{"DUNKAPI_API_KEY":"test","GOLDEN_DETAIL_DUNKAPI_FREE":"1"}), \
                patch.object(d,"request_json") as req:
            self.assertFalse(plays.due(self.db,NOW+timedelta(days=2)))
            self.assertEqual(plays.daily(self.db,NOW+timedelta(days=1)),"unchanged")
            req.assert_not_called()
        for bad in (dict(fixture["game"],status="scheduled"),dict(fixture["game"],date="2020-12-26"),
                    dict(fixture["game"],starts_at="2026-12-29T02:00:00Z")):
            with self.assertRaises(ValueError):d.nba_list_finals([bad],"2026-12-21","2026-12-27",NOW)


LICENSE=b"Creative Commons Attribution 4.0 International (CC BY 4.0)\nhttps://creativecommons.org/licenses/by/4.0/\n\nAttribution: Puck Nightly, https://pucknightly.com\n"

class OpenSyncTests(unittest.TestCase):
    setUp=DetailTests.setUp
    tearDown=DetailTests.tearDown
    # Use the same real SQLite schema and fixture, no remote calls.
    def test_ref_is_compact_validated_and_unchanged(self):
        g,p=d.puck_nightly(G,P,d.PIN,NOW)
        d.save(self.db,g,p)
        ref=json.dumps({"ref":"refs/heads/main","object":{"type":"commit","sha":d.PIN}}).encode()
        with patch.object(d,"fetch_open",side_effect=[ref,LICENSE]) as fetch:
            self.assertEqual(d.open_sync(self.db,NOW),"unchanged")
            self.assertEqual(fetch.call_count,2)
            self.assertTrue(fetch.call_args_list[0].args[0].endswith("/git/ref/heads/main"))
            self.assertEqual(fetch.call_args_list[0].args[1],10000)
        with db_session(self.db) as db:
            self.assertEqual(db.execute("SELECT state FROM golden_detail_runs").fetchone()[0],"unchanged")
            self.assertEqual(db.execute("SELECT count(*) FROM golden_detail_games").fetchone()[0],1)

    def test_catalog_reports_failed_latest_cycle_without_losing_old_data(self):
        earlier=NOW-timedelta(days=1)
        games,players=d.puck_nightly(G,P,d.PIN,earlier)
        d.save(self.db,games,players)
        self.assertTrue(d.claim(self.db,"puck-nightly","nhl",earlier))
        d.finish(self.db,"puck-nightly","nhl",earlier,"complete",1,1)
        self.assertTrue(d.claim(self.db,"puck-nightly","nhl",NOW))
        d.finish(self.db,"puck-nightly","nhl",NOW,"failed",0,0)
        cat=t.catalog(self.db,"nhl-xg","player",NOW)
        self.assertEqual(cat["capture_run"],{"state":"failed","cycle":"2026-12-28","observed_at":NOW.isoformat()})
        self.assertEqual(cat["captured"],earlier.isoformat())
        self.assertEqual(cat["entities"],[{"id":"17","label":"Player"}])
        self.assertTrue(cat["partial"])
        # No cross-source or cross-competition borrowing.
        self.assertEqual(t.catalog(self.db,"nhl-puck","team",NOW)["capture_run"],{"state":"not-recorded"})

    def test_catalog_handles_missing_optional_capture_ledger(self):
        games,players=d.puck_nightly(G,P,d.PIN,NOW)
        d.save(self.db,games,players)
        with db_session(self.db) as db:
            db.execute("DROP TABLE golden_detail_runs")
        cat=t.catalog(self.db,"nhl-xg","team",NOW)
        self.assertEqual(cat["capture_run"],{"state":"unavailable"})
        self.assertEqual(len(cat["entities"]),2)
        self.assertEqual(cat["captured"],NOW.isoformat())

    def test_changed_license_keeps_previous(self):
        g,p=d.puck_nightly(G,P,d.PIN,NOW)
        d.save(self.db,g,p)
        ref=json.dumps({"ref":"refs/heads/main","object":{"type":"commit","sha":"a"*40}}).encode()
        with patch.object(d,"fetch_open",side_effect=[ref,b"unreviewed"]) as fetch:
            with self.assertLogs(d.LOG,level="WARNING") as logs:
                self.assertEqual(d.open_sync(self.db,NOW),"failed")
            self.assertIn("stage=license reason=license-changed",logs.output[0])
            self.assertEqual(fetch.call_count,2)
        with db_session(self.db) as db:
            self.assertEqual(db.execute("SELECT revision FROM golden_detail_games").fetchone()[0],d.PIN)

    def test_new_snapshot_uses_one_revision(self):
        rev="a"*40
        ref=json.dumps({"ref":"refs/heads/main","object":{"type":"commit","sha":rev}}).encode()
        with patch.object(d,"fetch_open",side_effect=[ref,LICENSE,G,P]) as fetch:
            self.assertEqual(d.open_sync(self.db,NOW),"complete")
            self.assertEqual(fetch.call_count,4)
            self.assertTrue(all(rev in c.args[0] for c in fetch.call_args_list[1:]))
        with db_session(self.db) as db:
            self.assertEqual(db.execute("SELECT revision FROM golden_detail_games").fetchone()[0],rev)
            self.assertEqual(db.execute("SELECT game_count,player_count FROM golden_detail_runs").fetchone()[:],(1,1))

    def test_open_fetch_retries_only_one_transient_response(self):
        bad=MagicMock();bad.__enter__.return_value=bad;bad.status_code=503;bad.headers={}
        good=MagicMock();good.__enter__.return_value=good;good.status_code=200
        good.iter_content.return_value=[b"ok"]
        with patch.object(d.requests,"get",side_effect=[bad,good]) as get, patch.object(d.time,"sleep") as sleep:
            self.assertEqual(d.fetch_open("https://example.invalid",10),b"ok")
            self.assertEqual(get.call_count,2);sleep.assert_called_once_with(1)
        with patch.object(d.requests,"get",return_value=bad) as get, patch.object(d.time,"sleep"):
            with self.assertRaisesRegex(d.OpenFetchError,"http-503"):
                d.fetch_open("https://example.invalid",10)
            self.assertEqual(get.call_count,2)

    def test_open_fetch_respects_rate_limit_and_retry_after(self):
        for status,headers in ((403,{}),(429,{}),(503,{"Retry-After":"60"}),(404,{})):
            with self.subTest(status=status,headers=headers):
                bad=MagicMock();bad.__enter__.return_value=bad;bad.status_code=status;bad.headers=headers
                with patch.object(d.requests,"get",return_value=bad) as get, patch.object(d.time,"sleep") as sleep:
                    with self.assertRaisesRegex(d.OpenFetchError,f"http-{status}"):
                        d.fetch_open("https://example.invalid",10)
                    self.assertEqual(get.call_count,1);sleep.assert_not_called()

    def test_open_fetch_recovers_timeout_but_never_retries_tls(self):
        good=MagicMock();good.__enter__.return_value=good;good.status_code=200
        good.iter_content.return_value=[b"ok"]
        with patch.object(d.requests,"get",side_effect=[d.requests.exceptions.Timeout(),good]) as get, patch.object(d.time,"sleep"):
            self.assertEqual(d.fetch_open("https://example.invalid",10),b"ok")
            self.assertEqual(get.call_count,2)
        with patch.object(d.requests,"get",side_effect=d.requests.exceptions.SSLError()) as get, patch.object(d.time,"sleep") as sleep:
            with self.assertRaises(d.requests.exceptions.SSLError):
                d.fetch_open("https://example.invalid",10)
            self.assertEqual(get.call_count,1);sleep.assert_not_called()

    def test_invalid_ref_and_http_diagnostics(self):
        ref=json.dumps({"ref":"refs/heads/other","object":{"type":"commit","sha":d.PIN}}).encode()
        with patch.object(d,"fetch_open",return_value=ref):
            with self.assertRaisesRegex(d.OpenFetchError,"invalid-ref"):
                d.latest_puck_revision()
        response=MagicMock()
        response.__enter__.return_value=response
        response.status_code=429
        with patch.object(d.requests,"get",return_value=response):
            with self.assertRaisesRegex(d.OpenFetchError,"http-429"):
                d.fetch_open("https://example.invalid",10)
        response.status_code=200
        response.iter_content.return_value=[b"12345",b"678901"]
        with patch.object(d.requests,"get",return_value=response):
            with self.assertRaisesRegex(d.OpenFetchError,"size-limit"):
                d.fetch_open("https://example.invalid",10)

