"""Collect normalized game observations and player averages from local season pages."""
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from lxml import html

root = Path(sys.argv[1])
teams = json.loads((root / "teams.json").read_text())


def text(node):
    return " ".join(node.text_content().split())


def team_for(cell):
    title = " ".join(cell.xpath(".//a/@title"))
    for team in teams:
        if team in title:
            return team
    short = text(cell).replace("@", "").strip().removeprefix("at ")
    for team in teams:
        if team.startswith(short+" ") and short not in ("Los Angeles","LA"):
            return team
    if "Clippers" in short:
        return "Los Angeles Clippers"
    if "Lakers" in short:
        return "Los Angeles Lakers"


def extract(path, year, team):
    raw = path.read_text()
    page = html.fromstring(raw)
    revision = re.search(r'wgRevisionId":(\d+)',raw)[1]
    games, players = [], []
    for row in page.xpath("//table[contains(@class,'wikitable')]//tr"):
        cells = row.xpath("./td")
        if len(cells)<4 or not text(cells[0]).isdigit():
            continue
        number, day, opponent, score = map(text,cells[:4])
        day = re.sub(r"^(\d+) ([A-Za-z]+)$", r"\2 \1", day)
        date = re.search(r"(October|November|December|January|February|March|April) (\d+)",day)
        points = re.search(r"([WL])\s*(\d+)\s*[−–-]\s*(\d+)",score)
        if not date or not points:
            continue
        other = team_for(cells[2])
        if not other or other==team:
            continue
        dt = datetime.strptime(date[0]+" 2000","%B %d %Y")
        dt = dt.replace(year=year-int(dt.month>=10))
        first,last = {2022:(19,10),2023:(18,9),2024:(24,14),2025:(22,13),2026:(21,12)}[year]
        if not f"{year-1}-10-{first}" <= dt.date().isoformat() <= f"{year}-04-{last:02}":
            continue
        if dt.date().isoformat() in ("2023-12-09","2024-12-17","2025-12-16"):
            continue
        x,y = int(points[2]),int(points[3])
        if (x>y)!=(points[1]=="W") or x==y:
            continue
        games.append([dt.date().isoformat(),other,x,y,"@" in opponent or opponent.startswith("at ")])
    for table in page.xpath("//table[contains(@class,'wikitable')]"):
        section = table.xpath("preceding::*[self::h2 or self::h3 or self::h4][1]")
        heading = text(section[0]).lower().removesuffix(" statistics") if section else ""
        if heading == "playoff": heading = "playoffs"
        if heading not in ("regular season","playoffs"):
            continue
        headings = [text(c) for c in table.xpath(".//tr/th")]
        if not all(h in headings for h in ("GP","MPG","RPG","APG","PPG")):
            continue
        for row in table.xpath(".//tr"):
            cells = [text(c) for c in row.xpath("./td|./th")]
            indexes = {12:(11,7,8,9,10,3,1),16:(15,11,12,13,14,10,2)}.get(len(cells))
            if not indexes or not cells[indexes[-1]].isdigit():
                continue
            name = cells[0].strip(" †‡*≠")
            try:
                stats=[float(cells[i]) for i in indexes]
            except ValueError:
                continue
            if name and 0 < stats[-1] <= (28 if heading=="playoffs" else 82) and all(0<=n<=60 for n in stats[:-1]):
                players.append([heading,name,team,*stats])
    return dict(revision=revision,games=games,players=players)


def collect(year):
    obs=defaultdict(list)
    profiles=[]
    revisions={}
    for i, team in enumerate(teams):
        path=root/f"{year}-{i}.html"
        if not path.exists():
            continue
        data=extract(path,year,team)
        revisions[team]=data["revision"]
        profiles.extend(data["players"])
        for day,other,x,y,away in data["games"]:
            key=tuple(sorted([team,other]))
            obs[(day,*key)].append((team,other,x,y,away))
    games=[]
    for (date,t1,t2),rows in sorted(obs.items()):
        # Keep only games corroborated by both team logs.
        team,other,x,y,away=rows[0]
        if (other,team,y,x,not away) not in rows:
            if len(revisions)==30:print("unpaired",date,rows)
            continue
        games.append([date,other,team,y,x] if away else [date,team,other,x,y])
    print(year,len(revisions),len(games),len(profiles),Counter(Counter(t for g in games for t in g[1:3]).values()))
    return dict(revisions=revisions,games=games,players=profiles)


if __name__=="__main__":
    seasons={y:collect(y) for y in range(2022,2027)}
    if all(len(d["revisions"]) == 30 for d in seasons.values()):
        import gzip
        Path("golden_data/nba.json.gz").write_bytes(gzip.compress(json.dumps(seasons,ensure_ascii=False).encode(),mtime=0))
    (root/"raw.json").write_text(json.dumps(seasons))
