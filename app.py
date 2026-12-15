from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
import urllib.request, json, os

app = FastAPI()
ROOT = Path(__file__).parent

@app.get("/api/health")
def health():
    return {"status": "ok", "version": "3.0"}

@app.get("/api/nba/search")
def search(q: str = ""):
    ql = q.lower().strip()
    base = [
        {"nombre": "Jayson Tatum", "equipo": "Boston Celtics", "posicion": "F", "id": "4066650"},
        {"nombre": "Jaylen Brown", "equipo": "Boston Celtics", "posicion": "G", "id": "4066651"},
        {"nombre": "Luka Doncic", "equipo": "LA Lakers", "posicion": "G", "id": "4066652"},
        {"nombre": "Nikola Jokic", "equipo": "Denver Nuggets", "posicion": "C", "id": "4066653"},
        {"nombre": "Shai Gilgeous-Alexander", "equipo": "OKC Thunder", "posicion": "G", "id": "4066654"},
        {"nombre": "Stephen Curry", "equipo": "Golden State Warriors", "posicion": "G", "id": "4066656"},
        {"nombre": "LeBron James", "equipo": "LA Lakers", "posicion": "F", "id": "4066657"},
        {"nombre": "Kevin Durant", "equipo": "Houston Rockets", "posicion": "F", "id": "4066658"},
        {"nombre": "Anthony Edwards", "equipo": "Minnesota Timberwolves", "posicion": "G", "id": "4066659"},
        {"nombre": "Giannis Antetokounmpo", "equipo": "Milwaukee Bucks", "posicion": "F", "id": "4066655"},
    ]
    if not ql:
        return base
    out = []
    for e in base:
        if ql in e["nombre"].lower():
            out.append(e)
    return out

@app.get("/api/valor")
def valor(prob: float = 0.5, cuota: float = 2.0, bank: float = 100000):
    v = (prob * cuota - 1) * 100
    k = 0
    if cuota > 1:
        k = (prob * cuota - 1) / (cuota - 1)
    if k < 0:
        k = 0
    apuesta = round(bank * k * 0.25)
    rec = "APOSTAR" if v > 5 else "NO VALOR"
    return {"valor_pct": round(v, 2), "kelly_pct": round(k * 100, 2), "apuesta_sugerida": apuesta, "recomendacion": rec}

@app.get("/api/odds")
def odds():
    key = os.environ.get("ODDS_API_KEY", "")
    if not key:
        return {"error": "Falta ODDS_API_KEY"}
    url = "https://api.the-odds-api.com/v4/sports/basketball_nba/odds/?apiKey=" + key + "&regions=us&markets=h2h&oddsFormat=decimal"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read().decode())
    except Exception as e:
        return {"error": str(e)}

@app.get("/")
def home():
    f = ROOT / "static" / "index.html"
    return FileResponse(str(f))

app.mount("/static", StaticFiles(directory=str(ROOT / "static")), name="static")
