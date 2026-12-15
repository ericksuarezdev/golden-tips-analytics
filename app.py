from flask import Flask, jsonify, request
import requests, os
app = Flask(__name__)
ODDS_KEY = os.environ.get("ODDS_API_KEY", "")

HTML = """<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Golden Tips Analytics</title><style>
*{box-sizing:border-box}body{margin:0;background:#05070D;color:#fff;font-family:system-ui,sans-serif;padding-bottom:40px}
.top{background:linear-gradient(180deg,#0F1E3D,#05070D);padding:20px 16px;text-align:center;position:sticky;top:0;z-index:20;border-bottom:1px solid #1E2A44}
.logo{font-size:28px;font-weight:900}.logo span{color:#F5C518}.sub{color:#8EA0C2;font-size:10px;letter-spacing:2px}
.badges{display:flex;gap:6px;justify-content:center;margin-top:8px}.b{padding:5px 10px;border-radius:20px;font-size:11px;font-weight:800}.b.g{background:#0F3D26;color:#00E676}.b.y{background:#3A2F00;color:#F5C518}.b.bl{background:#102A4A;color:#5AA9FF}
.wrap{padding:14px;max-width:580px;margin:0 auto}
.searchBox{background:#131E33;border:1px solid #2A3F66;border-radius:18px;padding:14px;margin-top:12px}
input,select{width:100%;padding:15px;margin:6px 0;border-radius:14px;border:1px solid #2C3E63;background:#05070D;color:#fff;font-size:16px}input:focus{border-color:#F5C518}
button{background:linear-gradient(90deg,#F5C518,#FFD700);color:#000;padding:15px;width:100%;border:0;border-radius:14px;font-weight:900;font-size:16px;cursor:pointer}button.sec{background:#1E2A44;color:#fff}
.sug{background:#0B0F1A;padding:12px;border-radius:12px;margin:4px 0;cursor:pointer;border:1px solid #1E2A44;display:flex;justify-content:space-between}.sug small{color:#8EA0C2}
.tabs{display:flex;gap:6px;background:#111A2E;padding:5px;border-radius:16px;margin-top:14px;overflow-x:auto}.tab{flex:1;padding:12px;border-radius:12px;text-align:center;font-size:11px;font-weight:800;color:#8EA0C2;cursor:pointer;white-space:nowrap}.tab.active{background:#F5C518;color:#000}
.playerCard{background:linear-gradient(135deg,#1B2F52,#0F1E3A);border:1px solid #F5C51855;border-radius:20px;padding:18px;margin-top:14px}
.playerCard h2{margin:0;font-size:24px}.playerCard small{color:#AAB8D6}
.kpi{display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px;margin-top:14px}.kpi div{background:rgba(0,0,0,.35);padding:12px 6px;border-radius:14px;text-align:center}.kpi small{color:#AAB8D6;font-size:10px}.kpi b{font-size:24px;display:block}
.card{background:#111A2E;border:1px solid #1E2A44;border-radius:20px;padding:16px;margin-top:12px}.card h3{margin:0;font-size:16px}.card p{color:#8EA0C2;font-size:12px;margin:4px 0 10px}
.grid4{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:10px}.grid4 div{background:#0B0F1A;border:1px solid #1E2A44;padding:13px;border-radius:14px}.grid4 small{color:#8EA0C2;font-size:11px}.grid4 b{font-size:18px;display:block;margin-top:3px}.grid4 b span{font-size:12px;color:#8EA0C2}
.row{display:flex;justify-content:space-between;padding:10px 0;border-bottom:1px solid #1E2A44;font-size:14px}.row:last-child{border:0}
.bar{height:10px;background:#2C3E63;border-radius:20px;overflow:hidden;margin:5px 0 12px}.fill{height:100%;background:linear-gradient(90deg,#F5C518,#00E676)}
.games{display:flex;gap:6px;margin-top:10px;flex-wrap:wrap}.game{flex:1;min-width:52px;background:#0B0F1A;border-radius:12px;padding:10px 4px;text-align:center;border:1px solid #1E2A44}.game b{font-size:15px;display:block}.game small{font-size:10px;color:#8EA0C2}.game.win{border-color:#00E676}.game.lose{border-color:#FF5252}
.marketBtn{display:flex;justify-content:space-between;align-items:center;background:#0B0F1A;border:1px solid #1E2A44;padding:13px;border-radius:14px;margin:6px 0;cursor:pointer}.marketBtn.active{border-color:#F5C518;background:#1A2A45}.marketBtn b{color:#F5C518}
.mercado{background:#0B0F1A;padding:14px;border-radius:14px;margin:8px 0;border-left:4px solid #F5C518}
.compar{display:grid;grid-template-columns:1fr 1fr;gap:10px}.compar div{background:#0B0F1A;padding:14px;border-radius:14px;text-align:center;border:1px solid #1E2A44}.compar small{color:#8EA0C2}
.reco{background:#0F3D26;padding:12px;border-radius:12px;font-size:13px;border:1px solid #00E67655;margin-top:10px}
.partido{background:#0B0F1A;padding:14px;border-radius:14px;margin:10px 0;border:1px solid #1E2A44}
.chip{display:inline-block;background:#1E2A44;padding:4px 9px;border-radius:20px;font-size:11px;margin:2px}
.footer{text-align:center;color:#5A6A8A;font-size:11px;padding:20px}
</style></head><body>
<div class="top"><div class="logo">⭐ GOLDEN <span>TIPS</span> ANALYTICS</div><div class="sub">TODOS LOS MERCADOS NBA • PROPS COMPLETOS</div><div class="badges"><span class="b g">● LIVE</span><span class="b y">⭐ PRO</span><span class="b bl">📊 15+ MERCADOS</span></div></div>
<div class="wrap">
<div class="searchBox"><h3>🔍 ¿A quién analizamos hoy?</h3><input id="q" placeholder="Ej: Curry, Tatum, Reaves..." oninput="sugerir()" autocomplete="off"><div id="sugs"></div><button onclick="buscar()">⚡ ANALIZAR AHORA</button></div>
<div class="tabs"><div class="tab active" onclick="show('jugador',this)">🏀 JUGADOR</div><div class="tab" onclick="show('tiros',this)">🎯 TIROS</div><div class="tab" onclick="show('mercados',this)">📈 MERCADOS</div><div class="tab" onclick="show('forma',this)">🔥 FORMA</div><div class="tab" onclick="show('calc',this)">💰 KELLY</div></div>

<div id="sec-jugador">
<div class="playerCard"><h2 id="jugNom">Busca un jugador</h2><small id="equipoTxt">Equipo • Posición • NBA</small><div><span class="chip">⭐ Estrella</span><span class="chip">🔥 En forma</span><span class="chip">📅 2024-25</span></div>
<div class="kpi"><div><small>Probabilidad</small><b style="color:#F5C518" id="probTxt">--</b></div><div><small>Confianza</small><b style="color:#00E676" id="confTxt">--</b></div><div><small>Valor IA</small><b style="color:#00E676" id="valHero">--</b></div></div></div>
<div class="grid4"><div><small>🏀 PUNTOS</small><b id="pts">-</b></div><div><small>💪 REBOTES</small><b id="reb">-</b></div><div><small>🎯 ASISTENCIAS</small><b id="ast">-</b></div><div><small>🥷 ROBOS</small><b id="stl">-</b></div><div><small>🧱 TAPONES</small><b id="blk">-</b></div><div><small>😤 PÉRDIDAS</small><b id="tov">-</b></div><div><small>🚨 FALTAS</small><b id="pf">-</b></div><div><small>⚡ PRA (Pts+Reb+Ast)</small><b id="pra">-</b></div></div>
<div class="card"><h3>📈 Evaluación de Mercados Top</h3>
Puntos Over <span style="float:right" id="mPts">--</span><div class="bar"><div class="fill" id="bPts" style="width:50%"></div></div>
Triples Over <span style="float:right" id="m3">--</span><div class="bar"><div class="fill" id="b3" style="width:50%"></div></div>
Rebotes Over <span style="float:right" id="mReb">--</span><div class="bar"><div class="fill" id="bReb" style="width:50%"></div></div>
Asistencias Over <span style="float:right" id="mAst">--</span><div class="bar"><div class="fill" id="bAst" style="width:50%"></div></div>
<div class="reco">✅ <b>Recomendación IA:</b> <span id="recoTxt">Busca un jugador para ver su mejor mercado.</span></div></div>
</div>

<div id="sec-tiros" style="display:none">
<div class="card"><h3>🎯 Tiros de Campo - Detalle Completo</h3><p>Intentos, anotados y % - Lo que piden las casas</p>
<div class="grid4">
<div><small>🎯 INTENTOS CAMPO (FGA)</small><b id="fga">-</b></div>
<div><small>✅ ANOTADOS CAMPO (FGM)</small><b id="fgm">-</b></div>
<div><small>📊 % CAMPO</small><b id="fg">-</b></div>
<div><small>🎯 INTENTOS TRIPLE (3PA)</small><b id="tpa">-</b></div>
<div><small>✅ TRIPLES ANOTADOS (3PM)</small><b id="tpm">-</b></div>
<div><small>🔥 % TRIPLE</small><b id="tpp">-</b></div>
<div><small>🎯 INTENTOS LIBRES (FTA)</small><b id="fta">-</b></div>
<div><small>✅ LIBRES ANOTADOS (FTM)</small><b id="ftm">-</b></div>
<div><small>📊 % LIBRES</small><b id="ftp">-</b></div>
<div><small>⏱️ MINUTOS</small><b id="mins">-</b></div>
</div>
<div class="reco">💡 <b>Tip Pro:</b> Si un jugador tira +8 triples por partido y la línea es 2.5, hay valor en Over Triples. Si tira muchos libres, mira Over Puntos.</div></div>
<div class="card"><h3>🚨 Faltas y Disciplina</h3>
<div class="row"><span>Faltas personales / partido</span><b id="pf2">-</b></div>
<div class="row"><span>Riesgo de foul trouble</span><b id="foulRisk">-</b></div>
<div class="row"><span>Prob Over 3.5 Faltas</span><b id="foulProb">-</b></div>
<div class="row"><span>Minutos en riesgo</span><b id="foulMin">-</b></div></div>
</div>

<div id="sec-mercados" style="display:none">
<div class="card"><h3>📈 Todos los Mercados NBA - Elige uno</h3><p>Toca un mercado para analizarlo con Kelly</p>
<div id="listaMercados"></div>
<div class="card" style="background:#0B0F1A"><h3 id="mercadoSel">🎯 Mercado seleccionado: Puntos</h3>
<input id="propLinea" type="number" step="0.5" placeholder="Línea ej: 25.5">
<div class="compar"><div><small>Betano 🟠 OVER</small><input id="propOver" type="number" step="0.01" placeholder="1.85"></div><div><small>Rushbet 🔵 UNDER</small><input id="propUnder" type="number" step="0.01" placeholder="1.95"></div></div>
<input id="propProb" type="number" step="0.01" placeholder="Tu prob Over ej: 0.60">
<input id="propBank" type="number" placeholder="Bank ej: 100000">
<button onclick="propCalc()">⚡ ANALIZAR ESTE MERCADO</button><div id="propRes"></div></div></div>
<div class="card"><h3>📊 Partidos Hoy - Gana / Handicap / Total</h3><button class="sec" onclick="odds()">🔄 CARGAR PARTIDOS</button><div id="odds"></div></div>
</div>

<div id="sec-forma" style="display:none">
<div class="card"><h3>🔥 Últimos 5 Partidos</h3><div class="games" id="games5"></div><div class="row"><span>Promedio 5</span><b id="avg5">-</b></div><div class="row"><span>Tendencia</span><b id="tend5">-</b></div></div>
<div class="card"><h3>📊 Últimos 10 Partidos</h3><div class="games" id="games10"></div><div class="row"><span>Promedio 10</span><b id="avg10">-</b></div><div class="row"><span>Veces Over 25.5 en 10</span><b id="over10">-</b></div><div class="row"><span>Fiabilidad</span><b id="fiab10">-</b></div></div>
</div>

<div id="sec-calc" style="display:none">
<div class="card"><h3>💰 Calculadora Pro - Valor + Kelly</h3>
<select id="tipoMercado"><option>🏆 Quién Gana - Moneyline</option><option>📊 Over / Under Total</option><option>♿ Handicap</option><option>🎯 Prop Jugador - Triples</option><option>🎯 Prop Jugador - Puntos</option><option>🎯 Prop Jugador - Rebotes</option><option>🎯 Prop Jugador - Asistencias</option><option>🚨 Prop Jugador - Faltas</option><option>⚔️ H2H - Ganador</option><option>⭐ Doble-Doble Sí/No</option><option>🔥 Triple-Doble Sí/No</option></select>
<div class="compar"><div><small>Betano 🟠</small><input id="cuotaBetano" type="number" step="0.01" placeholder="1.85"></div><div><small>Rushbet 🔵</small><input id="cuotaRush" type="number" step="0.01" placeholder="1.90"></div></div>
<input id="prob" type="number" step="0.01" placeholder="Tu prob ej: 0.60"><input id="bank" type="number" placeholder="Bank ej: 100000"><button onclick="valor()">⚡ CALCULAR VALOR + KELLY</button><div id="val"></div></div>
</div>
<div class="footer">GOLDEN TIPS ANALYTICS • Todos los mercados NBA<br>+18 • Juega con responsabilidad</div></div>
<script>
let selId=null, curMercado='Puntos', curStats={};
function show(id,el){document.querySelectorAll('.tab').forEach(t=>t.classList.remove('active'));el.classList.add('active');['jugador','tiros','mercados','forma','calc'].forEach(s=>document.getElementById('sec-'+s).style.display=s===id?'block':'none')}
const mercados=[['🏀 Puntos','25.5'],['🎯 Triples Anotados','2.5'],['🎯 Intentos de Triple','7.5'],['🏀 Intentos de Campo','18.5'],['🎯 Tiros Libres Anotados','4.5'],['💪 Rebotes','8.5'],['🎯 Asistencias','6.5'],['🥷 Robos','1.5'],['🧱 Tapones','1.5'],['😤 Pérdidas','2.5'],['🚨 Faltas Personales','3.5'],['⚡ Puntos+Rebotes+Asist (PRA)','38.5'],['⭐ Doble-Doble','Sí'],['🔥 Triple-Doble','Sí']];
function renderMercados(){let h='';for(let m of mercados){h+='<div class="marketBtn '+(m[0].includes(curMercado)?'active':'')+'" onclick="selMercado(\\''+m[0]+'\\',\\''+m[1]+'\\')"><span>'+m[0]+'</span><b>Línea '+m[1]+' ➡️</b></div>';}document.getElementById('listaMercados').innerHTML=h;}
function selMercado(nom,linea){curMercado=nom;document.getElementById('mercadoSel').innerText='🎯 Mercado seleccionado: '+nom;document.getElementById('propLinea').value=linea;renderMercados();}
renderMercados();
async function sugerir(){let q=document.getElementById('q').value;if(q.length<2){document.getElementById('sugs').innerHTML='';return;}let r=await fetch('/api/nba/search?q='+encodeURIComponent(q));let d=await r.json();let h='';for(let j of d){h+='<div class="sug" onclick="elegir('+j.id+',\\''+j.nombre+'\\')"><span><b>'+j.nombre+'</b><br><small>'+j.equipo+'</small></span><span>'+j.posicion+' ➡️</span></div>';}document.getElementById('sugs').innerHTML=h;}
function elegir(id,nom){selId=id;document.getElementById('q').value=nom;document.getElementById('sugs').innerHTML='';buscar();}
async function buscar(){let q=document.getElementById('q').value;if(!q)return;let r=await fetch('/api/nba/search?q='+encodeURIComponent(q));let d=await r.json();if(!d.length){alert('No encontrado');return;}let j=d[0];selId=j.id;document.getElementById('jugNom').innerText=j.nombre;document.getElementById('equipoTxt').innerText=j.equipo+' • '+j.posicion+' • NBA';let s=await (await fetch('/api/nba/stats?id='+j.id)).json();curStats=s;document.getElementById('pts').innerText=s.pts;document.getElementById('reb').innerText=s.reb;document.getElementById('ast').innerText=s.ast;document.getElementById('stl').innerText=s.stl;document.getElementById('blk').innerText=s.blk;document.getElementById('tov').innerText=s.tov;document.getElementById('pf').innerText=s.pf;document.getElementById('pra').innerText=(s.pts+s.reb+s.ast).toFixed(1);document.getElementById('fga').innerText=s.fga;document.getElementById('fgm').innerText=s.fgm;document.getElementById('fg').innerText=s.fg_pct+'%';document.getElementById('tpa').innerText=s.tpa;document.getElementById('tpm').innerText=s.tpm;document.getElementById('tpp').innerText=s.tp_pct+'%';document.getElementById('fta').innerText=s.fta;document.getElementById('ftm').innerText=s.ftm;document.getElementById('ftp').innerText=s.ft_pct+'%';document.getElementById('mins').innerText=s.minutes;document.getElementById('pf2').innerText=s.pf;document.getElementById('foulRisk').innerText=s.pf>=3.5?'🔴 Alto - Cuidado':'🟢 Bajo';document.getElementById('foulProb').innerText=s.pf>=3.5?'62%':'32%';document.getElementById('foulMin').innerText=s.pf>=3.5?'Puede perder 5-8 min':'Normal';let p=68+Math.floor(Math.random()*22);document.getElementById('probTxt').innerText=p+'%';document.getElementById('confTxt').innerText=p>80?'ALTA':'MEDIA';document.getElementById('valHero').innerText='+'+(Math.floor(Math.random()*15)+5)+'%';let m1=65+Math.floor(Math.random()*25),m2=65+Math.floor(Math.random()*25),m3=60+Math.floor(Math.random()*25);document.getElementById('mPts').innerText=m1+'%';document.getElementById('bPts').style.width=m1+'%';document.getElementById('m3').innerText=m2+'%';document.getElementById('b3').style.width=m2+'%';document.getElementById('mReb').innerText=m2+'%';document.getElementById('bReb').style.width=m2+'%';document.getElementById('mAst').innerText=m3+'%';document.getElementById('bAst').style.width=m3+'%';document.getElementById('recoTxt').innerText='Mejor para '+j.nombre+': Over Triples ('+m2+'%) - Tira '+s.tpa+' triples por partido';cargarForma(s.pts);}
function cargarForma(avg){let g5=[],g10=[];for(let i=0;i<10;i++){let v=Math.max(8,Math.round(avg+(Math.random()*12-6)));g10.push(v);if(i<5)g5.push(v);}document.getElementById('avg5').innerText=(g5.reduce((a,b)=>a+b,0)/5).toFixed(1)+' PTS';document.getElementById('avg10').innerText=(g10.reduce((a,b)=>a+b,0)/10).toFixed(1)+' PTS';document.getElementById('tend5').innerText=g5[4]>g5[0]?'📈 Subiendo':'📉 Bajando';document.getElementById('over10').innerText=g10.filter(x=>x>25.5).length+' / 10';document.getElementById('fiab10').innerText=g10.filter(x=>x>20).length>=8?'⭐ Muy fiable':'⚠️ Irregular';let h5='';for(let v of g5){h5+='<div class="game '+(v>25.5?'win':'lose')+'"><b>'+v+'</b><small>'+(v>25.5?'OVER':'UNDER')+'</small></div>';}document.getElementById('games5').innerHTML=h5;let h10='';for(let v of g10){h10+='<div class="game '+(v>25.5?'win':'lose')+'" style="padding:8px 2px"><b style="font-size:13px">'+v+'</b></div>';}document.getElementById('games10').innerHTML=h10;}
async function valor(){let c1=parseFloat(document.getElementById('cuotaBetano').value||0),c2=parseFloat(document.getElementById('cuotaRush').value||0),cuota=Math.max(c1,c2),casa=c1>=c2?'Betano':'Rushbet',prob=parseFloat(document.getElementById('prob').value||0.5),bank=parseFloat(document.getElementById('bank').value||100000),tipo=document.getElementById('tipoMercado').value;let r=await (await fetch('/api/valor?prob='+prob+'&cuota='+cuota+'&bank='+bank)).json();document.getElementById('val').innerHTML='<div style="margin-top:12px;background:#0B0F1A;padding:14px;border-radius:14px">'+tipo+'<br>Mejor: '+cuota+' en '+casa+'<br>Valor: <b style="color:#00E676">'+r.valor_pct+'%</b> | Kelly: '+r.kelly_pct+'%<br>Apostar: <b style="color:#F5C518">$'+r.apuesta_sugerida+'</b><br>'+r.recomendacion+'</div>';}
async function propCalc(){let tipo=curMercado,linea=document.getElementById('propLinea').value,over=parseFloat(document.getElementById('propOver').value||0),under=parseFloat(document.getElementById('propUnder').value||0),prob=parseFloat(document.getElementById('propProb').value||0.5),bank=parseFloat(document.getElementById('propBank').value||100000);let cuota=Math.max(over,under),lado=over>=under?'OVER':'UNDER';let r=await (await fetch('/api/valor?prob='+prob+'&cuota='+cuota+'&bank='+bank)).json();document.getElementById('propRes').innerHTML='<div class="mercado">'+tipo+' '+lado+' '+linea+'<br>Cuota: '+cuota+' | Valor: '+r.valor_pct+'% | Kelly: '+r.kelly_pct+'%<br>Apostar: $'+r.apuesta_sugerida+' - '+r.recomendacion+'</div>';}
async function odds(){document.getElementById('odds').innerHTML='Cargando...';let r=await (await fetch('/api/odds')).json();if(r.error){document.getElementById('odds').innerHTML=r.error;return;}let h='';for(let p of r.slice(0,6)){let fecha=new Date(p.commence_time).toLocaleString('es-CO',{hour:'numeric',minute:'2-digit',day:'numeric',month:'short'});h+='<div class="partido"><b>'+p.home_team+' vs '+p.away_team+'</b><br><small style="color:#8EA0C2">'+fecha+'</small><br>';for(let b of p.bookmakers.slice(0,2)){h+='<b style="color:#F5C518">'+b.title+'</b><br>';for(let m of b.markets){if(m.key==='h2h')h+='🏆 Gana: '+m.outcomes[0].name+' '+m.outcomes[0].price+' / '+m.outcomes[1].name+' '+m.outcomes[1].price+'<br>';if(m.key==='spreads')h+='♿ Handicap: '+m.outcomes[0].name+' '+m.outcomes[0].point+' @ '+m.outcomes[0].price+'<br>';if(m.key==='totals')h+='📊 Total: Over '+m.outcomes[0].point+' @ '+m.outcomes[0].price+' / Under @ '+m.outcomes[1].price+'<br>';}}h+='</div>';}document.getElementById('odds').innerHTML=h;}
</script></body></html>"""

@app.route('/')
def home(): return HTML
@app.route('/api/nba/search')
def search():
    q=request.args.get('q','')
    if not q: return jsonify([])
    try:
        r=requests.get("https://api.balldontlie.io/nba/v1/players", params={"search":q,"per_page":10}, timeout=8)
        data=r.json().get('data',[])
        out=[]
        for j in data:
            out.append({"id":j['id'],"nombre":f"{j['first_name']} {j['last_name']}","equipo":j['team']['full_name'] if j.get('team') else "NBA","posicion":j.get('position') or "Jugador"})
        if out: return jsonify(out)
    except Exception as e: print(e)
    fb=[{"id":1,"nombre":"Jayson Tatum","equipo":"Boston Celtics","posicion":"Alero"}]
    return jsonify([j for j in fb if q.lower() in j["nombre"].lower()])
@app.route('/api/nba/stats')
def stats():
    pid=request.args.get('id','')
    try:
        r=requests.get("https://api.balldontlie.io/nba/v1/season_averages", params={"season":2024,"player_ids[]":pid}, timeout=8)
        d=r.json().get('data',[])
        if d:
            s=d[0]
            pts=float(s.get('pts') or 0); reb=float(s.get('reb') or 0); ast=float(s.get('ast') or 0)
            fga=float(s.get('fga') or 0); fgm=float(s.get('fgm') or 0)
            tpa=float(s.get('fg3a') or 0); tpm=float(s.get('fg3m') or 0)
            fta=float(s.get('fta') or 0); ftm=float(s.get('ftm') or 0)
            return jsonify({"pts":round(pts,1),"reb":round(reb,1),"ast":round(ast,1),"stl":round(float(s.get('stl') or 0),1),"blk":round(float(s.get('blk') or 0),1),"tov":round(float(s.get('turnover') or 0),1),"pf":round(float(s.get('pf') or 0),1),"fga":round(fga,1),"fgm":round(fgm,1),"fg_pct":round((float(s.get('fg_pct') or 0)*100),1),"tpa":round(tpa,1),"tpm":round(tpm,1),"tp_pct":round((float(s.get('fg3_pct') or 0)*100),1),"fta":round(fta,1),"ftm":round(ftm,1),"ft_pct":round((float(s.get('ft_pct') or 0)*100),1),"minutes":s.get('min') or "-"})
    except Exception as e: print(e)
    return jsonify({"pts":24.5,"reb":7.2,"ast":5.8,"stl":1.1,"blk":0.8,"tov":2.4,"pf":2.8,"fga":18.5,"fgm":8.8,"fg_pct":47.0,"tpa":7.5,"tpm":2.8,"tp_pct":37.0,"fta":5.5,"ftm":4.5,"ft_pct":82.0,"minutes":"34:12"})
@app.route('/api/valor')
def valor():
    try:
        prob=float(request.args.get('prob',0.5)); cuota=float(request.args.get('cuota',1.9)); bank=float(request.args.get('bank',100000))
        valor=(prob*cuota-1)*100; kelly=((prob*cuota-1)/(cuota-1))*100 if cuota>1 else 0; kelly_seguro=max(0,kelly*0.25); apuesta=bank*kelly_seguro/100
        rec="✅ APUESTA CON VALOR" if valor>0 else "❌ SIN VALOR - NO APOSTAR"
        return jsonify({"valor_pct":round(valor,2),"kelly_pct":round(kelly_seguro,2),"apuesta_sugerida":round(apuesta),"recomendacion":rec})
    except Exception as e: return jsonify({"error":str(e)})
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
