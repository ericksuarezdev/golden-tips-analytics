import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch
from flask import Flask
from golden_data import multi_source as m
from golden_data.journal_validation import report

NOW = datetime(2026, 12, 27, tzinfo=timezone.utc)


class DataExpansion(unittest.TestCase):
    def game(self, day):
        player = dict(team_key="a", team="A", name="Player", minutes=24, pts=12, reb=4, ast=3,
                      fgm=1, fga=2 if day==0 else 8, ftm=0, fta=0)
        return dict(start=(NOW-timedelta(days=day+1)).isoformat(), status="finished",
                    home="A", away="B", score=[70,60], box=dict(players=[player]))

    def test_weighted_and_missing(self):
        games=[self.game(i) for i in range(12)]
        player=m.trend_rows(games,10)[0]
        self.assertEqual(player["count"],10)
        self.assertEqual(player["pra"],19)
        self.assertEqual(player["shooting"][0]["pct"],13.5)
        self.assertEqual(player["shooting"][1]["n"],0)
        self.assertIsNone(player["shooting"][2]["pct"])
        self.assertEqual(m.trend_rows(games,20)[0]["count"],12)

    def test_player_page(self):
        app=Flask(__name__,template_folder=str(Path(__file__).resolve().parents[1]/"public"))
        app.add_url_rule("/datos/", view_func=m.page)
        with patch.object(m,"schedule"), patch.object(m,"get_snapshot",return_value=dict(
                games=[self.game(i) for i in range(7)],captured=NOW.isoformat())):
            c=app.test_client()
            for n,count in (("10",7),("bad",5)):
                response=c.get("/datos/?liga=nba&ventana="+n)
                self.assertEqual(response.status_code,200)
                self.assertIn(f"N={count}",response.get_data(as_text=True))
                self.assertIn(b"PRA",response.data)

    def test_second_division_isolated(self):
        row=dict(matchID=1, leagueShortcut="bl2",leagueSeason=2026,
                 matchDateTimeUTC=(NOW+timedelta(days=1)).isoformat(),
                 team1=dict(teamId=1,teamName="A"),team2=dict(teamId=2,teamName="B"))
        with patch.object(m,"get_json",return_value=[row,dict(row,leagueShortcut="bl1",matchID=2)]) as get:
            self.assertEqual(len(m.collect_openliga(NOW,"bundesliga2")["games"]),1)
            self.assertIn("/bl2/2026",get.call_args.args[0])
        self.assertNotEqual(m.cache_name("bundesliga"),m.cache_name("bundesliga2"))

    def test_no_lookahead_or_repeated_final(self):
        row=dict(source="the-odds-api",league="nba",kind="scores",external_id="a",
                 start_time="2026-12-20T12:00:00Z",observed_at="2026-12-21T03:00:00Z",
                 home_team="A",away_team="B",payload='{"score":[90,83]}')
        changed=dict(row,payload='{"score":[90,84]}',observed_at="2026-12-28T00:00:00Z")
        r=report([row,row,changed,dict(row,observed_at="2026-12-20T12:00:00Z")],NOW)
        self.assertEqual(r["rejected"],1)
        self.assertEqual(r["leagues"]["nba"]["events"],1)
        self.assertNotIn("brier",r["leagues"]["nba"]["sports"][0])
        self.assertEqual(report([row,changed],NOW+timedelta(days=2))["conflicts"],1)

    def test_nba_cutoff_and_unchanged_future(self):
        row=dict(competition_slug="national-basketball-association",status="finished",
                 home_slug="team-a",away_slug="team-b",home="Team A",away="Team B",
                 home_score="80",away_score="75",time=(NOW-timedelta(days=45)).isoformat())
        self.assertIsNotNone(m.sportscore_game(row,"nba",NOW))
        row["time"]=(NOW-timedelta(days=89)).isoformat()
        self.assertIsNotNone(m.sportscore_game(row,"nba",NOW))
        for days in (-91,16):
            row["time"]=(NOW+timedelta(days=days)).isoformat()
            self.assertIsNone(m.sportscore_game(row,"nba",NOW))

    def test_compare_identity_and_missing_stats(self):
        games=[self.game(day) for day in range(3)]
        player=games[0]["box"]["players"][0]
        games[0]["box"]["players"].append(dict(player,team_key="b",team="B",pts=23))
        roster=m.trend_rows(games)
        choices=m.comparison(roster,"","")["roster"]
        a,b=[key for key,title in choices]
        pair=m.comparison(roster[::-1],a,b)
        self.assertEqual([p["count"] for p in pair["pair"]],[3,1])
        self.assertEqual(pair["stats"][0][1:3],(12,23))
        self.assertIsNone(pair["pair"][0]["shooting"][1]["pct"])
        self.assertIsNone(m.comparison(roster,a,a)["pair"])
        self.assertIsNone(m.comparison(roster,a,"unknown")["pair"])
        self.assertEqual(m.comparison(roster+[dict(name="No stats",team="A",games=[])],"","")["roster"],choices)

