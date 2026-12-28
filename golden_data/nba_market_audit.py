"""Private, read-only retrospective audit of the captured NBA market baseline.

The provider documents stable game IDs across kickoff shifts. We use a much
narrower FIVE-minute audit tolerance, exact teams and source/league, and require
the observation to precede the EARLIEST recorded tipoff. This policy does not
enable journal settlement or make retrospective probabilities model forecasts.
"""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import json
import math

from app.db import db_session

SOURCE = "the-odds-api"
WINDOW_DAYS = 90
MAX_ROWS = 10000
MIN_MATCHES = 200
MAX_DRIFT = timedelta(minutes=5)
MAX_QUOTE_AGE = timedelta(hours=12)


def _instant(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("missing timezone")
    return value.astimezone(timezone.utc)


def _text(value, limit):
    return (isinstance(value,str) and 0 < len(value) <= limit
            and value == value.strip() and all(c.isprintable() for c in value))


def _probability(value):
    return type(value) in (int,float) and math.isfinite(value) and 0 < value < 1


def _normalize(row, observed):
    start = _instant(row["start_time"])
    home,away = row["home_team"],row["away_team"]
    if not (_text(home,100) and _text(away,100)) or home.casefold()==away.casefold():
        raise ValueError("invalid participants")
    payload = json.loads(row["payload"])
    if not isinstance(payload,dict):
        raise ValueError("invalid payload")
    if row["kind"] == "scores":
        score=payload.get("score")
        if (not start<observed or not isinstance(score,list) or len(score)!=2
                or any(type(v) is not int or not 0<v<500 for v in score) or score[0]==score[1]):
            raise ValueError("invalid NBA final")
        value=tuple(score)
    elif row["kind"]=="odds":
        rows=payload.get("rows")
        count=payload.get("count")
        oldest=_instant(payload.get("oldest"))
        if (not observed<start or not timedelta(0)<=observed-oldest<=MAX_QUOTE_AGE
                or payload.get("market")!="h2h" or payload.get("region")!="us"
                or type(count) is not int or count<2 or not isinstance(rows,list) or len(rows)!=2
                or not all(isinstance(r,dict) for r in rows)
                or [r.get("label") for r in rows]!=["Local","Visitante"]
                or not all(_probability(r.get("probability")) for r in rows)
                or abs(sum(r["probability"] for r in rows)-1)>1e-5):
            raise ValueError("invalid pregame consensus")
        value=float(rows[0]["probability"])
    else:
        raise ValueError("unexpected kind")
    return (row["kind"],start,observed,home,away,value)


def _metrics(pairs):
    if not pairs:
        return None
    n=len(pairs)
    def loss(p,y):
        p=max(1e-12,min(1-1e-12,p))
        return -(y*math.log(p)+(1-y)*math.log1p(-p))
    return dict(brier=sum((p-y)**2 for p,y in pairs)/n,
                log_loss=sum(loss(p,y) for p,y in pairs)/n,
                accuracy=sum(int((p>=.5)==bool(y)) for p,y in pairs)/n,
                coin_flip_brier=.25,coin_flip_log_loss=math.log(2))


def report(rows,as_of):
    as_of=_instant(as_of)
    since=as_of-timedelta(days=WINDOW_DAYS)
    counts=dict(observations=0,unique_ids=0,matched=0,exact_start=0,minor_shift=0,
                no_pregame=0,no_final=0,identity_conflicts=0,result_conflicts=0,
                temporal_conflicts=0,invalid_events=0,invalid_records=0,invalid_identity_records=0)
    result=dict(source="The Odds API",sport="nba",market="h2h",window_days=WINDOW_DAYS,
                since=since.isoformat(),as_of=as_of.isoformat(),max_shift_minutes=5,
                min_evaluation_samples=MIN_MATCHES,counts=counts,metrics=None,
                status="insufficient",qualification="market_baseline_only",
                warning="Referencia retrospectiva de consenso prepartido, no pronóstico de Golden Bot ni prueba de rentabilidad. No se habilita liquidación automática.")
    # A truncated history cannot be claimed as an evaluation.
    rows=list(rows)
    if len(rows)>MAX_ROWS:
        result["status"]="limited"
        return result
    groups=defaultdict(list)
    invalid=set()
    ids=set()
    for raw in rows:
        row=dict(raw)
        if row.get("source")!=SOURCE or row.get("league")!="nba" or row.get("kind") not in ("odds","scores"):
            continue
        key=row.get("external_id")
        try:
            observed=_instant(row.get("observed_at"))
        except (ValueError,TypeError,OverflowError):
            counts["invalid_records"]+=1
            if _text(key,128):
                invalid.add(key);ids.add(key)
            else:
                counts["invalid_identity_records"]+=1
            continue
        if not since<=observed<=as_of:
            continue
        counts["observations"]+=1
        if not _text(key,128):
            counts["invalid_records"]+=1
            counts["invalid_identity_records"]+=1
            continue
        ids.add(key)
        try:
            groups[key].append(_normalize(row,observed))
        except (ValueError,TypeError,KeyError,OverflowError,AttributeError):
            counts["invalid_records"]+=1
            invalid.add(key)
    counts["unique_ids"]=len(ids)
    pairs=[]
    for key in sorted(ids):
        if key in invalid:
            counts["invalid_events"]+=1
            continue
        group=groups[key]
        if len({(r[3],r[4]) for r in group})!=1:
            counts["identity_conflicts"]+=1
            continue
        earliest=min(r[1] for r in group);latest=max(r[1] for r in group)
        if latest-earliest>MAX_DRIFT:
            counts["identity_conflicts"]+=1
            continue
        odds=[r for r in group if r[0]=="odds"]
        finals=[r for r in group if r[0]=="scores"]
        if not odds and not finals:
            raise ValueError("empty identity group")
        if not odds:
            counts["no_pregame"]+=1
            continue
        if not finals:
            counts["no_final"]+=1
            continue
        if len({r[5] for r in finals})!=1:
            counts["result_conflicts"]+=1
            continue
        if any(r[2]<=latest for r in finals):
            counts["temporal_conflicts"]+=1
            continue
        # Before ALL recorded starts, not just the later corrected start.
        usable=[r for r in odds if r[2]<earliest]
        if not usable:
            counts["temporal_conflicts"]+=1
            continue
        last=max(r[2] for r in usable)
        probabilities={r[5] for r in usable if r[2]==last}
        if len(probabilities)!=1:
            counts["temporal_conflicts"]+=1
            continue
        h,a=finals[0][5]
        pairs.append((probabilities.pop(),int(h>a)))
        counts["matched"]+=1
        counts["exact_start" if earliest==latest else "minor_shift"]+=1
    result["metrics"]=_metrics(pairs)
    result["status"]="evaluated" if counts["matched"]>=MIN_MATCHES else "insufficient"
    return result


def read_report(target,now=None):
    now=_instant(now if now is not None else datetime.now(timezone.utc))
    since=(now-timedelta(days=WINDOW_DAYS)).isoformat()
    with db_session(target) as db:
        rows=db.execute("""SELECT source,league,kind,external_id,start_time,observed_at,
                                   home_team,away_team,payload
            FROM golden_day_observations
            WHERE source=? AND league='nba' AND kind IN ('scores','odds')
            AND observed_at>=? AND observed_at<=? ORDER BY observed_at,external_id,kind LIMIT 10001""",
            (SOURCE,since,now.isoformat())).fetchall()
    return report(rows,now)


# In deployments where the capture role cannot SELECT the ledger, the owner
# may publish ONE aggregate report via scripts/nba_market_owner_report.sql.
# No credentials, ACL changes, event identifiers or raw provider data.
OWNER_CACHE_KEY = "gd-nba-market-owner-audit-v1"
OWNER_MAX_AGE = timedelta(hours=36)
COUNT_FIELDS = frozenset((
    "observations", "unique_ids", "matched", "exact_start", "minor_shift",
    "no_pregame", "no_final", "identity_conflicts", "result_conflicts",
    "temporal_conflicts", "invalid_events", "invalid_records", "invalid_identity_records"))
METRIC_FIELDS = frozenset(("brier", "log_loss", "accuracy", "coin_flip_brier", "coin_flip_log_loss"))


def validate_owner_snapshot(data, updated, now):
    """Validate an aggregate before it can be used as the private fallback."""
    now = _instant(now)
    if not isinstance(data, dict):
        raise ValueError("invalid aggregate")
    # Use the engine's canonical header and warning, not free-form cached text.
    expected = report([], now)
    if set(data) != set(expected):
        raise ValueError("unexpected fields")
    for field in ("source", "sport", "market", "window_days", "max_shift_minutes",
                  "min_evaluation_samples", "qualification", "warning"):
        if data[field] != expected[field] or type(data[field]) is not type(expected[field]):
            raise ValueError("unexpected report contract")
    as_of, since = _instant(data["as_of"]), _instant(data["since"])
    if _instant(updated) != as_of or not timedelta(0) <= now-as_of <= OWNER_MAX_AGE:
        raise ValueError("stale or inconsistent report timestamp")
    if as_of-since != timedelta(days=WINDOW_DAYS):
        raise ValueError("invalid window")
    counts = data["counts"]
    if not isinstance(counts,dict) or set(counts)!=COUNT_FIELDS or any(
            type(v) is not int or not 0<=v<=MAX_ROWS for v in counts.values()):
        raise ValueError("invalid report counts")
    c = counts
    groups=("matched","no_pregame","no_final","identity_conflicts","result_conflicts",
            "temporal_conflicts","invalid_events")
    if (sum(c[k] for k in groups)!=c["unique_ids"] or
            c["matched"]!=c["exact_start"]+c["minor_shift"] or
            c["unique_ids"]>c["observations"]+c["invalid_records"] or
            c["invalid_identity_records"]>c["invalid_records"] or
            c["invalid_events"]>c["invalid_records"] or
            2*c["matched"]>c["observations"]):
        raise ValueError("inconsistent report counts")
    metrics = data["metrics"]
    if data["status"]=="limited":
        if any(c.values()) or metrics is not None:
            raise ValueError("partial limited report")
    else:
        if data["status"]!=("evaluated" if c["matched"]>=MIN_MATCHES else "insufficient"):
            raise ValueError("incorrect evaluation status")
        if c["matched"]==0:
            if metrics is not None:
                raise ValueError("metrics without matches")
        elif (not isinstance(metrics,dict) or set(metrics)!=METRIC_FIELDS
              or any(type(v) not in (int,float) or not math.isfinite(v)
                     for v in metrics.values())
              or not 0<=metrics["brier"]<=1 or not 0<=metrics["accuracy"]<=1
              or not 0<=metrics["log_loss"]<=28
              or abs(metrics["coin_flip_brier"]-.25)>1e-9
              or abs(metrics["coin_flip_log_loss"]-math.log(2))>1e-9):
            raise ValueError("invalid aggregate metrics")
    return {**data,"source_mode":"owner_aggregate_cache"}


def read_owner_snapshot(target, now=None):
    now=_instant(now if now is not None else datetime.now(timezone.utc))
    with db_session(target) as db:
        row=db.execute("SELECT updated,data FROM model_cache WHERE name=?",(OWNER_CACHE_KEY,)).fetchone()
    if not row:
        return None
    try:
        return validate_owner_snapshot(json.loads(row["data"]), row["updated"], now)
    except (ValueError,TypeError,KeyError,OverflowError,AttributeError):
        # Do not return stale metrics, raw data or cached error text.
        return None
