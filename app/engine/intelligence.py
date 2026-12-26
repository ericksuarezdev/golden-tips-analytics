"""Chronological, reproducible estimates; no external ML dependencies."""
import math
import random
from collections import defaultdict
from statistics import mean, median, pstdev

def logistic(x):
    return 1/(1+math.exp(-max(-35,min(35,x))))

def validation_details(predictions, dates):
    """Aggregate the held-out predictions without exposing individual records."""
    groups, months = defaultdict(list), defaultdict(list)
    for (p, y), day in zip(predictions, dates):
        groups[min(9, int(10 * p))].append((p, y))
        months[str(day)[:7]].append((p >= .5) == bool(y))
    return dict(
        calibration=[dict(n=len(group), predicted=mean(p for p, _ in group),
                          observed=mean(y for _, y in group))
                     for _, group in sorted(groups.items())],
        monthly=[dict(month=month, n=len(group), accuracy=mean(group))
                 for month, group in sorted(months.items())],
        log_loss=mean(-math.log(max(1e-15, p if y else 1-p)) for p, y in predictions),
    )


def ratings_and_validation(events, *, details=False):
    dates = defaultdict(list)
    ratings=defaultdict(lambda: {"rating":1500.0,"games":0})
    samples=defaultdict(list)
    seen=set()
    for e in sorted(events,key=lambda x:(x["start_time"] or "",x["id"])):
        if not e["is_final"] or e["home_score"] is None or e["away_score"] is None or not e["start_time"]: continue
        key=(e["sport"],str(e["start_time"]),e["home_team"].casefold(),e["away_team"].casefold())
        if key in seen: continue
        seen.add(key)
        a=(e["sport"],e["home_team"]); b=(e["sport"],e["away_team"])
        h,v=ratings[a],ratings[b]
        x=(h["rating"]-v["rating"])/400
        p=logistic(x*math.log(10))
        y=1 if e["home_score"]>e["away_score"] else 0 if e["home_score"]<e["away_score"] else .5
        # Binary target explicitly home win, including draws as non-wins.
        if min(h["games"],v["games"])>=3:
            samples[e["sport"]].append((x,float(y==1)))
            if details:
                dates[e["sport"]].append(e["start_time"])
        delta=24*(y-p)
        h["rating"]+=delta; v["rating"]-=delta; h["games"]+=1; v["games"]+=1
    models=[]
    for sport, rows in samples.items():
        split=int(len(rows)*.75)
        if split<30 or len(rows)-split<10:
            models.append(dict(sport=sport,samples=len(rows),status="insufficient")); continue
        train,test=rows[:split],rows[split:]
        a=b=0.0
        for _ in range(180):
            da=db=0
            for x,y in train:
                err=logistic(a+b*x)-y; da+=err; db+=err*x
            a-=.2*da/len(train); b-=.2*(db/len(train)+.02*b)
        base=mean(y for x,y in train)
        preds=[(logistic(a+b*x),y) for x,y in test]
        models.append(dict(sport=sport,status="evaluated",samples=len(rows),train=len(train),test=len(test),
                           brier=mean((p-y)**2 for p,y in preds),baseline_brier=mean((base-y)**2 for _,y in preds),
                           accuracy=mean((p>=.5)==bool(y) for p,y in preds),intercept=a,slope=b))
        if details:
            models[-1].update(validation_details(preds, dates[sport][split:]))
    return {"teams":sorted([dict(sport=s,team=t,rating=round(d["rating"],1),games=d["games"]) for (s,t),d in ratings.items()],key=lambda x:(x["sport"],-x["rating"])), "models":models, "events_used":len(seen)}

def prop_summary(logs,line,side):
    values=[float(x["value"]) for x in logs]
    if not values: return {"samples":0,"hits":0,"pushes":0,"rate":None,"lower":None}
    hits=sum(v>line if side=="over" else v<line for v in values)
    pushes=sum(v==line for v in values)
    n=len(values)-pushes
    rate=hits/n if n else None
    # Wilson confidence bound for observed hit rate, not a model forecast.
    lower=None
    if n:
        z=1.96; lower=(rate+z*z/(2*n)-z*math.sqrt((rate*(1-rate)+z*z/(4*n))/n))/(1+z*z/n)
    return dict(samples=len(values),hits=hits,pushes=pushes,rate=rate,lower=lower,average=mean(values),median=median(values),deviation=pstdev(values),minimum=min(values),maximum=max(values))

def monte_carlo(home,away,n=10000,seed=42):
    rng=random.Random(seed)
    def pois(lam):
        l=math.exp(-lam); k=0; p=1.0
        while p>l: k+=1; p*=rng.random()
        return k-1
    h=d=a=over=0
    for _ in range(n):
        x,y=pois(home),pois(away)
        h+=x>y; d+=x==y; a+=x<y; over+=x+y>2.5
    return {"iterations":n,"home":h/n,"draw":d/n,"away":a/n,"over_2_5":over/n,"seed":seed}
