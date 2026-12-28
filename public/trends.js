"use strict";
(() => {
 const $=id=>document.getElementById(id);
 const node=(parent,tag,text,cls)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined&&text!==null)n.textContent=text;parent.append(n);return n;};
 const fmt=n=>n===null||n===undefined||!Number.isFinite(n)?"—":n.toLocaleString("es-CO",{maximumFractionDigits:2});
 const pct=n=>n===null||n===undefined?"—":fmt(100*n)+"%";
 const date=s=>s.slice(0,10).split("-").reverse().join("/");
 const time=s=>new Date(s).toLocaleString("es-CO",{timeZone:"America/Bogota",day:"2-digit",month:"short",hour:"2-digit",minute:"2-digit"});
 const chosen=id=>$(id).selectedOptions[0]?.textContent||"";
 function captureCaption(data){
   const captured=data?.captured, run=data?.capture_run;
   let caption=captured?(run?" · Datos guardados: ":" · Captura ")+time(captured):"";
   if(!run)return caption;
   const labels={started:"Inicio registrado; resultado pendiente",complete:"Ciclo de captura completado",unchanged:"Sin cambio de revisión",partial:"Captura parcial",failed:"Último intento fallido","not-recorded":"Sin intento registrado",unavailable:"Estado de captura no verificable"};
   const label=labels[run.state]||labels.unavailable;
   caption+=" · "+label+(run.observed_at?" ("+time(run.observed_at)+")":"");
   return caption;
 }
 const modeNames={team:"Equipo",match:"Total del partido",against:"Rival",player:"Jugador"};
 let mode="team",windowSize="10",catalog=null,catToken=0,seriesToken=0,summaryText="",requestTimer,boardToken=0,lastBoardKey="";
 const get=async(path,params={})=>{
   const url="/signals/trends/"+path+"?"+new URLSearchParams(params);
   const response=await fetch(url,{cache:"no-store",credentials:"same-origin"});
   let data;try{data=await response.json()}catch{throw Error("No se pudo acceder al historial.")}
   if(!response.ok)throw Error(data.error||"Consulta no disponible");
   return data;
 };
 function fill(id,items,blank,selected){
   const el=$(id);el.replaceChildren();
   if(blank!==null)node(el,"option",blank).value="";
   for(const item of items){const opt=node(el,"option",item.label);opt.value=item.id;}
   if(selected!==undefined&&[...el.options].some(o=>o.value===selected))el.value=selected;
 }
 function pressed(id,value){$(id).querySelectorAll("button").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.value===value)));}
 function invalidate(text){
   seriesToken++;$("result").hidden=true;$("empty").hidden=false;$("empty").textContent=text;
   $("copy").disabled=true;summaryText="";$("subject").textContent=chosen("entity")||"Sin selección";$("subtitle").textContent="";
 }
 function periods(){
   const p=catalog?.periods||{game:"Partido completo"};
   const allowed=["score","margin","win","btts"].includes($("metric").value)?p:{game:p.game};
   const prev=$("period").value;fill("period",Object.entries(allowed).map(([id,label])=>({id,label})),null,prev);
 }
 function setDefaultLine(){
   const m=$("metric").value;
   const sport=$("scope").value.startsWith("nba")?"nba":$("scope").value.startsWith("nfl")?"nfl":$("scope").value.startsWith("mlb")?"mlb":$("scope").value.startsWith("nhl")?"nhl":"football";
   const neutral={win:.5,btts:.5,margin:0,score:sport==="nba"?(mode==="match"?219.5:109.5):sport==="nfl"?(mode==="match"?44.5:21.5):sport==="mlb"?(mode==="match"?8.5:4.5):sport==="nhl"?(mode==="match"?5.5:2.5):(mode==="match"?2.5:1.5),
        pts:mode==="player"?14.5:109.5,reb:mode==="player"?5.5:43.5,ast:mode==="player"?3.5:24.5,
        tpm:mode==="player"?1.5:11.5,corners:mode==="match"?9.5:4.5,shots:mode==="match"?22.5:10.5,on_target:mode==="match"?7.5:3.5,
        xg:sport==="nhl"?(mode==="match"?5.5:2.5):(mode==="match"?2.5:1.5),gsax:0,gsax_5v5:0,high_danger_gsax:0,xga:2.5,passing_yards:199.5,rushing_yards:39.5,receiving_yards:39.5,receptions:3.5,rush_rec:49.5};
   $("line").value=neutral[m]??0.5;
 }
 function search(keep){
   const q=$("search").value.trim().toLocaleLowerCase("es"), previous=keep??$("entity").value;
   fill("entity",(catalog?.entities||[]).filter(x=>x.label.toLocaleLowerCase("es").includes(q)),null,previous);
   $("entity").disabled=!$("entity").options.length;
 }
 function currentRequest(){
   return {scope:$("scope").value,mode,entity:$("entity").value,metric:$("metric").value,
      period:$("period").value,window:windowSize,venue:$("venue").value,opponent:$("opponent").value,
      season:$("season").value,line:$("line").value,direction:$("direction").value};
 }
 function schedule(){
   const parent=$("schedule");parent.replaceChildren();
   if(!catalog?.events.length){node(parent,"p","Sin próximos encuentros confirmados en esta fuente. El archivo histórico sigue disponible.","muted");return;}
   for(const event of catalog.events){const b=node(parent,"button",null,"event");node(b,"b",event.home+" — "+event.away);node(b,"small",time(event.start));
     b.onclick=async()=>{mode="team";pressed("modes",mode);await loadCatalog(event.home_key,event.away_key);};}
 }
 async function loadCatalog(entity, opponent){
   const t=++catToken; catalog=null;boardToken++;lastBoardKey="";$("board").replaceChildren();$("board-credit").textContent="";$("credit").textContent="";invalidate("Consultando cobertura…");$("status").textContent="Cargando catálogo…";
   for(const id of ["entity","opponent","season","metric","period"])$(id).disabled=true;
   $("search").value="";
   try{
     const data=await get("catalog",{scope:$("scope").value,mode});
     if(t!==catToken)return;
     catalog=data;search(entity);
     fill("opponent",data.opponents,"Cualquiera",opponent);
     fill("season",data.seasons.map(s=>({id:s,label:s})),"Todas");
     fill("metric",Object.entries(data.metrics).map(([id,label])=>({id,label})),null,mode==="player"?(data.metrics.pts?"pts":"passing_yards"):"score");
     periods();setDefaultLine();
     $("credit").textContent=data.credit+captureCaption(data);
     for(const id of ["opponent","season","metric","period"])$(id).disabled=!$(id).options.length;
     schedule();
     if(!data.entities.length||!Object.keys(data.metrics).length){
       $("status").textContent="Cobertura no disponible para esta selección.";
       invalidate(mode==="player"?"No hay registros individuales verificables en esta fuente. Selecciona otra fuente con cobertura individual.":"Sin datos confirmados en esta fuente. Elige otro archivo histórico.");
       return;
     }
     $("status").textContent=data.partial?"Cobertura parcial de la fuente.":"Catálogo disponible.";
     await loadSeries();
   }catch(e){if(t===catToken){$("status").textContent=e.message;invalidate("No fue posible cargar esta fuente.");}}
 }
 const state=(v,line,direction)=>v===null?"na":v===line?"push":(direction==="over"?v>line:v<line)?"hit":"miss";
 function stat(parent,label,value,note,primary=false){const box=node(parent,"div",null,"stat"+(primary?" primary":""));node(box,"small",label);node(box,"strong",value);node(box,"span",note);}
 function render(data,params){
   const s=data.summary,line=Number(params.line),dir=params.direction,selection=chosen("entity"),metric=chosen("metric");
   $("subject").textContent=selection;
   $("subtitle").textContent=modeNames[mode]+" · "+metric+" · "+(dir==="over"?"Más de ":"Menos de ")+fmt(line)+" · "+chosen("period");
   $("analysis-source").textContent=chosen("scope");
   $("credit").textContent=data.credit+captureCaption(catalog?.scope===params.scope&&catalog.capture_run?catalog:data);
   $("empty").hidden=true;$("result").hidden=false;
   const summary=$("summary");summary.replaceChildren();
   stat(summary,"Frecuencia histórica",pct(s.rate),s.hits+"/"+s.resolved+" resueltos",true);
   stat(summary,"Promedio",fmt(s.mean),"Mediana "+fmt(s.median));
   stat(summary,"Rango",s.min===null?"—":fmt(s.min)+" – "+fmt(s.max),s.observed+" observaciones");
   stat(summary,s.minutes===null?"Partidos de muestra":"Minutos promedio",s.minutes===null?fmt(s.games):fmt(s.minutes),
      s.missing+" sin dato · "+s.pushes+" igual a línea");
   const rates=$("rates");rates.replaceChildren();
   for(const [label,v] of [["L5",data.windows["5"]],["L10",data.windows["10"]],["L20",data.windows["20"]],["H2H",data.h2h]]){
      const b=node(rates,"div",null,"window");node(b,"small",label);node(b,"strong",pct(v?.rate));node(b,"small",v?v.hits+"/"+v.resolved+" válidos":"Elige rival");
   }
   const rows=data.rows.slice(0,40).reverse(), chart=$("chart");chart.replaceChildren();chart.style.minWidth=rows.length?(rows.length*55+24)+"px":"100%";
   $("chart-count").textContent=rows.length+" de "+s.games+" partidos · últimos registros";
   if(!rows.length){node(chart,"p","No hay encuentros con estos filtros.","muted");}
   else{
      const values=rows.map(r=>r.value).filter(v=>v!==null);
      const min=Math.min(0,line,...values),max=Math.max(1,line,...values);
      const pad=Math.max(0.3,(max-min)*.12), bottom=min-pad*.2,top=max+pad;
      const scale=v=>100*(v-bottom)/(top-bottom),base=scale(0);
      const plot=node(chart,"div",null,"plot");const zero=node(plot,"div",null,"zero");zero.style.bottom=base+"%";
      const threshold=node(plot,"div",null,"threshold");threshold.style.bottom=scale(line)+"%";node(threshold,"span",fmt(line));
      for(const r of rows){
        const c=node(chart,"div",null,"sample"),a=node(c,"div",null,"bararea"),v=r.value;
        const kind=state(v,line,dir),bar=node(a,"div",null,"bar "+kind);
        if(v===null){bar.style.bottom=base+"%";bar.style.height="4px";}
        else{
          const point=scale(v);bar.style.bottom=Math.min(point,base)+"%";bar.style.height=Math.abs(point-base)+"%";
          if(r.parts&&v>0&&r.parts.every(x=>x>=0)){const first=node(bar,"div");first.style.height=100*r.parts[0]/v+"%";const sw=node(bar,"div",null,"second");sw.style.height=100*r.parts[1]/v+"%";}
        }
        const label=node(a,"div",v===null?"—":fmt(v),"v");label.style.bottom=Math.min(96,Math.max(0,scale(v===null?0:v)+2))+"%";
        const meta=node(c,"div",null,"meta");node(meta,"span",r.opponent,"op");node(meta,"span",(r.venue==="home"?"L · ":"V · ")+date(r.day));
        if(r.minutes!==null)node(meta,"span",fmt(r.minutes)+" min");
        c.title=r.opponent+" · "+date(r.day)+" · "+fmt(v);
      }
   }
   const list=$("game-list");list.replaceChildren();
   for(const r of data.rows.slice(0,40)){const row=node(list,"div",null,"listrow");
      node(row,"span",date(r.day));node(row,"b",(r.venue==="home"?"L · ":"V · ")+r.opponent);
      node(row,"span",fmt(r.value));const kind=state(r.value,line,dir);node(row,"span",kind==="na"?"Sin dato":kind==="push"?"Igual":kind==="hit"?"Cumple":"No cumple","pill "+kind);
   }
   $("context").textContent=(s.interval?"Intervalo descriptivo 95%: "+pct(s.interval[0])+" – "+pct(s.interval[1])+". ":"")+
      (mode==="match"?"Barra apilada cuando hay dos valores verificables: equipo seleccionado y rival. ":"")+"L = local · V = visitante. Se excluyen iguales a la línea del porcentaje.";
   $("warning").textContent=(s.resolved<5?"Muestra insuficiente: menos de 5 resultados resueltos. ":"")+(data.partial?"Captura parcial. ":"")+(data.truncated?"La consulta se limita a los últimos 1.000 encuentros. ":"")+"Frecuencia retrospectiva, no probabilidad estimada ni pronóstico. EV no disponible.";
   $("copy").disabled=!s.observed;
   summaryText="Golden Trends · "+selection+" | "+metric+" | "+(dir==="over"?"Más de ":"Menos de ")+fmt(line)+
       "\n"+pct(s.rate)+" ("+s.hits+"/"+s.resolved+" resueltos), promedio "+fmt(s.mean)+", "+s.missing+" sin dato, "+s.pushes+" iguales. "+
       "\n"+$("credit").textContent+"\nFrecuencia histórica, no pronóstico.";
 }
 async function loadSeries(){
   const t=++seriesToken, params=currentRequest();
   $("copy").disabled=true;
   if(catalog&&params.metric)loadBoard(params);
   if(!catalog||!params.entity||!params.metric){invalidate("Selecciona una entidad con cobertura.");return;}
   if(params.window==="h2h"&&!params.opponent){invalidate("Selecciona contra qué rival quieres consultar el H2H.");return;}
   if(!params.line.trim()||!Number.isFinite(Number(params.line))){invalidate("Introduce una línea numérica válida.");return;}
   $("status").textContent="Consultando muestra…";
   $("result").hidden=true;$("empty").hidden=false;$("empty").textContent="Consultando resultados…";
   try{const data=await get("series",params);if(t!==seriesToken)return;render(data,params);$("status").textContent=data.summary.games+" partidos en la ventana.";}
   catch(e){if(t===seriesToken){invalidate(e.message);$("status").textContent="Consulta no disponible.";}}
 }
 function queue(){seriesToken++;clearTimeout(requestTimer);$("copy").disabled=true;requestTimer=setTimeout(loadSeries,200);}
 async function loadBoard(params){
   const q={scope:params.scope,mode:params.mode,metric:params.metric,period:params.period,line:params.line,direction:params.direction};
   const key=JSON.stringify(q);if(lastBoardKey===key)return;lastBoardKey=key;
   const token=++boardToken,parent=$("board");parent.replaceChildren();$("board-credit").textContent="";
   if(!params.line.trim()||!Number.isFinite(Number(params.line))){node(parent,"p","Introduce una línea válida.","muted");return;}
   node(parent,"p","Consultando jornada…","muted");
   try{
     const data=await get("board",q);if(token!==boardToken)return;parent.replaceChildren();
     if(!data.cards.length){node(parent,"p",data.reason||"Sin cobertura para hoy.","muted");return;}
     $("board-credit").textContent=data.credit+" · "+data.cards.length+" de "+data.total+" entidades con datos · "+date(data.day);
     for(const r of data.cards){
       const card=node(parent,"button",null,"trendcard");node(card,"h3",r.label);
       node(card,"small",r.opponent+" · "+time(r.start));node(card,"span",pct(r.summary.rate),"big");
       node(card,"small",r.summary.hits+"/"+r.summary.resolved+" resueltos · "+r.summary.observed+" observados");
       const mini=node(card,"div",null,"mini"),max=Math.max(1,...r.values.filter(v=>v!==null).map(Math.abs),Math.abs(Number(params.line)));
       for(const v of r.values){const bar=node(mini,"i",null,state(v,Number(params.line),params.direction));bar.style.height=(v===null?12:Math.max(7,100*Math.abs(v)/max))+"%";bar.title=fmt(v);}
       card.onclick=()=>{$("search").value="";search(r.entity);$("opponent").value="";$("venue").value="all";$("season").value="";windowSize="5";pressed("windows","5");queue();$("analysis").scrollIntoView({behavior:"smooth",block:"start"});};
     }
   }catch(e){if(token===boardToken){parent.replaceChildren();node(parent,"p",e.message,"muted");lastBoardKey="";}}
 }
 async function loadProps(){
   const parent=$("props");parent.replaceChildren();node(parent,"p","Consultando observaciones…","muted");
   try{const data=await get("props");parent.replaceChildren();if(!data.rows.length){node(parent,"p","No hay cuotas vigentes en la captura actual. No se muestran cuotas caducadas ni se inventan precios.","muted");return;}
      for(const r of data.rows){const card=node(parent,"article",null,"prop");node(card,"h3",r.player);
         node(card,"small",r.home_team+" — "+r.away_team+" · "+time(r.start_time));
         const labels={player_points:"Puntos",player_rebounds:"Rebotes",player_assists:"Asistencias",player_threes:"Triples",player_points_rebounds_assists:"PRA",player_points_q1:"Puntos Q1",player_rebounds_q1:"Rebotes Q1",player_assists_q1:"Asistencias Q1"};
         const market=r.metric.replace(/_alternate$/,"");
         node(card,"p",(labels[market]||market.replace(/^player_/,"").replaceAll("_"," "))+" · "+fmt(r.line));
         const quotes=node(card,"div",null,"quotes");const a=node(quotes,"span","Más ");node(a,"b",fmt(r.over));const b=node(quotes,"span","Menos ");node(b,"b",fmt(r.under));
         node(card,"small","Prob. implícita bruta: "+pct(1/r.over)+" / "+pct(1/r.under)+" · "+r.book_count+" casas");
         node(card,"small","Precio más antiguo: "+time(r.oldest));
      }
   }catch(e){parent.replaceChildren();node(parent,"p","Cuotas temporalmente no disponibles.","muted");}
 }
 $("scope").onchange=()=>loadCatalog();
 $("modes").querySelectorAll("button").forEach(b=>b.onclick=()=>{mode=b.dataset.value;pressed("modes",mode);loadCatalog()});
 $("windows").querySelectorAll("button").forEach(b=>b.onclick=()=>{windowSize=b.dataset.value;pressed("windows",windowSize);queue()});
 $("metric").onchange=()=>{periods();setDefaultLine();queue()};$("period").onchange=()=>{if($("period").value!=="game"){const nba=$("scope").value.startsWith("nba"),match=mode==="match";$("line").value=$("metric").value==="score"?(nba?($("period").value.startsWith("q")?(match?53.5:26.5):(match?108.5:54.5)):(match?1.5:0.5)):0.5;}else{setDefaultLine();}queue()};
 for(const id of ["entity","direction","venue","season","opponent"])$(id).onchange=queue;
 $("search").oninput=()=>{search();queue()};$("line").oninput=queue;
 for(const [id,delta] of [["down",-.5],["up",.5]])$(id).onclick=()=>{$("line").value=Math.max(-10000,Math.min(10000,(Number($("line").value)||0)+delta));queue()};
 $("refresh-props").onclick=loadProps;
 $("copy").onclick=async()=>{if(!summaryText)return;try{await navigator.clipboard.writeText(summaryText);$("status").textContent="Resumen copiado.";}catch{$("status").textContent="No se pudo acceder al portapapeles.";}};
 async function init(){
   try{const data=await get("options");fill("scope",data.sources,null,"nba-recent");await loadCatalog();}
   catch(e){$("status").textContent=e.message;invalidate("No se pudo abrir el explorador.");}
   loadProps();
 }
 init();
})();
