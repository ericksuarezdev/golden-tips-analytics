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
    url = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams?limit=100"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read().decode())
    except Exception as e:
        return [{"error": str(e)}]
    out = []
    for t in data.get("sports", [{}])[0].get("leagues", [{}])[0].get("teams", []):
        team = t.get("team", {})
        for a in team.get("athletes", []):
            at = a.get("athlete", a)
            nombre = at.get("fullName", "") or at.get("displayName", "")
            if ql in nombre.lower():
                out.append({"nombre": nombre, "equipo": team.get("displayName", ""), "posicion": at.get("position", {}).get("abbreviation", "")})
    return out

@app.get("/")
def home():
    f = ROOT / "static" / "index.html"
    if f.exists():
        return FileResponse(str(f))
    return JSONResponse({"msg": "Golden Tips OK, falta index.html"})

app.mount("/static", StaticFiles(directory=str(ROOT / "static")), name="static")
