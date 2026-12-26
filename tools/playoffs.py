"""Build the attributed NBA postseason snapshot from local Wikipedia HTML."""
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from bs4 import BeautifulSoup


def parse(path, year):
    raw = path.read_text()
    revision = re.search(r'wgRevisionId":(\d+)', raw)[1]
    games = []
    series = defaultdict(Counter)
    for block in BeautifulSoup(raw, "html.parser").find_all("div"):
        tables = block.find_all("table", recursive=False)
        if len(tables) != 5 or "Scoring by quarter" not in tables[3].get_text():
            continue
        date = re.search(r"(April|May|June) \d+", tables[1].get_text(" ", strip=True))[0]
        day = datetime.strptime(f"{date} {year}", "%B %d %Y").date().isoformat()
        rows = tables[3].find_all("tr")
        score = rows[0].get_text(" ", strip=True).split(" (")[0]
        match = re.fullmatch(r"(.+?) (\d+)\s*, (.+?) (\d+)", score)
        if not match:
            raise ValueError(score)
        away, a, home, h = match.groups()
        a, h = int(a), int(h)
        periods = re.findall(r"(\d+)\s*[–-]\s*(\d+)", rows[1].get_text(" ", strip=True))
        if [sum(map(int, col)) for col in zip(*periods)] != [a, h]:
            raise ValueError((day, score, periods))
        series[tuple(sorted([home, away]))][home if h > a else away] += 1
        games.append(dict(date=day,team1=home,team2=away,score=[h,a]))
    if len(series) != 15 or any(max(s.values()) != 4 or sum(s.values()) > 7 for s in series.values()):
        raise ValueError(f"Incomplete postseason {year}")
    print(year, len(games), "verified scores")
    return dict(revision=revision,matches=sorted(games,key=lambda m:m["date"]))


if __name__ == "__main__":
    data = {year: parse(Path(sys.argv[1])/f"play{year}",year) for year in (2022,2023,2024,2025,2026)}
    Path("golden_data/postseason.json").write_text(json.dumps(data, ensure_ascii=False, indent=1)+"\n")
