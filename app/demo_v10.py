"""Explicitly artificial V10 historical fixtures, only called for DEMO_TARGET."""
from datetime import datetime,timedelta,timezone
from app.db import db_session

def seed_v10(target):
    now=datetime.now(timezone.utc).replace(microsecond=0)
    competitions=[("football","Liga Atlas",["Atlético Dorado","Sporting Esmeralda","Costa United","Academia Norte"]),
                  ("nba","Liga Aurora",["Capital Comets","Pacific Waves","Golden Sparks","Metro Wolves"])]
    with db_session(target) as c:
        for sport,league,teams in competitions:
            for i in range(96):
                rnd=i//2;pair=((0,1),(2,3)) if rnd%3==0 else ((0,2),(1,3)) if rnd%3==1 else ((0,3),(1,2))
                h,a=pair[i%2]
                if rnd%2:h,a=a,h
                date=now-timedelta(days=100-i,hours=4+(i%2)*3)
                hs,as_=((h*2+i)%4,(a+i*3)%4) if sport=="football" else (94+(i*7+h*3)%31,92+(i*3+a*9)%29)
                if sport=="nba" and hs==as_:hs+=1
                observed=date+timedelta(hours=3)
                c.execute("""INSERT INTO events(sport,league,home_team,away_team,start_time,status,source,external_id,home_score,away_score,updated_at,result_observed_at)
                VALUES (?,?,?,?,?,'finished','demo',?,?,?,?,?) ON CONFLICT(source,external_id) WHERE external_id IS NOT NULL AND external_id<>'' DO UPDATE SET
                  start_time=excluded.start_time,updated_at=excluded.updated_at,result_observed_at=excluded.result_observed_at""",
                  (sport,league,teams[h],teams[a],date.isoformat(),f"v10-{sport}-{i}",hs,as_,observed.isoformat(),observed.isoformat()))
            # Metrics explicitly fictional for examples of the match comparison.
            event=c.execute("SELECT id,updated_at FROM events WHERE source='demo' AND external_id=?",(f"v10-{sport}-95",)).fetchone()
            if event:
                sample={"shots":(13,8),"shots_on_target":(5,2),"corners":(6,3),"possession":(56,44),"xg":(1.4,.8)} if sport=="football" else {"rebounds":(44,39),"assists":(26,19),"turnovers":(12,15),"field_goal_pct":(48,43)}
                for k,(h,a) in sample.items():
                    for side,val in (("home",h),("away",a)):
                        c.execute("INSERT INTO match_stats VALUES(?,?,?,?,?,?) ON CONFLICT(event_id,side,metric) DO UPDATE SET observed_at=excluded.observed_at",(event["id"],side,k,val,"demo",event["updated_at"]))
