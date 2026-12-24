"""Synthetic, completely isolated demonstration database."""
from datetime import datetime, timedelta, timezone
from app.db import db_session

def seed_demo(target):
    now = datetime.now(timezone.utc).replace(microsecond=0)
    stamp = lambda t: t.isoformat()
    teams = [
        ("football","Liga Atlas","Atlético Dorado","Sporting Esmeralda",2,1),
        ("football","Liga Atlas","Costa United","Academia Norte",1,1),
        ("football","Liga Atlas","Atlético Dorado","Costa United",3,0),
        ("football","Liga Atlas","Sporting Esmeralda","Academia Norte",2,0),
        ("football","Liga Atlas","Atlético Dorado","Academia Norte",1,0),
        ("football","Liga Atlas","Costa United","Sporting Esmeralda",0,2),
        ("nba","Liga Aurora","Capital Comets","Pacific Waves",112,106),
        ("nba","Liga Aurora","Capital Comets","Pacific Waves",108,115),
        ("tennis","Circuito Atlas","Alex Rivera","Sam Vega",2,1),
        ("nfl","Liga Aurora","Metro Falcons","Valley Knights",24,17),
        ("nhl","Liga Polar","Nordic Foxes","Lake Blades",3,2),
        ("mlb","Liga Diamante","Harbor Hawks","Prairie Stars",5,3),
    ]
    with db_session(target) as con:
        seeds=con.execute("SELECT id,external_id,start_time FROM events WHERE source='demo'").fetchall()
        if seeds:
            for r in seeds:
                key=r["external_id"] or ""
                if not key.startswith(("history-","next-")): continue
                try: i=int(key.split("-")[-1])
                except ValueError: continue
                start=now-timedelta(hours=3) if key.startswith("history-") and i==0 else now-timedelta(days=i+1) if key.startswith("history-") else now+timedelta(hours=2+i*3)
                con.execute("UPDATE events SET start_time=?,updated_at=? WHERE id=?",(stamp(start),stamp(now),r["id"]))
            return
        for i,(sport,league,h,a,hs,away) in enumerate(teams):
            t = now-timedelta(hours=3) if i==0 else now-timedelta(days=i+1)
            con.execute("""INSERT INTO events(sport,league,home_team,away_team,start_time,status,source,external_id,home_score,away_score,updated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)""", (sport,league,h,a,stamp(t),"finished","demo",f"history-{i}",hs,away,stamp(t)))
        upcoming = [teams[i] for i in [0,1,6,8,9,10,11]]
        for i,(sport,league,h,a,_,__) in enumerate(upcoming):
            row = con.execute("""INSERT INTO events(sport,league,home_team,away_team,start_time,status,source,external_id,updated_at)
            VALUES (?,?,?,?,?,?,?,?,?) RETURNING id""",
            (sport,league,h,a,stamp(now+timedelta(hours=2+i*3)),"scheduled","demo",f"next-{i}",stamp(now))).fetchone()
            selections = [h,"Empate",a] if sport=="football" else [h,a]
            for j in range(4):
                for k,book in enumerate(["Casa Alfa (demo)","Casa Beta (demo)","Casa Gamma (demo)"]):
                    for l,name in enumerate(selections):
                        base = ([1.92,3.5,4.0] if sport=="football" else [1.83,2.04])[l]
                        odds = round(base+(k-1)*.06+(j-1)*.035*(1 if l%2==0 else -1),2)
                        con.execute("""INSERT INTO odds(event_id,bookmaker,market,selection,decimal_odds,captured_at)
                        VALUES (?,?,?,?,?,?)""",(row["id"],book,"h2h",name,odds,stamp(now-timedelta(hours=(3-j)*4))))
        for i,(p,y) in enumerate([(.72,1),(.55,0),(.39,0),(.58,1),(.81,1),(.63,0),(.24,0),(.45,1)]):
            con.execute("""INSERT INTO predictions(label,model,probability,outcome,created_at,resolved_at)
            VALUES (?,?,?,?,?,?)""",(f"Escenario sintético {i+1}","Demo",p,y,stamp(now-timedelta(days=3+i)),stamp(now-timedelta(days=2+i))))
