"""Independent basketball box-score metrics. Missing inputs stay unknown."""
from math import isfinite

def number(row, key):
    value = row.get(key)
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value) else None

def ratio(a, b):
    return a / b if a is not None and b is not None and b > 0 else None

def total(row, *keys):
    values = [number(row, k) for k in keys]
    return sum(values) if all(v is not None for v in values) else None

def player_metrics(row):
    """Canonical box score: pts, reb, ast, stl, blk, tov, fgm, fga, fg3m, fta."""
    p, fgm, fga, threes, fta = [number(row,k) for k in ('pts','fgm','fga','fg3m','fta')]
    ts = ratio(p, 2*(fga+.44*fta)) if fga is not None and fta is not None else None
    efg = ratio(fgm+.5*threes, fga) if fgm is not None and threes is not None else None
    categories = [number(row,k) for k in ('pts','reb','ast','stl','blk')]
    known = sum(v is not None and v >= 10 for v in categories)
    missing = categories.count(None)
    def achievement(n):
        return True if known >= n else False if known+missing < n else None
    return {'pra':total(row,'pts','reb','ast'), 'pr':total(row,'pts','reb'),
            'pa':total(row,'pts','ast'), 'ra':total(row,'reb','ast'),
            'ts_pct':None if ts is None else 100*ts,
            'efg_pct':None if efg is None else 100*efg,
            'ast_tov':ratio(number(row,'ast'),number(row,'tov')),
            'double_double':achievement(2),'triple_double':achievement(3)}

def recent_summary(rows, metric, limit=10):
    """Rows must be unique completed player games, newest first, before analysis cutoff."""
    if limit not in (5,10,20):
        raise ValueError('limit must be 5, 10 or 20')
    sample = list(rows)[:limit]
    values = [number(row,metric) for row in sample]
    values = [v for v in values if v is not None]
    return {'games':len(sample),'observed':len(values),
            'average':sum(values)/len(values) if values else None,
            'minimum':min(values) if values else None,
            'maximum':max(values) if values else None}
