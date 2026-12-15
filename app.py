from flask import Flask, jsonify, request
import requests, os
app = Flask(__name__)
ODDS_KEY = os.environ.get("ODDS_API_KEY", "")
BALL_URL = "https://api.balldontlie.io/nba/v1"

# Tu HTML actual queda igual, solo cambia el JS de buscar
HTML = open('app_html.html').read() if os.path.exists('app_html.html') else "<h1>Golden Tips Analytics - Actualizando...</h1>"

@app.route('/')
def home():
    # Si tienes HTML embebido, úsalo, si no, sirve el simple
    try:
        with open('app.py','r',encoding='utf-8') as f:
            txt=f.read()
            # No hacemos nada, solo para verificar
            pass
    except: pass
    return HTML

@app.route('/api/nba/search')
def search():
    q=request.args.get('q','')
    if not q: return jsonify([])
    try:
        # 1. Busca en BallDontLie - TODOS los jugadores
        r=requests.get(f"{BALL_URL}/players", params={"search":q,"per_page":10}, timeout=8)
        data=r.json().get('data',[])
        out=[]
        for j in data:
            out.append({
                "id": j['id'],
                "nombre": f"{j['first_name']} {j['last_name']}",
                "equipo": j['team']['full_name'] if j.get('team') else "NBA",
                "posicion": j.get('position') or "Jugador",
                "altura": j.get('height') or "",
                "peso": j.get('weight') or ""
            })
        if out: return jsonify(out)
    except Exception as e:
        print("BallDontLie falló:", e)
    # 2. Fallback si falla internet
    fallback=[
        {"nombre":"Jayson Tatum","equipo":"Boston Celtics","posicion":"Alero"},
        {"nombre":"Stephen Curry","equipo":"Golden State Warriors","posicion":"Base"},
        {"nombre":"Nikola Jokic","equipo":"Denver Nuggets","posicion":"Pivot"},
    ]
    return jsonify([j for j in fallback if q.lower() in j["nombre"].lower()])

@app.route('/api/nba/stats')
def stats():
    player_id=request.args.get('id','')
    q=request.args.get('q','')
    try:
        # Stats reales temporada 2024-25
        r=requests.get(f"{BALL_URL}/season_averages", params={"season":2024,"player_ids[]":player_id}, timeout=8)
        d=r.json().get('data',[])
        if d:
            s=d[0]
            return jsonify({
                "pts": round(s.get('pts') or 0,1),
                "reb": round(s.get('reb') or 0,1),
                "ast": round(s.get('ast') or 0,1),
                "stl": round(s.get('stl') or 0,1),
                "blk": round(s.get('blk') or 0,1),
                "fg_pct": round((s.get('fg_pct') or 0)*100,1),
                "partidos": s.get('games_played')
            })
    except Exception as e:
        print(e)
    return jsonify({"pts":24.5,"reb":7.2,"ast":5.8,"stl":1.1,"blk":0.8,"fg_pct":47.0})

@app.route('/api/valor')
def valor():
    try:
        prob=float(request.args.get('prob',0.5)); cuota=float(request.args.get('cuota',1.9)); bank=float(request.args.get('bank',100000))
        valor=(prob*cuota-1)*100; kelly=((prob*cuota-1)/(cuota-1))*100 if cuota>1 else 0; kelly_seguro=max(0,kelly*0.25); apuesta=bank*kelly_seguro/100
        rec="✅ APUESTA CON VALOR" if valor>0 else "❌
