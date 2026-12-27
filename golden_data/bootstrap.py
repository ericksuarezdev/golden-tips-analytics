"""Seed a dedicated Golden Data database with the reviewed CC0 snapshot."""
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from app.db import db_session
from golden_data import initialize
from golden_data.approved_sources import register_openfootball
from golden_data.environments import targets
from golden_data.import_json import import_file


def seed_football(target):
    initialize(target)
    with db_session(target) as con:
        source = con.execute("SELECT approved FROM gd_sources WHERE source_id=?", ("openfootball-json",)).fetchone()
    if not source:
        register_openfootball(target)
    elif not source["approved"]:
        return
    data = Path(__file__).with_name("data") / "openfootball.json.gz"
    groups = json.loads(gzip.decompress(data.read_bytes()))
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "matches.json"
        for group, matches in groups.items():
            league, season = group.split("/")
            with db_session(target) as con:
                if con.execute("SELECT 1 FROM gd_matches WHERE source_id=? AND competition_id=? AND season=? LIMIT 1",
                               ("openfootball-json", league, season)).fetchone():
                    continue
            path.write_text(json.dumps(matches), encoding="utf8")
            print(group, import_file(target, path, "openfootball-json", league, season))





def seed_profiles(target):
    """Read only the reviewed JSON archive, never scripts or demo generators."""
    import re
    from golden_data.sync_openfootball import LEAGUES
    html = (Path(__file__).parents[1] / "public/index.html").read_text(encoding="utf8")
    archive = json.loads(re.search(r'<script type="application/json" id="archive">(.*?)</script>', html, re.S)[1])
    leagues = {code: name for name, code in LEAGUES.items()}
    for dataset in archive:
        nba = dataset["sport"] == "nba"
        if nba:
            source, league = "538-nba", "nba"
            license_name = "CC BY 4.0"
            license_url = "https://creativecommons.org/licenses/by/4.0/"
            url = "https://github.com/fivethirtyeight/data"
        elif "events" in dataset:
            league = leagues[dataset["id"].split("-")[0]]
            source, url = "scorers-" + league, dataset["sourceGoals"]
            license_name = "CC0-1.0"
            license_url = "https://creativecommons.org/publicdomain/zero/1.0/"
        else:
            continue
        season = dataset["season"]
        with db_session(target) as con:
            con.execute("INSERT INTO gd_sources VALUES (?,?,?,?,?,1) ON CONFLICT DO NOTHING",
                        (source, url, license_name, license_url, "2026-12-26"))
            if not con.execute("SELECT 1 FROM gd_sources WHERE source_id=? AND approved=1", (source,)).fetchone():
                continue
            if con.execute("SELECT 1 FROM gd_profiles WHERE source_id=? AND season=? LIMIT 1", (source, season)).fetchone():
                continue
        if nba:
            matches = [dict(date=d,team1=h,team2=a,score=[x,y]) for d,h,a,x,y in dataset["rows"]]
            with TemporaryDirectory() as tmp:
                path = Path(tmp) / "nba.json"
                path.write_text(json.dumps(matches), encoding="utf8")
                import_file(target, path, source, league, season)
            profiles = {(pid, name, team): [war, total, off, defense, minutes, poss]
                        for name, team, minutes, poss, off, defense, total, war, pid in dataset["profiles"]}
        else:
            profiles = {}
            for index, events in dataset["events"].items():
                match = dataset["rows"][int(index)]
                for side, number, minute, tag in events:
                    if tag == "og":
                        continue
                    player = (str(number), dataset["scorers"][number], match[1 + side])
                    counts = profiles.setdefault(player, [0, 0])
                    counts[0] += 1
                    counts[1] += int(tag == "p")
        with db_session(target) as con:
            for (pid, name, team), metrics in profiles.items():
                con.execute("INSERT INTO gd_profiles VALUES (?,?,?,?,?,?,?) ON CONFLICT DO NOTHING",
                            (source, league, season, pid, name, team, json.dumps(metrics)))


def seed_playoffs(target):
    seasons = json.loads(Path(__file__).with_name("postseason.json").read_text(encoding="utf8"))
    for year, dataset in seasons.items():
        source = f"wikipedia-nba-{year}"
        url = f"https://en.wikipedia.org/w/index.php?oldid={dataset['revision']}"
        with db_session(target) as con:
            con.execute("INSERT INTO gd_sources VALUES (?,?,?,?,?,1) ON CONFLICT DO NOTHING",
                        (source, url, "CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/", "2026-12-26"))
            if not con.execute("SELECT 1 FROM gd_sources WHERE source_id=? AND approved=1", (source,)).fetchone():
                continue
            if con.execute("SELECT COUNT(*) AS n FROM gd_matches WHERE source_id=?", (source,)).fetchone()["n"] == len(dataset["matches"]):
                continue
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "postseason.json"
            path.write_text(json.dumps(dataset["matches"]), encoding="utf8")
            import_file(target, path, source, "nba-playoffs", f"{int(year)-1}-{year[-2:]}")


def seed_nba(target):
    from golden_data.import_json import key
    data = json.loads(gzip.decompress(Path(__file__).with_name("nba.json.gz").read_bytes()))
    for year, dataset in data.items():
        season = f"{int(year)-1}-{year[-2:]}"
        source = "wiki-regular-" + year
        with db_session(target) as con:
            con.execute("INSERT INTO gd_sources VALUES (?,?,?,?,?,1) ON CONFLICT DO NOTHING",
                        (source, f"https://en.wikipedia.org/wiki/{int(year)-1}–{year[-2:]}_NBA_season",
                         "CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/", "2026-12-26"))
            if not con.execute("SELECT 1 FROM gd_sources WHERE source_id=? AND approved=1", (source,)).fetchone():
                continue
            count = con.execute("SELECT COUNT(*) AS n FROM gd_matches WHERE source_id=?", (source,)).fetchone()["n"]
        if count != len(dataset["games"]):
            matches = [dict(date=day, team1=h, team2=a, score=[x,y]) for day,h,a,x,y in dataset["games"]]
            with TemporaryDirectory() as tmp:
                path = Path(tmp) / "games.json"
                path.write_text(json.dumps(matches), encoding="utf8")
                import_file(target, path, source, "nba", season)
        with db_session(target) as con:
            imported = con.execute("SELECT COUNT(*) AS n FROM gd_profiles WHERE source_id=?", (source,)).fetchone()["n"]
            if imported == len(dataset["players"]):
                continue
            has_playoffs = con.execute(
                "SELECT 1 FROM gd_seasons WHERE competition_id=? AND season=?", ("nba-playoffs",season)).fetchone()
            for phase, name, team, *stats in dataset["players"]:
                league = "nba" if phase == "regular season" else "nba-playoffs"
                if league == "nba-playoffs" and not has_playoffs:
                    continue
                con.execute("INSERT INTO gd_profiles VALUES (?,?,?,?,?,?,?) ON CONFLICT DO NOTHING",
                            (source, league, season, key(team,name), name, team, json.dumps(stats)))


def seed(target):
    seed_football(target)
    seed_profiles(target)
    seed_playoffs(target)
    seed_nba(target)
    from golden_data.seed_cups import seed_additional_cups
    seed_additional_cups(target)


if __name__ == "__main__":
    seed(targets()["production"])
