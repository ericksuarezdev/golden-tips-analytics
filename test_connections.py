"""Optional live connectivity diagnostic, never prints credentials or account data."""
import os
from pathlib import Path
import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")

def check(name, url, key, *, header=False):
    print(f"\n{name}")
    if not key:
        print("Clave no configurada; prueba omitida.")
        return
    try:
        response=requests.get(url,headers={"x-apisports-key":key} if header else {},
                              params={} if header else {"apiKey":key},timeout=15)
        if not response.ok:
            print(f"Proveedor devolvió HTTP {response.status_code}. Revisa clave, cobertura o límites.")
            return
        data=response.json()
        if isinstance(data,dict) and data.get("errors"):
            print("El proveedor rechazó la consulta; revisa el panel de tu cuenta.")
            return
        print("Conexión correcta. Respuesta JSON recibida.")
        remaining=response.headers.get("x-requests-remaining")
        if remaining is not None: print("Solicitudes restantes según proveedor:",remaining)
    except (requests.RequestException,ValueError):
        print("Conexión fallida o respuesta inválida. Revisa la red y el proveedor.")

if __name__=="__main__":
    check("API-Football","https://v3.football.api-sports.io/status",os.getenv("API_FOOTBALL_KEY"),header=True)
    check("The Odds API","https://api.the-odds-api.com/v4/sports/",os.getenv("THE_ODDS_API_KEY") or os.getenv("ODDS_API_KEY"))
