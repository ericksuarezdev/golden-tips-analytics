"""OpenFootball cup snapshots. Scores refer to 90 minutes, excluding shootouts."""
import json
import re
from datetime import date, datetime, timezone
from pathlib import Path

SOURCES = {
  "mundial": [
    "Mundial 2026",
    "worldcup.json",
    "2026/worldcup.json",
    104
  ],
  "clubes": [
    "Mundial de Clubes 2025",
    "worldcup.json",
    "2025/clubworldcup.json",
    64
  ],
  "lib2026": [
    "Libertadores 2026",
    "south-america",
    "copa-libertadores/2026_copal.txt",
    126
  ],
  "lib2025": [
    "Libertadores 2025",
    "south-america",
    "copa-libertadores/2025_copal.txt",
    155
  ],
  "lib2024": [
    "Libertadores 2024",
    "south-america",
    "copa-libertadores/2024_copal.txt",
    155
  ],
  "ucl2025-26": [
    "Champions 2025-26",
    "champions-league",
    "2025-26/cl.txt",
    189
  ],
  "ucl2024-25": [
    "Champions 2024-25",
    "champions-league",
    "2024-25/cl.txt",
    189
  ]
}

MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def record(day, home, away, score, awarded=False):
    if not all(isinstance(t, str) and 0 < len(t.strip()) <= 100 and t != "N.N."
               and t.isprintable() for t in (home, away)) or home == away:
        raise ValueError("Invalid team")
    if not isinstance(score, (list, tuple)) or len(score) != 2 or not all(
            type(n) is int and 0 <= n <= 30 for n in score):
        raise ValueError("Invalid score")
    return [date.fromisoformat(day).isoformat(), home, away, *score, awarded]


def parse_text(raw):
    year = day = None
    for line in raw.splitlines():
        header = re.fullmatch(r"  (Mon|Tue|Wed|Thu|Fri|Sat|Sun) ([A-Za-z]{3}) (\d+)(?: (\d{4}))?", line.rstrip())
        if header:
            weekday, month, number, explicit = header.groups()
            year = int(explicit) if explicit else year
            day = date(year, MONTHS.index(month)+1, int(number))
            if day.weekday() != "Mon Tue Wed Thu Fri Sat Sun".split().index(weekday):
                raise ValueError("Date mismatch")
        if " v " not in line:
            continue
        match = re.fullmatch(r"(?:\d\d:\d\d\s+)?(.+? \([A-Z]{3}\))\s+v (.+? \([A-Z]{3}\))\s+(.+)", line.strip())
        if not match:
            if re.search(r"\d+-\d+", line):
                raise ValueError("Unknown fixture format")
            continue
        home, away, result = match.groups()
        if "pen." in result or "a.e.t." in result:
            ft = re.search(r"\((\d+)-(\d+)(?:, \d+-\d+)?\)$", result)
        else:
            ft = re.fullmatch(r"(\d+)-(\d+)(?:\s+\(\d+-\d+\)|\s+\[awarded\])?", result)
        if not ft or day is None:
            raise ValueError("Missing regulation score: " + result)
        yield record(day.isoformat(), home, away, list(map(int, ft.groups())), "[awarded]" in result)


def parse(key, raw):
    if SOURCES[key][2].endswith(".json"):
        rows = [record(m["date"], m["team1"], m["team2"], m["score"]["ft"])
                for m in json.loads(raw)["matches"]]
    else:
        rows = list(parse_text(raw))
    validate(key, rows)
    return sorted(rows, reverse=True)


def validate(key, rows):
    start = 2026 if key == "mundial" else 2025 if key == "clubes" else int(key[3:7])
    end = start + int(key.startswith("ucl"))
    limit = min(date(end, 12, 31), datetime.now(timezone.utc).date())
    seen = set()
    if not SOURCES[key][3] <= len(rows) <= 200:
        raise ValueError("Unexpected coverage")
    for day, home, away, a, b, awarded in rows:
        record(day, home, away, [a,b], awarded)
        if type(awarded) is not bool or not date(start,1,1) <= date.fromisoformat(day) <= limit:
            raise ValueError("Invalid result")
        team_days = {(day, home), (day, away)}
        if seen & team_days:
            raise ValueError("Duplicate match")
        seen.update(team_days)


def baseline():
    data = json.loads(Path(__file__).with_name("cups.json").read_text(encoding="utf-8"))
    for key in SOURCES:
        validate(key, data[key])
    return data
