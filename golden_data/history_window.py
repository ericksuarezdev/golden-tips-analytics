"""One rolling history policy; keep stored observations outside the active window.

NBA and EuroLeague seasons roll over July 1, consistent with Golden Data's season identifiers.
The caller supplies the relevant calendar date (America/Bogota for analysis).
Other sports retain a calendar-five-year window.
"""
from datetime import date


def history_start(today, sport):
    if sport in {"nba", "euroleague"}:
        current_start_year = today.year if today.month >= 7 else today.year - 1
        return date(current_start_year - 2, 7, 1)
    try:
        return today.replace(year=today.year - 5)
    except ValueError:  # Leap day.
        return today.replace(year=today.year - 5, day=28)

def nba_seasons(today):
    """Active labels, newest first; no substitution by older available data."""
    first=history_start(today,"nba").year
    return [f"{year}-{(year+1)%100:02d}" for year in range(first+2,first-1,-1)]

