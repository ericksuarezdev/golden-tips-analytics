"""Active history windows without destructive expiry.

Football keeps five rolling years. NBA, EuroLeague, NHL and NFL use July 1
as the season-year boundary, which keeps NFL winter playoffs in their season.
MLB, tennis and table tennis use calendar-year seasons. NBA keeps two seasons. Every other non-football sport keeps the current
season plus the previous two. Use the caller's relevant calendar date.
"""
from datetime import date


def history_start(today, sport):
    if sport in {"nba", "euroleague", "nhl", "nfl"}:
        current_start_year = today.year if today.month >= 7 else today.year - 1
        return date(current_start_year - (1 if sport == "nba" else 2), 7, 1)
    if sport in {"mlb", "tennis", "table_tennis"}:
        return date(today.year - 2, 1, 1)
    try:
        return today.replace(year=today.year - 5)
    except ValueError:  # Leap day.
        return today.replace(year=today.year - 5, day=28)


def nba_seasons(today):
    """Active labels, newest first; no substitution by older available data."""
    first=history_start(today,"nba").year
    return [f"{year}-{(year+1)%100:02d}" for year in range(first+1,first-1,-1)]
