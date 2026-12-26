"""Descriptive statistics from approved results, not predictions."""
from app.db import db_session

def team_form(target, competition, season, team_id, limit=10):
    if not isinstance(limit,int) or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    with db_session(target) as con:
        rows = con.execute(
            "SELECT m.* FROM gd_matches m JOIN gd_sources s ON s.source_id=m.source_id "
            "WHERE s.approved=1 AND m.status='finished' AND m.competition_id=? AND m.season=? "
            "AND (m.home_id=? OR m.away_id=?) ORDER BY m.match_date DESC,m.external_id LIMIT ?",
            (competition,season,team_id,team_id,limit)).fetchall()
    scores = [(r["home_score"],r["away_score"]) if r["home_id"]==team_id else
              (r["away_score"],r["home_score"]) for r in rows]
    n=len(scores)
    return {"sample_size":n,"wins":sum(a>b for a,b in scores),
            "draws":sum(a==b for a,b in scores),"losses":sum(a<b for a,b in scores),
            "goals_for":sum(a for a,b in scores),"goals_against":sum(b for a,b in scores),
            "average_goals_for":sum(a for a,b in scores)/n if n else None,
            "both_score_rate":sum(a>0 and b>0 for a,b in scores)/n if n else None,
            "over_2_5_rate":sum(a+b>2.5 for a,b in scores)/n if n else None}


def standings(matches, sport="football"):
    """Descriptive table and chronological Elo validation with a logistic home-win model."""
    teams = {}
    from app.engine.intelligence import ratings_and_validation
    events = []
    for match in sorted(matches, key=lambda m: m["day"]):
        home, away = [
            teams.setdefault(match[key], dict(name=match[key], played=0, points=0,
                                              gf=0, ga=0, elo=None))
            for key in ("home", "away")
        ]
        if match["status"] != "finished":
            continue
        h, a = match["hg"], match["ag"]
        events.append(dict(id=len(events), sport=sport, is_final=True,
                           start_time=match["day"], home_team=home["name"],
                           away_team=away["name"], home_score=h, away_score=a))
        for team, gf, ga in ((home, h, a), (away, a, h)):
            team["played"] += 1
            team["gf"] += gf
            team["ga"] += ga
            team["points"] += int(gf > ga) if sport == "nba" else (3 if gf > ga else int(gf == ga))
    order = lambda t: (-t["points"], t["ga"] - t["gf"], -t["gf"], t["name"])
    report = ratings_and_validation(events, details=True)
    for entry in report["teams"]:
        teams[entry["team"]]["elo"] = entry["rating"]
    return dict(teams=sorted(teams.values(), key=order),
                model=next(iter(report["models"]), None))
