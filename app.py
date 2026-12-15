
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from pathlib import Path
import sqlite3, math, random

ROOT = Path(__file__).parent
DB = ROOT / "sports_analytics.db"
app = FastAPI(title="Sports Analytics Pro", version="0.1.0")

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute("""CREATE TABLE IF NOT EXISTS bets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event TEXT NOT NULL, market TEXT NOT NULL,
        odds REAL NOT NULL, stake REAL NOT NULL,
        probability REAL, bank_antes REAL DEFAULT 0,
        result TEXT NOT NULL DEFAULT 'pending',
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""")
    con.commit()
    return con

class EVInput(BaseModel):
    probability: float = Field(gt=0, lt=1)
    odds: float = Field(gt=1)
    stake: float = Field(gt=0, default=10000)

class BetInput(BaseModel):
    event: str
    market: str
    odds: float = Field(gt=1)
    stake: float = Field(gt=0)
    probability: float | None = Field(default=None, gt=0, lt=1)
    bank_antes: float | None = Field(default=0)
    result: str = "pending"

@app.get("/api/health")
def health():
    return {"status":"ok","version":"0.1.0","data_mode":"demo_until_provider_connected"}

@app.post("/api/ev")
def calculate_ev(x: EVInput):
    ev = x.probability * x.odds - 1
    ev_percent = round(ev*100, 2)
    # NUEVO: veredicto simple
    tiene_valor = ev > 0.03  # mas de 3% = valor real
    return {
        "ev_percent": ev_percent,
        "fair_odds": round(1/x.probability, 3),
        "implied_probability_percent": round(100/x.odds, 2),
        "net_profit_if_win": round(x.stake*(x.odds-1), 2),
        "expected_value_money": round(x.stake*ev, 2),
        "positive_ev": ev > 0,
        "veredicto": "TIENE VALOR" if tiene_valor else "SIN VALOR",
        "recomendacion": "APOSTAR" if tiene_valor else "NO APOSTAR",
        "color": "verde" if tiene_valor else "rojo"
    }

@app.get("/api/scan")
def scan():
    examples = [
        {"sport":"NBA","event":"EJEMPLO — Equipo A vs Equipo B","market":"Jugador · puntos","selection":"Más de 20.5","odds":1.90,"model_probability":0.60,"source":"DEMO"},
        {"sport":"Fútbol","event":"EJEMPLO — Equipo C vs Equipo D","market":"Total goles","selection":"Más de 1.5","odds":1.55,"model_probability":0.68,"source":"DEMO"},
        {"sport":"Tenis","event":"EJEMPLO — Jugador E vs Jugador F","market":"Ganador","selection":"Jugador E","odds":1.80,"model_probability":0.57,"source":"DEMO"},
        {"sport":"NFL","event":"EJEMPLO — Equipo G vs Equipo H","market":"Hándicap","selection":"Equipo G","odds":2.05,"model_probability":0.50,"source":"DEMO"}
    ]
    for x in examples:
        x["ev_percent"] = round((x["model_probability"]*x["odds"]-1)*100,2)
        x["fair_odds"] = round(1/x["model_probability"],2)
        x["status"] = "DEMO — no es una recomendación real"
    return {"mode":"demo","notice":"No hay proveedor deportivo conectado. Estos registros son ficticios.","picks":sorted(examples,key=lambda z:z["ev_percent"],reverse=True)}

@app.post("/api/bets")
def add_bet(x: BetInput):
    if x.result not in ("pending","win","loss","void"):
        raise HTTPException(400,"Resultado inválido")
    con=db()
    cur=con.execute("INSERT INTO bets(event,market,odds,stake,probability,bank_antes,result) VALUES(?,?,?,?,?,?,?)",
                    (x.event,x.market,x.odds,x.stake,x.probability,x.bank_antes,x.result))
    con.commit()
    row=con.execute("SELECT * FROM bets WHERE id=?",(cur.lastrowid,)).fetchone()
    con.close()
    d = dict(row)
    d["bank_restante"] = round((x.bank_antes or 0) - x.stake, 2)
    d["mensaje"] = f"Guardado. Te quedan ${d['bank_restante']} de bank"
    return d

@app.get("/api/bets")
def list_bets():
    con=db(); rows=con.execute("SELECT * FROM bets ORDER BY id DESC").fetchall(); con.close()
    return [dict(r) for r in rows]

@app.patch("/api/bets/{bet_id}")
def settle_bet(bet_id:int, result:str):
    if result not in ("pending","win","loss","void"):
        raise HTTPException(400,"Resultado inválido")
    con=db(); cur=con.execute("UPDATE bets SET result=? WHERE id=?",(result,bet_id)); con.commit()
    if cur.rowcount==0:
        con.close(); raise HTTPException(404,"Registro no encontrado")
    row=con.execute("SELECT * FROM bets WHERE id=?",(bet_id,)).fetchone(); con.close()
    return dict(row)

@app.get("/api/performance")
def performance():
    con=db(); rows=con.execute("SELECT * FROM bets WHERE result!='pending'").fetchall(); con.close()
    settled=[r for r in rows if r["result"] in ("win","loss")]
    wins=sum(1 for r in settled if r["result"]=="win")
    stake=sum(r["stake"] for r in settled)
    profit=sum(r["stake"]*(r["odds"]-1) if r["result"]=="win" else -r["stake"] for r in settled)
    return {"settled":len(settled),"wins":wins,"hit_rate":round(wins/len(settled)*100,2) if settled else None,
            "profit":round(profit,2),"roi":round(profit/stake*100,2) if stake else None,
            "note":"ROI histórico de registros liquidados; no predice resultados futuros."}

@app.get("/api/poisson")
def poisson(lam:float=1.4, max_goals:int=8):
    if not 0 < lam <= 10 or not 1 <= max_goals <= 15:
        raise HTTPException(400,"Parámetros fuera de rango")
    probs=[math.exp(-lam)*lam**k/math.factorial(k) for k in range(max_goals+1)]
    return {"lambda":lam,"probabilities":[round(p,6) for p in probs],
            "covered_probability_percent":round(sum(probs)*100,3),
            "note":"Demostración matemática. Lambda debe estimarse con datos históricos validados."}

@app.get("/")
def index():
    return FileResponse(ROOT/"static"/"index.html")

app.mount("/", StaticFiles(directory=ROOT/"static"), name="static")
