from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
import sqlite3, math, urllib.request, json, urllib.parse

ROOT = Path(__file__).parent
DB = ROOT / "sports_analytics.db"
app = FastAPI(title="Golden Tips Pro", version="2.1")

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
    return {"status":"ok","version":"2.1"}

@app.post("/api/ev")
def ev(x: dict):
    p = float(x.get("probability",0.5))
    o = float(x.get("odds",1.9))
    s = float(x.get("stake",500))
    evv = p*o-1
    tiene = evv > 0.03
    return {"ev_percent":round(evv*100,2),"fair_odds":round(1/p,3),"expected_value_money":round(s*evv,2),"veredicto":"TIENE VALOR" if tiene else "SIN VALOR","recomendacion":"APOSTAR" if tiene else
