from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from pathlib import Path
import sqlite3, math, urllib.request, json, urllib.parse

ROOT = Path(__file__).parent
DB = ROOT / "sports_analytics.db"
app = FastAPI(title="Golden Tips Pro", version="2.0")

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute("CREATE TABLE IF NOT EXISTS bets (id INTEGER PRIMARY KEY AUTOINCREMENT, event TEXT, market TEXT, odds REAL, stake REAL, probability REAL, bank_antes REAL DEFAULT 0, result TEXT DEFAULT 'pending', created_at TEXT DEFAULT CURRENT_TIMESTAMP)")
    con.commit()
    return con

def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent":"Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode())

@app.get("/api/health")
def health():
    return {"status":"ok","version":"2.0"}

@app.post("/api/ev")
def ev(x: dict):
    p = float(x.get("probability",0.5))
    o = float(x.get("odds",1.9))
    s = float(x.get("stake",500))
    evv = p*o-1
    tiene = evv > 0.03
    return {"ev_percent":round(evv*100,2),"fair_odds":round(1/p,3),"expected_value_money":round(s*evv,2),"veredicto":"TIENE VALOR" if tiene else "SIN VALOR","recomendacion":"APOSTAR" if tiene else "NO APOSTAR","color":"verde" if tiene else "rojo"}

@app.get("/api/nba/search")
def nba_search(q: str):
    try:
        d = fetch_json(f"https://api.balldontlie.io/nba/v1/players?search={urllib.parse.quote(q)}&per_page=10")
        out=[]
        for p in d.get("data",[]):
            out.append({"id":p["id"],"nombre":p["first_name"]+" "+p["last_name"],"posicion":p.get("position"),"equipo":p.get("team",{}).get("full_name")})
        return {"jugadores":out}
    except Exception as e:
        return {"jugadores":[],"error":str(e)}

@app.get("/api/nba/stats")
def nba_stats(player_id: int, season: int = 2025):
    try:
        d = fetch_json(f"https://api.balldontlie.io/nba/v1/season_averages?season={season}&player_ids[]={player_id}")
        a = d.get("data",[])[0] if d.get("data") else None
        if not a:
            return {"error":"Sin datos"}
        return {"player_id":player_id,"season":season,"partidos":a["games_played"],"puntos":round(a["pts"],1),"rebotes":round(a["reb"],1),"asistencias":round(a["ast"],1),"triples":round(a["fg3m"],1),"minutos":round(a["min"],1)}
    except Exception as e:
        return {"error":str(e)}

@app.get("/api/nba/props")
def nba_props(player_id: int, stat: str = "pts", linea: float = 25.5, odds: float = 1.90, season: int = 2025):
    s = nba_stats(player_id, season)
    if "error" in s:
        return s
    mapa = {"pts":s["puntos"],"reb":s["rebotes"],"ast":s["asistencias"],"triples":s["triples"]}
    prom = mapa.get(stat, s["puntos"])
    sd = {"pts":6.5,"reb":3.2,"ast":2.8,"triples":1.4}.get(stat,5.0)
    z = (linea-prom)/sd
    prob = 0.5*(1-math.erf(z/math.sqrt(2)))
    prob = max(0.05,min(0.95,prob))
    evv = prob*odds-1
    return {"promedio_real":prom,"linea":linea,"stat":stat,"prob_over":round(prob*100,1),"ev_percent":round(evv*100,2),"veredicto":"TIENE VALOR OVER" if evv>0.03 else "SIN VALOR","recomendacion":"APOSTAR OVER" if evv>0.03 else "NO APOSTAR","color":"verde" if evv>0.03 else "rojo","cuota_justa_over":round(1/prob,2)}

@app.get("/api/poisson")
def poisson(lam: float = 1.4):
    probs=[math.exp(-lam)*lam**k/math.factorial(k) for k in range(9)]
    return {"lambda":lam,"probabilities":[round(p,6) for p in probs]}

@app.get("/api/scan")
def scan():
    return {"picks":[{"sport":"NBA","event":"EJEMPLO","market":"Puntos","selection":"Mas 20.5","odds":1.9,"model_probability":0.6,"ev_percent":14.0}]}

@app.post("/api/bets")
def add_bet(x: dict):
    con=db()
    cur=con.execute("INSERT INTO bets(event,market,odds,stake,probability,bank_antes,result) VALUES(?,?,?,?,?,?,?)",(x.get("event",""),x.get("market",""),x.get("odds",1.9),x.get("stake",500),x.get("probability"),x.get("bank_antes",0),x.get("result","pending")))
    con.commit()
    row=con.execute("SELECT * FROM bets WHERE id=?",(cur.lastrowid,)).fetchone()
    con.close()
    d=dict(row)
    d["bank_restante"]=round((x.get("bank_antes",0) or 0)-x.get("stake",0),2)
    d["mensaje"]=f"Guardado. Te quedan ${d['bank_restante']}"
    return d

@app.get("/api/performance")
def perf():
    con=db(); rows=con.execute("SELECT * FROM bets WHERE result!='pending'").fetchall(); con.close()
    settled=[r for r in rows if r["result"] in ("win","loss")]
    wins=sum(1 for r in settled if r["result"]=="win")
    stake=sum(r["stake"] for r in settled)
    profit=sum(r["stake"]*(r["odds"]-1) if r["result"]=="win" else -r["stake"] for r in settled)
    return {"settled":len(settled),"wins":wins,"hit_rate":round(wins/len(settled)*100,2) if settled else 0,"profit":round(profit,2),"roi":round(profit/stake*100,2) if stake else 0}

@app.get("/")
def index():
    f=ROOT/"static"/"index.html"
    if f.exists():
        return FileResponse(f)
    return {"status":"ok","app":"Golden Tips Pro"}

try:
    app.mount("/", StaticFiles(directory=ROOT/"static"), name="static")
except:
    pass
