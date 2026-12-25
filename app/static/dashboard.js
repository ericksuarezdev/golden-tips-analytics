"use strict";
const $=s=>document.querySelector(s), byId=id=>document.getElementById(id);
const sports={all:["Todos","◉"],football:["Fútbol","⚽"],nba:["NBA","◉"],tennis:["Tenis","◌"],nfl:["NFL","⬭"],nhl:["NHL","◆"],mlb:["MLB","◍"]};
const titles={overview:"Panorama general",events:"Calendario y resultados",match:"Centro de partido",teams:"Equipos y ligas",markets:"Mercados y cuotas",models:"Laboratorio de modelos",validation:"Validación y registro",data:"Datos y conexiones"};
const state={mode:"demo",sport:"all",page:"overview",overview:null,detail:null,eventId:null,search:"",filter:"all",model:"poisson",oddsFilter:"",seriesSelection:"",connections:null,predictions:null,leagueFilter:"",teamFilter:""};
try{state.mode=localStorage.getItem("golden-mode")==="real"?"real":"demo"}catch{}
const publicViewer=document.querySelector('meta[name="gta-viewer"]')?.content==="1",realAllowed=document.querySelector('meta[name="gta-real"]')?.content==="1",csrfToken=document.querySelector('meta[name="gta-csrf"]')?.content||"";
const membership=document.querySelector('meta[name="gta-plan"]')?.content||"premium";
const launchSports=document.querySelector('meta[name="gta-sports"]')?.content||"all";
const planRank={free:0,standard:1,premium:2};
const pageMin={standings:1,playerStats:1,props:1,radar:1,ratings:1,availability:1,markets:1,models:1,walkforward:2};
function pageAllowed(page){return !publicViewer || (planRank[membership]??0)>=(pageMin[page]||0)}
function membershipNotice(){notify("Esta herramienta requiere otro plan. Consulta Planes en el menú.",true)}
if(publicViewer&&!realAllowed)state.mode="demo";
if(publicViewer)document.body.classList.add("public-viewer");if(publicViewer&&!realAllowed)document.body.classList.add("demo-only");
const esc=x=>String(x??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmt=x=>x==null||!Number.isFinite(Number(x))?"—":Number(x).toLocaleString("es-CO",{maximumFractionDigits:2});
const pct=x=>x==null||!Number.isFinite(Number(x))?"—":(Number(x)*100).toFixed(1)+"%";
const date=x=>{if(!x)return "Sin fecha";let d=new Date(/Z$|[+-]\d\d:\d\d$/.test(x)?x:x+"Z");return isNaN(d)?"Fecha sin formato":d.toLocaleString("es-CO",{dateStyle:"short",timeStyle:"short"})};
const localDay=()=>{const d=new Date();return [d.getFullYear(),String(d.getMonth()+1).padStart(2,"0"),String(d.getDate()).padStart(2,"0")].join("-")};
const source=x=>({demo:"Demo sintético",manual:"Registro manual",csv:"CSV importado",api_football:"API-Football",espn_football:"ESPN fútbol público",espn_catalog:"Catálogo público ESPN",the_odds_api:"The Odds API",espn_nba:"ESPN NBA",espn_nfl:"ESPN NFL",espn_tennis:"ESPN Tenis",espn_tennis_atp:"ESPN ATP",espn_tennis_wta:"ESPN WTA",nhl_public_api:"NHL Web API",mlb_stats_api:"MLB Stats API"}[x]||x||"Sin fuente");
const sportName=x=>sports[x]?.[0]||x;
const status=e=>e.state==="unknown"?["Sin estado","gold"]:e.state==="cancelled"?["Suspendido/Cancelado","red"]:e.state==="live"?["Último estado: en juego","gold"]:e.is_final?["Finalizado","green"]:/cancel|postpon|susp|abandon|canc|pst/i.test(e.status)?["Suspendido/Cancelado","red"]:/progress|live|in_progress|halftime|intermission|end_period|end_quarter|^live$|^crit$|^1h$|^2h$|^ht$/i.test(e.status)?["En juego","green"]:["Programado","gold"];
const tag=(text,cls="")=>'<span class="tag '+esc(cls)+'">'+esc(text)+'</span>';
const btn=(text,action,cls="",extra="")=>'<button type="button" class="btn '+cls+'" data-action="'+action+'" '+extra+'>'+esc(text)+'</button>';
const field=(name,label,value="",type="text",extra="")=>'<div class="field"><label for="'+name+'">'+esc(label)+'</label><input id="'+name+'" name="'+name+'" type="'+type+'" value="'+esc(value)+'" '+extra+'></div>';
const select=(name,label,values,selected="")=>'<div class="field"><label for="'+name+'">'+esc(label)+'</label><select id="'+name+'" name="'+name+'">'+values.map(([v,l])=>'<option value="'+esc(v)+'" '+(String(v)===String(selected)?"selected":"")+'>'+esc(l)+'</option>').join("")+'</select></div>';
const empty=(title,description)=>'<div class="empty"><strong>'+esc(title)+'</strong>'+esc(description)+'</div>';
const panel=(title,sub,body,action="")=>'<section class="panel"><div class="panel-header"><div><h2>'+esc(title)+'</h2>'+(sub?'<p>'+esc(sub)+'</p>':'')+'</div>'+action+'</div>'+body+'</section>';
const heading=(title,sub,actions="")=>'<div class="heading"><div><h1>'+esc(title)+'</h1><p>'+esc(sub)+'</p></div><div class="actions">'+actions+'</div></div>';
const kpi=(label,val,sub,icon)=>'<article class="kpi"><div class="kpi-top">'+esc(label)+'<span class="kpi-icon">'+icon+'</span></div><strong>'+esc(val)+'</strong><small>'+esc(sub)+'</small></article>';
const mini=(label,value,klass="")=>'<div class="result-value"><span>'+esc(label)+'</span><b class="'+klass+'">'+esc(value)+'</b></div>';
const initials=name=>esc(String(name).split(/\s+/).slice(0,2).map(x=>x[0]||"").join("").toUpperCase());
const badge=e=>tag(...status(e));
// The name is always visible. Initials are a fallback, never a fabricated crest.
document.addEventListener("error",e=>{if(e.target.matches?.("img[data-fallback-logo]"))e.target.hidden=true},true);
function teamLogoUrl(name,sport,provided){
 if(provided)return provided;
 if(!sport)return null;
 for(const e of allEvents()){
   if(e.sport!==sport)continue;
   if(e.home_team===name&&e.home_logo)return e.home_logo;
   if(e.away_team===name&&e.away_logo)return e.away_logo;
 }
 return null;
}
function identityMark(name,sport,url,klass=""){const safe=teamLogoUrl(name,sport,url);return '<span class="identity-mark '+klass+'"><span class="identity-initials">'+initials(name)+'</span>'+(safe?'<img src="'+esc(safe)+'" alt="" loading="lazy" referrerpolicy="no-referrer" data-fallback-logo>':'')+'</span>'}
const logo=(name,away=false,sport=null,url=null)=>'<div class="team-logo '+(away?"away":"")+'">'+identityMark(name,sport,url,"large")+'</div>';
function teamText(name,sport,url){return '<span class="team-with-logo">'+identityMark(name,sport,url)+'<span>'+esc(name)+'</span></span>'}
function eventPair(e){return '<div class="fixture-pair"><div>'+teamText(e.home_team,e.sport,e.home_logo)+'</div><div>'+teamText(e.away_team,e.sport,e.away_logo)+'</div></div>'}
const table=(heads,rows)=>'<div class="table-wrap"><table><thead><tr>'+heads.map(x=>'<th>'+esc(x)+'</th>').join("")+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(x=>'<td>'+x+'</td>').join("")+'</tr>').join("")+'</tbody></table></div>';
const allEvents=()=>state.overview?.events||[];
const currentEvents=()=>allEvents().filter(e=>state.sport==="all"||e.sport===state.sport);
const eventOptions=()=>currentEvents().map(e=>[e.id,e.home_team+" vs "+e.away_team+" · "+sportName(e.sport)+" · "+(e.league||"Competición no informada")]);
function notify(msg,error=false){let el=byId("toast");el.textContent=msg;el.className="show"+(error?" error":"");clearTimeout(notify.timer);notify.timer=setTimeout(()=>el.className="",4200)}
async function api(path,body,options={}){
 const method=options.method||(body===undefined?"GET":"POST");
 const r=await fetch("/api"+path,{method,headers:{"Content-Type":"application/json","X-Data-Mode":state.mode,"X-CSRF-Token":csrfToken},body:body===undefined?undefined:JSON.stringify(body),signal:options.signal});
 if(!r.ok){let d;try{d=await r.json()}catch{}throw new Error(d?.error||"Error "+r.status+" al consultar el servidor.")}
 return options.raw?r:r.json();
}
async function loadOverview(){
 const mode=state.mode;
 const d=await api("/analytics/overview");if(mode!==state.mode)return;
 state.overview=d;
 if(!currentEvents().some(e=>e.id===state.eventId))state.eventId=currentEvents().find(e=>!e.is_final)?.id||currentEvents()[0]?.id||null;
}
function renderChrome(){
 $("#crumb").textContent=titles[state.page];document.querySelectorAll("[data-page]").forEach(b=>b.classList.toggle("active",b.dataset.page===state.page));
 document.querySelectorAll(".segmented [data-mode]").forEach(b=>{const active=b.dataset.mode===state.mode;b.classList.toggle("active",active);b.setAttribute("aria-pressed",String(active))});
 $("#modeBanner").className="mode-banner"+(state.mode==="real"?" real":"");
 $("#modeBanner").innerHTML=state.mode==="demo"?'<span>◈</span><div><b>Entorno de demostración</b> · Equipos, cuotas y resultados ficticios. No son información deportiva real.</div><button data-mode="real">Usar datos reales ↗</button>':'<span>●</span><div><b>Datos reales / manuales</b> · Se muestran registros guardados, no una transmisión en directo.</div><button data-mode="demo">Explorar demo ↗</button>';
 $("#sportSwitch").innerHTML=Object.entries(sports).map(([key,[name,icon]])=>'<button class="sport-button '+(state.sport===key?"active":"")+'" data-sport="'+key+'" aria-pressed="'+(state.sport===key)+'"><span>'+icon+'</span>'+name+'</button>').join("");
}
function eventTable(events){
 if(!events.length)return empty("Sin eventos","Sincroniza un proveedor o registra un encuentro manualmente.");
 return table(["Encuentro","Fecha / hora local","Estado","Marcador","Fuente",""],events.map(e=>[
 '<div class="table-main">'+eventPair(e)+'<small>'+esc(sportName(e.sport))+' · '+esc(e.league)+'</small></div>',esc(date(e.start_time)),badge(e),'<span class="num">'+esc(e.home_score!=null&&e.away_score!=null?fmt(e.home_score)+" : "+fmt(e.away_score):"—")+'</span>',esc(source(e.source)),btn("Analizar","open-event","small subtle",'data-id="'+e.id+'"')
 ]));
}
function overview(){
 const d=state.overview||{},events=currentEvents(),upcoming=events.filter(e=>!e.is_final&&status(e)[0]==="Programado"&&(!e.start_time||new Date(e.start_time).getTime()>=Date.now())).sort((a,b)=>String(a.start_time).localeCompare(String(b.start_time)));
 const featured=upcoming[0]||events[0];
 const total=state.sport==="all"?d.total_events??events.length:d.coverage?.find(c=>c.sport===state.sport)?.count||0;
 const coverage=d.coverage||[],max=Math.max(1,...coverage.map(c=>c.count));
 return heading("Inteligencia deportiva","Explora partidos, mercados y modelos cuantitativos desde una sola estación.",btn("Sincronizar datos","go-data","primary")+btn("Exportar eventos","export","",'data-kind="events"'))+
 '<div class="kpi-grid">'+kpi("Eventos guardados",fmt(total),"Filtro: "+sportName(state.sport),"◷")+kpi("Capturas de cuotas",fmt(d.odds_count??0),"Todos los deportes","≋")+kpi("Proveedores de cuotas",fmt(d.bookmakers??0),"Casas registradas en base","▥")+kpi("Predicciones registradas",fmt(d.predictions??0),"Todos los deportes","◎")+'</div>'+
 '<div class="grid">'+panel("Encuentro destacado",featured? sportName(featured.sport)+" · "+featured.league:"Selecciona un encuentro",featured?'<div class="match-card"><div class="match-meta"><span>'+esc(date(featured.start_time))+'</span>'+badge(featured)+'</div><div class="match-teams"><div>'+logo(featured.home_team,false,featured.sport,featured.home_logo)+'<div class="team-name">'+esc(featured.home_team)+'</div></div><div class="vs">'+esc(featured.is_final&&featured.home_score!=null&&featured.away_score!=null?featured.home_score+" : "+featured.away_score:"VS")+'</div><div>'+logo(featured.away_team,true,featured.sport,featured.away_logo)+'<div class="team-name">'+esc(featured.away_team)+'</div></div></div><div class="actions">'+btn("Abrir centro de partido","open-event","primary",'data-id="'+featured.id+'"')+btn("Comparar cuotas","open-market","",'data-id="'+featured.id+'"')+'</div></div><p class="note">Fuente: '+esc(source(featured.source))+' · Los datos de mercado se muestran solo si existen capturas.</p>':empty("No hay partidos disponibles","Abre Datos y conexiones para cargar tus primeros eventos."))+
 panel("Cobertura deportiva","Eventos almacenados por disciplina",'<div class="chart-rows">'+Object.entries(sports).filter(([k])=>k!=="all").map(([k,[name]])=>{const n=coverage.find(x=>x.sport===k)?.count||0;return '<div class="chart-row"><span>'+name+'</span><div class="bar-bg"><div class="bar-fill" style="width:'+100*n/max+'%"></div></div><b>'+n+'</b></div>'}).join("")+'</div><div class="section-line"></div><div class="source-list">'+(d.sources||[]).slice(0,4).map(x=>'<div class="source-line"><strong>'+esc(source(x.source))+'</strong>'+tag(x.count+" eventos")+'</div>').join("")+'</div>')+'</div>'+
 panel("Próximos encuentros","Calendario guardado · zona horaria de tu dispositivo",eventTable(upcoming.slice(0,7)),btn("Ver calendario","go-events","small subtle"))+
 '<div class="grid equal">'+panel("Laboratorio cuantitativo","Modelos de probabilidad interpretables",'<div class="source-line"><div><strong>Poisson</strong><small>Fútbol · distribución de marcadores</small></div>'+tag("Goles","gold")+'</div><div class="source-line"><div><strong>Elo binario</strong><small>Comparación de ratings ingresados</small></div>'+tag("Duelo","green")+'</div><div class="source-line"><div><strong>Margen normal</strong><small>Distribución continua de diferencia</small></div>'+tag("Margen")+'</div>',btn("Abrir modelos","go-models","small"))+
 panel("Calidad de datos","Control de trazabilidad y resultados",'<div class="source-line"><div><strong>Resultados finalizados</strong><small>Dentro de los eventos cargados (máx. 500)</small></div><b>'+events.filter(e=>e.is_final).length+'</b></div><div class="source-line"><div><strong>Sincronización</strong><small>Manual para controlar solicitudes</small></div>'+tag("Bajo demanda","gold")+'</div><div class="source-line"><div><strong>Entorno</strong><small>Base de datos independiente</small></div>'+tag(state.mode==="demo"?"Simulado":"Real / manual",state.mode==="demo"?"gold":"green")+'</div>',btn("Conexiones","go-data","small"))+'</div>';
}
function eventsPage(){
 return heading("Calendario y resultados","Consulta, busca y organiza los encuentros que has almacenado.",btn("Sincronizar","go-data","primary")+(state.mode==="real"?'<button class="btn" data-v4="logos">Actualizar escudos</button>':"")+btn("Exportar CSV","export","",'data-kind="events"'))+
 panel("Todos los encuentros","Filtra por nombre, liga y estado. Hasta 500 registros recientes.",'<div class="filter-row">'+field("eventSearch","Buscar",state.search,"search",'placeholder="Equipo o liga"')+select("eventStatus","Estado",[["all","Todos"],["scheduled","Programados"],["live","Último estado: en juego"],["finished","Finalizados"],["cancelled","Aplazados"],["unknown","Sin estado"]],state.filter)+'</div><div id="eventList">'+eventTable(filteredEvents())+'</div>')+
 panel("Registrar encuentro","Añade un evento manual si no está disponible por proveedor.",'<form data-form="event"><div class="form-grid three">'+select("sport","Deporte",Object.entries(sports).filter(([k])=>k!=="all").map(([k,[n]])=>[k,n]),state.sport==="all"?"football":state.sport)+field("league","Liga / torneo","","text","required maxlength=150")+field("start","Fecha y hora local","","datetime-local","required")+'</div><div class="form-grid">'+field("home_team","Local / participante 1","","text","required maxlength=150")+field("away_team","Visitante / participante 2","","text","required maxlength=150")+'</div><button class="btn primary">Guardar encuentro</button></form>');
}
function filteredEvents(){const term=state.search.toLowerCase();return currentEvents().filter(e=>(!term||[e.home_team,e.away_team,e.league].join(" ").toLowerCase().includes(term))&&(state.filter==="all"||(e.state|| (e.is_final?"finished":"scheduled"))===state.filter)).sort((a,b)=>String(b.start_time).localeCompare(String(a.start_time)))}
function chooser(){const options=eventOptions();return options.length?'<div class="filter-row">'+select("eventSelect","Encuentro seleccionado",options,state.eventId)+'</div>':empty("No hay encuentros para analizar","Sincroniza o crea uno desde Calendario y resultados.")}
function formPanel(f){return panel(f.team,f.samples+" encuentros previos disponibles",f.samples?'<div class="result-values">'+mini("Victorias",f.wins)+mini("Anota / partido",fmt(f.avg_for))+mini("Recibe / partido",fmt(f.avg_against))+'</div><div class="form-strip">'+f.games.map(x=>'<span class="form-chip '+x.result+'" title="'+esc(x.opponent)+'">'+x.result+'</span>').join("")+'</div>'+table(["Rival","Resultado","Fecha"],f.games.slice(0,5).map(x=>[teamText(x.opponent,x.sport,x.opponent_logo),tag(x.for+" – "+x.against,x.result==="W"?"green":x.result==="L"?"red":"gold"),esc(date(x.date))])):empty("Histórico insuficiente","Importa resultados previos del mismo deporte para calcular forma."))}
function matchPage(){
 const d=state.detail,e=d?.event;
 return heading("Centro de partido","Perfil del encuentro, forma reciente, resultados y estadísticas de origen.",btn("Mercados del encuentro","go-markets","primary"))+
 panel("Seleccionar encuentro","Los registros y modelos corresponden al entorno activo.",chooser())+
 (!e?"":'<div class="center-title"><div>'+logo(e.home_team,false,e.sport,e.home_logo)+'<h2>'+esc(e.home_team)+'</h2></div><div>'+tag(sportName(e.sport),"gold")+'<div class="muted match-league">'+esc(e.league||"Competición no informada")+'</div><div class="score">'+esc(e.home_score!=null&&e.away_score!=null?e.home_score+" : "+e.away_score:"VS")+'</div>'+badge(e)+'<br><small>'+esc(date(e.start_time))+'</small></div><div>'+logo(e.away_team,true,e.sport,e.away_logo)+'<h2>'+esc(e.away_team)+'</h2></div></div>'+
 '<div class="grid equal">'+d.forms.map(formPanel).join("")+'</div>'+
 (d.related_events?.length?panel("Registros vinculados","La conciliación manual mantiene cada fuente separada. Abre cada registro para consultar sus propias cuotas.",table(["Fuente","Partido","Capturas",""],d.related_events.map(r=>[esc(source(r.source)),esc(r.home_team+" vs "+r.away_team),fmt(r.odds),btn("Abrir fuente","open-event","small",'data-id="'+r.id+'"')]))):"")+
 panel("Enfrentamientos directos","Resultados anteriores al inicio del encuentro seleccionado.",d.h2h.length?eventTable(d.h2h):empty("Sin historial directo","No hay enfrentamientos previos finalizados en la base."))+
 '<div class="grid equal">'+panel("Estadísticas del proveedor","Consulta detallada bajo demanda.",state.mode==="real"&&e.external_id&&!["the_odds_api","csv","manual"].includes(e.source)?btn("Consultar estadísticas","provider-stats","primary")+btn("Jugadores registrados","player-stats","")+'<div id="providerResult" class="result-box"></div>':empty("Sin conexión para este encuentro",state.mode==="demo"?"Los eventos de demostración solo tienen resultados sintéticos.":"El evento no tiene un proveedor de estadísticas asociado."))+
 panel("Resultado y trazabilidad",source(e.source)+" · ID local "+e.id,(["manual","demo","csv"].includes(e.source))?'<form data-form="result"><div class="form-grid">'+field("home_score","Marcador local",e.home_score??"","number","required min=0 max=1000 step=1")+field("away_score","Marcador visitante",e.away_score??"","number","required min=0 max=1000 step=1")+'</div><button class="btn">Guardar resultado final</button></form><p class="note">Registro manual; no verifica el resultado externamente.</p>':'<p class="note">El resultado se actualiza sincronizando el proveedor de origen.</p>')+'</div>');
}
function groupOdds(d){
 const groups=new Map();
 for(const o of d?.latest_odds||[]){const key=JSON.stringify([o.market,o.point]);if(!groups.has(key))groups.set(key,{label:o.market+(o.point!=null?" · línea "+o.point:""),rows:[]});groups.get(key).rows.push(o)}
 return groups;
}
const keyFor=o=>JSON.stringify([o.market,o.point]);
function marketComparison(d){
 const groups=groupOdds(d);if(!groups.size)return empty("No hay cuotas guardadas","Añade cuotas manualmente o sincroniza The Odds API.");
 if(!groups.has(state.oddsFilter))state.oddsFilter=groups.keys().next().value;
 const rows=groups.get(state.oddsFilter).rows,bySelection=new Map();
 for(const o of rows){if(!bySelection.has(o.selection))bySelection.set(o.selection,[]);bySelection.get(o.selection).push(o)}
 let opts=Array.from(bySelection.keys()).map(x=>[x,x]);
 if(!bySelection.has(state.seriesSelection))state.seriesSelection=opts[0]?.[0]||"";
 return '<div class="filter-row">'+select("marketFilter","Mercado / línea",Array.from(groups,([k,v])=>[k,v.label]),state.oddsFilter)+select("seriesFilter","Selección para evolución",opts,state.seriesSelection)+'</div>'+
 table(["Selección","Casa","Cuota decimal","Prob. implícita","Captura"],Array.from(bySelection.values()).flatMap(arr=>arr.sort((a,b)=>b.decimal_odds-a.decimal_odds).map((o,j)=>[([d.event.home_team,d.event.away_team].includes(o.selection)?teamText(o.selection,d.event.sport):esc(o.selection)),esc(o.bookmaker+(o.region?" · "+o.region:" · región no verificada")),'<span class="num '+(j===0?"positive":"")+'">'+fmt(o.decimal_odds)+'</span> '+(j===0?tag("Mayor","green"):""),pct(1/o.decimal_odds),esc(date(o.captured_at))])))+
 '<p class="note">Probabilidad implícita bruta = 1 / cuota. Compara únicamente selecciones con el mismo mercado y línea; las capturas pueden tener horas distintas. No es una recomendación.</p><div class="section-line"></div><h3>Historial de precios</h3><div id="chartLegend" class="legend"></div><div class="canvas-wrap"><canvas id="oddsChart" aria-label="Gráfico de evolución de cuotas"></canvas></div>';
}
function marketsPage(){
 let d=state.detail;
 return heading("Mercados y cuotas","Comparación por casa, selección y línea; capturas históricas y cálculos descriptivos.",btn("Exportar cuotas","export","",'data-kind="odds"')+btn("Sincronizar cuotas","go-data","primary"))+
 panel("Seleccionar encuentro","Cada cuota conserva su proveedor y fecha de captura.",chooser())+
 (d?panel("Comparador de mercado",d.event.home_team+" vs "+d.event.away_team,'<div id="comparison">'+marketComparison(d)+'</div>'):"")+
 '<div class="grid equal">'+panel("Probabilidad y valor esperado","Ingresa una probabilidad independiente y una cuota decimal.",'<form data-form="market"><div class="form-grid">'+field("probability","Probabilidad propia (%)",55,"number","required min=0 max=100 step=.01")+field("decimal_odds","Cuota decimal",2,"number","required min=1.001 max=10000 step=.001")+'</div><button class="btn primary">Calcular métricas</button></form><div id="marketResult" class="result-box"></div><p class="note">El valor esperado depende de que la estimación sea fiable. Una cifra positiva no garantiza ganancias.</p>')+
 panel("Margen del mercado","Normalización proporcional de resultados mutuamente excluyentes.",'<form data-form="margin">'+field("marginOdds","Cuotas separadas por espacio","1.92 3.50 4.00","text","required")+'<button class="btn" style="margin-top:12px">Eliminar margen</button></form><div id="marginResult" class="result-box"></div><p class="note">Introduce todos los resultados posibles de una sola casa, mercado y línea.</p>')+'</div>'+
 (d?panel("Añadir captura manual","Guarda una cuota sin necesidad de una clave externa.",'<form data-form="odds"><div class="form-grid three">'+field("book","Casa / fuente","","text","required maxlength=150")+select("oddsMarket","Mercado",[["h2h","Ganador / 1X2"],["spreads","Hándicap"],["totals","Total"],["other","Otro"]],"h2h")+field("selection","Selección","","text","required maxlength=150")+field("price","Cuota decimal","","number","required min=1.001 max=10000 step=.001")+field("point","Línea (si aplica)","","number","step=any")+'</div><button class="btn primary">Guardar captura</button></form>'):"");
}
function drawOdds(){
 const canvas=byId("oddsChart"),d=state.detail;if(!canvas||!d)return;
 const ctx=canvas.getContext("2d"),box=canvas.getBoundingClientRect(),ratio=devicePixelRatio||1,w=box.width,h=box.height;
 if(w<50||h<50)return;canvas.width=w*ratio;canvas.height=h*ratio;ctx.scale(ratio,ratio);ctx.clearRect(0,0,w,h);
 const series=new Map(),colors=["#e4c274","#70caa4","#89a9e8","#d899bf","#e6997e","#a3d76c"];
 for(const o of d.odds_history||[]){if(keyFor(o)!==state.oddsFilter||o.selection!==state.seriesSelection)continue;const t=new Date(/Z$|[+-]\d\d:\d\d$/.test(o.captured_at)?o.captured_at:o.captured_at.replace(" ","T")+"Z").getTime();if(!Number.isFinite(t))continue;const book=o.bookmaker+(o.region?" · "+o.region:"");if(!series.has(book))series.set(book,[]);series.get(book).push([t,Number(o.decimal_odds)])}
 const all=Array.from(series.values()).flat();if(!all.length){ctx.fillStyle="#9baab6";ctx.fillText("Sin capturas válidas.",20,30);return}
 const x0=Math.min(...all.map(x=>x[0])),x1=Math.max(...all.map(x=>x[0])),y0=Math.min(...all.map(x=>x[1]))-.03,y1=Math.max(...all.map(x=>x[1]))+.03,left=48,right=w-16,top=15,bottom=h-32;
 const x=t=>left+(t-x0)/(x1-x0||1)*(right-left),y=v=>bottom-(v-y0)/(y1-y0||1)*(bottom-top);
 ctx.font="11px Segoe UI";ctx.textAlign="right";for(let i=0;i<5;i++){let v=y0+(y1-y0)*i/4;ctx.strokeStyle="#34414a";ctx.beginPath();ctx.moveTo(left,y(v));ctx.lineTo(right,y(v));ctx.stroke();ctx.fillStyle="#a3b0bb";ctx.fillText(v.toFixed(2),left-7,y(v)+4)}
 ctx.textAlign="left";ctx.fillText(date(new Date(x0).toISOString()),left,bottom+20);ctx.textAlign="right";if(x1>x0)ctx.fillText(date(new Date(x1).toISOString()),right,bottom+20);
 let i=0;const legend=[];for(const [book,pts] of series){const c=colors[i++%colors.length];legend.push('<span style="--c:'+c+'">'+esc(book)+'</span>');pts.sort((a,b)=>a[0]-b[0]);ctx.strokeStyle=c;ctx.fillStyle=c;ctx.lineWidth=2;ctx.beginPath();for(let j=0;j<pts.length;j++){let [t,v]=pts[j];j?ctx.lineTo(x(t),y(v)):ctx.moveTo(x(t),y(v))}ctx.stroke();for(const[t,v]of pts){ctx.beginPath();ctx.arc(x(t),y(v),3,0,2*Math.PI);ctx.fill()}}
 byId("chartLegend").innerHTML=legend.join("");
}
function leagueEvents(){
 const entries=currentEvents();const leagues=new Map(entries.map(e=>[JSON.stringify([e.sport,e.league]),e.league+" · "+sportName(e.sport)]));
 if(!leagues.has(state.leagueFilter))state.leagueFilter=leagues.keys().next().value||"";
 return entries.filter(e=>JSON.stringify([e.sport,e.league])===state.leagueFilter);
}
function teamRecords(events){
 const teams=new Map();
 const get=n=>{if(!teams.has(n))teams.set(n,{name:n,g:0,w:0,d:0,l:0,f:0,a:0,games:[]});return teams.get(n)};
 for(const e of events){let h=get(e.home_team),a=get(e.away_team);if(!e.is_final||e.home_score==null||e.away_score==null)continue;let hs=Number(e.home_score),as=Number(e.away_score);for(const [t,f,x,op] of [[h,hs,as,e.away_team],[a,as,hs,e.home_team]]){t.g++;t.f+=f;t.a+=x;t.w+=Number(f>x);t.d+=Number(f===x);t.l+=Number(f<x);t.games.push({op,f,x,date:e.start_time,result:f>x?"W":f===x?"D":"L"})}}
 return Array.from(teams.values());
}
function teamDetail(events){
 const rows=teamRecords(events),t=rows.find(t=>t.name===state.teamFilter)||rows[0];if(!t)return empty("Sin equipo","Importa encuentros para analizar equipos.");state.teamFilter=t.name;
 return '<div class="result-values">'+mini("Partidos",t.g)+mini("Victorias",t.w)+mini("A favor / partido",t.g?fmt(t.f/t.g):"—")+mini("En contra / partido",t.g?fmt(t.a/t.g):"—")+'</div><div class="form-strip">'+t.games.sort((a,b)=>String(b.date).localeCompare(String(a.date))).slice(0,10).map(x=>'<span class="form-chip '+x.result+'">'+x.result+'</span>').join("")+'</div>'+(t.games.length?table(["Rival","Marcador","Fecha"],t.games.slice(0,10).map(x=>[teamText(x.op,events[0]?.sport),esc(x.f+" – "+x.x),esc(date(x.date))])):empty("Sin resultados","No hay marcadores finalizados registrados."));
}
function teamsPage(){
 let entries=leagueEvents(),rows=teamRecords(entries),isFootball=entries[0]?.sport==="football";
 const leagues=Array.from(new Map(currentEvents().map(e=>[JSON.stringify([e.sport,e.league]),e.league+" · "+sportName(e.sport)])));
 const ranks=rows.filter(t=>t.g).sort((a,b)=>isFootball?(b.w*3+b.d)-(a.w*3+a.d)||(b.f-b.a)-(a.f-a.a):(b.w/b.g)-(a.w/a.g)||b.w-a.w);
 return heading("Equipos y ligas","Rendimiento derivado de marcadores finales almacenados; no sustituye una clasificación oficial.")+
 panel("Liga o circuito","Los cálculos utilizan como máximo los últimos 500 eventos de toda la base.",leagues.length?'<div class="filter-row">'+select("leagueFilter","Liga / circuito",leagues,state.leagueFilter)+'</div>':empty("Sin ligas registradas","Sincroniza resultados o importa un CSV."))+
 '<div class="grid">'+panel("Clasificación de la muestra",isFootball?"Puntos calculados: victoria 3, empate 1. No considera sanciones ni desempates oficiales.":"Orden por porcentaje de victorias, solo marcadores registrados.",ranks.length?table(["#","Equipo","PJ","G","E","P","A favor","En contra",isFootball?"Pts":"% vict."],ranks.map((t,i)=>[String(i+1),teamText(t.name,entries[0]?.sport),String(t.g),String(t.w),String(t.d),String(t.l),String(t.f),String(t.a),'<strong class="positive">'+(isFootball?t.w*3+t.d:pct(t.w/t.g))+'</strong>'])):empty("Sin resultados finalizados","Necesitas importar marcadores para calcular una clasificación."))+
 panel("Perfil de rendimiento","Últimos partidos existentes en la base.",rows.length?select("teamFilter","Equipo / jugador",rows.map(t=>[t.name,t.name]),state.teamFilter||rows[0].name)+'<div id="teamDetail">'+teamDetail(entries)+'</div>':empty("Sin datos","Añade un evento primero."))+'</div>'+
 (state.mode==="real"?'<div class="grid equal">'+panel("Clasificación oficial · fútbol","Consulta con los IDs de liga y temporada de API-Football.",'<form data-form="footballStandings"><div class="form-grid">'+field("leagueId","ID de liga","","number","required min=1 step=1")+field("season","Temporada",new Date().getFullYear(),"number","required min=1900 max=2100 step=1")+'</div><button class="btn primary">Consultar clasificación</button></form><div id="standingsResult" class="result-box"></div>')+
 panel("Estadística oficial · equipo","Consulta de la misma fuente. Plan y cobertura aplican.",'<form data-form="footballTeam"><div class="form-grid three">'+field("teamLeague","ID liga","","number","required min=1 step=1")+field("teamSeason","Temporada",new Date().getFullYear(),"number","required min=1900 max=2100 step=1")+field("teamId","ID equipo","","number","required min=1 step=1")+'</div><button class="btn">Consultar equipo</button></form><div id="teamStatsResult" class="result-box"></div>')+'</div>':"");
}
function modelsPage(){
 const models=[["poisson","Poisson · goles de fútbol"],["elo","Elo · duelo binario"],["margin","Normal · diferencia continua"]];
 const inputs=state.model==="poisson"?'<div class="form-grid">'+field("modelHome","Goles esperados local",1.5,"number","min=0 max=10 step=.01 required")+field("modelAway","Goles esperados visitante",1.1,"number","min=0 max=10 step=.01 required")+'</div>':state.model==="elo"?'<div class="form-grid three">'+field("modelHome","Rating local",1600,"number","min=0 max=4000 step=1 required")+field("modelAway","Rating visitante",1500,"number","min=0 max=4000 step=1 required")+field("advantage","Ventaja local (Elo)",50,"number","min=-400 max=400 step=1 required")+'</div>':'<div class="form-grid three">'+field("mean","Diferencia media local − visitante",3,"number","step=any required")+field("sd","Desviación estándar",10,"number","min=.01 step=any required")+field("threshold","Umbral de diferencia",0,"number","step=any required")+'</div>';
 return heading("Laboratorio de modelos","Prueba escenarios con parámetros explícitos; no se generan predicciones automáticas no verificadas.")+
 '<div class="grid">'+panel("Simulador de probabilidades","Los valores iniciales son ejemplos editables, no estadísticas de un partido.",'<form data-form="model">'+select("modelType","Modelo",models,state.model)+'<div style="height:12px"></div>'+inputs+'<button class="btn primary">Ejecutar modelo</button></form><div id="modelResult" class="result-box"></div>')+
 panel("Metodología y alcance","Utiliza entradas propias o históricas.",'<div class="source-line"><div><strong>Poisson independiente</strong><small>Probabilidades 1X2, ambos anotan, total 2.5 y matriz de marcadores.</small></div>'+tag("Fútbol","gold")+'</div><div class="source-line"><div><strong>Elo binario</strong><small>NBA, tenis, NFL, NHL o MLB con ratings comparables y dos desenlaces.</small></div>'+tag("Binario")+'</div><div class="source-line"><div><strong>Distribución normal</strong><small>Escenarios continuos de margen; no contempla pushes.</small></div>'+tag("Normal")+'</div><p class="note">No hay entrenamiento, calibración ni ratings automáticos todavía. Guarda estimaciones antes del evento y valida con resultados posteriores.</p>',btn("Ir a validación","go-validation","small subtle"))+'</div>';
}
function renderModel(d){
 const el=byId("modelResult");
 if(state.model==="poisson"){
  const cells=['<span class="axis">L / V</span>',...Array.from({length:6},(_,i)=>'<span class="axis">'+i+'</span>')];
  for(let i=0;i<6;i++){cells.push('<span class="axis">'+i+'</span>');for(let j=0;j<6;j++){let p=d.score_matrix[i][j];cells.push('<span style="background:rgba(78,174,134,'+Math.min(.95,.12+p*4)+')">'+pct(p)+'</span>')}}
  el.innerHTML='<h3>Distribución 1X2</h3><div class="prob-bar"><span style="width:'+d.home_win*100+'%"></span><span style="width:'+d.draw*100+'%"></span><span style="width:'+d.away_win*100+'%"></span></div><div class="result-values">'+mini("Local",pct(d.home_win))+mini("Empate",pct(d.draw))+mini("Visitante",pct(d.away_win))+'</div><div class="result-values">'+mini("Ambos anotan",pct(d.both_score))+mini("Más de 2.5",pct(d.over_2_5))+mini("Total esperado",fmt(d.expected_total))+'</div><h3>Matriz de marcadores · 0–5 goles</h3><div class="matrix">'+cells.join("")+'</div><p class="note">Masa mostrada: '+pct(d.matrix_mass)+'. Marcadores fuera de la matriz entran en las probabilidades 1X2.</p><h3>Marcadores más probables</h3>'+table(["Marcador","Probabilidad"],d.most_likely.map(r=>[esc(r.score),pct(r.probability)]));
 }else if(state.model==="elo"){el.innerHTML='<div class="result-values">'+mini("Participante 1",pct(d.home_win))+mini("Participante 2",pct(d.away_win))+'</div><div class="prob-bar"><span style="width:'+d.home_win*100+'%"></span><span style="width:'+d.away_win*100+'%"></span></div>'}
 else el.innerHTML='<div class="result-values">'+mini("Superior al umbral",pct(d.above))+mini("Inferior al umbral",pct(d.below))+'</div>';
 el.innerHTML+='<p class="note">'+esc(d.warning)+'</p>';
}
function validationPage(){
 const d=state.predictions||{},m=d.metrics,preds=d.predictions||[],opts=[["","Sin vincular (registro manual)"],...eventOptions()];
 return heading("Validación y registro","Registra estimaciones, resuelve resultados y comprueba calidad probabilística.",btn("Exportar predicciones","export","",'data-kind="predictions"'))+
 '<div class="kpi-grid">'+kpi("Muestras resueltas",fmt(m?.samples||0),"Sobre "+preds.length+" registros","▦")+kpi("Brier score",m?Number(m.brier_score).toFixed(3):"—","Menor es mejor · 0 a 1","◎")+kpi("Log loss",m?Number(m.log_loss).toFixed(3):"—","Menor es mejor","∑")+kpi("Precisión al 50%",m?pct(m.accuracy):"—","Clasificación binaria","◉")+'</div>'+
 '<div class="grid equal">'+panel("Registrar predicción","Probabilidad binaria: resultado ocurre (1) o no ocurre (0).",'<form data-form="prediction">'+field("predictionLabel","Descripción del desenlace","","text","required maxlength=150 placeholder=\"Ej. Local gana\"")+'<div style="height:10px"></div>'+select("predictionEvent","Vincular encuentro",opts,"")+'<div style="height:10px"></div><div class="form-grid">'+select("predictionModel","Modelo",[["Poisson","Poisson"],["Elo","Elo"],["Normal","Normal"],["Manual","Estimación manual"],["Otro","Otro"]],"Manual")+field("predictionProb","Probabilidad (%)",60,"number","required min=0 max=100 step=.01")+'</div><button class="btn primary">Registrar estimación</button></form><p class="note">Para un evento vinculado, solo se admiten registros previos al inicio. Los registros manuales no verifican cronología.</p>')+
 panel("Calibración por intervalos","Probabilidad media frente a frecuencia observada.",m?m.calibration.map(b=>'<div style="margin-bottom:10px"><div class="source-line" style="padding:4px 0;border:0"><strong>'+esc(b.range)+'</strong><span class="muted">n='+b.n+'</span></div><div class="chart-row" style="grid-template-columns:75px 1fr 38px"><span>Predicho</span><div class="bar-bg"><div class="bar-fill" style="width:'+b.predicted*100+'%"></div></div><b>'+pct(b.predicted)+'</b></div><div class="chart-row" style="grid-template-columns:75px 1fr 38px;margin-top:6px"><span>Observado</span><div class="bar-bg"><div class="bar-fill" style="width:'+b.observed*100+'%;background:#66c99e"></div></div><b>'+pct(b.observed)+'</b></div></div>').join("")+'<p class="note">Muestras pequeñas producen estimaciones inestables.</p>':empty("Sin predicciones resueltas","Registra y resuelve estimaciones para medir calibración."))+'</div>'+
 panel("Historial de estimaciones","Resuelve cada predicción con el resultado observado; no se permite cambiar una resolución.",preds.length?table(["Desenlace","Modelo","Probabilidad","Registro","Resultado",""],preds.slice(0,500).map(x=>['<div class="table-main">'+esc(x.label)+'<small>'+esc(x.event_id?"Evento #"+x.event_id:"Registro sin vínculo")+'</small></div>',esc(x.model),pct(x.probability),esc(date(x.created_at)),x.outcome==null?tag("Pendiente","gold"):tag(x.outcome===1?"Ocurrió":"No ocurrió",x.outcome===1?"green":""),x.outcome==null?btn("Ocurrió","resolve","small",'data-id="'+x.id+'" data-outcome="1"')+" "+btn("No ocurrió","resolve","small",'data-id="'+x.id+'" data-outcome="0"'):"—"])):empty("Historial vacío","Registra una estimación para comenzar."))+
 panel("Validación de lote","Pega valores probabilidad en 0–1 y resultado binario, separados por coma o punto y coma.",'<form data-form="batch"><div class="field"><label for="batchRows">Una predicción por línea (sin encabezado)</label><textarea id="batchRows" required placeholder="0.65,1&#10;0.30,0&#10;0.80,1"></textarea></div><button class="btn" style="margin-top:10px">Evaluar lote</button></form><div id="batchResult" class="result-box"></div><p class="note">Evalúa predicciones históricas que ya tengas. No guarda ni entrena modelos. Para backtesting válido, utiliza predicciones fuera de muestra y anteriores al evento.</p>');
}
const providerLinks={"API-Football":"https://www.api-football.com/","The Odds API":"https://the-odds-api.com/"};
const oddsKeys=[["soccer_epl","Fútbol · Premier League"],["soccer_spain_la_liga","Fútbol · LaLiga"],["soccer_uefa_champs_league","Fútbol · Champions League"],["basketball_nba","NBA"],["americanfootball_nfl","NFL"],["icehockey_nhl","NHL"],["baseball_mlb","MLB"]];
function dataPage(){
 const c=state.connections||{},prov=c.providers||[];
 return heading("Datos y conexiones","Gestiona proveedores, sincronización, importación y exportaciones.",btn("Actualizar estado","refresh","primary"))+
 panel("Proveedores de información","Configurado indica que la clave está presente o que no es necesaria; no confirma conectividad.",'<div class="provider-grid">'+prov.map(p=>'<div class="provider"><div class="actions" style="justify-content:space-between"><strong>'+esc(p.name)+'</strong>'+tag(p.requires_key?(p.configured?"Clave presente":"Clave pendiente"):"Sin clave",p.configured?"green":"gold")+'</div><p>'+esc(p.type)+'</p>'+(providerLinks[p.name]?'<a href="'+providerLinks[p.name]+'" target="_blank" rel="noopener noreferrer">Portal del proveedor ↗</a>':'')+'</div>').join("")+'</div><p class="note">La cobertura, disponibilidad y límites dependen de cada proveedor. No se crean cuotas ni estadísticas reales cuando falta la fuente.</p>')+
 (state.mode==="demo"?panel("Sincronización real","Cambia de entorno para evitar mezclar información ficticia y real.",empty("Estás utilizando la base de demostración","Usa Datos reales para conectar proveedores y guardar información.")+ '<div class="actions" style="margin-top:12px"><button class="btn primary" data-mode="real">Cambiar a datos reales</button></div>'):'<div class="grid equal">'+panel("Importar calendario y resultados","Consulta un día concreto. No requiere The Odds API.",'<form data-form="sync"><div class="form-grid">'+select("syncSport","Deporte",Object.entries(sports).filter(([k])=>k!=="all").map(([k,[n]])=>[k,n]),state.sport==="all"?"nba":state.sport)+field("syncDate","Fecha",localDay(),"date","required")+'</div>'+select("tour","Circuito (solo tenis)",[["","ATP + WTA"],["atp","ATP"],["wta","WTA"]],"")+'<div class="actions" style="margin-top:12px"><button class="btn primary">Sincronizar eventos</button></div></form><div id="syncResult" class="result-box"></div><p class="note">Fútbol requiere API_FOOTBALL_KEY. Las demás fuentes pueden cambiar, estar caídas o no tener eventos ese día.</p>')+
 panel("Sincronizar cuotas","The Odds API · mercado de cuota decimal.",'<form data-form="syncOdds">'+select("oddsSport","Liga del proveedor",oddsKeys,oddsKeys[0][0])+'<div class="form-grid" style="margin-top:12px">'+select("regions","Región",[["us","Estados Unidos"],["eu","Europa"],["uk","Reino Unido"],["au","Australia"]],"us")+select("markets","Mercado",[["h2h","Ganador / 1X2"],["spreads","Hándicap"],["totals","Totales"]],"h2h")+'</div><div class="actions"><button class="btn primary">Sincronizar cuotas</button>'+btn("Consultar ligas disponibles","get-odds-sports","")+'</div></form><div id="oddsSyncResult" class="result-box"></div><p class="note">Cada sincronización guarda una captura, no una transmisión en directo. No se unen automáticamente eventos de proveedores distintos.</p>')+'</div>')+
 '<div class="grid equal">'+panel("Importar histórico CSV","Agrega encuentros históricos propios a la base activa.",'<form data-form="csv"><div class="field"><label for="csvFile">Archivo CSV (UTF-8)</label><input id="csvFile" type="file" accept=".csv,text/csv" required></div><div class="actions" style="margin-top:12px"><button class="btn primary">Importar CSV</button>'+btn("Descargar plantilla","template","")+'</div></form><div id="csvResult" class="result-box"></div><p class="note">La plantilla incluye columnas, ejemplos ficticios y el formato requerido. Elimina los ejemplos o úsalos solo en demo.</p>')+
 panel("Almacenamiento y exportación","Base activa: "+(state.mode==="demo"?"SQLite de demostración":c.database||"Base real"),'<div class="source-line"><div><strong>Datos y resultados</strong><small>Archivo CSV con fuente y marcadores</small></div>'+btn("Exportar","export","small",'data-kind="events"')+'</div><div class="source-line"><div><strong>Histórico de cuotas</strong><small>Capturas almacenadas por selección</small></div>'+btn("Exportar","export","small",'data-kind="odds"')+'</div><div class="source-line"><div><strong>Registro cuantitativo</strong><small>Predicciones, tiempos y resultados</small></div>'+btn("Exportar","export","small",'data-kind="predictions"')+'</div><p class="note">Acceso por contraseña: '+(c.access_protected?"activado":"no activado · configura APP_PASSWORD si publicas el sistema")+'.</p>')+'</div>'+
 panel("Configurar claves de API","No pegues claves en el navegador ni las compartas.",'<ol class="note"><li>Abre CONFIGURAR.bat en la carpeta del proyecto (o el archivo .env con el Bloc de notas).</li><li>Completa API_FOOTBALL_KEY y/o THE_ODDS_API_KEY con tus claves privadas.</li><li>Guarda el archivo, cierra el servidor y vuelve a ejecutar INICIAR.bat.</li></ol><p class="note">No necesitas claves para explorar la demo, importar CSV, registrar datos ni calcular modelos. Nunca publiques .env en GitHub.</p>');
}
async function renderPage(){
 const token=++renderPage.token;
 renderChrome();
 const c=byId("content");c.innerHTML='<div class="loading">Cargando '+esc(titles[state.page])+'…</div>';
 try{
  if(!state.overview)await loadOverview();
  if(token!==renderPage.token)return;
  if(["match","markets"].includes(state.page)){
   state.detail=state.eventId?await api("/analytics/event/"+state.eventId):null;
  }else if(state.page==="validation")state.predictions=await api("/analytics/predictions");
  else if(state.page==="data")state.connections=await api("/analytics/connections");
  if(token!==renderPage.token)return;
  if(window.v4Pages?.[state.page]){const html=await window.v4Pages[state.page]();if(token===renderPage.token)c.innerHTML=html;return;}
  c.innerHTML=({overview,events:eventsPage,match:matchPage,teams:teamsPage,markets:marketsPage,models:modelsPage,validation:validationPage,data:dataPage}[state.page])();
  if(state.page==="markets")requestAnimationFrame(drawOdds);
 }catch(e){if(token===renderPage.token)c.innerHTML='<div class="alert">'+esc(e.message)+'</div>'+btn("Reintentar","refresh","primary")}
}
renderPage.token=0;
function navigate(page){if(!pageAllowed(page)){membershipNotice();return}if(!titles[page]||(publicViewer&&["data","admin","automation","validation","qualityReview","operations"].includes(page)))return;state.page=page;$("#sidebar").classList.remove("open");$("#mobileMenu").setAttribute("aria-expanded","false");renderPage();window.scrollTo({top:0,behavior:"instant"})}
async function refresh(){state.overview=null;await renderPage();notify("Datos actualizados.")}
function saveBlob(blob,filename){let url=URL.createObjectURL(blob),a=document.createElement("a");a.href=url;a.download=filename;a.click();setTimeout(()=>URL.revokeObjectURL(url),2000)}
function formValue(form,name){return form.elements[name]?.value??""}
function result(id,html){const el=byId(id);if(el)el.innerHTML=html}
function showMetrics(m){return '<div class="result-values">'+mini("Muestras",m.samples)+mini("Brier",m.brier_score.toFixed(3))+mini("Log loss",m.log_loss.toFixed(3))+mini("Precisión",pct(m.accuracy))+'</div><p class="note">'+esc(m.warning)+'</p>'}
async function handleForm(form){
 let kind=form.dataset.form,v=n=>formValue(form,n),n=k=>Number(v(k)),button=form.querySelector('button:not([type="button"])');
 if(button)button.disabled=true;
 try{
  if(kind==="event"){let d=await api("/events",{sport:v("sport"),league:v("league"),home_team:v("home_team"),away_team:v("away_team"),start_time:new Date(v("start")).toISOString()});state.overview=null;state.eventId=d.id;await renderPage();notify("Encuentro guardado.")}
  else if(kind==="result"){await api("/analytics/event/"+state.eventId+"/result",{home_score:n("home_score"),away_score:n("away_score")});state.overview=null;await renderPage();notify("Resultado final guardado.")}
  else if(kind==="market"){let r=await api("/analytics/market",{probability:n("probability")/100,odds:n("decimal_odds")});result("marketResult",'<div class="result-values">'+mini("Prob. implícita",pct(r.implied_probability))+mini("Diferencia (p.p.)",(r.edge*100).toFixed(2))+mini("Valor esperado",pct(r.expected_value),r.expected_value>=0?"positive":"negative")+mini("Cuota teórica",fmt(r.fair_odds))+'</div>')}
  else if(kind==="margin"){let odds=v("marginOdds").trim().split(/[\s;]+/).map(s=>Number(s.replace(",","."))),r=await api("/analytics/margin",{odds});result("marginResult",'<div class="result-values">'+mini("Margen",pct(r.overround))+'</div>'+table(["Resultado","Implícita","Sin margen"],r.implied.map((p,i)=>[String(i+1),pct(p),pct(r.normalized[i])])) )}
  else if(kind==="odds"){let market=v("oddsMarket"),point=v("point");if(["spreads","totals"].includes(market)&&point==="")throw Error("Introduce la línea para hándicap o totales.");await api("/odds",{event_id:state.eventId,bookmaker:v("book"),market,selection:v("selection"),decimal_odds:n("price"),point:point===""?null:Number(point)});state.overview=null;await renderPage();notify("Captura guardada.")}
  else if(kind==="model"){let body=state.model==="margin"?{mean:n("mean"),sd:n("sd"),threshold:n("threshold")}:{home:n("modelHome"),away:n("modelAway"),advantage:n("advantage")},d=await api("/analytics/model/"+state.model,body);renderModel(d)}
  else if(kind==="prediction"){await api("/analytics/predictions",{event_id:v("predictionEvent")||null,label:v("predictionLabel"),model:v("predictionModel"),probability:n("predictionProb")/100});state.overview=null;await renderPage();notify("Predicción registrada.")}
  else if(kind==="batch"){let lines=byId("batchRows").value.trim().split(/\r?\n/).filter(s=>s.trim());let predictions=lines.map(s=>{let t=s.trim().split(/[,;\s]+/);if(t.length!==2)throw Error("Cada línea necesita probabilidad y resultado.");return {probability:Number(t[0]),outcome:Number(t[1])}});result("batchResult",showMetrics(await api("/analytics/calibration",{predictions})))}
  else if(kind==="sync"){result("syncResult","Consultando proveedor…");let q=new URLSearchParams({date:v("syncDate")});if(v("syncSport")==="tennis"&&v("tour"))q.set("tour",v("tour"));let d=await api("/providers/"+v("syncSport")+"/events/sync?"+q,{});await loadOverview();result("syncResult",'<b>Sincronización completada</b><p>'+esc(d.received)+" recibidos · "+esc(d.inserted)+" nuevos · "+esc(d.already_existing_updated)+" actualizados.</p>");notify("Calendario sincronizado.")}
  else if(kind==="syncOdds"){result("oddsSyncResult","Consultando proveedor…");let q=new URLSearchParams({regions:v("regions"),markets:v("markets")}),d=await api("/providers/odds/"+encodeURIComponent(v("oddsSport"))+"/sync?"+q,{});await loadOverview();result("oddsSyncResult",'<b>Sincronización completada</b><p>'+esc(d.events_processed)+" eventos procesados · "+esc(d.odds_snapshots_saved)+" capturas nuevas.</p>");notify("Cuotas sincronizadas.")}
  else if(kind==="footballStandings"){let q=new URLSearchParams({league:v("leagueId"),season:v("season")});result("standingsResult","Consultando…");let d=await api("/providers/football/standings?"+q);let groups=(d.standings||[]).flatMap(x=>x.league?.standings||[]);result("standingsResult",groups.length?groups.map(g=>table(["Pos","Equipo","PJ","G","E","P","DG","Pts"],g.map(x=>[esc(x.rank),teamText(x.team?.name||"—","football",x.team?.logo),esc(x.all?.played),esc(x.all?.win),esc(x.all?.draw),esc(x.all?.lose),esc(x.goalsDiff),esc(x.points)]))).join(""):empty("Sin tabla","El proveedor no devolvió clasificación para esos filtros."))}
  else if(kind==="footballTeam"){let q=new URLSearchParams({league:v("teamLeague"),season:v("teamSeason"),team:v("teamId")});result("teamStatsResult","Consultando…");let d=await api("/providers/football/team-statistics?"+q);let x=d.statistics;result("teamStatsResult",x&&x.team?'<div class="result-values">'+mini("PJ",fmt(x.fixtures?.played?.total))+mini("Victorias",fmt(x.fixtures?.wins?.total))+mini("Goles a favor",fmt(x.goals?.for?.total?.total))+mini("Goles en contra",fmt(x.goals?.against?.total?.total))+'</div><details><summary>Datos de origen</summary><pre>'+esc(JSON.stringify(x,null,2))+'</pre></details>':'<pre>'+esc(JSON.stringify(x,null,2))+'</pre>')}
  else if(kind==="csv"){let file=byId("csvFile").files[0];if(!file||file.size>1e6)throw Error("Selecciona un CSV de hasta 1 MB.");let d=await api("/analytics/import/events",{csv:await file.text()});await loadOverview();result("csvResult",'<b>Importación completada</b><p>'+esc(d.processed)+" filas procesadas · "+esc(d.inserted)+" nuevas · "+esc(d.updated)+" actualizadas.</p>");notify("CSV importado.")}
 }catch(e){notify(e.message,true);const outputs={sync:"syncResult",syncOdds:"oddsSyncResult",csv:"csvResult",footballStandings:"standingsResult",footballTeam:"teamStatsResult"};if(outputs[kind])result(outputs[kind],'<div class="alert">'+esc(e.message)+'</div>')}
 finally{if(button)button.disabled=false}
}
document.addEventListener("submit",e=>{const form=e.target.closest("[data-form]");if(form){e.preventDefault();handleForm(form)}});
document.addEventListener("input",e=>{if(e.target.id==="eventSearch"){state.search=e.target.value;result("eventList",eventTable(filteredEvents()))}});
document.addEventListener("change",e=>{const el=e.target;
 if(el.id==="eventStatus"){state.filter=el.value;result("eventList",eventTable(filteredEvents()))}
 if(el.id==="eventSelect"){state.eventId=Number(el.value);state.oddsFilter="";renderPage()}
 if(el.id==="leagueFilter"){state.leagueFilter=el.value;state.teamFilter="";renderPage()}
 if(el.id==="teamFilter"){state.teamFilter=el.value;result("teamDetail",teamDetail(leagueEvents()))}
 if(el.id==="modelType"){state.model=el.value;renderPage()}
 if(el.id==="marketFilter"){state.oddsFilter=el.value;result("comparison",marketComparison(state.detail));drawOdds()}
 if(el.id==="seriesFilter"){state.seriesSelection=el.value;drawOdds()}
});
document.addEventListener("click",async e=>{
 const b=e.target.closest("button");if(!b)return;
 if(b.id==="mobileMenu"){const open=$("#sidebar").classList.toggle("open");b.setAttribute("aria-expanded",String(open));return}
 if(b.dataset.page){navigate(b.dataset.page);return}
 if(b.dataset.mode){if(publicViewer&&!realAllowed&&b.dataset.mode==="real")return;if(state.mode!==b.dataset.mode){state.mode=b.dataset.mode;try{localStorage.setItem("golden-mode",state.mode)}catch{}state.overview=null;state.eventId=null;state.detail=null;state.oddsFilter="";renderPage()}return}
 if(b.dataset.sport){state.sport=b.dataset.sport;state.leagueFilter="";state.teamFilter="";state.eventId=currentEvents().find(x=>!x.is_final)?.id||currentEvents()[0]?.id||null;state.oddsFilter="";renderPage();return}
 const a=b.dataset.action;if(!a)return;
 if(a.startsWith("go-")){navigate(a.slice(3));return}
 if(a==="open-event"||a==="open-market"){state.eventId=Number(b.dataset.id);state.oddsFilter="";navigate(a==="open-event"?"match":"markets");return}
 if(a==="refresh"){await refresh();return}
 b.disabled=true;
 try{
  if(a==="export"){const r=await api("/analytics/export/"+b.dataset.kind,undefined,{raw:true});saveBlob(await r.blob(),"golden-"+state.mode+"-"+b.dataset.kind+".csv");notify("CSV preparado.")}
  if(a==="template"){saveBlob(new Blob(["\ufeffexternal_id,sport,league,home_team,away_team,start_time,status,home_score,away_score\nexample-001,football,Liga Ficticia,Equipo Alfa,Equipo Beta,2026-01-01T18:00:00Z,finished,2,1\n"],{type:"text/csv"}),"plantilla-eventos.csv")}
  if(a==="resolve"){if(!confirm("¿Confirmas el resultado observado? No podrás cambiar esta resolución."))return;await api("/analytics/predictions/"+b.dataset.id+"/resolve",{outcome:Number(b.dataset.outcome)});await renderPage();notify("Resultado de predicción registrado.")}
  if(a==="provider-stats"){const ev=state.detail.event,q=ev.source==="espn_football"?"?"+new URLSearchParams({provider:"espn",league:ev.league}):ev.sport==="tennis"&&ev.source.endsWith("_wta")?"?tour=wta":"";result("providerResult","Consultando…");let d=await api("/providers/"+ev.sport+"/events/"+encodeURIComponent(ev.external_id)+"/statistics"+q);let s=d.statistics;let pretty=Array.isArray(s)&&s.every(x=>x.statistics)?s.map(x=>'<h3>'+esc(x.team?.name||"Equipo")+'</h3>'+table(["Estadística","Valor"],x.statistics.map(y=>[esc(y.type),esc(y.value??"—")]))).join(""):('<details open><summary>Datos originales del proveedor</summary><pre>'+esc(JSON.stringify(s,null,2))+'</pre></details>');result("providerResult",pretty||empty("Sin estadísticas","El proveedor no devolvió estadísticas."))}
  if(a==="player-stats"){const ev=state.detail.event;result("providerResult","Consultando registros…");let d=await api("/v8/player-stats?"+new URLSearchParams({event_id:ev.id}));result("providerResult",d.rows.length?table(["Jugador","Equipo","Métrica","Valor"],d.rows.map(r=>[esc(r.player),teamText(r.team||"—",r.sport,r.team_logo),esc(d.metrics[r.metric]||r.metric),fmt(r.value)]))+(d.limited?"<p>Primeras 150 observaciones. Más en Estadísticas de jugadores.</p>":""):empty("Sin datos registrados","Todavía no se han importado observaciones de este partido."))}

  if(a==="get-odds-sports"){result("oddsSyncResult","Consultando ligas…");let d=await api("/providers/odds/sports");let selectEl=byId("oddsSport");let items=(d.sports||[]).filter(x=>x.active!==false&&/^(soccer_|basketball_nba$|americanfootball_nfl$|tennis_|icehockey_nhl$|baseball_mlb$)/.test(x.key));selectEl.innerHTML=items.map(x=>'<option value="'+esc(x.key)+'">'+esc(x.title)+' · '+esc(x.description||x.group)+'</option>').join("");result("oddsSyncResult",esc(items.length)+" ligas disponibles para los deportes de la plataforma.");}
 }catch(e){notify(e.message,true);if(a==="provider-stats"||a==="player-stats")result("providerResult",'<div class="alert">'+esc(e.message)+'</div>');if(a==="get-odds-sports")result("oddsSyncResult",'<div class="alert">'+esc(e.message)+'</div>')}
 finally{b.disabled=false}
});
window.addEventListener("resize",()=>{if(state.page==="markets")drawOdds()});
function clock(){byId("clock").textContent=new Date().toLocaleString("es-CO",{dateStyle:"medium",timeStyle:"short"})}
async function init(){if(publicViewer&&launchSports!=="all"){for(const key of Object.keys(sports)){if(key!=="all"&&!launchSports.split(",").includes(key))delete sports[key]}}if(publicViewer){document.querySelectorAll("#nav [data-page]").forEach(b=>{const page=b.dataset.page;if(!pageAllowed(page)){b.classList.add("plan-locked");b.title="Requiere "+(pageMin[page]===2?"Premium":"Estándar");const small=document.createElement("small");small.textContent=pageMin[page]===2?"Premium":"Estándar";small.className="plan-lock-label";b.append(small)}})}clock();setInterval(clock,60000);try{const h=await api("/health"),c=await api("/analytics/connections");byId("apiStatus").textContent=h.status==="ok"?"API operativa":"API no disponible";byId("dbStatus").textContent=c.database+" · conexión local"}catch{byId("apiStatus").textContent="API no disponible";byId("apiDot").classList.add("off")}renderPage()}
window.addEventListener("DOMContentLoaded",init);
