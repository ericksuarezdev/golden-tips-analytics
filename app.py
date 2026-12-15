from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
import urllib.request, json, os, time

app = FastAPI()
ROOT = Path(__file__).parent
CACHE = {"players": [], "ts": 0}

def cargar_jugadores():
    if CACHE["players"] and time.time() - CACHE["ts"] < 3600:
        return CACHE["players"]
    jugadores = []
    for team_id in range(1, 31):
        try:
            url = f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/{team_id}/roster"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=8) as r:
                d = json.loads(r.read().decode())
            team = d.get("team
