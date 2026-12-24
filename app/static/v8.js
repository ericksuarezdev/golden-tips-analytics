"use strict";
Object.assign(titles,{standings:"Clasificaciones locales",walkforward:"Validación temporal",qualityReview:"Calidad y conciliación"});
const V8={choices:[],choice:null,from:null,to:null};
const v8Date=d=>[d.getFullYear(),String(d.getMonth()+1).padStart(2,"0"),String(d.getDate()).padStart(2,"0")].join("-");
function v8Range(){
 if(!V8.to){const today=new Date();V8.to=v8Date(today);today.setFullYear(today.getFullYear()-1);V8.from=v8Date(today)}
}
function v8key(o){return JSON.stringify([o.sport,o.league,o.source])}
async function v8Standings(){
 v8Range();const response=await api("/v8/standings/options?sport="+encodeURIComponent(state.sport));V8.choices=response.options;
 if(!V8.choices.some(o=>v8key(o)===V8.choice))V8.choice=V8.choices.length?v8key(V8.choices[0]):null;
 if(!V8.choice)return heading("Clasificaciones locales","Rendimiento de los encuentros registrados.")+panel("Sin competiciones disponibles","",empty("Sin registros","Elige otro deporte o sincroniza resultados verificados."));
 const form='<form data-v8form="standings"><div class="form-grid">'+select("competition","Competición y fuente",V8.choices.map(o=>[v8key(o),sportName(o.sport)+" · "+o.league+" · "+source(o.source)]),V8.choice)+field("from","Desde (Colombia)",V8.from,"date","required") +field("to","Hasta (Colombia)",V8.to,"date","required")+'</div><button class="btn primary">Calcular clasificación</button></form>';
 const result=await v8StandingsData();
 return heading("Clasificaciones locales","Resultados finalizados de una sola competición y fuente. No son posiciones oficiales.")+
 panel("Selección del intervalo","Elige una fuente concreta para evitar mezclar resultados de proveedores.",form)+
 '<div id="v8StandingsResult">'+result+'</div>'+(response.limited?'<p class="note">Se muestran hasta 300 competiciones con registros; filtra por deporte.</p>':"");
}
async function v8StandingsData(){
 const [sport,league,src]=JSON.parse(V8.choice);
 const d=await api("/v8/standings?"+new URLSearchParams({sport,league,source:src,from:V8.from,to:V8.to}));
 const football=sport==="football";
 return '<div class="kpi-grid">'+kpi("Encuentros utilizados",fmt(d.used),"Finalizados con marcador","◷")+kpi("Participantes",fmt(d.rows.length),"Equipos o jugadores","◎")+kpi("Conflictos excluidos",fmt(d.conflicts),"Marcadores divergentes","!")+'</div>'+
 panel(league,"Fuente: "+source(src)+" · "+d.from_date+" a "+d.to_date,d.rows.length?table(["Participante","PJ","V","E","D","A favor","En contra","Dif.",football?"Puntos":"% victorias"],d.rows.map(r=>[teamText(r.team,sport),fmt(r.games),fmt(r.wins),fmt(r.draws),fmt(r.losses),fmt(r.scored),fmt(r.allowed),fmt(r.difference),football?fmt(r.points):pct(r.win_rate)])):empty("Sin resultados válidos","Prueba otra fuente o intervalo."))+'<div class="radar-warning">'+esc(d.warning)+'</div>';
}
async function v8Walkforward(){
 const d=await api("/v8/walkforward?sport="+encodeURIComponent(state.sport));
 const cols=[["invalid_or_not_final","No finalizado / inválido"],["unknown_result_availability","Sin fecha fiable de disponibilidad"],["duplicate_rows","Filas duplicadas"],["conflicting_duplicates","Duplicados contradictorios"]];
 return heading("Validación temporal estricta","Cada evaluación usa únicamente resultados registrados antes de su hora de inicio.")+
 '<div class="kpi-grid">'+kpi("Resultados elegibles",fmt(d.events),"Con fecha de disponibilidad","◷")+kpi("Evaluaciones",fmt(d.sports.reduce((s,r)=>s+r.samples,0)),"Prueba secuencial","∑")+kpi("Deportes evaluados",fmt(d.sports.filter(r=>r.status==="evaluated").length),"Al menos 20 evaluaciones","◎")+'</div>'+
 '<div class="radar-warning">'+esc(d.method)+(d.limited?" · Consulta limitada a 30.000 registros recientes.":"")+'</div>'+
 panel("Comparación con referencia","Objetivo binario: gana local / no gana local. Menor Brier y Log Loss es mejor.",d.sports.length?table(["Deporte","Muestras válidas","Prueba","Brier","Brier ref.","Log loss","Log loss ref.","Estado"],d.sports.map(r=>[esc(sportName(r.sport)),fmt(r.eligible),fmt(r.samples),fmt(r.brier),fmt(r.baseline_brier),fmt(r.log_loss),fmt(r.baseline_log_loss),tag(r.status==="evaluated"?"Evaluado":"Insuficiente",r.status==="evaluated"?"green":"gold")])):empty("Sin datos compatibles","Importa histórico y conserva la fecha real de captura de cada resultado."))+
 panel("Calibración de probabilidades","Compara pronóstico medio vs frecuencia observada por intervalo.",d.sports.some(r=>r.status==="evaluated")?d.sports.filter(r=>r.status==="evaluated").map(r=>'<h3>'+esc(sportName(r.sport))+'</h3>'+table(["Intervalo","Muestra","Prob. media","Frecuencia"],r.calibration.map(b=>[pct(b.low)+"–"+pct(b.high),fmt(b.n),pct(b.predicted),pct(b.observed)]))).join(""):empty("Sin evaluación suficiente","No se presentan cifras de calibración sin muestra mínima."))+
 panel("Exclusiones y datos no utilizables","No se simulan resultados ausentes.",table(["Motivo","Filas"],cols.map(([k,name])=>[esc(name),fmt(d.excluded[k]||0)])));
}
const v8Issues={invalid_date:"Fecha ausente o inválida",unknown_status:"Estado desconocido",final_missing_score:"Finalizado sin marcador válido",invalid_score:"Marcador inválido",past_scheduled:"Programado en el pasado (+6 h)",stale_live:"En juego sin captura reciente",missing_update:"Fecha de actualización ausente"};
function v8Source(e){return '<b>'+esc(source(e.source))+'</b><small class="muted"> · #'+esc(e.id)+'</small><br>'+esc(e.home_team+" vs "+e.away_team)+'<br><small class="muted">'+esc(date(e.start_time))+' · '+esc(e.league)+'</small>'}
async function v8Quality(){
 const [q,r]=await Promise.all([api("/v8/quality?sport="+encodeURIComponent(state.sport)),api("/v8/reconciliation?sport="+encodeURIComponent(state.sport))]);
 return heading("Calidad y conciliación","Diagnóstico y revisión de fuentes sin gastar créditos externos.")+
 '<div class="kpi-grid">'+kpi("Registros revisados",fmt(q.scanned),"Base "+(state.mode==="demo"?"demo":"real"),"▦")+kpi("Vínculos revisados",fmt(q.linked),"Sin borrar registros ni cuotas","◎")+kpi("Candidatos visibles",fmt(r.candidates.length),"No vinculados automáticamente","↔")+'</div>'+
 (q.limited||r.limited?'<div class="radar-warning">Consulta acotada. Filtra por deporte; la lista no implica cobertura total.</div>':"")+
 panel("Anomalías detectadas","Una fila puede presentar varios problemas; no se corrige automáticamente.",table(["Problema","Registros"],Object.entries(v8Issues).map(([k,n])=>[esc(n),fmt(q.counts[k]||0)]))+
 '<p class="note">Cuotas con precio inválido almacenado: '+fmt(q.invalid_odds)+'. Valores detectados dentro de los límites indicados.</p>')+
 panel("Ejemplos de registros afectados","Hasta 12 por categoría",Object.entries(q.examples).length?Object.entries(q.examples).map(([k,items])=>'<h3>'+esc(v8Issues[k]||k)+'</h3>'+table(["Partido","Fuente","ID"],items.map(e=>[esc(e.home+" vs "+e.away),esc(source(e.source)),fmt(e.id)]))).join(""):empty("No se detectaron anomalías","Comprueba igualmente los datos con su fuente original."))+
 panel("Encuentros posiblemente equivalentes","Mismo deporte, competición y participantes; diferencia de horario máxima de 15 min. Verifica el encuentro en ambas fuentes antes de confirmar.",r.candidates.length?table(["Registro A (principal)","Registro B (secundario)","Diferencia","Confirmación manual"],r.candidates.map(p=>[v8Source(p.left),v8Source(p.right),fmt(p.minutes)+" min",'<form data-v8form="link"><input type="hidden" name="primary_id" value="'+p.left.id+'"><input type="hidden" name="secondary_id" value="'+p.right.id+'"><label class="field"><span>Nota de verificación</span><input name="note" maxlength="250" required placeholder="Cómo verificaste ambos partidos"></label><button class="btn small primary">Vincular</button></form>'])):empty("Sin candidatos automáticos","No hay coincidencias estrictas en los registros inspeccionados. No se infieren alias."))+
 panel("Vínculos confirmados","Reversibles; no se fusionan marcadores ni cuotas y se conservan los IDs.",r.links.length?table(["Principal","Secundario","Revisión","Nota",""],r.links.map(x=>[fmt(x.primary_id),fmt(x.secondary_id),esc(date(x.reviewed_at)),esc(x.note),'<button class="btn small" data-v8unlink="'+x.secondary_id+'">Desvincular</button>'])):empty("Sin vínculos","Cuando confirmes un candidato, aparecerá aquí."));
}
Object.assign(window.v4Pages,{standings:v8Standings,walkforward:v8Walkforward,qualityReview:v8Quality});
document.addEventListener("submit",async e=>{
 const form=e.target.closest("form[data-v8form]");if(!form)return;e.preventDefault();
 const btn=form.querySelector("button");btn.disabled=true;
 try{
  if(form.dataset.v8form==="standings"){
   V8.choice=formValue(form,"competition");V8.from=formValue(form,"from");V8.to=formValue(form,"to");
   result("v8StandingsResult",await v8StandingsData());
  }else if(form.dataset.v8form==="link"){
   await api("/v8/reconciliation/link",{primary_id:Number(formValue(form,"primary_id")),secondary_id:Number(formValue(form,"secondary_id")),note:formValue(form,"note")});
   notify("Vínculo de fuentes guardado.");await renderPage();
  }
 }catch(err){notify(err.message,true)}finally{btn.disabled=false}
});
document.addEventListener("click",async e=>{
 const b=e.target.closest("[data-v8unlink]");if(!b)return;
 if(!confirm("¿Desvincular ambos registros? No se borrará ningún encuentro ni cuota."))return;
 b.disabled=true;try{await api("/v8/reconciliation/unlink",{secondary_id:Number(b.dataset.v8unlink)});notify("Vínculo eliminado.");await renderPage()}catch(err){notify(err.message,true)}finally{b.disabled=false}
});

Object.assign(titles,{operations:"Estado de conexiones",playerStats:"Estadísticas de jugadores",teamCatalog:"Escudos y participantes"});
const observedFilters={q:"",metric:"",page:1};
const catalogFilters={q:"",page:1};
async function v81Operations(){
 const d=await api("/v8/operations");
 const statusName={ok:"Respondió",error:"Error",running:"En ejecución",pending:"Sin verificar",unconfigured:"Sin configurar"};
 const total=d.coverage.reduce((n,r)=>n+r.events,0);
 const logs=d.coverage.reduce((n,r)=>n+r.player_rows,0);
 return heading("Estado de conexiones","Monitor privado de la base REAL. No realiza solicitudes a proveedores.")+
 '<div class="kpi-grid">'+kpi("Base de datos",esc(d.database==="postgresql"?"PostgreSQL":"SQLite"),d.hosting_render&&d.database==="sqlite"?"Almacenamiento temporal en Render":"Motor conectado","⛁")+kpi("Registros deportivos",fmt(total),"No son partidos únicos","◷")+kpi("Estadísticas registradas",fmt(logs),"Observaciones individuales","▥")+kpi("Sincronización",d.auto_sync?"Activada":"Desactivada","Solo mientras el servidor despierto","↻")+'</div>'+
 panel("Proveedores","Estado de la última consulta registrada; no es garantía de cobertura ni de servicio actual.",table(["Proveedor","Configuración","Consulta","Última comprobación"],d.providers.map(p=>[esc(p.name),tag(p.configured?"Lista":"Pendiente",p.configured?"green":"gold"),tag(statusName[p.status]||p.status,p.status==="ok"?"green":p.status==="error"?"red":"gold"),esc(p.checked_at?date(p.checked_at):"Sin registro")])) )+
 panel("Cobertura almacenada","Filas por deporte, que pueden duplicar eventos entre fuentes.",table(["Deporte","Registros","Con marcador","Cuotas capturadas","Stats de jugadores","Nombres de jugadores","Imágenes","Últ. actualización","Fuentes"],d.coverage.map(r=>[esc(sportName(r.sport)),fmt(r.events),fmt(r.scored),fmt(r.odds),fmt(r.player_rows),fmt(r.player_names),fmt(r.logo_assets),esc(r.last_update?date(r.last_update):"—"),esc(r.sources.map(s=>source(s.source)+" ("+s.records+")").join(" · ")||"—")])) )+
 panel("Presupuesto de consultas","Consumo reservado por la aplicación. No equivale al saldo del proveedor.",table(["Periodo UTC","Reservado","Límite local","Restante local"],d.quotas.map(q=>[esc(q.label),fmt(q.used),fmt(q.cap),fmt(Math.max(0,q.cap-q.used))])))+
 panel("Tareas y copia","Última copia interna: "+(d.last_backup?date(d.last_backup):"sin registro")+". Es una copia en la misma base, no un respaldo externo.",d.jobs.length?table(["Tarea","Estado","Última ejecución"],d.jobs.map(j=>[esc(j.name),tag(statusName[j.status]||j.status,j.status==="ok"?"green":j.status==="error"?"red":"gold"),esc(j.last_at?date(j.last_at):"—")])):empty("Sin ejecuciones","Activa el sincronizador y espera la primera comprobación."))+
 '<div class="radar-warning">'+esc(d.warning)+'</div>';
}
async function v81Players(){
 const d=await api("/v8/player-stats?"+new URLSearchParams({sport:state.sport,q:observedFilters.q,metric:observedFilters.metric,page:observedFilters.page}));
 const form='<form data-observed-stats><div class="form-grid">'+field("q","Buscar jugador",observedFilters.q,"text",'maxlength="100"')+select("metric","Métrica",[["","Todas"],...Object.entries(d.metrics)],observedFilters.metric)+'</div><button class="btn primary">Filtrar</button></form>';
 return heading("Estadísticas de jugadores","Observaciones almacenadas por jugador, partido, métrica y fuente. No son proyecciones.")+
 panel("Buscar registros",d.mode==="demo"?"Modo demostración: datos de ejemplo.":"Modo real: datos registrados de proveedores o importaciones.",form)+
 panel("Últimos registros","Página "+d.page+" · hasta 150 observaciones por página.",d.rows.length?table(["Jugador","Deporte","Equipo","Rival","Métrica","Valor","Fecha","Fuente"],d.rows.map(r=>['<span class="v82-player">'+(r.headshot?'<img class="v82-player-photo" src="'+esc(r.headshot)+'" alt="" loading="lazy" referrerpolicy="no-referrer">':"")+esc(r.player)+'</span>',esc(sportName(r.sport)),teamText(r.team||"—",r.sport,r.team_logo),esc(r.opponent||"—"),esc(d.metrics[r.metric]||r.metric),fmt(r.value),esc(date(r.played_at)),esc(source(r.source))])):empty("Sin estadísticas disponibles","Espera la importación de partidos finalizados o cambia el filtro."))+v82Pager("players",d.page,d.limited);
}
Object.assign(window.v4Pages,{operations:v81Operations,playerStats:v81Players});
document.addEventListener("submit",e=>{
 const form=e.target.closest("form[data-observed-stats]");if(!form)return;
 e.preventDefault();observedFilters.q=formValue(form,"q");observedFilters.metric=formValue(form,"metric");observedFilters.page=1;renderPage();
});

function v82Pager(kind,page,more){
 return '<div class="v82-pager">'+(page>1?'<button class="btn" data-v82-page="'+kind+'" data-next="'+(page-1)+'">Anterior</button>':"")+(more?'<button class="btn" data-v82-page="'+kind+'" data-next="'+(page+1)+'">Siguiente</button>':"")+'</div>';
}
async function v82Catalog(){
 const d=await api("/v8/team-catalog?"+new URLSearchParams({sport:state.sport,q:catalogFilters.q,page:catalogFilters.page}));
 const filter='<form data-v82-catalog><div class="form-grid">'+field("q","Buscar equipo o participante",catalogFilters.q,"text",'maxlength="100"')+'</div><button class="btn primary">Buscar</button></form>';
 const leagues=[["col.1","Colombia Primera A"],["eng.1","Premier League"],["esp.1","La Liga"],["ita.1","Serie A"],["ger.1","Bundesliga"],["fra.1","Ligue 1"],["uefa.champions","Champions League"],["bra.1","Brasil Serie A"]];
 const sync=!publicViewer&&state.mode==="real"?panel("Calendario público de fútbol","Importa una fecha desde ESPN sin gastar cuota de API-Football.",'<form data-v82-sync><div class="form-grid">'+select("league","Liga",leagues,leagues[0][0])+field("date","Fecha",new Date().toISOString().slice(0,10),"date","required")+'</div><button class="btn primary">Sincronizar fecha</button></form>'):"";
 return heading("Escudos y participantes","Imágenes reales suministradas por los proveedores. Los nombres pueden repetirse entre fuentes.")+
 panel("Catálogo disponible",d.total+" imágenes de fuente registradas · selecciona deporte para filtrar.",filter)+
 (d.rows.length?'<div class="v82-logo-grid">'+d.rows.map(r=>'<article class="v82-logo-card"><img src="'+esc(r.logo_url)+'" alt="" loading="lazy" referrerpolicy="no-referrer"><strong>'+esc(r.name)+'</strong><small>'+esc(sportName(r.sport))+' · '+esc(source(r.source))+'</small></article>').join("")+'</div>':empty("Sin imágenes registradas","Todavía no hay imágenes para esta búsqueda."))+v82Pager("catalog",d.page,d.limited)+sync;
}
window.v4Pages.teamCatalog=v82Catalog;
document.addEventListener("click",e=>{
 const b=e.target.closest("[data-v82-page]");if(!b)return;
 const filters=b.dataset.v82Page==="players"?observedFilters:catalogFilters;filters.page=Number(b.dataset.next);renderPage();
});
document.addEventListener("submit",async e=>{
 const form=e.target.closest("form[data-v82-catalog],form[data-v82-sync]");if(!form)return;
 e.preventDefault();
 if(form.hasAttribute("data-v82-catalog")){catalogFilters.q=formValue(form,"q");catalogFilters.page=1;renderPage();return}
 const b=form.querySelector("button");b.disabled=true;
 try{const d=await api("/providers/football/events/sync?"+new URLSearchParams({provider:"espn",league:formValue(form,"league"),date:formValue(form,"date")}),{});notify("Consulta completada: "+d.received+" registros.");await renderPage()}catch(err){notify(err.message,true)}finally{b.disabled=false}
});
