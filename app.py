from flask import Flask, jsonify, request
import requests, os
app = Flask(__name__)
ODDS_KEY = os.environ.get("ODDS_API_KEY", "")

HTML = """<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Golden Tips Analytics</title><style>
*{box-sizing:border-box}body{margin:0;background:#070B14;color:#fff;font-family:system-ui,sans-serif}
.top{background:linear-gradient(135deg,#0A1428,#1A2E55);padding:22px 16px;text-align:center;border-bottom:2px solid #F5C518}
.logo{font-size:28px;font-weight:900}.logo span{color:#F5C518}.sub{color:#AAB8D6;font-size:11px;letter-spacing:2px;margin-top:6px}
.pill{display:inline-block;background:#0F3D26;color:#00E676;padding:6px 12px;border-radius:20px;font-size:11px;font-weight:800;margin-top:10px}
.wrap{padding:14px;max-width:560px;margin:0 auto;padding-bottom:40px}
.tabs{display:flex;gap:8px;background:#111A2E;padding:6px;border-radius:14px}.tab{flex:1;padding:12px;border-radius:10px;text-align:center;font-size:13px;font-weight:800;color:#8EA0C2;cursor:pointer}.tab.active{background:#F5C518;color:#000}
.hero{background:#1B2F52;padding:18px;border-radius:18px;margin-top:14px;border:1px solid #2A3F66}.hero h2{margin:0;font-size:22px}.hero p{color:#AAB8D6;font-size:13px}
.kpi{display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px;margin-top:12px}.kpi div{background:#16213A;padding:14px 10px;border-radius:14px;text-align:center}.kpi small{color:#8EA0C2;font-size:11px}.kpi b{font-size:26px;display:block}.kpi b.g{color:#00E676}.kpi b.y{color:#F5C518}
.card{background:#131E33;padding:16px;border-radius:18px;margin-top:12px;border:1px solid #1E2A44}.card h3{margin:0 0 4px}.card p{color:#8EA0C2;font-size:12px}
.row{display:flex;justify-content:space-between;padding:11px 0;border-bottom:1px solid #1E2A44}.row:last-child{border:0}
.bar{height:10px;background:#2C3E63;border-radius:20px;overflow:hidden;margin:5px 0 12px}.fill{height:100%;background:linear-gradient(90deg,#F5C518,#00E676)}
input,select{width:100%;padding:14px;margin:6px 0;border-radius:12px;border:1px solid #2C3E63;background:#070B14;color:#fff;font-size:16px}
button{background:#F5C518;color:#000;padding:15px;width:100%;border:0;border-radius:12px;font-weight:900;font-size:16px;cursor:pointer}button.sec{background:#1E2A44;color:#fff}
.partido{background:#0B0F1A;padding:14px;border-radius:14px;margin:10px 0}.badge{background:#F5C518;color:#000;padding:3px 8px;border-radius:20px;font-size:11px;font-weight:900}
.mercado{background:#0B0F1A;padding:14px;border-radius:14px;margin:8px 0;border-left:4px solid #F5C518}
.compar{display:grid;grid-template-columns:1fr 1fr;gap:10px}.compar div{background:#0B0F1A;padding:14px;border-radius:14px;text-align:center}
.sug{background:#0B0F1A;padding:10px;border-radius:10px;margin:4px 0;cursor:pointer;border:1px solid #1E2A44}
.footer{text-align:center;color:#5A6A8A;font-size:11px;padding:20px}
</style></head><body>
<div class="top"><div class="logo">⭐ GOLDEN <span>TIPS</span> ANALYTICS</div><div class="sub">TODOS LOS JUGADORES NBA • DATOS REALES</div><span class="pill">● LIVE • +500 JUGADORES</span></div>
<div class="wrap">
<div class="tabs"><div class="tab active" onclick="show('jugador',this)">🏀 JUGADOR</div><div class="tab" onclick="show('mercados',this)">📈 MERCADOS</div><div class="tab" onclick="show('calc',this)">💰 KELLY</div></div>
<div id="sec-jugador">
<div class="hero"><h2>🔥 Pick del Día</h2><p id="heroTxt">Busca cualquier jugador NBA abajo</p><div class="kpi"><div><small>Probabilidad</small><b class="y" id="probTxt">82%</b></div><div><small>Confianza</small><b class="g" id="confTxt">ALTA</b></div><div><small>Valor</small><b class="g">+12.4%</b></div></div></div>
<input id="q" placeholder="Escribe: Curry, Reaves, White, Wembanyama..." oninput="sugerir()"><div id="sugs"></div><button onclick="buscar()">🔍 ANALIZAR JUGADOR</button>
<div class="card"><h3>📊 Análisis - <span class="badge" id="jugNom">BUSCA UN JUGADOR</span></h3><p id="equipoTxt">Equipo • Posición</p>
<div class="row"><span>🏀 Puntos / partido</span><b id="pts">-</b></div>
<div class="row"><span>💪 Rebotes / partido</span><b id="reb">-</b></div>
<div class="row"><span>🎯 Asistencias / partido</span><b id="ast">-</b></div>
<div class="row"><span>🥷 Robos</span><b id="stl">-</b></div>
<div class="row"><span>🧱 Tapones</span><b id="blk">-</b></div>
<div class="row"><span>🎯 % Tiro</span><b id="fg">-</b></div></div>
<div class="card"><h3>📈 Evaluación de Mercados</h3>
Puntos Over <span style="float:right" id="mPts">78%</span><div class="bar"><div class="fill" id="bPts" style="width:78%"></div></div>
Rebotes Over <span style="float:right" id="mRe
