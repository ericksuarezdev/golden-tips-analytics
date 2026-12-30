"use strict";
(() => {
 const $=id=>document.getElementById(id);
 const fmt=n=>typeof n==="number"&&Number.isFinite(n)?n.toLocaleString("es-CO",{maximumFractionDigits:2}):"—";
 const add=(root,tag,value,cls)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(value!==null&&value!==undefined)n.textContent=value;root.append(n);return n;};
 const metrics={nba:{pts:["Puntos",14.5],reb:["Rebotes",5.5],ast:["Asistencias",3.5],tpm:["Triples",1.5],pra:["PRA",24.5]},football:{score:["Goles",1.5],corners:["Córners",4.5],shots:["Remates",10.5],on_target:["A puerta",3.5]}};
 let sport="nba",metric="pts",day="0",token=0;
 const league=()=>sport==="nba"?"nba":$("league").value;
 const scope=()=>league()+"-recent";
 const params=()=>({scope:scope(),mode:sport==="nba"?"player":"team",metric,period:"game",line:$("line").value,direction:$("direction").value,day_offset:day,venue:"all",season:""});
 const formatDay=d=>typeof d==="string"?d.slice(0,10).split("-").reverse().join("/"):"Fecha no disponible";
 const formatTime=d=>{const date=new Date(d);return Number.isNaN(date.getTime())?"":date.toLocaleString("es-CO",{timeZone:"America/Bogota",day:"2-digit",month:"short",hour:"2-digit",minute:"2-digit"});};
 const pressed=(selector,key,val)=>document.querySelectorAll(selector).forEach(b=>b.setAttribute("aria-pressed",String(b.dataset[key]===val)));
 const analysisURL=(p,entity=null,board=false)=>{
   const q=new URLSearchParams({sport:p.mode==="player"?"nba":"football",vista:p.mode,scope:p.scope,metric:p.metric,line:p.line,direction:p.direction,window:"5",day_offset:p.day_offset});
   if(entity!==null)q.set("entity",entity);
   return "/signals/trends/?"+q+(board?"#daily-board":"");
 };
 const links=()=>{const p=params();document.querySelectorAll("[data-jornada]").forEach(a=>a.href="/jornada/?liga="+league());document.querySelectorAll("[data-data]").forEach(a=>a.href="/datos/?liga="+league());document.querySelectorAll("[data-analysis]").forEach(a=>a.href=analysisURL(p,null,true));};
 const renderMetrics=()=>{$("metrics").replaceChildren();for(const [id,[label]] of Object.entries(metrics[sport])){const b=add($("metrics"),"button",label);b.type="button";b.dataset.metric=id;b.onclick=()=>{metric=id;$("line").value=metrics[sport][id][1];pressed("[data-metric]","metric",metric);refresh();};}pressed("[data-metric]","metric",metric);};
 const state=(v,line,dir)=>v===null||!Number.isFinite(v)?"missing":v===line?"push":((dir==="over"?v>line:v<line)?"hit":"miss");
 function render(data,p){
   const board=$("board");board.replaceChildren();
   const cards=Array.isArray(data.cards)?data.cards:[];
   if(!cards.length){add(board,"p",data.reason||"No hay partidos con muestra histórica disponible para esta fecha.","empty");$("board-status").textContent=formatDay(data.day)+" · Sin fichas con datos";}else{
     const shown=cards.slice(0,8);
     $("board-status").textContent=formatDay(data.day)+" · "+shown.length+" de "+(Number.isInteger(data.total)?data.total:cards.length)+" fichas · "+metrics[sport][p.metric][0]+" "+(p.direction==="over"?"> ":"< ")+fmt(Number(p.line));
     for(const row of shown){
       if(!row||typeof row.entity!=="string"||!row.summary||!Array.isArray(row.values))continue;
       const a=add(board,"a",null,"trend");a.href=analysisURL(p,row.entity);
       const info=add(a,"div",null,"trend-info");add(info,"h3",row.label);add(info,"p",(p.mode==="player"?row.team+" · ":"")+"vs "+row.opponent+" · "+formatTime(row.start));
       const mini=add(info,"div",null,"mini"),max=Math.max(1,Math.abs(Number(p.line)),...row.values.filter(v=>typeof v==="number"&&Number.isFinite(v)).map(Math.abs));
       mini.setAttribute("aria-label","Valores históricos: "+row.values.map(fmt).join(", "));
       for(const v of row.values){const bar=add(mini,"i",null,state(v,Number(p.line),p.direction));bar.style.height=(typeof v==="number"&&Number.isFinite(v)?Math.max(7,100*Math.abs(v)/max):10)+"%";bar.title=fmt(v);}
       const s=add(a,"div",null,"sample");add(s,"span",row.summary.hits+"/"+row.summary.resolved);add(s,"small",row.summary.observed+"/"+row.summary.games+" observados");
     }
   }
   $("credit").textContent=(data.credit||"")+(data.captured?" · Captura "+formatTime(data.captured):"");
 }
 async function refresh(){
   links();const p=params();const n=Number(p.line);
   if(!p.line.trim()||!Number.isFinite(n)||n<0||n>1000){++token;$("refresh").disabled=false;$("board").replaceChildren();$("credit").textContent="";$("board-status").textContent="Introduce una línea válida entre 0 y 1.000.";return;}
   const current=++token;$("refresh").disabled=true;$("board-status").textContent="Consultando datos guardados…";$("board").replaceChildren();$("credit").textContent="";
   try{const res=await fetch("/signals/trends/board?"+new URLSearchParams(p),{credentials:"same-origin",cache:"no-store"});const data=await res.json();if(!res.ok)throw Error("Datos temporalmente no disponibles.");if(current===token)render(data,p);}catch(e){if(current===token){$("board-status").textContent="No se pudo consultar la jornada guardada.";$("board").replaceChildren();add($("board"),"p","Puedes abrir el historial o volver a intentarlo. No se muestran valores inventados.","empty");}}finally{if(current===token)$("refresh").disabled=false;}
 }
 document.querySelectorAll("[data-sport]").forEach(b=>b.onclick=()=>{if(sport===b.dataset.sport)return;sport=b.dataset.sport;metric=sport==="nba"?"pts":"score";$("league-label").hidden=sport==="nba";$("line").value=metrics[sport][metric][1];pressed("[data-sport]","sport",sport);renderMetrics();refresh();});
 document.querySelectorAll("[data-day]").forEach(b=>b.onclick=()=>{day=b.dataset.day;pressed("[data-day]","day",day);refresh();});
 $("league").onchange=refresh;$("refresh").onclick=refresh;
 const stale=()=>{++token;$("refresh").disabled=false;links();$("board").replaceChildren();$("credit").textContent="";$("board-status").textContent="Pulsa Aplicar para recalcular.";};
 $("direction").onchange=stale;$("line").oninput=stale;
 const now=new Date(); $("today").append(" · "+now.toLocaleDateString("es-CO",{timeZone:"America/Bogota",day:"numeric",month:"short",year:"numeric"}));
 renderMetrics();refresh();
})();
