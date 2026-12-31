import csv, gzip, io, json, os, tempfile, unittest, zipfile
from datetime import datetime, timezone
from pathlib import Path
from golden_data import open_history as h
from app.db import db_session

NOW=datetime(2026,12,27,21,tzinfo=timezone.utc)

def csv_bytes(fields,rows):
    buf=io.StringIO()
    w=csv.DictWriter(buf,fieldnames=fields)
    w.writeheader(); w.writerows(rows)
    return buf.getvalue().encode()

def fixture():
    fields="game_id season game_type gameday away_team home_team away_score home_score".split()
    r=dict(zip(fields,["2026_01_A_B",2026,"REG","2026-09-08","A","B",21,24]))
    return csv_bytes(fields,[r,dict(r,game_id="future",gameday="2026-12-28"),dict(r,game_id="old",gameday="2020-01-01"),dict(r,game_id="old-season",season=2023,gameday="2024-02-11")])

def player_fixture():
    fields=["player_id","player_display_name","position","season","game_id","team","opponent_team",*h.COUNTS]
    return gzip.compress(csv_bytes(fields,[dict(player_id="00-1",player_display_name="Player A",
        position="QB",season=2026,game_id="2026_01_A_B",team="A",opponent_team="B",attempts=0,passing_yards=-2)]))

class OpenHistoryTests(unittest.TestCase):
    def verify(self,target):
        raw=fixture(); games=h.nfl_games(raw,NOW.date())
        self.assertEqual(len(games),1)
        h.save(target,"nflverse","games",2026,h.NFL_GAMES,raw,games.values(),NOW)
        payload=player_fixture()
        players=h.nfl_players(payload,games,2026)
        self.assertEqual(len(players),1)
        metrics=json.loads(next(iter(players.values()))[-1])
        self.assertEqual(metrics,{"attempts":0,"passing_yards":-2})
        for _ in range(2):
            h.save(target,"nflverse","players",2026,h.NFL+"stats_player/stats_player_week_2026.csv.gz",payload,players.values(),NOW)
        games,players,batches=h.coverage(target,NOW.date())
        self.assertEqual(games[0]["games"],1)
        self.assertEqual(players[2026]["player_games"],1)
        self.assertEqual(len(batches),2)

    def test_sqlite_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            target=str(Path(d)/"history.db")
            h.init_local(target); self.verify(target)

    def test_archived_games_outside_active_window_remain_stored(self):
        with tempfile.TemporaryDirectory() as d:
            target=str(Path(d)/"window.db")
            h.init_local(target)
            for source,sport,season,day,gid in [
                ("nflverse","nfl",2023,"2024-02-11","nfl-old"),
                ("nflverse","nfl",2024,"2025-02-09","nfl-new"),
                ("retrosheet","mlb",2023,"2023-09-01","mlb-old"),
                ("retrosheet","mlb",2024,"2024-04-01","mlb-new"),
            ]:
                row=(source,gid,sport,season,day,"REG","A","B",3,1,"{}")
                h.save(target,source,"games",season,"https://example.invalid",b"fixture",[row],NOW)
            games,players,batches=h.coverage(target,NOW.date())
            self.assertEqual({(g["sport"],g["season"]) for g in games},{("nfl",2024),("mlb",2024)})
            self.assertEqual(len(batches),2)
            with db_session(target) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM golden_open_games").fetchone()[0],4)

    def test_mlb_columns(self):
        row=[""]*161
        for i,v in {0:"20260401",1:"0",3:"NYA",6:"BOS",9:"2",10:"3",21:"30",22:"4",49:"31",50:"7"}.items():
            row[i]=v
        buf=io.StringIO(); csv.writer(buf).writerow(row)
        blob=io.BytesIO()
        with zipfile.ZipFile(blob,"w") as z:
            z.writestr("GL2026.TXT",buf.getvalue())
        out=next(iter(h.mlb_games(blob.getvalue(),NOW.date(),2026).values()))
        self.assertEqual(out[8:10],(3,2))
        self.assertEqual(json.loads(out[-1]),{"away":{"at_bats":30,"hits":4},"home":{"at_bats":31,"hits":7}})

    @unittest.skipUnless(os.getenv("GTA_TEST_POSTGRES_URL"),"PostgreSQL CI only")
    def test_postgres_idempotent(self):
        import uuid, psycopg
        from psycopg import sql
        from urllib.parse import urlsplit,urlunsplit,parse_qsl,urlencode
        base=os.environ["GTA_TEST_POSTGRES_URL"]
        schema="open_history_"+uuid.uuid4().hex
        with psycopg.connect(base,autocommit=True) as root:
            root.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            try:
                u=urlsplit(base); params=dict(parse_qsl(u.query));params["options"]="-csearch_path="+schema
                target=urlunsplit((u.scheme,u.netloc,u.path,urlencode(params),u.fragment))
                with db_session(target) as db:
                    for stmt in (Path(__file__).parents[1]/"scripts/provision_open_history.sql").read_text().split(";"):
                        if stmt.strip(): db.execute(stmt)
                self.verify(target)
            finally:
                root.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


class DetailCoverageTests(unittest.TestCase):
    def test_source_scoped_window_and_counts(self):
        with tempfile.TemporaryDirectory() as d:
            target=str(Path(d)/"coverage.db")
            schema=(Path(__file__).parents[1]/"scripts/provision_detail_stats.sql").read_text()
            with db_session(target) as db:
                for stmt in schema.split(";"):
                    if stmt.strip(): db.execute(stmt)
                for source,competition,gid,day,home,away in [
                    ("dunkapi","nba","1","2026-12-27",101,90),
                    ("dunkapi","nba","2","2026-12-26",None,None),
                    ("dunkapi","nba","old","2024-06-30",90,91),
                    ("dunkapi","nba","future","2026-12-28",90,91),
                    ("puck-nightly","nhl","1","2024-10-12",None,None),
                    ("puck-nightly","nhl","old","2023-10-12",None,None),
                    ("puckapi","nhl","1","2024-10-12",None,None),
                ]:
                    db.execute("INSERT INTO golden_detail_games VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (source,competition,gid,day,"2026","H","A",home,away,"{}","https://example.org","https://example.org","r1",NOW.isoformat()))
                for source,competition,gid,pid in [
                    ("dunkapi","nba","1","a"),("dunkapi","nba","1","b"),
                    ("dunkapi","nba","old","a"),("dunkapi","nba","future","a"),
                    ("puck-nightly","nhl","1","a"),("puck-nightly","nhl","old","a"),
                ]:
                    db.execute("INSERT INTO golden_detail_players VALUES(?,?,?,?,?,?,?,?)",
                        (source,competition,gid,pid,pid,"H","{}",NOW.isoformat()))
            rows={r["source"]:r for r in h.detail_coverage(target,NOW.date())}
            self.assertEqual((rows["dunkapi"]["games"],rows["dunkapi"]["finals"],rows["dunkapi"]["games_with_players"],rows["dunkapi"]["player_rows"]),(2,1,1,2))
            self.assertEqual(rows["dunkapi"]["first_day"],"2026-12-26")
            self.assertEqual((rows["puck-nightly"]["games"],rows["puck-nightly"]["finals"],rows["puck-nightly"]["player_rows"]),(1,0,1))
            self.assertEqual(rows["puckapi"]["games_with_players"],0)
            self.assertEqual(rows["puckapi"]["player_rows"],0)
            with db_session(target) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM golden_detail_games").fetchone()[0],7)
