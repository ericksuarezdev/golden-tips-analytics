import math

METRICS = {"pts":"Puntos","reb":"Rebotes","ast":"Asistencias","tpm":"Triples","pra":"Puntos + rebotes + asistencias",
           "pr":"Puntos + rebotes", "pa":"Puntos + asistencias", "ra":"Rebotes + asistencias",
           "stl":"Robos", "blk":"Tapones", "stocks":"Robos + tapones", "to":"Pérdidas",
           "oreb":"Rebotes ofensivos", "dreb":"Rebotes defensivos",
           "fga":"Tiros de campo intentados", "missed":"Tiros de campo fallados",
           "tpa":"Triples intentados", "fta":"Tiros libres intentados"}

COMPONENTS = {"pra":("pts","reb","ast"), "pr":("pts","reb"), "pa":("pts","ast"),
              "ra":("reb","ast"), "stocks":("stl","blk"), "missed":("fga","fgm")}

def filters(args):
    metric = args.get("metric","pts")
    window = {"5":5,"10":10,"20":20}.get(args.get("window"),10)
    side = "under" if args.get("side")=="under" else "over"
    raw = args.get("line","").strip().replace(",",".")
    try:
        line = float(raw)
    except ValueError:
        line = None
    if line is not None and (not math.isfinite(line) or not 0<=line<=200 or not (2*line).is_integer()):
        line = None
    venue = args.get("venue")
    return dict(venue=venue if venue in ("home","away") else "all",metric=metric if metric in METRICS else "pts",window=window,side=side,line=line,invalid=bool(raw and line is None))

def observed(games, cfg):
    line = cfg["line"]
    keys = COMPONENTS.get(cfg["metric"], (cfg["metric"],))
    bars, values = [], []
    hits = ties = 0
    for g in games[:cfg["window"]]:
        valid = all(type(g.get(k)) in (float,int) and 0<=g[k]<=400 and float(g[k]).is_integer() for k in keys)
        if cfg["metric"]=="tpm":
            valid = valid and type(g.get("tpa")) in (int,float) and g["tpm"]<=g["tpa"]<=200 and float(g["tpa"]).is_integer()
        if cfg["metric"] == "missed":
            valid = valid and g["fgm"] <= g["fga"] <= 200
            v = g["fga"] - g["fgm"] if valid else None
        else:
            v = sum(g[k] for k in keys) if valid else None
        state = "missing"
        if valid:
            values.append(v)
            state = "plain"
            if line is not None:
                if v==line:
                    ties += 1
                    state = "tie"
                elif (v>line)==(cfg["side"]=="over"):
                    hits += 1
                    state = "hit"
                else:
                    state = "miss"
        bars.append(dict(value=v,state=state))
    scale = max([1,line or 0]+values)
    for b in bars:
        b["height"]=round(100*(b["value"] or 0)/scale,2)
    return dict(bars=bars,n=len(values),hits=hits,ties=ties,missing=len(bars)-len(values),
                mean=round(sum(values)/len(values),1) if values else None,
                threshold=round(100*line/scale,2) if line is not None else None)
