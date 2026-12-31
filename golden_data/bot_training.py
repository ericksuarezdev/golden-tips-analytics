"""Golden Bot score-only experimental trainer and time-ordered holdout.
No staking, EV or certified forecast. Retrospective archives lack historical
observation timestamps; regrouping by match day prevents same-day leakage,
but cannot prove the source was available in real time.
"""
from collections import defaultdict
from datetime import date, datetime, timezone
from itertools import groupby
from math import exp, log, isclose, isfinite
from pathlib import Path
import hashlib
import json
import os
import logging
import re
from golden_data.reference_history import cutoff,today_local,LEAGUES
from golden_data.history_window import history_start

VERSION = "score-elo-logistic-v2"
CACHE_KEY = "gd-bot-training-v2"
MIN_TRAIN = 100
MIN_TEST = 200
REPORT_AGE_WARNING_HOURS = 48
REPORT_TARGET = "gana el local vs. no gana el local (empates incluidos en no gana)"
REPORT_METHOD = "Elo + regresión logística incremental; 80% días para ajuste, 20% posteriores para evaluación. El estado Elo avanza después de cada día; los coeficientes y el baseline quedan congelados en evaluación."
REPORT_WARNING = "Evaluación retrospectiva de marcadores. No prueba disponibilidad histórica en tiempo real ni rentabilidad; no utiliza cuotas, lesiones o estadísticas individuales. No emite stakazos."
LOG = logging.getLogger(__name__)
SOURCES={("openfootball-json","football"),("wiki-nba","nba"),("nflverse","nfl"),("retrosheet","mlb")}
WINDOW_POLICY="football-5y-others-3seasons-v1"

def seasonal_windows(today):
    return {sport:history_start(today,sport).isoformat() for sport in ("nba","nfl","mlb")}


def sigmoid(x):
    x=max(-30.,min(30.,x))
    return 1/(1+exp(-x))


def loss(p,y):
    p=max(1e-12,min(1-1e-12,p))
    return -(y*log(p)+(1-y)*log(1-p))


def measure(predictions):
    n=len(predictions)
    if not n:
        return None
    brier=sum((p-y)**2 for p,b,y in predictions)/n
    baseline=sum((b-y)**2 for p,b,y in predictions)/n
    bins=[[] for _ in range(5)]
    for p,_,y in predictions:
        bins[min(4,int(p*5))].append((p,y))
    return {"brier":brier,"baseline_brier":baseline,"brier_improvement":baseline-brier,
            "log_loss":sum(loss(p,y) for p,b,y in predictions)/n,
            "baseline_log_loss":sum(loss(b,y) for p,b,y in predictions)/n,
            "accuracy":sum((p>=.5)==bool(y) for p,b,y in predictions)/n,
            "calibration":[{"low":i/5,"high":(i+1)/5,"n":len(bucket),
                "prediction":sum(p for p,y in bucket)/len(bucket),
                "frequency":sum(y for p,y in bucket)/len(bucket)}
                for i,bucket in enumerate(bins) if bucket]}


def fit_scope(records):
    """Learn logistic coefficients during first 80% of unique days.
    Freeze them and baseline priors on holdout; Elo state evolves only after
    each day's games. MLB doubleheaders retain native distinct IDs.
    """
    byday=[(day,list(batch)) for day,batch in groupby(sorted(records,key=lambda r:(r[4],r[3])),key=lambda r:r[4])]
    if len(byday)<10:
        return {"status":"insufficient","games":len(records),"training_samples":0,"validation_samples":0}
    split=max(1,min(len(byday)-1,int(len(byday)*.8)))
    ratings=defaultdict(lambda:[1500.,0])
    w=[0.,1.]
    base_total=base_wins=learned=0
    preds=[]
    for index,(day,batch) in enumerate(byday):
        fitting=index<split
        changes=defaultdict(float)
        counts=defaultdict(int)
        gradient=[0.,0.]
        contributing=0
        for _,sport,_,_,_,home,away,h,a in batch:
            rh,nh=ratings[home];ra,na=ratings[away]
            x=(rh-ra)/400
            win=int(h>a)
            p=sigmoid(w[0]+w[1]*x)
            # Exclude cold teams from logistic training and test; Elo learns
            # all scores, including ties as equal sporting performance.
            if min(nh,na)>=5:
                if fitting:
                    gradient[0]+=win-p;gradient[1]+=(win-p)*x
                    contributing+=1;learned+=1
                elif learned>=MIN_TRAIN and base_total:
                    baseline=(base_wins+1)/(base_total+2)
                    preds.append((p,baseline,win))
            if fitting:
                base_total+=1;base_wins+=win
            expected=1/(1+10**max(-30,min(30,-x)))
            actual=1. if h>a else .5 if h==a else 0.
            delta=20*(actual-expected)
            changes[home]+=delta;changes[away]-=delta
            counts[home]+=1;counts[away]+=1
        # Batch updates: a result on the same day never predicts another game.
        if fitting and contributing:
            w[0]+=0.12*gradient[0]/contributing
            w[1]+=0.12*(gradient[1]/contributing-0.01*w[1])
        for name,delta in changes.items():
            ratings[name][0]+=delta;ratings[name][1]+=counts[name]
    metrics=measure(preds)
    return {"games":len(records),"first_day":byday[0][0],"last_day":byday[-1][0],
            "fitted_until":byday[split-1][0],"validation_from":byday[split][0],
            "training_samples":learned,"validation_samples":len(preds),
            "status":"evaluated" if len(preds)>=MIN_TEST and metrics else "insufficient",
            "metrics":metrics,
            "model":{"coefficients":w,"baseline":(base_wins+1)/(base_total+2),
                     "ratings":dict(ratings),"ratings_through":byday[-1][0]}}


def train(records,now):
    scopes=defaultdict(list)
    seen={}
    conflicts=set()
    today=today_local(now)
    lo,hi=cutoff(today).isoformat(),today.isoformat()
    windows=seasonal_windows(today)
    nba_lo=windows["nba"]
    for row in records:
        source,sport,comp,ident,day,home,away,h,a=row
        if (source,sport) not in SOURCES or not windows.get(sport,lo)<=day<=hi:
            continue
        if type(h) is not int or type(a) is not int or min(h,a)<0 or home==away or not home or not away:
            raise ValueError("invalid final")
        key=(source,comp,ident)
        if key in seen and seen[key]!=tuple(row):
            conflicts.add(key)
        seen[key]=tuple(row)
    if conflicts:
        raise ValueError("conflicting final records; reconcile before training")
    for row in seen.values():
        scopes[row[:3]].append(row)
    results=[]
    for scope,rows in sorted(scopes.items()):
        report=fit_scope(rows)
        report.update(source=scope[0],sport=scope[1],competition=scope[2])
        results.append(report)
    digest=hashlib.sha256(json.dumps(sorted(seen.values()),ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
    return {"version":VERSION,"trained_at":now.astimezone(timezone.utc).isoformat(),
            "data_digest":digest,"window_start":lo,"nba_window_start":nba_lo,"window_end":hi,
            "window_policy":WINDOW_POLICY,"seasonal_windows":windows,
            "status":"experimental","target":REPORT_TARGET,
            "method":REPORT_METHOD,
            "warning":REPORT_WARNING,
            "min_validation_samples":MIN_TEST,
            "games":len(seen),"training_samples":sum(x["training_samples"] for x in results),
            "validation_samples":sum(x["validation_samples"] for x in results),"scopes":results}


def reference_record(row):
    # Exact source-specific fixture identity. Do NOT merge providers by name.
    identity=json.dumps([row["season"],row["game_date"],row["home_team"],row["away_team"]],ensure_ascii=False,separators=(",",":"))
    return (row["source"],row["sport"],row["competition"],identity,row["game_date"],row["home_team"],row["away_team"],row["home_score"],row["away_score"])


def db_records(target, now):
    from app.db import db_session
    today=today_local(now)
    dates=(cutoff(today).isoformat(),today.isoformat())
    windows=seasonal_windows(today)
    nba_lo=windows["nba"]
    with db_session(target) as db:
        ext=db.execute("""SELECT source,sport,competition,season,game_date,home_team,away_team,home_score,away_score
                         FROM golden_reference_finals WHERE game_date BETWEEN ? AND ?
                         AND (sport<>'nba' OR game_date>=?)""",(*dates,nba_lo)).fetchall()
        opened=db.execute("""SELECT source,sport,external_id,game_date,home_team,away_team,home_score,away_score
                            FROM golden_open_games WHERE game_date<=?
                            AND ((sport='nfl' AND game_date>=?) OR (sport='mlb' AND game_date>=?))""",
                            (dates[1],windows["nfl"],windows["mlb"])).fetchall()
    return [reference_record(r) for r in ext]+[(r["source"],r["sport"],r["sport"],r["external_id"],r["game_date"],
        r["home_team"],r["away_team"],r["home_score"],r["away_score"]) for r in opened]


def save_report(target, report):
    from app.db import db_session
    with db_session(target) as db:
        db.execute("""INSERT INTO model_cache(name,updated,data) VALUES (?,?,?)
           ON CONFLICT(name) DO UPDATE SET updated=excluded.updated,data=excluded.data
           WHERE model_cache.updated<=excluded.updated""",
           (CACHE_KEY,report["trained_at"],json.dumps(report,ensure_ascii=False,allow_nan=False,separators=(",",":"))))


def _report_date(value):
    if not isinstance(value,str):
        raise ValueError("invalid training date")
    parsed=date.fromisoformat(value)
    if value!=parsed.isoformat():
        raise ValueError("invalid training date")
    return parsed


def _report_time(value):
    if not isinstance(value,str):
        raise ValueError("invalid training timestamp")
    parsed=datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError("invalid training timestamp")
    return parsed.astimezone(timezone.utc)


def _report_count(value):
    if type(value) is not int or value<0:
        raise ValueError("invalid sample count")
    return value


def _report_number(value,low=0.,high=1.):
    if type(value) not in (int,float) or not isfinite(value) or not low<=value<=high:
        raise ValueError("invalid training metric")
    return value


def _project_metrics(raw,n):
    if n==0:
        if raw is not None: raise ValueError("metrics without sample")
        return None
    if not isinstance(raw,dict): raise ValueError("missing evaluation metrics")
    result={k:_report_number(raw[k]) for k in ("brier","baseline_brier","accuracy")}
    result.update({k:_report_number(raw[k],0.,30.) for k in ("log_loss","baseline_log_loss")})
    delta=_report_number(raw["brier_improvement"],-1.,1.)
    if not isclose(delta,result["baseline_brier"]-result["brier"],abs_tol=1e-9,rel_tol=0.):
        raise ValueError("inconsistent Brier comparison")
    result["brier_improvement"]=delta
    buckets=raw["calibration"]
    if not isinstance(buckets,list) or not 1<=len(buckets)<=5:
        raise ValueError("invalid calibration buckets")
    clean=[];seen=set();total=0
    for bucket in buckets:
        low,high=(_report_number(bucket[k]) for k in ("low","high"))
        index=round(low*5)
        count=_report_count(bucket["n"])
        pred=_report_number(bucket["prediction"]); freq=_report_number(bucket["frequency"])
        if (index not in range(5) or index in seen or not count
            or not isclose(low,index/5,abs_tol=1e-9,rel_tol=0.)
            or not isclose(high,(index+1)/5,abs_tol=1e-9,rel_tol=0.)
            or not low-1e-9<=pred<=high+1e-9
            or not isclose(freq,round(freq*count)/count,abs_tol=1e-9,rel_tol=0.)):
            raise ValueError("invalid calibration interval")
        seen.add(index);total+=count
        clean.append({"low":low,"high":high,"n":count,"prediction":pred,"frequency":freq,
                      "gap":pred-freq})
    if total!=n:
        raise ValueError("calibration sample mismatch")
    result["calibration"]=sorted(clean,key=lambda b:b["low"])
    # Derive diagnostics from the validated aggregate holdout. Existing v2
    # caches need no retraining, and no extra private model state is exposed.
    result["calibration_error"]=sum(b["n"]/n*abs(b["gap"]) for b in clean)
    result["calibration_bias"]=sum(b["n"]/n*b["gap"] for b in clean)
    relative=delta/result["baseline_brier"] if result["baseline_brier"]>0 else None
    result["brier_skill"]=relative if relative is not None and isfinite(relative) else None
    return result


def project_report(report,now,updated=None):
    """Allowlist private evaluation metadata; reject incoherent cache reports.

    Training age is separate from the source's latest completed match date.
    Neither makes a retrospective evaluation a live forecast.
    """
    if (not isinstance(report,dict) or report.get("version")!=VERSION
        or report.get("status")!="experimental" or report.get("min_validation_samples")!=MIN_TEST):
        raise ValueError("unsupported training report")
    trained=_report_time(report["trained_at"])
    if now.tzinfo is None or trained>now.astimezone(timezone.utc) or (updated is not None and trained!=_report_time(updated)):
        raise ValueError("inconsistent training timestamp")
    lo,hi=(_report_date(report[k]) for k in ("window_start","window_end"))
    nba_lo=_report_date(report["nba_window_start"])
    windows=seasonal_windows(hi)
    if (report.get("window_policy")!=WINDOW_POLICY or report.get("seasonal_windows")!=windows
        or hi!=today_local(trained) or lo!=cutoff(hi) or nba_lo!=history_start(hi,"nba")):
        raise ValueError("inconsistent training window")
    digest=report["data_digest"]
    if not isinstance(digest,str) or not re.fullmatch(r"[0-9a-f]{64}",digest):
        raise ValueError("invalid training digest")
    totals={k:_report_count(report[k]) for k in ("games","training_samples","validation_samples")}
    scopes=report["scopes"]
    expected={("openfootball-json","football"):set(LEAGUES),("wiki-nba","nba"):{"nba","nba-playoffs"},
              ("nflverse","nfl"):{"nfl"},("retrosheet","mlb"):{"mlb"}}
    if not isinstance(scopes,list) or len(scopes)>sum(map(len,expected.values())):
        raise ValueError("invalid training scopes")
    projected=[];seen=set()
    current_day=today_local(now)
    for s in scopes:
        source,sport,competition=(s[k] for k in ("source","sport","competition"))
        key=(source,sport,competition)
        if competition not in expected.get(key[:2],set()) or key in seen:
            raise ValueError("unapproved or duplicate training scope")
        seen.add(key)
        counts={k:_report_count(s[k]) for k in totals}
        fit,n=counts["training_samples"],counts["validation_samples"]
        if not counts["games"] or fit+n>counts["games"] or (n and fit<MIN_TRAIN):
            raise ValueError("inconsistent training samples")
        metrics=_project_metrics(s.get("metrics"),n)
        status="evaluated" if n>=MIN_TEST else "insufficient"
        if s["status"]!=status:
            raise ValueError("inconsistent evaluation status")
        dates={}
        date_keys=("first_day","fitted_until","validation_from","last_day")
        if any(k in s for k in date_keys):
            first,fitted,start,last=(_report_date(s[k]) for k in date_keys)
            scope_start=date.fromisoformat(windows.get(sport,lo.isoformat()))
            if not scope_start<=first<=fitted<start<=last<=hi:
                raise ValueError("inconsistent temporal split")
            dates={k:s[k] for k in date_keys}
            age=(current_day-last).days
        elif fit or n:
            raise ValueError("missing temporal split")
        else:
            age=None
        projected.append({"source":source,"sport":sport,"competition":competition,"status":status,
                          **counts,**dates,"metrics":metrics,"coverage_age_days":age})
    if any(sum(s[k] for s in projected)!=v for k,v in totals.items()):
        raise ValueError("training total mismatch")
    age_hours=int((now.astimezone(timezone.utc)-trained).total_seconds()//3600)
    return {"version":VERSION,"status":"experimental","trained_at":trained.isoformat(),
            "data_digest":digest,"window_start":lo.isoformat(),"nba_window_start":nba_lo.isoformat(),"window_end":hi.isoformat(),
            "window_policy":WINDOW_POLICY,"seasonal_windows":windows,
            "target":REPORT_TARGET,"method":REPORT_METHOD,"warning":REPORT_WARNING,
            "min_validation_samples":MIN_TEST,"report_age_hours":age_hours,
            "report_age_warning":age_hours>=REPORT_AGE_WARNING_HOURS,
            **totals,"scopes":projected}


def read_report(target,now=None):
    from app.db import db_session
    with db_session(target) as db:
        row=db.execute("SELECT updated,data FROM model_cache WHERE name=?",(CACHE_KEY,)).fetchone()
    if not row:
        return None
    present=now or datetime.now(timezone.utc)
    raw=json.loads(row["data"])
    if not isinstance(raw,dict) or raw.get("window_policy")!=WINDOW_POLICY:
        return None
    report=project_report(raw,present,row["updated"])
    # On any season rollover, wait for a new fit instead of serving an old season window.
    if report["seasonal_windows"]!=seasonal_windows(today_local(present)):
        return None
    return report


def sync():
    from app.db import is_postgres,db_session
    target=os.getenv("GOLDEN_DAY_DATABASE_URL") or os.getenv("DATABASE_URL","")
    if os.getenv("RENDER")!="true" or os.getenv("GOLDEN_BOT_TRAIN","1")!="1" or not is_postgres(target):
        return
    now=datetime.now(timezone.utc)
    with db_session(target) as db:
        previous=db.execute("SELECT updated,data FROM model_cache WHERE name=?",(CACHE_KEY,)).fetchone()
        if previous and today_local(datetime.fromisoformat(previous["updated"]))==today_local(now):
            try:
                previous_report=json.loads(previous["data"])
            except (TypeError, ValueError):
                previous_report=None
            if isinstance(previous_report,dict) and previous_report.get("window_policy")==WINDOW_POLICY:
                return
    report=train(db_records(target,now),now)
    if not report["games"]:
        raise ValueError("no licensed finals")
    save_report(target,report)
    LOG.info("Golden Bot trained on %s finals; holdout %s",report["games"],report["validation_samples"])


if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument("--database",help="PostgreSQL DSN (prefer DATABASE_URL via environment)")
    p.add_argument("--reference-export",type=Path)
    p.add_argument("--sports-jsonl",type=Path,nargs="*",default=[])
    p.add_argument("--report",type=Path,required=True)
    args=p.parse_args()
    now=datetime.now(timezone.utc)
    if args.reference_export:
        records=[]
        for _,rows in json.loads(args.reference_export.read_text()):
            for row in rows:
                records.append(reference_record(dict(zip(
                  ("source","competition","season","sport","game_date","home_team","away_team","home_score","away_score"), row[:9]))))
        for file in args.sports_jsonl:
            records.extend(json.loads(line) for line in file.read_text().splitlines() if line)
    else:
        target=args.database or os.environ["DATABASE_URL"]
        records=db_records(target,now)
    report=train(records,now)
    args.report.write_text(json.dumps(report,ensure_ascii=False,allow_nan=False,separators=(",",":")),encoding="utf8")
    print(json.dumps({k:report[k] for k in ("games","training_samples","validation_samples","trained_at")}))
