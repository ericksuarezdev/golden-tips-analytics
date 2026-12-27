"""Evaluate observed finals by league. Never infer a result's availability."""
import json
from collections import defaultdict
from datetime import datetime, timezone
from app.engine.walkforward import evaluate


def instant(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("missing offset")
    return parsed.astimezone(timezone.utc)


def report(rows, as_of):
    if as_of.tzinfo is None:
        raise ValueError("missing cutoff offset")
    try:
        cutoff = as_of.replace(year=as_of.year-5)
    except ValueError:
        cutoff = as_of.replace(year=as_of.year-5, day=28)
    groups = defaultdict(list)
    rejected = 0
    for r in rows:
        if r["source"] != "the-odds-api" or r["kind"] != "scores":
            continue
        try:
            start, observed = instant(r["start_time"]), instant(r["observed_at"])
            if observed > as_of or start < cutoff:
                continue
            score = json.loads(r["payload"])["score"]
            if (start >= observed or not isinstance(score, list) or len(score) != 2
                    or any(type(v) is not int or not 0 <= v < 500 for v in score)
                    or not r["external_id"] or r["league"] not in ("nba","epl","laliga")):
                raise ValueError("invalid final")
            groups[r["league"], r["external_id"]].append(
                (observed, start, r["home_team"], r["away_team"], *score))
        except (ValueError, KeyError, AttributeError, TypeError):
            rejected += 1
    leagues = defaultdict(list)
    conflicts = 0
    for (league, _), group in groups.items():
        if len({entry[2:] for entry in group}) != 1:
            conflicts += 1
            continue
        observed, start, home, away, h, a = min(group)
        leagues[league].append(dict(sport="nba" if league == "nba" else "football",
            league=league, status="finished", home_team=home, away_team=away,
            home_score=h, away_score=a, start_time=start.isoformat(),
            result_observed_at=observed.isoformat()))
    return dict(as_of=as_of.isoformat(), rejected=rejected, conflicts=conflicts,
                leagues={key:evaluate(events) for key, events in leagues.items()})


if __name__ == "__main__":
    import os
    from app.db import db_session
    with db_session(os.environ["GOLDEN_VALIDATION_DATABASE_URL"]) as db:
        rows = db.execute("""SELECT source, league, kind, external_id, start_time,
            observed_at, home_team, away_team, payload FROM golden_day_observations
            WHERE source='the-odds-api' AND kind='scores'""").fetchall()
    print(json.dumps(report(rows, datetime.now(timezone.utc)), ensure_ascii=False))
