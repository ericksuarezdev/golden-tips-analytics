from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from pathlib import Path
import sqlite3, math, urllib.request, json, urllib.parse

ROOT = Path(__file__).parent
DB = ROOT / "sports_analytics.db"
app = FastAPI(title="Golden Tips Pro", version="2.0.0")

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

# --- HELPER PARA LLAMAR APIS GRATIS ---
def fetch_json(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {"User-Agent":"Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode())

@app.get("/api/health")
def health():
    return {"status":"ok","version":"2.0.0","data_mode":"NBA real + resto demo"}

@app.post("/api/ev")
def calculate_ev(x: EVInput):
    ev = x.probability * x.odds - 1
    ev_percent = round(ev*100, 2)
    tiene_valor = ev > 0.03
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

# ===== NUEVO: NBA REAL - SIN LLAVE =====
@app.get("/api/nba/search")
def nba_search(q: str):
    # Busca jugador real en BallDontLie (gratis)
    try:
        data = fetch_json(f"https://api.balldontlie.io/nba/v1/players?search={urllib.parse.quote(q)}&per_page=10")
        players = []
        for p in data.get("data", []):
            players.append({
                "id": p["id"],
                "nombre": f"{p['first_name']} {p['last_name']}",
                "posicion": p.get("position"),
                "equipo": p.get("team", {}).get("full_name"),
                "altura": p.get("height"),
            })
        return {"jugadores": players, "fuente": "BallDontLie - datos reales"}
    except Exception as e:
        return {"jugadores": [], "error": str(e), "nota": "Si falla, prueba en 1 min, la API gratis a veces se cae"}

@app.get("/api/nba/stats")
def nba_stats(player_id: int, season: int = 2025):
    try:
        # Promedio de temporada real
        data = fetch_json(f"https://api.balldontlie.io/nba/v1/season_averages?season={season}&player_ids[]={player_id}")
        d = data.get("data", [])[0] if data.get("data") else None
        if not d:
            return {"error": "Sin datos de esa temporada, prueba season=2024"}
        return {
            "player_id": player_id,
            "season": season,
            "partidos": d["games_played"],
            "puntos": round(d["pts"], 1),
            "rebotes": round(d["reb"], 1),
            "asistencias": round(d["ast"], 1),
            "triples": round(d["fg3m"], 1),
            "robos": round(d["stl"], 1),
            "tapones": round(d["blk"], 1),
            "minutos": round(d["min"], 1),
            "fuente": "BallDontLie - temporada real"
        }
    except Exception as e:
        raise HTTPException(500, f"Error NBA API: {str(e)}")

@app.get("/api/nba/props")
def nba_props(player_id: int, stat: str = "pts", linea: float = 25.5, odds: float = 1.90, stake: float = 500, season: int = 2025):
    # Calcula probabilidad real con distribución normal simple basada en promedio
    try:
        s = nba_stats(player_id, season)
        if "error" in s:
            return s
        mapa = {"pts": s["puntos"], "reb": s["rebotes"], "ast": s["asistencias"], "triples": s["triples"], "fg3m": s["triples"]}
        promedio = mapa.get(stat.lower(), s["puntos"])
        # Desviación estándar estimada por stat (NBA real aprox)
        sd_map = {"pts": 6.5, "reb": 3.2, "ast": 2.8, "triples": 1.4}
        sd = sd_map.get(stat.lower(), 5.0)
        # Probabilidad de Over usando normal
        z = (linea - promedio) / sd
        # Aproximación normal
        import math as m
        prob_over = 0.5 * (1 - m.erf(z / m.sqrt(2)))
        prob_over = max(0.05, min(0.95, prob_over))
        ev = prob_over * odds - 1
        return {
            "promedio_real": promedio,
            "linea": linea,
            "stat": stat,
            "prob_over": round(prob_over*100, 1),
            "prob_under": round((1-prob_over)*100, 1),
            "ev_percent": round(ev*100, 2),
            "veredicto": "TIENE VALOR OVER" if ev > 0.03 else ("TIENE VALOR UNDER" if (1-prob_over)*odds - 1 > 0.03 else "SIN VALOR"),
            "recomendacion": "APOSTAR OVER" if ev > 0.03 else ("APOSTAR UNDER" if (1-prob_over)*odds - 1 > 0.03 else "NO APOSTAR"),
            "color": "verde" if ev > 0.03 or (1-prob_over)*odds - 1 > 0.03 else "rojo",
            "cuota_justa_over": round(1/prob_over, 2),
            "fuente": "Promedio real + modelo normal"
        }
    except Exception as e:
        raise HTTPException(500, str(e))

@app.get("/api/scan")
def scan():
    examples = [
        {"sport":"NBA","event":"EJEMPLO —
