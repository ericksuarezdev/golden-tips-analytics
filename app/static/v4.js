"use strict";
Object.assign(titles,{props:"Player props",radar:"Radar del día",ratings:"Ratings y Machine Learning",availability:"Bajas y alineaciones",automation:"Automatización y alertas",admin:"Seguridad y copias"});
Object.assign(sports,{nba:["NBA","🏀"],tennis:["Tenis","🎾"],nfl:["NFL","🏈"],nhl:["NHL","🏒"],mlb:["MLB","⚾"]});
const V={window:10,search:"",metric:"all",book:"all",props:null};
const bookNames=["Rushbet","Betano","BetPlay","Wplay","Stake","Betsson","Sportium"];
function quick(icon,title,desc,page){if(!pageAllowed(page))desc="Requiere "+(pageMin[page]===2?"Premium":"Estándar");return '<button class="quick-card" data-page="'+page+'"><span class="quick-icon">'+icon+'</span><div><b>'+title+'</b><small>'+desc+'</small></div></button>'}
function bookCoverage(){return '<div class="coverage-grid">'+bookNames.map(b=>'<div class="coverage-book"><b>'+esc(b)+'</b><small>Colombia · sin feed verificado</small></div>').join("")+'</div><p class="note">Las cuotas internacionales se identifican por región. No se atribuyen a la versión colombiana de una casa sin un proveedor verificado.</p>'}
const v7Colors={football:"#45d6a0",nba:"#f6a65f",tennis:"#e3db70",nfl:"#a59aff",nhl:"#67c7f7",mlb:"#f28298"};
let v7Window="upcoming";
function v7Fixture(e){
 const mark=e.home_score!=null&&e.away_score!=null?esc(e.home_score)+" : "+esc(e.away_score):"VS";
 return '<button type="button" class="fixture-v7" data-action="open-event" data-id="'+e.id+'" style="--sport-color:'+v7Colors[e.sport]+'"><div class="fixture-v7-top"><span><i></i>'+esc(sportName(e.sport))+' · '+esc(e.league)+'</span>'+badge(e)+'</div><div class="fixture-v7-teams"><span>'+identityMark(e.home_team,e.sport,e.home_logo,"fixture-logo")+'<b>'+esc(e.home_team)+'</b></span><strong>'+mark+'</strong><span>'+identityMark(e.away_team,e.sport,e.away_logo,"fixture-logo")+'<b>'+esc(e.away_team)+'</b></span></div><div class="fixture-v7-foot"><span>'+esc(date(e.start_time))+'</span><span>Analizar →</span></div></button>';
}
function v7Coverage(covered){
 const total=covered.reduce((n,c)=>n+Number(c.count||0),0),max=Math.max(1,...covered.map(c=>c.count));
 return '<div class="coverage-summary"><strong>'+fmt(total)+'</strong><span>Encuentros registrados<br><b>'+covered.filter(c=>c.count>0).length+' de '+(Object.keys(sports).length-1)+'</b> deportes con datos</span></div><div class="chart-rows v7-chart">'+Object.entries(sports).filter(([k])=>k!=="all").map(([k,[label,icon]])=>{const n=covered.find(c=>c.sport===k)?.count||0;return '<div class="chart-row" style="--sport-color:'+v7Colors[k]+'"><span>'+icon+' '+label+'</span><div class="bar-bg"><div class="bar-fill" style="width:'+100*n/max+'%"></div></div><b>'+fmt(n)+'</b></div>'}).join("")+'</div>';
}
async function dashboardV4(){
 const d=state.overview||{},events=currentEvents(),today=localDay();
 const dayKey=t=>{let d=new Date(t);return isNaN(d)?"":[d.getFullYear(),String(d.getMonth()+1).padStart(2,"0"),String(d.getDate()).padStart(2,"0")].join("-")};
 const todays=events.filter(e=>e.start_time&&dayKey(e.start_time)===today).sort((a,b)=>String(a.start_time).localeCompare(String(b.start_time)));
 const upcoming=events.filter(e=>e.state==="scheduled"&&e.start_time&&new Date(e.start_time).getTime()>Date.now()).sort((a,b)=>a.start_time.localeCompare(b.start_time));
 const recent=events.filter(e=>e.is_final).sort((a,b)=>String(b.start_time).localeCompare(String(a.start_time)));
 const data=await Promise.allSettled([(publicViewer?Promise.resolve({}):api("/v4/system")),(publicViewer?Promise.resolve({}):api("/analytics/predictions")),pageAllowed("props")?api("/v4/props?sport="+state.sport+"&window=10"):Promise.resolve({})]);
 const sys=data[0].value||{},p=data[1].value||{},prop=data[2].value||{};
 const chosen=upcoming.find(e=>e.source==="the_odds_api")||upcoming[0];
 const chosenDetail=chosen?await api("/analytics/event/"+chosen.id).catch(()=>null):null;
 const metrics=p.metrics||{},last=Object.values(sys.jobs||[]).filter(x=>x.last_at).sort((a,b)=>String(b.last_at).localeCompare(a.last_at))[0];
 const covered=d.coverage||[];
 const list={today:todays,upcoming,recent}[v7Window]||upcoming;
 const tab=(id,label,count)=>'<button data-window="'+id+'" class="'+(v7Window===id?"active":"")+'" aria-pressed="'+(v7Window===id)+'">'+label+' <span>'+count+'</span></button>';
 return '<div class="v7-overview">'+
 '<div class="heading v7-pagehead"><div><h1>Centro de inteligencia</h1><p>Panorama general · '+esc(sportName(state.sport))+'</p></div><div class="actions">'+(!publicViewer?btn("Conectar fuentes","go-data","subtle"):"")+btn("Actualizar datos","refresh","")+'</div></div>'+
 '<section class="hero-v4"><div class="hero-copy"><span class="hero-overline">GOLDEN TIPS / INTELLIGENCE</span><h2>El juego cambia.<br><em>Los datos hablan.</em></h2><p>Explora encuentros, analiza rendimientos y compara información de mercado.</p><div class="actions">'+btn("Explorar partidos →","go-events","primary")+btn("Laboratorio de modelos","go-models","hero-secondary")+'</div></div><div class="hero-caption"><span></span>'+ (state.mode==="demo"?"ENTORNO DE PRUEBA":"BASE REAL / MANUAL")+'</div></section>'+
 '<div class="kpi-grid v7-kpis">'+kpi("Encuentros guardados",fmt(d.total_events||0),"Base disponible · "+(Object.keys(sports).length-1)+" deportes","◷")+kpi("Capturas de cuotas",fmt(d.odds_count||0),"Histórico almacenado","≋")+kpi("Líneas de jugadores",fmt(prop.props?.length||0),"Próximos eventos · "+sportName(state.sport),"▥")+(publicViewer?kpi("Deportes cubiertos",covered.length,"Según la base seleccionada","◎"):kpi("Acierto registrado",metrics.samples?pct(metrics.accuracy):"—",metrics.samples?metrics.samples+" predicciones resueltas":"Sin muestra resuelta","◎"))+'</div>'+
 '<div class="v7-analysis-grid"><section class="panel fixture-panel"><div class="panel-header"><div><h2>Encuentros</h2><p>Calendario · '+esc(sportName(state.sport))+'</p></div>'+btn("Calendario completo →","go-events","small subtle")+'</div><div class="window-tabs">'+tab("upcoming","Próximos",upcoming.length)+tab("today","Hoy",todays.length)+tab("recent","Finalizados",recent.length)+'</div>'+(list.length?'<div class="fixtures-grid">'+list.slice(0,4).map(v7Fixture).join("")+'</div>':empty("Sin encuentros para este filtro","Elige otro periodo o explora los registros disponibles."))+'</section>'+
 panel("Cobertura deportiva","Registros por disciplina",v7Coverage(covered))+'</div>'+
 '<div class="quick-grid v7-quick">'+quick("▥","Player props","Historial y estadísticas","props")+quick("✦","Radar estadístico","Tendencias de jugadores","radar")+quick("↗","Ratings y modelos","Evaluación cuantitativa","ratings")+(!publicViewer?quick("◴","Automatización","Estado de las fuentes","automation"):"")+'</div>'+
 '<div class="grid equal">'+panel("Comparador de cuotas",chosen?chosen.home_team+" vs "+chosen.away_team:"Mercados registrados",dashCompare(chosenDetail),chosen?btn("Abrir comparador","open-market","small",'data-id="'+chosen.id+'"'):btn("Abrir comparador","go-markets","small"))+
 panel("Estado de datos",state.mode==="demo"?"Demostración":"Automatización durante actividad del servidor",'<div class="source-line"><span>Sincronización</span>'+tag(sys.automatic?"Activada":state.mode==="demo"?"Demo":"Desactivada",sys.automatic?"green":"gold")+'</div><div class="source-line"><span>Última tarea</span><b>'+esc(last?date(last.last_at):"Pendiente")+'</b></div><div class="source-line"><span>Alertas no leídas</span><b>'+fmt((sys.alerts||[]).filter(x=>!x.read_at).length)+'</b></div>'+ (publicViewer?"":btn("Ver estado","go-automation","small")))+'</div>'+
 (publicViewer?"":panel("Rendimiento histórico","Aciertos acumulados de predicciones resueltas · no es ROI",performance(p.predictions||[])))+panel("Casas de apuestas de Colombia","Cobertura solicitada",bookCoverage())+'</div>';
}
document.addEventListener("click",e=>{const t=e.target.closest("button[data-window]");if(t&&["today","upcoming","recent"].includes(t.dataset.window)){v7Window=t.dataset.window;renderPage()}});
function dashCompare(d){
 const rows=(d?.latest_odds||[]).filter(x=>x.market==="h2h"&&x.decimal_odds>1);
 if(!rows.length)return empty("Sin cuotas de ganador","Se muestran cuando existe una captura.");
 const selections=[...new Set(rows.map(x=>x.selection))].slice(0,3);
 const books=[...new Set(rows.map(x=>x.bookmaker+(x.region?" · "+x.region:"")))].slice(0,3);
 let items=selections.map(sel=>{let vals=books.map(b=>rows.find(o=>o.selection===sel&&o.bookmaker+(o.region?" · "+o.region:"")===b));let best=Math.max(...vals.map(x=>x?.decimal_odds||0));return[([d?.event?.home_team,d?.event?.away_team].includes(sel)?teamText(sel,d.event.sport):esc(sel)),...vals.map(o=>o?'<b class="'+(o.decimal_odds===best?"positive":"")+'">'+fmt(o.decimal_odds)+'</b>':"—")]});
 return table(["Selección",...books],items)+'<p class="note">Mayor cuota resaltada (no implica valor esperado positivo). Capturas disponibles; consulta el comparador para ver fechas.</p>';
}
function performance(preds){
 const done=preds.filter(x=>x.outcome!==null&&x.outcome!==undefined).slice(0,30).reverse();
 if(!done.length)return empty("Sin predicciones resueltas","El historial se construye a medida que registras resultados.");
 let hits=0;const values=done.map((x,i)=>{hits+=((x.probability>=.5)===(x.outcome===1))?1:0;return {n:i+1,p:hits/(i+1)}});
 return '<div class="performance-chart" role="img" aria-label="Exactitud acumulada">'+values.map(v=>'<div title="'+v.n+' predicciones · '+pct(v.p)+'"><span>'+pct(v.p)+'</span><i style="height:'+Math.max(3,v.p*100)+'%"></i></div>').join("")+'</div><p class="note">Últimas '+done.length+' resueltas · exactitud acumulada '+pct(values.at(-1).p)+'</p>';
}
function fixtureLogoText(text,sport){
 if(!text)return "";
 let names=text.split(" @ ");
 return names.length===2?'<span class="prop-matchup">'+teamText(names[0],sport)+'<span class="vs-small">vs</span>'+teamText(names[1],sport)+'</span>':teamText(text,sport);
}
function propChart(q){
 const logs=q.logs||[];if(!logs.length)return empty("Sin historial del jugador","Se necesitan estadísticas de partidos y coincidencia exacta de nombre.");
 const max=Math.max(q.line,...logs.map(x=>x.value),1)*1.15;
 const height=150;
 return '<div class="prop-chart" role="img" aria-label="Historial de resultados, línea '+esc(q.line)+'"><div class="threshold" style="bottom:'+Math.max(0,Math.min(150,q.line/max*height))+'px"><span>'+fmt(q.line)+'</span></div>'+logs.map(l=>{const hit=q.side==="over"?l.value>q.line:l.value<q.line;return '<div class="prop-bar-col" title="'+esc(l.opponent||"Rival")+' · '+esc(l.played_at.slice(0,10))+' · '+fmt(l.value)+' · '+fmt(l.minutes)+' min"><span class="value">'+fmt(l.value)+'</span><div class="prop-bar '+(l.value===q.line?"push":hit?"":"miss")+'" style="height:'+Math.max(3,l.value/max*height)+'px"></div></div>'}).join("")+'</div><div class="prop-labels">'+logs.map(l=>'<div title="'+esc(l.opponent||"Rival")+'">'+esc((l.opponent||"—").split(" ").map(x=>x[0]).join("").slice(0,4))+'<br>'+esc(l.played_at.slice(8,10)+"/"+l.played_at.slice(5,7))+'<br>'+fmt(l.minutes)+'m</div>').join("")+'</div>';
}
function stat(label,val,cl=""){return '<div class="prop-stat"><small>'+esc(label)+'</small><b class="'+cl+'">'+esc(val)+'</b></div>'}
function propCard(q,metrics){
 const s=q.stats,side=q.side==="over"?"Más de":"Menos de";
 return '<article class="prop-card"><div class="prop-head"><div class="prop-avatar">'+initials(q.player)+(q.headshot?'<img loading="lazy" referrerpolicy="no-referrer" src="'+esc(q.headshot)+'" alt="" onerror="this.hidden=true">':'')+'</div><div><h3>'+esc(q.player)+'</h3><p>'+esc(sportName(q.sport))+' · '+fixtureLogoText(q.opponent||"Rival pendiente",q.sport)+' · '+esc(date(q.start_time))+'</p></div></div><div class="prop-line"><div><small>'+side+' · '+esc(metrics[q.metric]||q.metric)+'</small><strong>'+fmt(q.line)+'</strong></div><div class="price"><small>Cuota · '+esc(q.bookmaker)+'</small><strong>'+fmt(q.price)+'</strong></div></div>'+
 '<div class="prop-stats">'+stat("Historial",s.samples?s.hits+"/"+s.samples:"—","confidence-ring")+stat("Media",fmt(s.average))+stat("Mediana",fmt(s.median))+stat("Desv.",fmt(s.deviation))+'</div>'+propChart(q)+
 '<div class="prop-stats">'+stat("Acierto obs.",pct(s.rate))+stat("Límite inf. 95%",pct(s.lower))+stat("Prob. implícita",pct(q.implied))+stat("Igual a línea",s.pushes||0)+'</div>'+
 '<p class="note">No es una probabilidad futura. '+(q.age_minutes>120?"⚠ Captura antigua. ":"")+'Actualizada: '+esc(date(q.updated))+' · '+esc(q.source)+' · región '+esc(q.region)+'</p><div class="booklist">'+q.books.map(b=>'<span>'+esc(b.bookmaker)+' · '+esc(b.region)+' · <b>'+fmt(b.price)+'</b></span>').join("")+'</div></article>';
}
function propsControls(d){
 let opts=Object.entries(d.metrics||{});return '<div class="prop-toolbar"><div class="actions">'+[5,10,20].map(n=>'<button data-v4="window" data-n="'+n+'" class="'+(V.window===n?"active":"")+'">L'+n+'</button>').join("")+'</div><input id="propSearch" type="search" placeholder="Buscar jugador" value="'+esc(V.search)+'"><select id="propMetric"><option value="all">Todos los mercados</option>'+opts.map(([k,m])=>'<option value="'+esc(k)+'" '+(V.metric===k?"selected":"")+'>'+esc(m)+'</option>').join("")+'</select></div>';
}
function renderProps(d,radar=false){
 let arr=d.props.filter(q=>(V.metric==="all"||q.metric===V.metric)&&(!V.search||q.player.toLowerCase().includes(V.search.toLowerCase())));
 if(radar)arr=arr.filter(q=>q.stats.samples>=10&&q.stats.rate>=.7&&q.age_minutes<=120).slice(0,12);
 return (arr.length?'<div class="prop-grid">'+arr.slice(0,radar?12:80).map(q=>propCard(q,d.metrics)).join("")+'</div>':empty(radar?"Sin tendencias elegibles":"No hay líneas disponibles",radar?"Se exigen 10 partidos, al menos 70% de acierto observado y cuota capturada en las últimas 2 horas. No se fuerzan selecciones.":"Espera las consultas automáticas de NBA, cambia el filtro o explora la demo. El feed gratuito no cubre todos los países y mercados."));
}
async function propsPage(radar=false){
 const d=await api("/v4/props?sport="+state.sport+"&window="+V.window);V.props=d;
 return heading(radar?"Radar estadístico del día":"Player props · Explorador",radar?"Tendencias ordenadas por límite inferior de confianza histórica, no pronósticos garantizados.":"Líneas, cuotas, resultados y comportamiento histórico del jugador.",btn("Actualizar","refresh","subtle"))+
 (radar?'<div class="radar-warning">Señales descriptivas, no apuestas seguras. Una racha alta no garantiza el próximo resultado. Se excluyen cuotas antiguas y muestras pequeñas.</div>':'<div class="radar-warning">Barras verdes: supera la condición · rojas: falla · doradas: igualdad (push). La línea punteada marca el umbral real de la captura.</div>')+
 propsControls(d)+'<div id="propCards">'+renderProps(d,radar)+'</div>'+panel("Fuentes y cobertura","NBA: ingesta progresiva de box scores. Otros deportes: importación de registros CSV.","<p class='note'>Historial disponible: "+fmt(d.logs_count)+" registros de métricas. Las líneas no se inventan. No se muestran estimaciones futuras de props sin modelo validado.</p>"+bookCoverage())+
 panel("Importar historial de jugadores","CSV: sport,player,metric,game_id,played_at,opponent,team,minutes,value",'<form data-v4form="logs"><input name="file" type="file" accept=".csv" required><div class="actions"><button class="btn primary">Importar CSV</button><button type="button" class="btn" data-v4="template">Descargar plantilla</button></div></form>')+panel("Importar cuotas de props","Para otros deportes o fuentes autorizadas: exporta tus datos reales en CSV. Se identifican como importación manual.",'<form data-v4form="quotes"><input name="file" type="file" accept=".csv" required><div class="actions"><button class="btn primary">Importar líneas</button><button type="button" class="btn" data-v4="quote-template">Plantilla de cuotas</button></div></form>');
}
async function ratingsPage(){
 const d=await api("/v4/intelligence"),players=await api("/v4/players?sport="+state.sport);
 const teams=d.teams.filter(x=>state.sport==="all"||x.sport===state.sport).slice(0,70);
 return heading("Ratings dinámicos y validación","Elo renovado por resultados cronológicos y regresión logística con separación temporal.",btn("Validación temporal →","go-walkforward","primary"))+
 '<div class="kpi-grid">'+kpi("Partidos usados",fmt(d.events_used),"Finalizados, deduplicados","◷")+kpi("Equipos calificados",fmt(d.teams.length),"Elo inicial 1500","↗")+kpi("Modelos evaluados",fmt(d.models.filter(x=>x.status==="evaluated").length),"Muestra de prueba separada","∑")+kpi("Series de jugadores",fmt(players.players.length),"Métricas almacenadas","▥")+'</div>'+
 panel("Backtesting cronológico","Objetivo binario: gana local vs. no gana local. Entrenamiento 75% / prueba 25%; solo historial previo.",d.models.length?table(["Deporte","Muestras","Entrenamiento / prueba","Brier","Brier base","Exactitud","Estado"],d.models.map(x=>[esc(sportName(x.sport)),fmt(x.samples),x.status==="evaluated"?x.train+" / "+x.test:"—",fmt(x.brier),fmt(x.baseline_brier),pct(x.accuracy),tag(x.status==="evaluated"?"Evaluado":"Muestra insuficiente",x.status==="evaluated"?"green":"gold")])):empty("Aún sin datos suficientes","El modelo requiere al menos 30 observaciones de entrenamiento y 10 de prueba."))+
 panel("Probabilidades experimentales","Gana local / no gana local. Solo modelos que superaron el Brier de referencia en el conjunto de prueba; no son garantías.",d.projections?.length?table(["Encuentro","Fecha","P gana local","P no gana local","Muestras prueba"],d.projections.filter(x=>state.sport==="all"||x.sport===state.sport).slice(0,30).map(x=>[teamText(x.home,x.sport)+" "+teamText(x.away,x.sport),esc(date(x.start_time)),pct(x.probability),pct(1-x.probability),fmt(x.test)])):empty("Predicciones aún no habilitadas","Se necesitan equipos con historial y un modelo evaluado que supere al baseline."))+
 '<div class="grid equal">'+panel("Ratings de equipos","Elo por deporte · no comparable entre deportes",teams.length?table(["Equipo","Deporte","Elo","Partidos"],teams.map(x=>[teamText(x.team,x.sport),esc(sportName(x.sport)),fmt(x.rating),fmt(x.games)])):empty("Sin ratings","Importa o sincroniza resultados."))+
 panel("Indicadores dinámicos de jugadores","Índice de forma: 100 = promedio previo del propio jugador; L5 vs. hasta 15 anteriores. No compara habilidad entre jugadores.",players.players.length?table(["Jugador","Métrica","Media L20","Registros","Índice forma"],players.players.slice(0,70).map(x=>[esc(x.player),esc(players.metrics[x.metric]||x.metric),fmt(x.average),fmt(x.games),fmt(x.form_index)])):empty("Sin estadísticas","La ingesta NBA incorpora partidos terminados."))+'</div>'+
 panel("Simulador Monte Carlo","Fútbol · distribución Poisson independiente · semilla reproducible",'<form data-v4form="simulation"><div class="form-grid three">'+field("home","Goles esperados local",1.5,"number",'min=".01" max="10" step=".01" required')+field("away","Goles esperados visita",1.1,"number",'min=".01" max="10" step=".01" required')+field("n","Simulaciones",10000,"number",'min="1000" max="50000" step="1000" required')+'</div><button class="btn primary">Simular</button></form><div id="simulationResult"></div>');
}
async function availabilityPage(){
 const d=await api("/v4/availability");
 return heading("Bajas y alineaciones","Fútbol: API-Football cuando existe cobertura. Para otros deportes, registro verificado. No se infieren estados.")+
 panel("Disponibilidad de jugadores","Solo información registrada",d.items.length?table(["Jugador","Equipo","Estado","Detalle","Fuente / fecha"],d.items.map(x=>[esc(x.player),esc(x.team),tag(x.state,"gold"),esc(x.detail),esc(x.source+" · "+date(x.updated))])):empty("Sin novedades registradas","Agrega una baja, duda o titularidad verificada."))+
 panel("Registrar información","Comprueba la fuente antes de registrar.",'<form data-v4form="availability"><div class="form-grid three">'+select("sport","Deporte",Object.entries(sports).filter(x=>x[0]!=="all").map(([k,x])=>[k,x[0]]),"nba")+field("player","Jugador","","text","required")+field("team","Equipo","","text","required")+'</div><div class="form-grid">'+select("state","Estado",[["Lesión","Lesión"],["Duda","Duda"],["Baja","Baja"],["Titular","Titular confirmado"],["Disponible","Disponible"]])+field("detail","Detalles / fuente","","text","required")+'</div><button class="btn primary">Registrar</button></form>');
}
async function automationPage(){
 const d=await api("/v4/system");
 return heading("Centro de automatización","Calendarios, cuotas, históricos, estadísticas NBA, validación y copias. Funciona mientras el servidor está activo.",btn("Actualizar estado","refresh","primary"))+
 '<div class="radar-warning">Render gratuito duerme cuando no recibe tráfico. La frecuencia es limitada por cuota, cobertura y disponibilidad del proveedor. No se garantiza sincronización continua ni instantánea.</div>'+
 panel("Tareas automáticas",d.automatic?"Activadas · presupuestos locales conservadores":"Modo demo o automatización desactivada",d.jobs.length?table(["Tarea","Estado","Último intento","Próxima ejecución","Resultado"],d.jobs.map(x=>[esc(x.name),tag(x.status,x.status==="ok"?"green":x.status==="error"?"red":"gold"),esc(date(x.last_at)),esc(new Date(x.next_at*1000).toLocaleString("es-CO")),esc(x.detail)])):empty("No hay ejecuciones registradas","El servidor inicia las tareas en segundo plano al despertar."))+
 panel("Presupuesto de APIs","Límite local: 80 solicitudes fútbol/día; 15 créditos cuotas/día y 450/mes. No equivale exactamente al saldo del proveedor.",d.usage.length?table(["Periodo UTC","Uso reservado"],d.usage.map(x=>[esc(x.period),fmt(x.used)])):empty("Sin consumo registrado","Se contabiliza antes de cada consulta."))+
 panel("Alertas","Cambios de cuotas de props y errores de sincronización",d.alerts.length?table(["Tipo","Mensaje","Fecha","Estado"],d.alerts.map(x=>[esc(x.type),esc(x.message),esc(date(x.created)),tag(x.read_at?"Leída":"Nueva",x.read_at?"":"gold")])):empty("Sin alertas","Las novedades aparecerán en esta sección."),btn("Marcar leídas","v4-read","small"));
}
async function adminPage(){
 const d=await api("/v4/system");
 if(d.role!=="admin")return heading("Seguridad y copias","Acceso reservado al administrador.")+empty("Acceso restringido","Tu rol tiene permisos limitados.");
 const accounts=await api("/v4/accounts");
 return heading("Seguridad y copias","Gestiona acceso y conserva una copia descargable de los datos.")+
 panel("Copias de seguridad","Se guardan hasta 3 copias comprimidas en la base de datos · máximo 2 MB por copia.",d.backups.length?table(["Fecha","Tamaño"],d.backups.map(x=>[esc(date(x.created)),fmt(x.bytes/1024)+" KB"])):empty("Sin copia","La copia diaria se realiza mientras el servidor está activo."),'<div class="actions"><button class="btn primary" data-v4="backup">Crear copia</button><button class="btn" data-v4="download">Descargar última</button></div>')+
 '<div class="radar-warning">Descarga las copias a tu PC: las copias dentro de PostgreSQL no sobreviven si expira o se elimina esa base de datos. No incluyen claves ni contraseñas.</div>'+
 panel("Usuarios y permisos","Administrador: APP_PASSWORD. Analista: lectura / registro. Lector: solo lectura.",accounts.accounts.length?table(["Usuario","Rol",""],accounts.accounts.map(x=>[esc(x.username),esc(x.role),'<button class="btn small" data-v4="remove" data-user="'+esc(x.username)+'">Eliminar</button>'])):empty("Sin usuarios adicionales","Los usuarios se conectan con su usuario y contraseña en el diálogo del navegador."))+
 panel("Crear usuario","Usa una contraseña exclusiva de al menos 12 caracteres.",'<form data-v4form="account"><div class="form-grid three">'+field("username","Usuario","","text","required maxlength=64")+field("password","Contraseña","","password","required minlength=12 maxlength=128")+select("role","Rol",[["analyst","Analista"],["viewer","Lector"]],"viewer")+'</div><button class="btn primary">Crear usuario</button></form>');
}
window.v4Pages={overview:dashboardV4,props:()=>propsPage(false),radar:()=>propsPage(true),ratings:ratingsPage,availability:availabilityPage,automation:automationPage,admin:adminPage};
document.addEventListener("click",async e=>{
 const b=e.target.closest("button");if(!b)return;
 if(b.dataset.action==="v4-read"){e.stopImmediatePropagation();try{await api("/v4/alerts/read",{});await renderPage()}catch(x){notify(x.message,true)};return}
 if(!b.dataset.v4)return;e.stopImmediatePropagation();const a=b.dataset.v4;
 try{
 if(a==="logos"){b.disabled=true;try{let r=await api("/v4/logos/refresh",{});notify(r.detail);state.overview=null;await renderPage()}finally{b.disabled=false}}
 if(a==="window"){V.window=Number(b.dataset.n);await renderPage()}
 if(a==="template")saveBlob(new Blob(["sport,player,metric,game_id,played_at,opponent,team,minutes,value\nnba,Ejemplo Ficticio,points,example-1,2026-01-01T00:00:00Z,Rival,Equipo,30,20\n"],{type:"text/csv"}),"plantilla-player-logs.csv");
 if(a==="quote-template")saveBlob(new Blob(["sport,player,metric,event_key,start_time,opponent,bookmaker,region,side,line,price,updated\n"],{type:"text/csv"}),"plantilla-cuotas-props.csv");
 if(a==="backup"){await api("/v4/backup",{});notify("Copia creada");await renderPage()}
 if(a==="download"){let r=await api("/v4/backup/download",undefined,{raw:true});saveBlob(await r.blob(),"golden-tips-backup.json.gz")}
 if(a==="remove"&&confirm("¿Eliminar este usuario?")){await api("/v4/accounts/remove",{username:b.dataset.user});await renderPage()}
 }catch(x){notify(x.message,true)}
},true);
document.addEventListener("submit",async e=>{
 const f=e.target.closest("[data-v4form]");if(!f)return;e.preventDefault();e.stopImmediatePropagation();
 const d=Object.fromEntries(new FormData(f)),a=f.dataset.v4form,b=f.querySelector("button");b.disabled=true;
 try{
 if(a==="logs"){let r=await api("/v4/import/player-logs",{csv:await d.file.text()});notify(r.imported+" registros importados.");await renderPage()}
 if(a==="quotes"){let r=await api("/v4/import/prop-quotes",{csv:await d.file.text()});notify(r.imported+" líneas importadas.");await renderPage()}
 if(a==="account"){await api("/v4/accounts",d);notify("Usuario creado.");await renderPage()}
 if(a==="availability"){await api("/v4/availability",d);notify("Información registrada.");await renderPage()}
 if(a==="simulation"){let r=await api("/v4/simulation",d);result("simulationResult",'<div class="result-values">'+mini("Local",pct(r.home))+mini("Empate",pct(r.draw))+mini("Visitante",pct(r.away))+mini("Más 2.5",pct(r.over_2_5))+'</div><p class="note">'+fmt(r.iterations)+' simulaciones · parámetros introducidos por el usuario.</p>')}
 }catch(x){notify(x.message,true)}finally{b.disabled=false}
},true);
document.addEventListener("input",e=>{if(e.target.id==="propSearch"){V.search=e.target.value;if(V.props)result("propCards",renderProps(V.props,state.page==="radar"))}});
document.addEventListener("change",e=>{if(e.target.id==="propMetric"){V.metric=e.target.value;if(V.props)result("propCards",renderProps(V.props,state.page==="radar"))}});
document.addEventListener("keydown",e=>{if(e.target.id==="globalSearch"&&e.key==="Enter"){state.search=e.target.value;V.search=e.target.value;if(state.page==="props"||state.page==="radar")renderPage();else navigate("events")}});
setInterval(()=>{if(!document.hidden&&state.mode==="real"&&["overview","events","match","teams","props","radar","automation"].includes(state.page)&&!document.activeElement?.matches("input,select,textarea")){state.overview=null;renderPage()}},120000);
