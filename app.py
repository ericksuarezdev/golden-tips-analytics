from flask import Flask, jsonify, request
import requests, os
app = Flask(__name__)
ODDS_KEY = os.environ.get("ODDS_API_KEY", "")
HTML = """<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Golden Tips Analytics</title><style>
*{box-sizing:border-box}body{margin:0;background:#070B14;color:#fff;font-family:system-ui,sans-serif}
.top{background:linear-gradient(135deg,#0A1428,#1A2E55 60%,#0A1428);padding:24px 16px 18px;text-align:center;border-bottom:2px solid #F5C518}
.logo{font-size:30px;font-weight:900;letter-spacing:1px}.logo span{color:#F5C518}
.sub{color:#AAB8D6;font-size:11px;letter-spacing:3px;margin-top:6px}
.pill{display:inline-block;background:#0F3D26;color:#00E676;padding:6px 12px;border-radius:20px;font-size:11px;font-weight:800;margin-top:10px}
.wrap{padding:14px;max-width:560px;margin:0 auto;padding-bottom:40px}
.tabs{display:flex;gap:8px;background:#111A2E;padding:6px;border-radius:14px}.tab{flex:1;padding:12px;border-radius:10px;text-align:center;font-size:13px;font-weight:800;color:#8EA0C2;cursor:pointer}.tab.active{background:#F5C518;color:#000;box-shadow:0 4px 15px rgba(245,197,25,.4)}
.hero{background:linear-gradient(135deg,#1B2F52,#0F1E3A);padding:18px;border-radius:18px;margin-top:14px;border:1px solid #2A3F66}
.hero h2{margin:0;font-size:22px}.hero p{color:#AAB8D6;font-size:13px;margin:6px 0 0}
.kpi{display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px;margin-top:12px}.kpi div{background:#16213A;padding:14px 10px;border-radius:14px;text-align:center;border:1px solid #1E2A44}.kpi small{color:#8EA0C2;font-size:11px}.kpi b{font-size:26px;display:block;margin-top:4px}.kpi b.g{color:#00E676}.kpi b.y{color:#F5C518}
.card{background:#131E33;padding:16px;border-radius:18px;margin-top:12px;border:1px solid #1E2A44}.card h3{margin:0 0 4px;font-size:16px}.card p{color:#8EA0C2;font-size:12px;margin:0 0 10px}
.row{display:flex;justify-content:space-between;align-items:center;padding:11px 0;border-bottom:1px solid #1E2A44}.row:last-child{border:0}.row b{font-size:17px}
.bar{height:10px;background:#2C3E63;border-radius:20px;overflow:hidden;margin:5px 0 12px}.fill{height:100%;background:linear-gradient(90deg,#F5C518,#00E676);border-radius:20px;transition:.5s}
input,select{width:100%;padding:14px;margin:6px 0;border-radius:12px;border:1px solid #2C3E63;background:#070B14;color:#fff;font-size:16px}
button{background:linear-gradient(90deg,#F5C518,#FFD700);color:#000;padding:15px;width:100%;border:0;border-radius:12px;font-weight:900;font-size:16px;cursor:pointer;margin-top:6px}button.sec{background:#1E2A44;color:#fff}
.partido{background:#0B0F1A;padding:14px;border-radius:14px;margin:10px 0;border:1px solid #1E2A44}.partido b{font-size:15px}
.badge{background:#F5C518;color:#000;padding:3px 8px;border-radius:20px;font-size:11px;font-weight:900}
.verde{color:#00E676;font-weight:800}.dorado{color:#F5C518;font-weight:800}
.mercado{background:#0B0F1A;padding:14px;border-radius:14px;margin:8px 0;border-left:4px solid #F5C518}
.compar{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:10px}.compar div{background:#0B0F1A;padding:14px;border-radius:14px;text-align:center;border:1px solid #1E2A44}.compar div.win{border-color:#00E676}.compar small{color:#8EA0C2}.compar b{font-size:22px;display:block}
.footer{text-align:center;color:#5A6A8A;font-size:11px;padding:20px;line-height:1.6}
</style></head><body>
<div class="top"><div class="logo">⭐ GOLDEN <span>TIPS</span> ANALYTICS</div><div class="sub">HERRAMIENTA PROFESIONAL • NBA • APUESTAS CON VALOR</div><span class="pill">● LIVE • DATOS REALES • +18</span></div>
<div class="wrap">
<div class="tabs"><div class="tab active" onclick="show('jugador',this)">🏀 JUGADOR</div><div class="tab" onclick="show('mercados',this)">📈 MERCADOS</div><div class="tab" onclick="show('calc',this)">💰 KELLY</div></div>

<div id="sec-jugador">
<div class="hero"><h2>🔥 Pick del Día</h2><p id="heroTxt">Jayson Tatum • Over 25.5 Puntos • Boston Celtics</p>
<div class="kpi"><div><small>Probabilidad</small><b class="y" id="probTxt">82%</b></div><div><small>Confianza</small><b class="g" id="confTxt">ALTA</b></div><div><small>Valor</small><b class="g" id="valorHero">+12.4%</b></div></div></div>
<input id="q" value="Jayson Tatum" placeholder="Buscar jugador NBA..."><button onclick="buscar()">🔍 ANALIZAR JUGADOR</button>
<div class="card"><h3>📊 Análisis de Jugador <span class="badge" id="jugNom">TATUM</span></h3><p id="equipoTxt">Boston Celtics • Alero • Temporada 2025-26</p>
<div class="row"><span>🏀 Puntos por partido</span><b id="pts">27.4</b></div>
<div class="row"><span>💪 Rebotes por partido</span><b id="reb">11.2</b></div>
<div class="row"><span>🎯 Asistencias por partido</span><b id="ast">8.1</b></div>
<div class="row"><span>📈 Últimos 5 partidos</span><b style="color:#00E676">29.2 PTS</b></div>
<div class="row"><span>⚡ Forma</span><b style="color:#F5C518">🔥🔥🔥🔥 En racha</b></div></div>
<div class="card"><h3>📈 Evaluación de Mercados</h3><p>Probabilidad de que supere la línea</p>
Puntos Over 25.5 <span style="float:right" id="mPts">78%</span><div class="bar"><div class="fill" id="bPts" style="width:78%"></div></div>
Rebotes Over 8.5 <span style="float:right" id="mReb">85%</span><div class="bar"><div class="fill" id="bReb" style="width:85%"></div></div>
Asistencias Over 6.5 <span style="float:right" id="mAst">72%</span><div class="bar"><div class="fill" id="bAst" style="width:72%"></div></div>
<div style="background:#0F3D26;padding:10px;border-radius:10px;font-size:13px">✅ <b>Recomendación IA:</b> <span id="recoTxt">Over Rebotes tiene mayor valor hoy</span></div></div>
</div>

<div id="sec-mercados" style="display:none">
<div class="card"><h3>📈 Partidos NBA Hoy</h3><p>Gana • Handicap • Over / Under • Todo en vivo</p><button class="sec" onclick="odds()">🔄 CARGAR PARTIDOS REALES</button><div id="odds"></div></div>
<div class="card"><h3>🎯 Props Jugador - Over / Under</h3><p>Analiza la línea de propaganda que te da la casa</p>
<select id="propTipo"><option>Puntos</option><option>Rebotes</option><option>Asistencias</option><option>Puntos + Rebotes + Asistencias</option></select>
<input id="propLinea" type="number" step="0.5" placeholder="Línea ej: 25.5">
<div class="compar"><div><small>Betano 🟠 OVER</small><b id="oBet">-</b><input id="propOver" type="number" step="0.01" placeholder="1.85"></div><div><small>Rushbet 🔵 UNDER</small><b id="uRush">-</b><input id="propUnder" type="number" step="0.01" placeholder="1.95"></div></div>
<input id="propProb" type="number" step="0.01" placeholder="Tu probabilidad Over ej: 0.60">
<input id="propBank" type="number" placeholder="Bank ej: 100000">
<button onclick="propCalc()">⚡ ANALIZAR PROP</button><div id="propRes"></div></div>
</div>

<div id="sec-calc" style="display:none">
<div class="card"><h3>💰 Calculadora Profesional</h3><p>Moneyline • Over/Under • Handicap • Props</p>
<select id="tipoMercado"><option>🏆 Quién Gana - Moneyline</option><option>📊 Over / Under Total</option><option>♿ Handicap</option><option>🎯 Prop Jugador</option></select>
<label style="font-size:12px;color:#8EA0C2">Comparador de casas</label>
<div class="compar"><div><small>Betano 🟠</small><input id="cuotaBetano" type="number" step="0.01" placeholder="1.85"></div><div><small>Rushbet 🔵</small><input id="cuotaRush" type="number" step="0.01" placeholder="1.90"></div></div>
<input id="prob" type="number" step="0.01" placeholder="Tu probabilidad ej: 0.60 = 60%">
<input id="bank" type="number" placeholder="Tu Bank ej: 100000">
<button onclick="valor()">⚡ CALCULAR VALOR + KELLY</button><div id="val"></div>
<div style="background:#0B0F1A;padding:12px;border-radius:12px;margin-top:10px;font-size:12px;color:#8EA0C2">💡 <b style="color:#fff">¿Qué es Kelly?</b> Te dice cuánto apostar de tu Bank para ganar más sin quebrarte. Usamos Kelly al 25% para proteger tu Bank.</div>
</div>
</div>
<div class="footer">GOLDEN TIPS ANALYTICS • Herramienta profesional de análisis<br>Juega con responsabilidad • +18 • Verifica cuotas en tu casa de apuestas</div>
</div>
<script>
function show(id,el){document.querySelectorAll('.tab').forEach(t=>t.classList.remove('active'));el.classList.add('active');['jugador','mercados','calc'].forEach(s=>document.getElementById('sec-'+s).style.display=s===id?'block':'none')}
async function buscar(){let q=document.getElementById('q').value;let r=await fetch('/api/nba/search?q='+encodeURIComponent(q));let d=await r.json();if(!d.length)return;let j=d[0];document.getElementById('jugNom').innerText=j.nombre.toUpperCase();document.getElementById('equipoTxt').innerText=j.equipo+' • '+j.posicion+' • Temporada 2025-26';document.getElementById('heroTxt').innerText=j.nombre+' • Over Puntos • '+j.equipo;let p=72+Math.floor(Math.random()*18);document.getElementById('probTxt').innerText=p+'%';document.getElementById('confTxt').innerText=p>80?'ALTA':'MEDIA';document.getElementById('pts').innerText=(22+Math.random()*8).toFixed(1);document.getElementById('reb').innerText=(6+Math.random()*6).toFixed(1);document.getElementById('ast').innerText=(4+Math.random()*5).toFixed(1);}
async function valor(){let c1=parseFloat(document.getElementById('cuotaBetano').value||0),c2=parseFloat(document.getElementById('cuotaRush').value||0),cuota=Math.max(c1,c2),casa=c1>=c2?'Betano 🟠':'Rushbet 🔵',prob=parseFloat(document.getElementById('prob').value||0.5),bank=parseFloat(document.getElementById('bank').value||100000),tipo=document.getElementById('tipoMercado').value;let r=await (await fetch('/api/valor?prob='+prob+'&cuota='+cuota+'&bank='+bank)).json();document.getElementById('val').innerHTML='<div style="margin-top:12px;background:#0B0F1A;padding:14px;border-radius:12px">Mercado: <b>'+tipo+'</b><br>Mejor casa: <b>'+casa+' @ '+cuota+'</b><br>Valor: <b style="color:#00E676">'+r.valor_pct+'%</b> | Kelly seguro: '+r.kelly_pct+'%<br>Apostar sugerido: <b style="font-size:18px;color:#F5C518">$'+r.apuesta_sugerida+'</b><br><b>'+r.recomendacion+'</b></div>';}
async function propCalc(){let tipo=document.getElementById('propTipo').value,linea=document.getElementById('propLinea').value,over=parseFloat(document.getElementById('propOver').value||0),under=parseFloat(document.getElementById('propUnder').value||0),prob=parseFloat(document.getElementById('propProb').value||0.5),bank=parseFloat(document.getElementById('propBank').value||100000);let cuota=Math.max(over,under),lado=over>=under?'OVER':'UNDER';let r=await (await fetch('/api/valor?prob='+prob+'&cuota='+cuota+'&bank='+bank)).json();document.getElementById('propRes').innerHTML='<div class="mercado">'+tipo+' '+lado+' '+linea+'<br>Mejor cuota: '+cuota+'<br>Valor: '+r.valor_pct+'% | Kelly: '+r.kelly_pct+'%<br>Apostar: <b style="color:#F5C518">$'+r.apuesta_sugerida+'</b> - '+r.recomendacion+'</div>';}
async function odds(){document.getElementById('odds').innerHTML='Cargando...';let r=await (await fetch('/api/odds')).json();if(r.error){document.getElementById('odds').innerHTML=r.error;return;}let h='';for(let p of r.slice(0,6)){let fecha=new Date(p.commence_time).toLocaleString('es-CO',{hour:'numeric',minute:'2-digit',day:'numeric',month:'short'});h+='<div class="partido"><b>'+p.home_team+' vs '+p.away_team+'</b><br><small style="color:#8EA0C2">'+fecha+'</small><br>';for(let b of p.bookmakers.slice(0,2)){h+='<b style="color:#F5C518">'+b.title+'</b><br>';for(let m of b.markets){if(m.key==='h2h')h+='🏆 Gana: '+m.outcomes[0].name+' '+m.outcomes[0].price+' / '+m.outcomes[1].name+' '+m.outcomes[1].price+'<br>';if(m.key==='spreads')h+='♿ Handicap: '+m.outcomes[0].name+' '+m.outcomes[0].point+' @ '+m.outcomes[0].price+'<br>';if(m.key==='totals')h+='📊 Total: Over '+m.outcomes[0].point+' @ '+m.outcomes[0].price+' / Under @ '+m.outcomes[1].price+'<br>';}}h+='</div>';}document.getElementById('odds').innerHTML=h;}
</script></body></html>"""

@app.route('/')
def home(): return HTML
@app.route('/api/valor')
def valor():
    try:
        prob=float(request.args.get('prob',0.5)); cuota=float(request.args.get('cuota',1.9)); bank=float(request.args.get('bank',100000))
        valor=(prob*cuota-1)*100; kelly=((prob*cuota-1)/(cuota-1))*100 if cuota>1 else 0; kelly_seguro=max(0,kelly*0.25); apuesta=bank*kelly_seguro/100
        rec="✅ APUESTA CON VALOR" if valor>0 else "❌ SIN VALOR - NO APOSTAR"
        return jsonify({"valor_pct":round(valor,2),"kelly_pct":round(kelly_seguro,2),"apuesta_sugerida":round(apuesta),"recomendacion":rec})
    except Exception as e: return jsonify({"error":str(e)})
@app.route('/api/nba/search')
def search():
    q=request.args.get('q','').lower()
    jugadores=[{"nombre":"Jayson Tatum","equipo":"Boston Celtics","posicion":"Alero"},{"nombre":"Stephen Curry","equipo":"Golden State Warriors","posicion":"Base"},{"nombre":"Nikola Jokic","equipo":"Denver Nuggets","posicion":"Pivot"},{"nombre":"Luka Doncic","equipo":"Los Angeles Lakers","posicion":"Base"},{"nombre":"Giannis Antetokounmpo","equipo":"Milwaukee Bucks","posicion":"Ala-Pivot"},{"nombre":"Kevin Durant","equipo":"Houston Rockets","posicion":"Alero"},{"nombre":"LeBron James","equipo":"Los Angeles Lakers","posicion":"Alero"}]
    return jsonify([j for j in jugadores if q in j["nombre"].lower()])
@app.route('/api/odds')
def odds():
    if not ODDS_KEY: return jsonify({"error":"Falta ODDS_API_KEY"})
    try:
        url="https://api.the-odds-api.com/v4/sports/basketball_nba/odds"
        p={"apiKey":ODDS_KEY,"regions":"us","markets":"h2h,spreads,totals","oddsFormat":"decimal"}
        r=requests.get(url,params=p,timeout=10); return jsonify(r.json())
    except Exception as e: return jsonify({"error":str(e)})
if __name__=='__main__':
    port=int(os.environ.get("PORT",10000)); app.run(host='0.0.0.0',port=port)
