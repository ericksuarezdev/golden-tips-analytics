from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
import urllib.request, json

app = FastAPI()
ROOT = Path(__file__).parent

@app.get("/api/health")
def health():
    return {"status": "ok", "version": "2.1"}

@app.get("/api/nba/search")
def nba_search(q: str = ""):
    ql = q.lower().strip()
    if not ql:
        return []
    estrellas = [
        {"nombre": "Jayson Tatum", "equipo": "Boston Celtics", "posicion": "F"},
        {"nombre": "Jaylen Brown", "equipo": "Boston Celtics", "posicion": "G"},
        {"nombre": "Luka Doncic", "equipo": "LA Lakers", "posicion": "G"},
        {"nombre": "Nikola Jokic", "equipo": "Denver Nuggets", "posicion": "C"},
        {"nombre": "Shai Gilgeous-Alexander", "equipo": "OKC Thunder", "posicion": "G"},
        {"nombre": "Giannis Antetokounmpo", "equipo": "Milwaukee Bucks", "posicion": "F"},
        {"nombre": "Stephen Curry", "equipo": "Golden State Warriors", "posicion": "G"},
        {"nombre": "Kevin Durant", "equipo": "Houston Rockets", "posicion": "F"},
        {"nombre": "LeBron James", "equipo": "LA Lakers", "posicion": "F"},
        {"nombre": "Anthony Edwards", "equipo": "Minnesota Timberwolves", "posicion": "G"},
        {"nombre": "Victor Wembanyama", "equipo": "San Antonio Spurs", "posicion": "C"},
        {"nombre": "Devin Booker", "equipo": "Phoenix Suns", "posicion": "G"},
    ]
    out = []
    for e in estrellas:
        if ql in e["nombre"].lower():
            out.append(e)
    return out

@app.get("/")
def home():
    f = ROOT / "static" / "index.html"
    if f.exists():
        return FileResponse(str(f))
    return JSONResponse({"msg": "Golden Tips OK"})

app.mount("/static", StaticFiles(directory=str(ROOT / "static")), name="static")
