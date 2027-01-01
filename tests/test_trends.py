import json
import os
import base64
from unittest.mock import patch
import tempfile
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path

from app.db import db_session
from golden_data import trends as t

NOW=datetime(2026,12,28,1,tzinfo=timezone.utc)

class TrendsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.target=str(Path(self.tmp.name)/"trends.db")
        with db_session(self.target) as db:
            db.execute("CREATE TABLE model_cache(name TEXT PRIMARY KEY,updated TEXT,data TEXT)")
            db.execute("""CREATE TABLE golden_reference_finals(source TEXT,competition TEXT,sport TEXT,season TEXT,
            game_date TEXT,home_team TEXT,away_team TEXT,home_score INTEGER,away_score INTEGER,home_half INTEGER,away_half INTEGER)""")
            for day,home,away,h,a,hh,ah in [
                ("2026-12-26","A","B",2,1,1,0),("2026-12-24","C","A",1,0,None,None),
                ("2026-12-20","A","B",1,1,0,1),("2026-12-16","A","C",3,0,2,0),
                ("2021-12-26","A","B",5,1,3,0),("2026-12-29","A","B",9,1,4,0)]:
                db.execute("INSERT INTO golden_reference_finals VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    ("openfootball-json","epl","football","2026-27",day,home,away,h,a,hh,ah))
            db.execute("INSERT INTO golden_reference_finals VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                       ("wiki-nba","nba","nba","2025-26","2026-06-12","A","B",112,109,None,None))
            db.execute("""CREATE TABLE golden_open_games(source TEXT,external_id TEXT,sport TEXT,season INTEGER,
                       game_date TEXT,home_team TEXT,away_team TEXT,home_score INTEGER,away_score INTEGER,metrics TEXT)""")
            db.execute("""CREATE TABLE golden_open_player_games(source TEXT,external_id TEXT,player_id TEXT,player_name TEXT,team TEXT,metrics TEXT)""")
            for id,day,yards,receiving in [("one","2026-12-20",20,10),("two","2026-12-24",-2,None)]:
                db.execute("INSERT INTO golden_open_games VALUES (?,?,?,?,?,?,?,?,?,?)",
                           ("nflverse",id,"nfl",2026,day,"X","Y",21,17,"{}"))
                p={"rushing_yards":yards}
                if receiving is not None:p["receiving_yards"]=receiving
                db.execute("INSERT INTO golden_open_player_games VALUES (?,?,?,?,?,?)",
                           ("nflverse",id,"id","Test Player","X",json.dumps(p)))
            db.execute("""CREATE TABLE golden_player_prop_observations(source TEXT,event_id TEXT,observed_at TEXT,start_time TEXT,
                       home_team TEXT,away_team TEXT,metric TEXT,player TEXT,line REAL,payload TEXT)""")
    def tearDown(self): self.tmp.cleanup()
    def analyze(self,**kw):
        args=dict(target=self.target,scope="epl-history",mode="team",entity="A",metric="score",period="game",
                  window="10",venue="all",opponent="",season="",line=1,direction="over",now=NOW)
        args.update(kw);return t.analyze(**args)
    def test_threshold_push_missing_cutoff(self):
        r=self.analyze()
        self.assertEqual([x["value"] for x in r["rows"]],[2,0,1,3])
        self.assertEqual((r["summary"]["hits"],r["summary"]["misses"],r["summary"]["pushes"]),(2,1,1))
        self.assertAlmostEqual(r["summary"]["rate"],2/3)
        h=self.analyze(period="h1",line=.5)
        self.assertEqual(h["summary"]["missing"],1)
        self.assertEqual(h["summary"]["observed"],3)
    def test_venue_h2h_combined_and_margin(self):
        r=self.analyze(mode="match",venue="home",opponent="B",window="h2h",line=2.5)
        self.assertEqual([x["value"] for x in r["rows"]],[3,2])
        self.assertEqual(r["rows"][0]["parts"],[2,1])
        self.assertEqual(r["h2h"]["hits"],1)
        self.assertEqual(self.analyze(metric="margin",venue="away",line=0)["rows"][0]["value"],-1)
        self.assertEqual(self.analyze(mode="against",venue="away")["rows"][0]["value"],1)
        self.assertEqual(self.analyze(mode="team",scope="nba-history")["summary"]["games"],1)
    def test_invalid_metric_and_h2h(self):
        with self.assertRaises(ValueError):self.analyze(period="q1")
        with self.assertRaises(ValueError):self.analyze(window="h2h")
        with self.assertRaises(ValueError):self.analyze(metric="corners")
        with self.assertRaises(ValueError):self.analyze(line=float("nan"))
    def test_nfl_player_native_identity_and_missing_combo(self):
        r=self.analyze(scope="nfl-history",mode="player",entity="id",metric="rush_rec",line=20.5)
        self.assertEqual([x["value"] for x in r["rows"]],[None,30])
        self.assertEqual(r["summary"]["observed"],1)
        cat=t.catalog(self.target,"nfl-history","player",NOW)
        self.assertEqual(cat["entities"],[{"id":"id","label":"Test Player"}])
        self.assertEqual(self.analyze(scope="nfl-history",mode="player",entity="id",metric="rushing_yards")["rows"][0]["value"],-2)
    def mlb_archive(self, rows=True):
        with db_session(self.target) as db:
            db.execute("""CREATE TABLE golden_mlb_player_games(source TEXT,external_id TEXT,player_id TEXT,
                        player_name TEXT,team TEXT,metrics TEXT,observed_at TEXT)""")
            if not rows:return
            for gid,day,season,home,away,team,metrics in [
                ("20260901-BOS-1","2026-09-01",2026,"BOS","NYA","BOS",{"b_h":2,"b_d":1,"b_t":0,"b_hr":1,"b_r":1,"b_rbi":2}),
                ("20260901-BOS-2","2026-09-01",2026,"BOS","NYA","BOS",{"b_h":0,"b_d":0,"b_t":0,"b_hr":0,"b_r":0,"b_rbi":0,"p_k":5}),
                ("20260825-NYA-0","2026-08-25",2026,"NYA","BOS","BOS",{"b_h":1,"b_d":0,"b_t":0,"b_hr":0,"b_r":1}),
                ("20260903-TOR-0","2026-09-03",2026,"TOR","NYA","TOR",{"b_h":1,"b_d":3,"b_t":0,"b_hr":0}),
                ("20211226-BOS-0","2021-12-26",2021,"BOS","NYA","BOS",{"b_h":99}),
                ("20261229-BOS-0","2026-12-29",2026,"BOS","NYA","BOS",{"b_h":99}),
            ]:
                db.execute("INSERT INTO golden_open_games VALUES (?,?,?,?,?,?,?,?,?,?)",
                           ("retrosheet",gid,"mlb",season,day,home,away,5,3,"{}"))
                db.execute("INSERT INTO golden_mlb_player_games VALUES (?,?,?,?,?,?,?)",
                           ("retrosheet",gid,"mlb-id","MLB Player",team,json.dumps(metrics),NOW.isoformat()))
    def test_mlb_archive_native_metrics_and_doubleheaders(self):
        self.mlb_archive()
        cat=t.catalog(self.target,"mlb-history","player",NOW)
        self.assertEqual(cat["entities"],[{"id":"mlb-id","label":"MLB Player"}])
        self.assertEqual(cat["archive_state"],"available")
        self.assertEqual(cat["seasons"],["2026"])
        self.assertTrue(cat["partial"])
        self.assertIn("retrosheet.org/downloads/csvdownloads.html",cat["credit"])
        args=dict(scope="mlb-history",mode="player",entity="mlb-id",window="all")
        result=self.analyze(**args,metric="b_tb",line=.5)
        self.assertEqual([x["value"] for x in result["rows"]],[None,0,6,1])
        self.assertEqual(result["summary"]["observed"],3)
        self.assertEqual(result["summary"]["missing"],1)
        pitching=self.analyze(**args,metric="p_k",line=4.5)
        self.assertEqual([x["value"] for x in pitching["rows"]],[None,5,None,None])
        self.assertEqual(pitching["summary"]["observed"],1)
        self.assertEqual(pitching["summary"]["hits"],1)
        self.assertTrue(pitching["partial"])
        combo=self.analyze(**args,metric="b_hrr",opponent="NYA",venue="home",line=.5)
        self.assertEqual([x["value"] for x in combo["rows"]],[None,0,5])
        self.assertEqual(combo["summary"]["games"],3)
        self.assertEqual(len({x["id"] for x in combo["rows"]}),3)
    def test_mlb_missing_archive_is_distinct_from_empty(self):
        cat=t.catalog(self.target,"mlb-history","player",NOW)
        self.assertEqual(cat["archive_state"],"unavailable")
        with self.assertRaisesRegex(ValueError,"Archivo individual MLB no disponible"):
            self.analyze(scope="mlb-history",mode="player",entity="mlb-id",metric="b_h")
        self.mlb_archive(rows=False)
        cat=t.catalog(self.target,"mlb-history","player",NOW)
        self.assertEqual(cat["archive_state"],"empty")
        self.assertEqual(cat["entities"],[])
        self.assertTrue(cat["partial"])
    def nba_cache(self,age=1,portrait_name=None,player_games=1,confirmed_zero=False):
        players=[{"name":"Player "+str(i),"team":"Team A","team_key":"a","pts":20,"ast":4,
                  "reb":5,"tpm":2,"fgm":8,"fga":15,"tpa":5,"minutes":32} for i in range(5)]
        players += [{"name":"Player "+str(i),"team":"Team B","team_key":"b","pts":18,"ast":3,
                     "reb":3,"tpm":1,"minutes":28} for i in range(5)]
        if portrait_name:
            players[0]["name"]=portrait_name
        games=[{"id":"g1","home":"Team A","away":"Team B","home_key":"a","away_key":"b",
                "start":"2026-12-26T23:00:00+00:00","score":[100,90],"status":"finished",
                "box":{"players":players,"periods":[{"label":"Q1","home":25,"away":19},{"label":"Q2","home":24,"away":21}]}},
               {"id":"g2","home":"Team A","away":"Team B","home_key":"a","away_key":"b",
                "start":"2026-12-25T23:00:00+00:00","score":[110,105],"status":"finished"},
               {"id":"g3","home":"Team A","away":"Team B","home_key":"a","away_key":"b",
                "start":(NOW+timedelta(hours=2)).isoformat(),"status":"upcoming"}]
        if confirmed_zero:
            games[1]["box"]={"players":[],"zero_minutes":[{k:p[k] for k in ("name","team","team_key")} for p in players]}
        for i in range(player_games-1):
            games.append({**games[0],"id":f"extra-{i}",
                          "start":(NOW-timedelta(days=i+4)).isoformat()})
        with db_session(self.target) as db:
            db.execute("INSERT INTO model_cache VALUES (?,?,?) ON CONFLICT(name) DO UPDATE SET updated=excluded.updated,data=excluded.data",
                       ("gd-supplemental-v1-sportscore-nba-data",(NOW-timedelta(hours=age)).isoformat(),json.dumps({"games":games,"partial":True})))
        return players
    def test_nba_quarter_team_totals_players_and_expiry(self):
        players=self.nba_cache()
        r=self.analyze(scope="nba-recent",mode="match",entity="a",period="q1",line=40.5)
        self.assertEqual([x["value"] for x in r["rows"]],[44,None])
        self.assertEqual(r["rows"][0]["parts"],[25,19])
        both=self.analyze(scope="nba-recent",mode="match",entity="a",metric="ast",line=30.5)
        self.assertEqual(both["rows"][0]["parts"],[20,15])
        p=self.analyze(scope="nba-recent",mode="player",entity=t.player_key(players[0]),metric="pra",line=25.5)
        self.assertEqual(p["rows"][0]["value"],29)
        self.assertEqual(p["summary"]["minutes"],32)
        self.assertNotEqual(t.player_key(players[0]),t.player_key(players[5]))
        cat=t.catalog(self.target,"nba-recent","player",NOW)
        self.assertEqual(len(cat["entities"]),10);self.assertEqual(len(cat["events"]),1)
        self.nba_cache(age=37)
        self.assertEqual(self.analyze(scope="nba-recent",entity="a")["summary"]["games"],0)
    def test_daily_board_is_today_and_not_ranking_by_hits(self):
        self.nba_cache()
        r=t.day_board(self.target,"nba-recent","team","score","q1",20.5,"over",NOW)
        self.assertEqual(len(r["cards"]),2)
        self.assertEqual(r["cards"][0]["label"],"Team A")
        self.assertEqual(r["cards"][0]["summary"]["missing"],1)
        self.assertEqual(r["cards"][0]["summary"]["hits"],1)
        self.assertEqual(t.day_board(self.target,"epl-history","team","score","game",2.5,"over",NOW)["cards"],[])
    def test_board_patterns_complete_windows_and_ties(self):
        rows=[{"value":v,"minutes":32} for v in [11,0,11,11,11,10]+[11]*14]
        sample=t.board_sample(rows,10,"over","qualified")
        self.assertEqual(sample[1]["hits"],18)
        self.assertEqual(sample[1]["pushes"],1)
        self.assertEqual([(q["window"],q["hits"]) for q in sample[2]],[(5,4),(10,8),(20,18)])
        self.assertEqual(len(t.board_sample(rows,10,"over","8/10")[0]),10)
        self.assertIsNone(t.board_sample(rows[:19],10,"over","18/20"))
        incomplete=[dict(r) for r in rows]
        incomplete[0]["value"]=None
        self.assertIsNone(t.board_sample(incomplete,10,"over","8/10"))
        self.assertIsNone(t.board_sample(rows,10,"under","4/5"))
        self.assertLess(sample[1]["streak"]["current"],18)
        checks=t.board_window_checks(incomplete[:12],10,"over")
        self.assertEqual([c["window"] for c in checks],[5,10,20])
        self.assertTrue(all(not c["complete"] and not c["qualified"] for c in checks))
        self.assertEqual(checks[2]["games"],12)
        self.assertEqual(checks[2]["observed"],11)
        self.assertIsNone(checks[2]["values"][-1])

    def test_board_filter_precedes_limit_and_uses_next_day(self):
        games=[]
        for i in range(20):
            players=[{"name":f"A {j:02}","team":"Team A","team_key":"a","pts":0,"minutes":20}
                     for j in range(61)]
            players.append({"name":"Z Qualified","team":"Team A","team_key":"a","pts":0 if i in (1,5) else 20,"minutes":32})
            games.append({"id":str(i),"home":"Team A","away":"Team B","home_key":"a","away_key":"b",
                          "start":(NOW-timedelta(days=i+1)).isoformat(),"score":[100,90],"status":"finished","box":{"players":players}})
        games.append({"id":"next","home":"Team A","away":"Team B","home_key":"a","away_key":"b",
                      "start":(NOW+timedelta(days=1)).isoformat(),"status":"upcoming"})
        with db_session(self.target) as db:
            db.execute("INSERT INTO model_cache VALUES (?,?,?)",("gd-supplemental-v1-sportscore-nba-data",NOW.isoformat(),json.dumps({"games":games})))
        args=(self.target,"nba-recent","player","pts","game",10.5,"over",NOW,1)
        for legacy in ("all","3","5"):
            legacy_result=t.day_board(*args,pattern=legacy)
            self.assertEqual(legacy_result["pattern"],"qualified")
            self.assertEqual(legacy_result["total"],1)
            self.assertEqual(legacy_result["cards"][0]["label"],"Z Qualified")
        for pattern,window,hits in [("4/5",5,4),("8/10",10,8),("18/20",20,18),("qualified",20,18)]:
            r=t.day_board(*args,pattern=pattern)
            self.assertEqual(r["total"],1)
            self.assertEqual(r["comparable"],62)
            card=r["cards"][0]
            self.assertEqual((card["label"],card["window"],card["summary"]["hits"]),("Z Qualified",window,hits))
            self.assertEqual(len(card["values"]),window)
            self.assertEqual([(c["window"],c["hits"],c["qualified"]) for c in card["window_checks"]],
                             [(5,4,True),(10,8,True),(20,18,True)])
        with self.assertRaises(ValueError): t.day_board(*args,pattern="100/100")

    def test_nba_board_does_not_skip_unknown_team_games(self):
        args=(self.target,"nba-recent","player","pts","game",14.5,"over",NOW)
        self.nba_cache(player_games=5)
        result=t.day_board(*args,pattern="4/5")
        self.assertEqual(result["total"],0)
        self.assertEqual(result["coverage_unverified"],10)
        # A box with some other players is not confirmation of DNP either.
        with db_session(self.target) as db:
            row=db.execute("SELECT data FROM model_cache").fetchone()
            payload=json.loads(row["data"])
            payload["games"][1]["box"]={"players":[payload["games"][0]["box"]["players"][0]]}
            db.execute("UPDATE model_cache SET data=?",(json.dumps(payload),))
        result=t.day_board(*args,pattern="4/5")
        self.assertEqual([c["label"] for c in result["cards"]],["Player 0"])
        # A source-confirmed zero-minute game is excluded, not counted as zero.
        self.nba_cache(player_games=5,confirmed_zero=True)
        result=t.day_board(*args,pattern="4/5")
        self.assertEqual(result["total"],10)
        self.assertTrue(all(c["summary"]["hits"]==5 and c["window"]==5 for c in result["cards"]))

    def test_nba_board_gap_invalidates_only_windows_containing_it(self):
        self.nba_cache(player_games=20,confirmed_zero=True)
        with db_session(self.target) as db:
            row=db.execute("SELECT data FROM model_cache").fetchone()
            payload=json.loads(row["data"])
            payload["games"][9].pop("box")
            db.execute("UPDATE model_cache SET data=?",(json.dumps(payload),))
        args=(self.target,"nba-recent","player","pts","game",14.5,"over",NOW)
        result=t.day_board(*args,pattern="qualified")
        self.assertEqual(result["total"],10)
        for c in result["cards"]:
            self.assertEqual(c["window"],5)
            self.assertEqual([x["qualified"] for x in c["window_checks"]],[True,False,False])
            self.assertIn(None,c["window_checks"][1]["values"])
        self.assertEqual(t.day_board(*args,pattern="18/20")["total"],0)

    def test_editorial_portraits_are_attributed_and_sport_scoped(self):
        from golden_data.player_profiles import portrait
        for name, asset in (("Nikola Jokić", "art-jokic.jpg"), ("Cooper Flagg", "art-cooper-flagg.jpg")):
            p=portrait(name, "nba")
            self.assertEqual(p["illustration"]["url"], "/signals/portraits/"+asset)
            self.assertEqual(p["illustration"]["kind"], "ai-editorial")
            self.assertTrue(p["author"] and p["license_url"] and p["source"])
            self.assertIsNone(portrait(name, "euroleague"))
            self.assertIsNone(portrait(name, "football"))
            self.assertTrue((Path(__file__).resolve().parents[1]/"public"/"portraits"/asset).is_file())
        self.assertNotIn("illustration", portrait("LeBron James", "nba"))
        self.assertIsNone(portrait("Unverified player", "nba"))

    def test_daily_board_reuses_attributed_local_player_portraits(self):
        self.nba_cache(portrait_name="Stephen Curry",player_games=5,confirmed_zero=True)
        r=t.day_board(self.target,"nba-recent","player","pts","game",14.5,"over",NOW)
        cards={c["label"]:c for c in r["cards"]}
        self.assertEqual(cards["Stephen Curry"]["portrait"]["url"],"/signals/portraits/curry.jpg")
        self.assertTrue(cards["Stephen Curry"]["portrait"]["license"])
        self.assertTrue(cards["Stephen Curry"]["opponent_id"])
        self.assertIsNone(cards["Player 1"]["portrait"])
        team=t.day_board(self.target,"nba-recent","team","score","game",14.5,"over",NOW)
        self.assertTrue(all("portrait" not in card for card in team["cards"]))
    def test_private_endpoints(self):
        from personal_access import protect_personal
        from signal_portal import portal
        from werkzeug.test import Client
        from werkzeug.wrappers import Response
        from flask import Flask
        password="synthetic-trend-unit-only"
        with patch.object(portal,"wsgi_app",Flask.wsgi_app.__get__(portal,Flask)),patch.dict(os.environ,{"GOLDEN_PERSONAL_MODE":"1","APP_PASSWORD":password,
                                    "GOLDEN_DAY_DATABASE_URL":self.target}):
            with patch("signal_portal.is_postgres",return_value=True),patch("signal_portal.datetime") as clock:
                clock.now.return_value=NOW
                client=Client(protect_personal(portal),Response)
                for path in ("","options","catalog","series","board","props"):
                    self.assertEqual(client.get("/signals/trends/"+path).status_code,401)
                headers={"Authorization":"Basic "+base64.b64encode(("admin:"+password).encode()).decode()}
                res=client.get("/signals/trends/catalog?scope=epl-history&mode=team",headers=headers)
                self.assertEqual(res.status_code,200);self.assertIn("no-store",res.headers["Cache-Control"])
                res=client.get("/signals/trends/series?scope=epl-history&entity=A&line=1",headers=headers)
                self.assertEqual(res.status_code,200);self.assertEqual(res.json["summary"]["hits"],2)
                self.assertEqual(client.get("/signals/trends/series?scope=epl-history&entity=A&metric=unknown",headers=headers).status_code,400)
                self.assertEqual(client.get("/signals/trends/props",headers=headers).status_code,200)
                self.assertEqual(res.json["summary"]["streak"],{"current":1,"longest":1})
                self.nba_cache()
                board=client.get("/signals/trends/board?scope=nba-recent&day_offset=0&venue=home&season=2026-27&line=90.5",headers=headers)
                self.assertEqual(board.status_code,200)
                self.assertEqual(len(board.json["cards"]),1)
                self.assertEqual(board.json["cards"][0]["fixture_key"],"g3")
                for invalid in ("day_offset=2","day_offset=abc","venue=neutral"):
                    self.assertEqual(client.get("/signals/trends/board?"+invalid,headers=headers).status_code,400)
        with patch.object(portal,"wsgi_app",Flask.wsgi_app.__get__(portal,Flask)),patch.dict(os.environ,{"GOLDEN_PERSONAL_MODE":"0"}):
            self.assertEqual(portal.test_client().get("/signals/trends/options").status_code,404)
    def test_props_only_current_separate(self):
        for age in (1,13):
            observed=(NOW-timedelta(hours=age)).isoformat()
            payload={"oldest":observed,"metric":"player_points","player":"P","line":10.5,"book_count":2,"over_price":1.9,"under_price":2.0}
            with db_session(self.target) as db:
                db.execute("INSERT INTO golden_player_prop_observations VALUES (?,?,?,?,?,?,?,?,?,?)",
                           ("the-odds-api","event",observed,(NOW+timedelta(hours=3)).isoformat(),
                            "A","B","player_points","P",10.5,json.dumps(payload)))
        r=t.current_props(self.target,NOW)
        self.assertEqual(len(r),1); self.assertEqual(r[0]["over"],1.9)
        self.assertNotIn("payload",r[0])
    def test_streak_counts_only_consecutive_observations(self):
        def rows(values):
            return [{"value":v,"minutes":None} for v in values]
        pattern=rows([24,19,None,20,22,21,15,24])
        self.assertEqual(t.consecutive(pattern,18.5,"over"),{"current":2,"longest":3})
        self.assertEqual(t.consecutive(rows([10,10,9]),10,"over"),{"current":0,"longest":0})
        self.assertEqual(t.consecutive(rows([8,9,10,6]),10,"under"),{"current":2,"longest":2})
        self.assertEqual(self.analyze()["summary"]["streak"],{"current":1,"longest":1})

    def test_nba_shooting_composition_requires_reconciled_complete_box(self):
        p={"pts":24,"fgm":8,"fga":16,"tpm":3,"tpa":7,"ftm":5,"fta":6}
        shots=t.shooting_context(p)
        self.assertEqual(shots,{"field":[8,16],"two":[5,9],"three":[3,7],"free":[5,6]})
        mix=t.shot_mix([{"shooting":shots,"points":24},{"shooting":shots,"points":30},
                        {"shooting":t.shooting_context({"pts":7,"fgm":2,"fga":5}),"points":7}])
        self.assertEqual((mix["complete"],mix["games"]),(1,3))
        self.assertEqual([part["points"] for part in mix["parts"]],[10,9,5])
        self.assertAlmostEqual(mix["parts"][0]["accuracy"],5/9)
        self.assertIsNone(t.shooting_context({"fgm":4,"fga":3})["field"])
        self.assertIsNone(t.shooting_context({"fgm":4,"fga":5,"tpm":5,"tpa":5})["two"])
        self.assertEqual(t.shot_mix([{"shooting":shots,"points":30}])["complete"],0)

    def test_series_shooting_context_and_board_date_filters(self):
        players=self.nba_cache()
        r=self.analyze(scope="nba-recent",mode="player",entity=t.player_key(players[0]),metric="pts",line=19.5)
        self.assertEqual(r["rows"][0]["shooting"]["field"],[8,15])
        self.assertEqual(r["shooting"]["window"]["complete"],0)
        self.assertEqual(r["summary"]["streak"]["current"],1)
        with db_session(self.target) as db:
            row=db.execute("SELECT data FROM model_cache").fetchone()
            payload=json.loads(row["data"])
            player=payload["games"][0]["box"]["players"][0]
            player.update({"pts":24,"fgm":8,"fga":16,"tpm":3,"tpa":7,"ftm":5,"fta":6})
            fixture=dict(payload["games"][-1],id="tomorrow",start=(NOW+timedelta(days=1,hours=2)).isoformat())
            payload["games"].append(fixture)
            db.execute("UPDATE model_cache SET data=?",(json.dumps(payload),))
        r=self.analyze(scope="nba-recent",mode="player",entity=t.player_key(players[0]),metric="pts")
        self.assertEqual(r["shooting"]["window"]["complete"],1)
        self.assertEqual(r["shooting"]["season"]["complete"],1)
        board=t.day_board(self.target,"nba-recent","team","score","game",90.5,"over",NOW,1,"home","2026-27")
        self.assertEqual(board["day"],"2026-12-28")
        self.assertEqual(len(board["cards"]),1) # Team A has home history; Team B doesn't.
        card=board["cards"][0]
        self.assertEqual((card["home"],card["away"],card["fixture_key"]),("Team A","Team B","tomorrow"))
        self.assertEqual(card["summary"]["streak"]["current"],2)
        self.assertEqual(t.day_board(self.target,"nba-recent","team","score","game",90.5,"over",NOW,1,"away","2025-26")["cards"],[])
        with self.assertRaises(ValueError):t.day_board(self.target,"nba-recent","team","score","game",90.5,"over",NOW,2)

if __name__=="__main__": unittest.main()

