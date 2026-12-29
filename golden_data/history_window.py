"""One rolling history policy; keep stored observations outside the active window.

NBA seasons roll over July 1, consistent with Golden Data's season identifiers.
The caller supplies the relevant calendar date (America/Bogota for analysis).
Other sports retain a calendar-five-year window.
"""
from datetime import date


def history_start(today, sport):
    if sport == "nba":
        current_start_year = today.year if today.month >= 7 else today.year - 1
        return date(current_start_year - 2, 7, 1)
    try:
        return today.replace(year=today.year - 5)
    except ValueError:  # Leap day.
        return today.replace(year=today.year - 5, day=28)
