from flask import Flask, jsonify, request, send_file
import requests, os
app = Flask(__name__)
ODDS_KEY = os.environ.get("ODDS_API_KEY", "")

@app.route('/')
def home():
    # Busca index.html en static/ o en la raíz
    if os.path.exists('static/index.html'):
        return send_file('static/index.html')
    if os.path.exists('index.html'):
        return send_file('index.html')
    return "Falta index.html - ponlo en static/", 404

@app.route('/api/valor')
def valor():
    try:
        prob=float(request.args.get('prob',0.5))
        cuota=float(request.args.get('cuota',1.9))
        bank=float(request.args.get('bank',100000))
        valor=(prob*cuota-1)*100
        kelly=((prob*cuota-1)/(cuota-1))*100 if cuota>1 else 0
        kelly_seguro=max(0,kelly*0.25)
        apuesta=bank*kelly_seguro/100
        rec="✅ APUESTA CON VALOR" if valor>0 else "❌ SIN VALOR - NO APOSTAR"
        return jsonify({"valor_pct":round(valor,2),"kelly_pct":round(kelly_seguro,2),"apuesta_sugerida":round(apuesta),"recomendacion":rec})
    except Exception as e:
        return jsonify({"error":str(e)})

@app.route('/api/nba/search')
def search():
    q=request.args.get('q','').lower()
    jugadores=[
        {"nombre":"Jayson Tatum","equipo":"Boston Celtics","posicion":"Alero"},
        {"nombre":"Stephen Curry","equipo":"Golden State Warriors","posicion":"Base"},
        {"nombre":"Nikola Jokic","equipo":"Denver Nuggets","posicion":"Pivot"},
        {"nombre":"Luka Doncic","equipo":"Los Angeles Lakers","posicion":"Base"},
        {"nombre":"Giannis Antetokounmpo","equipo":"Milwaukee Bucks","posicion":"Ala-Pivot"},
        {"nombre":"Kevin Durant","equipo":"Houston Rockets","posicion":"Alero"},
        {"nombre":"LeBron James","equipo":"Los Angeles Lakers","posicion":"Alero"}
    ]
    return jsonify([j for j in jugadores if q in j["nombre"].lower()])

@app.route('/api/odds')
def odds():
    if not ODDS_KEY:
        return jsonify({"error":"Falta ODDS_API_KEY en Render > Environment"})
    try:
        url="https://api.the-odds-api.com/v4/sports/basketball_nba/odds"
        p={"apiKey":ODDS_KEY,"regions":"us","markets":"h2h,spreads,totals","oddsFormat":"decimal"}
        r=requests.get(url,params=p,timeout=10)
        return jsonify(r.json())
    except Exception as e:
        return jsonify({"error":str(e)})

if __name__=='__main__':
    port=int(os.environ.get("PORT",10000))
    app.run(host='0.0.0.0',port=port)
