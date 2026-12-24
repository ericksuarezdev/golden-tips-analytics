"""Prequential evaluation: each prediction uses only results recorded before kickoff."""
from collections import defaultdict
from math import log
from app.professional import parse_time, safe_score, state_of

def evaluate(events, minimum=3, baseline_min=20):
    # Deduplicate exact cross-source observations, not names-only or same-day matches.
    # Conflicting duplicate scores are excluded rather than arbitrarily resolved.
    groups=defaultdict(list)
    excluded=defaultdict(int)
    for raw in events:
        e=dict(raw); start=parse_time(e.get("start_time")); available=parse_time(e.get("result_observed_at") or e.get("updated_at"))
        h,a=safe_score(e.get("home_score")),safe_score(e.get("away_score"))
        s=e.get("sport")
        if state_of(e.get("status"))!="finished" or not start or h is None or a is None or not s:
            excluded["invalid_or_not_final"]+=1; continue
        if not available or available<=start:
            excluded["unknown_result_availability"]+=1; continue
        key=(s,str(e.get("league","")).strip().casefold(),start,str(e.get("home_team","")).strip().casefold(),str(e.get("away_team","")).strip().casefold())
        if not key[3] or not key[4] or key[3]==key[4]:
            excluded["invalid_or_not_final"]+=1; continue
        groups[key].append((available,h,a,e))
    valid=[]
    for k,rows in groups.items():
        if len({(r[1],r[2]) for r in rows})!=1:
            excluded["conflicting_duplicates"]+=len(rows); continue
        available,h,a,e=min(rows,key=lambda r:r[0])
        excluded["duplicate_rows"]+=len(rows)-1
        valid.append((k[2],available,k[0],k[1],k[3],k[4],h,a))
    by_sport=defaultdict(list)
    for item in valid: by_sport[item[2]].append(item)
    output=[]
    for sport,items in sorted(by_sport.items()):
        # Separate state updates from scheduled predictions; an availability equal
        # to kickoff is not eligible. Teams are scoped by league to avoid collisions.
        arrivals=sorted(items,key=lambda x:x[1])
        ratings=defaultdict(lambda:[1500.,0])
        sample=[];known=0;home_wins=0;idx=0
        for event in sorted(items,key=lambda x:x[0]):
            start,_,_,league,home,away,h,a=event
            while idx<len(arrivals) and arrivals[idx][1]<start:
                _,_,_,lg,hm,aw,hs,as_=arrivals[idx]
                rh,ra=ratings[(lg,hm)],ratings[(lg,aw)]
                p=1/(1+10**max(-30,min(30,(ra[0]-rh[0])/400)))
                outcome=1. if hs>as_ else .5 if hs==as_ else 0.
                diff=24*(outcome-p)
                rh[0]+=diff;ra[0]-=diff;rh[1]+=1;ra[1]+=1
                known+=1;home_wins+=int(hs>as_);idx+=1
            rh,ra=ratings[(league,home)],ratings[(league,away)]
            if min(rh[1],ra[1])<minimum or known<baseline_min: continue
            p=1/(1+10**max(-30,min(30,(ra[0]-rh[0])/400)))
            # Laplace-smoothed baseline learned exclusively from past outcomes.
            baseline=(home_wins+1)/(known+2)
            sample.append((p,baseline,float(h>a)))
        row={"sport":sport,"eligible":len(items),"samples":len(sample),"status":"evaluated" if len(sample)>=20 else "insufficient"}
        if len(sample)>=20:
            n=len(sample)
            def loss(p,y):
                p=max(1e-12,min(1-1e-12,p));return -(y*log(p)+(1-y)*log(1-p))
            row.update(brier=sum((p-y)**2 for p,b,y in sample)/n,
                       baseline_brier=sum((b-y)**2 for p,b,y in sample)/n,
                       log_loss=sum(loss(p,y) for p,b,y in sample)/n,
                       baseline_log_loss=sum(loss(b,y) for p,b,y in sample)/n,
                       accuracy=sum((p>=.5)==bool(y) for p,b,y in sample)/n)
            row["calibration"]=[]
            for i in range(5):
                bin_=[(p,y) for p,b,y in sample if min(4,int(p*5))==i]
                if bin_:row["calibration"].append({"low":i/5,"high":(i+1)/5,"n":len(bin_),"predicted":sum(p for p,y in bin_)/len(bin_),"observed":sum(y for p,y in bin_)/len(bin_)})
        output.append(row)
    return {"sports":output,"events":len(valid),"excluded":dict(excluded),
            "method":"Elo secuencial (puntuación esperada usada como estimador binario sin calibrar); solo usa resultados registrados antes del inicio. Resultado objetivo: gana local vs. no gana local; mínimo 20 evaluaciones. El timestamp almacenado no prueba disponibilidad del proveedor original."}
