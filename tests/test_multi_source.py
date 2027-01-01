import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from flask import Flask
from golden_data import multi_source as m
from app.db import db_session

NOW=datetime(2026,12,27,3,tzinfo=timezone.utc)

def nba_row(**kw):
    return dict(home="Club A",away="Club B",home_slug="club-a",away_slug="club-b",
        competition_slug="national-basketball-association",status="finished",
        time=(NOW-timedelta(hours=3)).isoformat(),home_score="10",away_score="15",
        url="/basketball/match/club-a-vs-club-b/",home_logo="https://unauthorized.example/x.png",**kw)

def box_detail():
    row=nba_row()
    row["box_score"]={side:[dict(name=side+str(i),min="12",pts=pts,reb=1,ast=2) for i in range(5)]
                      for side,pts in (("home",2),("away",3))}
    row["odds"]={"secret":123}
    return {"match":row}

class MultiSources(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.target=str(Path(self.tmp.name)/'source.db')

    def test_exact_game_identity_and_points_total(self):
        game=m.sportscore_game(nba_row(),"nba",NOW)
        d=box_detail()
        self.assertEqual(len(m.box_score(d,game,NOW)["players"]),10)
        d["match"]["time"]=(NOW-timedelta(days=2)).isoformat()
        self.assertIsNone(m.box_score(d,game,NOW))
        d=box_detail()
        d["match"]["box_score"]["home"][0]["pts"]=100
        self.assertIsNone(m.box_score(d,game,NOW))

    def test_native_id_survives_date_listing_and_conflict(self):
        a=nba_row(); a["id"]="provider-id1"
        b=nba_row()
        self.assertEqual(next(iter(m.safe_games([a,b],"nba",NOW).values()))["detail_id"],"provider-id1")
        self.assertEqual(next(iter(m.safe_games([b,a],"nba",NOW).values()))["detail_id"],"provider-id1")
        c=nba_row(); c["id"]="provider-id2"
        self.assertNotIn("detail_id",next(iter(m.safe_games([a,c,b],"nba",NOW).values())))
        d=box_detail(); d["match"]["id"]="provider-id2"
        self.assertIsNone(m.box_score(d,m.sportscore_game(a,"nba",NOW),NOW))

    def test_dated_fixtures_validate_utc_and_rotate_missing_boxes(self):
        now=NOW
        older=nba_row(); older["time"]=(now-timedelta(days=2)).isoformat()
        older["id"]="older-native"
        recent=nba_row()
        game=m.sportscore_game(recent,"nba",now)
        calls=[]
        def fake(endpoint,**params):
            if endpoint=="matches":
                return {"matches":[recent]}
            if endpoint=="standings":
                return {"competition_slug":m.SCOPES["nba"][2],"tables":[]}
            if endpoint=="fixtures":
                day=params["date"]
                if day==now.date().isoformat():
                    rows=[recent]
                elif day==(now-timedelta(days=2)).date().isoformat():
                    rows=[older]
                elif day==(now-timedelta(days=1)).date().isoformat():
                    # The wrong UTC date cannot be accepted.
                    rows=[recent]
                else:
                    rows=[]
                return {"sport":"basketball","date":day,"count":len(rows),"matches":rows}
            if endpoint=="match":
                calls.append(params)
                if params.get("id")=="older-native":
                    # Mismatched date must never attach a different box.
                    return box_detail()
                return box_detail()
            raise AssertionError(endpoint)
        with patch.object(m,"sc",side_effect=fake),patch.object(m,"NBA_LOOKBACK",timedelta(days=3)),patch.object(m,"NBA_BOX_LIMIT",1):
            first=m.collect_sportscore("nba",now)
            self.assertEqual(len(first["games"]),2)
            self.assertEqual(first["dates_read"],3)
            self.assertEqual(first["dates_expected"],4)
            self.assertTrue(first["partial"])
            self.assertEqual(calls[0]["id"],"older-native")
            self.assertFalse(any("box" in g for g in first["games"]))
            self.assertIn(m.sportscore_game(older,"nba",now)["id"],first["box_attempts"])
            second=m.collect_sportscore("nba",now,first)
            self.assertIn("slug",calls[1])
            self.assertEqual([g["id"] for g in second["games"] if "box" in g],[game["id"]])
            self.assertFalse(any("detail_id" in g for g in second["games"]))

    def test_recent_box_reserve_keeps_historical_backfill_and_total_budget(self):
        def fixture(key,delay,native=False):
            return {"id":key,"status":"finished","start":(NOW-timedelta(days=delay)).isoformat(),
                    **({"detail_id":key} if native else {"detail_slug":key})}
        older=[fixture("old-"+str(i),30+i%40,True) for i in range(100)]
        recent=[fixture("recent-"+str(i),1+i%10) for i in range(20)]
        # Even when all recent slugs were attempted, their limited reserve
        # advances near-term coverage without consuming the historical budget.
        previous={g["id"]:(NOW-timedelta(hours=6)).isoformat() for g in recent}
        games={g["id"]:g for g in older+recent}
        picked=m.prioritize_nba_boxes(games,previous,NOW)
        self.assertEqual(len(picked),m.NBA_BOX_LIMIT)
        self.assertEqual(len({g["id"] for g in picked}),m.NBA_BOX_LIMIT)
        self.assertEqual(sum(g["id"].startswith("recent-") for g in picked),m.NBA_RECENT_RESERVE)
        self.assertEqual(sum(g["id"].startswith("old-") for g in picked),60)
        # Unused reserve is immediately filled by archive candidates.
        games={g["id"]:g for g in older+recent[:3]}
        picked=m.prioritize_nba_boxes(games,previous,NOW)
        self.assertEqual(len(picked),75)
        self.assertEqual(sum(g["id"].startswith("recent-") for g in picked),3)

    def test_older_fixtures_beyond_sixty_days_supported(self):
        row=nba_row(); row["time"]=(NOW-timedelta(days=69)).isoformat()
        self.assertIsNotNone(m.sportscore_game(row,"nba",NOW))
        row["time"]=(NOW-timedelta(days=91)).isoformat()
        self.assertIsNone(m.sportscore_game(row,"nba",NOW))

    def test_football_detail_metrics_and_identity(self):
        row=nba_row(); row.update(competition_slug="english-premier-league",home_score="2",away_score="0",url="/football/match/club-a-vs-club-b/abc/")
        game=m.sportscore_game(row,"epl",NOW)
        row.update(stats=[dict(label="Corners",home=0,away=4),dict(label="Shots on Target",home=3,away=5),
                          dict(label="Ball Possession",home=40,away=60),dict(label="Shots off Target",home=1,away=2),
                          dict(label="Shots off Target",home=2,away=2)],
                   incidents=[dict(type="Goal",side="home",time=15,player="Player A",home_score=1,away_score=0)],
                   odds={"secret":123})
        d=m.football_detail(row,game,"epl",NOW)
        self.assertEqual(d["metrics"]["Córners"],[0,4])
        self.assertNotIn("Remates fuera",d["metrics"])
        self.assertNotIn("Remates totales",d["metrics"])
        self.assertEqual(d["events"][0]["player"],"Player A")
        self.assertNotIn("odds",json.dumps(d))
        self.assertIsNone(m.football_detail(dict(row,home_score="3"),game,"epl",NOW))

    def test_conflicting_results_not_counted(self):
        a=nba_row(); b=nba_row(); b["home_score"]="12"
        self.assertEqual(len(m.safe_games([a,a],"nba",NOW)),1)
        self.assertEqual(m.safe_games([a,b,a],"nba",NOW),{})

    def test_future_result_and_other_league_rejected(self):
        a=nba_row();a["time"]=(NOW+timedelta(hours=3)).isoformat()
        self.assertIsNone(m.sportscore_game(a,"nba",NOW))
        a=nba_row();a["competition_slug"]="college"
        self.assertIsNone(m.sportscore_game(a,"nba",NOW))

    def test_partial_box_and_dnp_excluded(self):
        game=m.sportscore_game(nba_row(),"nba",NOW);d=box_detail()
        d["match"]["box_score"]["home"][0]["min"]="0"
        self.assertIsNone(m.box_score(d,game,NOW))

    def test_cache_expiry_reserve_and_scope_separation(self):
        data={"games":[m.sportscore_game(nba_row(),"nba",NOW)],"partial":False}
        with patch.object(m,"collect_sportscore",return_value=data) as sc:
            one=m.refresh(self.target,"nba",NOW)
            two=m.refresh(self.target,"nba",NOW+timedelta(minutes=1))
            self.assertEqual(one,two)
            self.assertEqual(sc.call_count,1)
            self.assertIsNone(m.read_cache(self.target,"bundesliga",NOW))
            self.assertIsNone(m.read_cache(self.target,"nba",NOW+m.TTL))
        with db_session(self.target) as db:
            raw=db.execute("SELECT data FROM model_cache WHERE name=?", (m.cache_name("nba"),)).fetchone()["data"]
        self.assertNotIn("home_logo",raw)
        with patch.object(m,"collect_sportscore",side_effect=RuntimeError):
            self.assertIsNotNone(m.refresh(self.target,"nba",NOW+timedelta(hours=7)))
            self.assertIsNone(m.refresh(self.target,"nba",NOW+timedelta(hours=37)))

    def test_openliga_final_result_only(self):
        row=dict(matchID=1,leagueShortcut="bl1",leagueSeason=2026,
            matchDateTimeUTC=(NOW-timedelta(days=1)).isoformat(),
            team1=dict(teamId=1,teamName="A",teamIconUrl="https://x.example"),
            team2=dict(teamId=2,teamName="B"),matchIsFinished=True,
            matchResults=[dict(resultTypeID=1,pointsTeam1=1,pointsTeam2=0),
                          dict(resultTypeID=2,pointsTeam1=2,pointsTeam2=1)])
        with patch.object(m,"get_json",return_value=[row,row]):
            d=m.collect_openliga(NOW)
        self.assertEqual(len(d["games"]),1)
        self.assertEqual(d["games"][0]["score"],[2,1])
        self.assertNotIn("teamIconUrl",json.dumps(d))

    def test_no_duplicate_primary_or_fabricated_odds(self):
        final=m.sportscore_game(nba_row(),"nba",NOW)
        future=nba_row();future["time"]=(NOW+timedelta(hours=4)).isoformat();future["status"]="upcoming"
        future=m.sportscore_game(future,"nba",NOW)
        primary=[{"home":"A","away":"B","market":{"real":True}}]
        up,done,used=m.supplement_matchday("nba",NOW,primary,[],{"games":[final,future]})
        self.assertEqual(up,primary)
        self.assertTrue(used)
        self.assertNotIn("market",done[0])
        up,done,used=m.supplement_matchday("nba",NOW,[],[],{"games":[final,future]})
        self.assertEqual(len(up),1)
        self.assertEqual(len(done),1)

    def test_trends_observed_not_missing_or_transfers(self):
        g=m.sportscore_game(nba_row(),"nba",NOW)
        g["box"]=m.box_score(box_detail(),g,NOW)
        p=m.trend_rows([g])
        self.assertEqual(len(p),10)
        self.assertEqual(p[0]["count"],1)
        self.assertEqual(p[0]["pts"],3)

    def test_persistent_cache_uses_existing_day_database(self):
        with patch.dict(os.environ,{"GOLDEN_SUPPLEMENTAL_DB":"","GOLDEN_DAY_DATABASE_URL":"postgresql://day","DATABASE_URL":"postgresql://general"}):
            self.assertEqual(m.cache_target(),"postgresql://day")

    @unittest.skipUnless(os.getenv("GTA_TEST_POSTGRES_URL"),"PostgreSQL CI only")
    def test_postgres_existing_cache_without_ddl(self):
        from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
        import uuid, psycopg
        from psycopg import sql
        url=os.environ["GTA_TEST_POSTGRES_URL"]
        schema="gta_supplemental_"+uuid.uuid4().hex
        with psycopg.connect(url,autocommit=True) as root:
            root.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            try:
                u=urlsplit(url)
                params=dict(parse_qsl(u.query));params["options"]="-csearch_path="+schema
                scoped=urlunsplit((u.scheme,u.netloc,u.path,urlencode(params),u.fragment))
                with db_session(scoped) as db:
                    db.execute("CREATE TABLE model_cache(name TEXT PRIMARY KEY,updated TEXT NOT NULL,data TEXT NOT NULL)")
                data={"games":[m.sportscore_game(nba_row(),"nba",NOW)],"partial":False}
                with patch.object(m,"collect_sportscore",return_value=data) as collect:
                    self.assertEqual(m.refresh(scoped,"nba",NOW)["games"],data["games"])
                    self.assertEqual(m.refresh(scoped,"nba",NOW+timedelta(minutes=1))["games"],data["games"])
                    self.assertEqual(collect.call_count,1)
                    self.assertIsNone(m.read_cache(scoped,"bundesliga",NOW))
            finally:
                root.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))

    def test_public_view_attribution_and_invalid_scope(self):
        app=Flask(__name__,template_folder=str(Path(__file__).resolve().parents[1]/"public"))
        app.add_url_rule("/datos/",view_func=m.page)
        with patch.object(m,"schedule"), patch.object(m,"get_snapshot",return_value=None):
            client=app.test_client()
            for scope,credit in (("nba",b"Powered by SportScore"),("bundesliga",b"OpenLigaDB")):
                response=client.get("/datos/?liga="+scope)
                self.assertEqual(response.status_code,200)
                self.assertIn(credit,response.data)
            self.assertEqual(client.get("/datos/?liga=unknown").status_code,404)

if __name__=="__main__":
    unittest.main()

