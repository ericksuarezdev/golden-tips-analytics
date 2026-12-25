"""Read-only OpenFootball archive. Does not query any provider or legacy table."""
import json
from pathlib import Path
from datetime import date
from functools import lru_cache
from flask import request,abort,session
from app.engine.advanced import poisson_match

REVISION="d2e7f3a19cc33c927bc094a6206e6251475cfa20"
LEAGUES={"en.1":"Premier League","es.1":"La Liga","de.1":"Bundesliga","it.1":"Serie A","fr.1":"Ligue 1"}
SEASONS=("2025-26","2024-25")

@lru_cache(maxsize=10)
def read(season,league):
    if season not in SEASONS or league not in LEAGUES: raise ValueError("Competición desconocida")
    raw=json.loads((Path(__file__).parent/"open_data"/f"{season}-{league}.json").read_text(encoding="utf8"))
    if raw["source"]!=f"{season}/{league}.json" or raw["revision"]!=REVISION:raise ValueError("Origen incorrecto")
    pairs=set()
    for day,h,a,x,y in raw["matches"]:
        if date.fromisoformat(day).year not in {int(season[:4]),int(season[:4])+1} or not h or not a or h==a or (h,a) in pairs or not all(type(v)==int and 0<=v<=25 for v in (x,y)):raise ValueError("Resultado inválido")
        pairs.add((h,a))
    return tuple(sorted(tuple(row) for row in raw["matches"]))

def context():
    season=request.args.get("season",SEASONS[0])
    league=request.args.get("league","en.1")
    if season not in SEASONS or league not in LEAGUES:abort(400)
    rows=read(season,league)
    teams=sorted({name for r in rows for name in r[1:3]})
    table=[]
    for team in teams:
        scores=[(x,y) if h==team else (y,x) for _,h,a,x,y in rows if team in (h,a)]
        w=sum(x>y for x,y in scores);d=sum(x==y for x,y in scores)
        gf=sum(x for x,_ in scores);ga=sum(y for _,y in scores)
        table.append(dict(team=team,games=len(scores),w=w,d=d,l=len(scores)-w-d,gf=gf,ga=ga,diff=gf-ga,pts=w*3+d,
                        form=["G" if x>y else "E" if x==y else "P" for x,y in scores[-5:]]))
    table.sort(key=lambda r:(-r["pts"],-r["diff"],-r["gf"],r["team"]))
    first=request.args.get("home","");second=request.args.get("away","")
    if first not in teams:first=table[0]["team"]
    if second not in teams:second=next(r["team"] for r in table if r["team"]!=first)

    home=[(x,y) for _,h,a,x,y in rows if h==first]
    away=[(y,x) for _,h,a,x,y in rows if a==second]
    def avg(items,k):return sum(r[k] for r in items)/len(items)
    model=None
    if first!=second and min(len(home),len(away))>=5:
        hg=(avg(home,0)+avg(away,1))/2
        ag=(avg(away,0)+avg(home,1))/2
        model=poisson_match(hg,ag)
    team=request.args.get("team","")
    if team and team not in teams:abort(400)
    recent=[r for r in reversed(rows) if not team or team in r[1:3]]
    return dict(seasons=SEASONS,leagues=LEAGUES,season=season,league=league,teams=teams,table=table,
        total=len(rows),expected=len(teams)*(len(teams)-1),first=first,second=second,model=model,
        samples=(len(home),len(away)),team=team,results=recent,goals=sum(r[3]+r[4] for r in rows),
        h2h=[r for r in reversed(rows) if set(r[1:3])=={first,second}],
        source_url=f"https://github.com/openfootball/football.json/blob/{REVISION}/{season}/{league}.json")

def archive():
    from app.commercial import page,session_role
    from app.beta import record_activity
    if session_role()=="public_viewer":record_activity(session.get("username"))
    return page("archive.html",title="Fútbol · Resultados y simulador",**context())

def coverage():
    from app.commercial import page
    rows=[]
    for season in SEASONS:
        for k,label in LEAGUES.items():
            data=read(season,k)
            rows.append((season,k,label,len(data),306 if k in ("fr.1","de.1") else 380))
    return page("coverage_public.html",title="Fuentes y cobertura",rows=rows,total=sum(r[3] for r in rows))
