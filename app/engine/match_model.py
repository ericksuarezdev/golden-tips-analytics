"""Same-competition score models and honest chronological validation.

No odds are used as labels. No future result, rival source, unknown time,
duplicate-conflicting score, or cross-league team name can enter a forecast.
"""
from collections import defaultdict
from datetime import timedelta
from math import erfc, sqrt
from statistics import mean, pstdev
from app.professional import parse_time, safe_score, state_of
from app.engine.advanced import poisson_match

MIN_LEAGUE=20
MIN_TEAM=5
OUTCOMES={"football":("home","draw","away"),"nba":("home","away")}

def key(v): return str(v or "").strip().casefold()

def observations(rows, sport, league, source):
    groups=defaultdict(list)
    for raw in rows:
        e=dict(raw)
        if (e.get("sport"),e.get("league"),e.get("source"))!=(sport,league,source): continue
        t=parse_time(e.get("start_time")); seen=parse_time(e.get("result_observed_at") or e.get("updated_at"))
        h,a=safe_score(e.get("home_score")),safe_score(e.get("away_score"))
        hm,aw=key(e.get("home_team")),key(e.get("away_team"))
        if state_of(e.get("status"))!="finished" or not t or not seen or seen<=t or None in (h,a) or not hm or not aw or hm==aw: continue
        if sport=="football" and max(h,a)>25 or sport=="nba" and (h==a or min(h,a)<30 or max(h,a)>250): continue
        groups[(t,hm,aw)].append((seen,h,a))
    out=[]; conflicts=0
    for (t,hm,aw),values in groups.items():
        if len({(h,a) for _,h,a in values})>1:
            conflicts+=len(values);continue
        seen,h,a=min(values)
        out.append((t,seen,hm,aw,h,a))
    return sorted(out),conflicts

def estimate(history, sport, home, away, cutoff):
    eligible=[r for r in history if r[0]<cutoff and r[1]<cutoff and r[0]>=cutoff-timedelta(days=365)]
    league=eligible[-240:]
    home,away=key(home),key(away)
    def recent(team):
        return [(r[4],r[5]) if r[2]==team else (r[5],r[4]) for r in eligible if team in r[2:4]][-16:]
    h,a=recent(home),recent(away)
    samples={"league":len(league),"home":len(h),"away":len(a)}
    if len(league)<MIN_LEAGUE or min(len(h),len(a))<MIN_TEAM:
        return {"status":"insufficient","samples":samples,"minimum":{"league":MIN_LEAGUE,"team":MIN_TEAM}}
    lh,la=mean(r[4] for r in league),mean(r[5] for r in league)
    avg=(lh+la)/2
    # Empirical-Bayes-style shrinkage to league average for short samples.
    def shr(rows,side):
        return (sum(r[side] for r in rows)+5*avg)/(len(rows)+5)
    base_counts={k:1 for k in OUTCOMES[sport]}
    for r in league:base_counts["home" if r[4]>r[5] else "draw" if r[4]==r[5] else "away"]+=1
    baseline={k:v/sum(base_counts.values()) for k,v in base_counts.items()}
    if sport=="football":
        if avg<=0 or lh<=0 or la<=0: return {"status":"insufficient","samples":samples,"minimum":{"league":MIN_LEAGUE,"team":MIN_TEAM}}
        expected_home=max(.05,min(8,lh*shr(h,0)/avg*shr(a,1)/avg))
        expected_away=max(.05,min(8,la*shr(a,0)/avg*shr(h,1)/avg))
        d=poisson_match(expected_home,expected_away)
        probs={"home":d["home_win"],"draw":d["draw"],"away":d["away_win"]}
        extra={"both_score":d["both_score"],"over_2_5":d["over_2_5"],"most_likely":d["most_likely"],"score_matrix":d["score_matrix"],"matrix_mass":d["matrix_mass"]}
        name="Poisson de forma reciente"
    else:
        # Recent scoring/defensive profile, adjusted by league home advantage.
        expected_home=max(30,min(200,(shr(h,0)+shr(a,1))/2+(lh-la)/2))
        expected_away=max(30,min(200,(shr(a,0)+shr(h,1))/2-(lh-la)/2))
        margins=[r[4]-r[5] for r in league]
        sd=max(5,pstdev(margins))
        p=.5*erfc(-(expected_home-expected_away)/(sd*sqrt(2)))
        probs={"home":p,"away":1-p}
        extra={"margin_sd":sd,"expected_margin":expected_home-expected_away}
        name="Margen normal de forma reciente"
    return {"status":"experimental","model":name,"probabilities":probs,"baseline":baseline,"samples":samples,
            "expected_home":expected_home,"expected_away":expected_away,"expected_total":expected_home+expected_away,**extra}

def validation(history,sport,cutoff):
    # Each candidate has its own cutoff; observations present only after that
    # kickoff are withheld. Evaluate only outcomes known at the outer cutoff.
    eligible=[r for r in history if r[0]<cutoff and r[1]<cutoff]
    results=[]; keys=OUTCOMES[sport]
    for t,seen,hm,aw,h,a in eligible[-160:]:
        d=estimate(history,sport,hm,aw,t)
        if d["status"]!="experimental":continue
        y="home" if h>a else "draw" if h==a else "away"
        p,b=d["probabilities"],d["baseline"]
        results.append((sum((p[k]-(k==y))**2 for k in keys)/len(keys),
                        sum((b[k]-(k==y))**2 for k in keys)/len(keys),max(p,key=p.get)==y))
    n=len(results)
    if n<20:return {"status":"insufficient","samples":n,"minimum":20}
    br,base=mean(r[0] for r in results),mean(r[1] for r in results)
    return {"status":"evaluated","samples":n,"brier":br,"baseline_brier":base,"accuracy":mean(r[2] for r in results),
            "beats_baseline":br<base,"method":"Brier medio por resultado, validación secuencial sin ajuste retrospectivo"}
