"""Date guard for historical ingestion; never deletes existing records."""
from datetime import date, datetime, timezone

def cutoff(today=None):
    today = today or datetime.now(timezone.utc).date()
    try:
        return today.replace(year=today.year-5)
    except ValueError:
        return today.replace(year=today.year-5, day=28)

def eligible(value, today=None):
    today = today or datetime.now(timezone.utc).date()
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return False
        value = value.astimezone(timezone.utc).date()
    elif isinstance(value, str):
        try:
            value = date.fromisoformat(value)
        except ValueError:
            return False
    return isinstance(value, date) and cutoff(today) <= value <= today
