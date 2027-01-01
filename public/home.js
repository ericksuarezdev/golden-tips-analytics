"use strict";
(() => {
 const $=id=>document.getElementById(id);
 const fmt=n=>typeof n==="number"&&Number.isFinite(n)?n.toLocaleString("es-CO",{maximumFractionDigits:2}):"—";
 const add=(root,tag,value,cls)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(value!==null&&value!==undefined)n.textContent=value;root.append(n);return n;};
 const PAGE_SIZE=6;
 const metrics={nba:{pts:["Puntos",14.5],reb:["Rebotes",5.5],ast:["Asistencias",3.5],tpm:["Triples",1.5],pra:["PRA",24.5]},football:{score:["Goles",1.5],corners:["Córners",4.5],shots:["Remates",10.5],on_target:["A puerta",3.5]}};
 let sport="nba",metric="pts",day="0",token=0,loaded=null,visible=PAGE_SIZE;
 const league=()=>sport==="nba"?"nba":$("league").value;
 const scope=()=>league()+"-recent";
 const params=()=>({scope:scope(),mode:sport==="nba"?"player":"team",metric,period:"game",line:$("line").value,direction:$("direction").value,day_offset:day,venue:"all",season:"",pattern:sport==="nba"?"4/5":"all"});
 const formatDay=d=>typeof d==="string"?d.slice(0,10).split("-").reverse().join("/"):"Fecha no disponible";
 const formatTime=d=>{const date=new Date(d);return Number.isNaN(date.getTime())?"":date.toLocaleString("es-CO",{timeZone:"America/Bogota",day:"2-digit",month:"short",hour:"2-digit",minute:"2-digit"});};
 const pressed=(selector,key,val)=>document.querySelectorAll(selector).forEach(b=>b.setAttribute("aria-pressed",String(b.dataset[key]===val)));
 const analysisURL=(p,entity=null,board=false,card=null)=>{
   const q=new URLSearchParams({sport:p.mode==="player"?"nba":"football",vista:p.mode,scope:p.scope,metric:p.metric,line:p.line,direction:p.direction,window:"5",day_offset:p.day_offset});
   if(entity!==null)q.set("entity",entity);
   if(card&&typeof card.opponent_id==="string"){q.set("rival_context",card.opponent_id);if(typeof card.start==="string")q.set("event_context",card.start);}
   return "/signals/trends/?"+q+(board?"#daily-board":"");
 };
 const homeURL=()=>"/signals/home/?liga="+league();
 const archiveURL=()=>"/archivo/?sport="+(sport==="nba"?"nba":"football")+"&liga="+league();
 const view=()=>["#fichas","#fichas-deportivas"].includes(location.hash)?"fichas":["#favoritos","#perfil"].includes(location.hash)?location.hash.slice(1):"home";
 function renderFavorites(){
   const list=$("favorites-list");list.replaceChildren();
   let saved;
   try{saved=JSON.parse(localStorage.getItem("gta-stars")||"[]");if(!Array.isArray(saved))throw Error("invalid");}
   catch{$("favorites-status").textContent="No se pudo leer la lista de favoritos de este navegador.";return;}
   const names=[...new Set(saved.filter(name=>typeof name==="string"&&name.trim()))];
   $("favorites-status").textContent=names.length?names.length+" equipos guardados":"Todavía no guardaste equipos. Usa Administrar para elegirlos.";
   for(const name of names)add(list,"li",name);
 }
 function setDestination(focus=false){
   const current=view();
   $("home-dashboard").hidden=current!=="home";
   $("favoritos").hidden=current!=="favoritos";
   $("perfil").hidden=current!=="perfil";
   $("fichas").hidden=current!=="fichas";
   for(const [name,attr] of [["home","data-home"],["favoritos","data-favorites"],["perfil","data-profile"],["fichas","data-directory"]]){
     document.querySelectorAll("["+attr+"]").forEach(a=>{if(current===name||(current==="fichas"&&name==="home"&&(a.closest(".dock")||a.closest(".side nav"))))a.setAttribute("aria-current","page");else a.removeAttribute("aria-current");});
   }
   if(current==="favoritos")renderFavorites();
   if(focus&&current!=="home")$(({favoritos:"favorites-title",perfil:"profile-title",fichas:"directory-title"})[current]).focus();
   if(current==="home"&&!loaded)refresh();
 }
 const links=()=>{const p=params();history.replaceState(null,"",homeURL()+location.hash);document.querySelectorAll("[data-jornada]").forEach(a=>a.href="/jornada/?liga="+league()+(day==="1"?"&dia=manana":""));document.querySelectorAll("[data-data]").forEach(a=>a.href="/datos/?liga="+league());document.querySelectorAll("[data-analysis]").forEach(a=>a.href=analysisURL(p));document.querySelectorAll("[data-board]").forEach(a=>a.href=analysisURL(p,null,true));document.querySelectorAll("[data-intelligence]").forEach(a=>a.href=analysisURL(p)+"#intelligence");
   document.querySelectorAll("[data-home],[data-brand-home]").forEach(a=>a.href=homeURL());
   document.querySelectorAll("[data-favorites]").forEach(a=>a.href="#favoritos");
   document.querySelectorAll("[data-profile]").forEach(a=>a.href="#perfil");
   document.querySelectorAll("[data-manage-favorites]").forEach(a=>a.href=archiveURL()+"&vista=favoritos");
   document.querySelectorAll("[data-archive]").forEach(a=>a.href=archiveURL());};
 const renderMetrics=()=>{$("metrics").replaceChildren();for(const [id,[label]] of Object.entries(metrics[sport])){const b=add($("metrics"),"button",label);b.type="button";b.dataset.metric=id;b.onclick=()=>{metric=id;$("line").value=metrics[sport][id][1];pressed("[data-metric]","metric",metric);refresh();};}pressed("[data-metric]","metric",metric);};
 const metricNames={pts:"puntos",reb:"rebotes",ast:"asistencias",tpm:"triples",pra:"puntos + rebotes + asistencias (PRA)",score:"goles",corners:"córners",shots:"remates",on_target:"remates a puerta"};
 const metricLine=p=>(p.direction==="over"?"Más de ":"Menos de ")+fmt(Number(p.line))+" "+metricNames[p.metric];
 const approvedPortrait=p=>p&&typeof p.url==="string"&&/^\/signals\/portraits\/[a-z0-9-]+\.jpg$/.test(p.url)&&typeof p.author==="string"&&typeof p.license==="string"&&typeof p.source==="string"&&p.source.startsWith("https://commons.wikimedia.org/wiki/File:")&&typeof p.license_url==="string"&&p.license_url.startsWith("https://creativecommons.org/");
 const artUrl=p=>approvedPortrait(p)&&p.illustration?.kind==="ai-editorial"&&typeof p.illustration.url==="string"&&/^\/signals\/portraits\/art-[a-z0-9-]+\.jpg$/.test(p.illustration.url)&&p.illustration.url===p.url.replace("/portraits/","/portraits/art-")?p.illustration.url:null;
 function playerPortrait(root,row,credits){
   const frame=add(root,"div",null,"player-portrait");frame.setAttribute("aria-hidden","true");
   add(frame,"span",String(row.label||"").trim().split(/\s+/).slice(0,2).map(w=>w.charAt(0).toUpperCase()).join("")||"—","portrait-initials");
   frame.title="Retrato no disponible";
   const p=row.portrait;if(!approvedPortrait(p))return;
   const art=artUrl(p),img=add(frame,"img",null,"portrait-pending");img.alt="";img.width=56;img.height=64;img.loading="lazy";img.decoding="async";
   img.onload=()=>{img.classList.remove("portrait-pending");frame.title=(img.dataset.illustration==="true"?"Ilustración IA, no oficial de ":"Foto de ")+row.label+" · "+p.author+" · "+p.license;};
   img.onerror=()=>{if(art&&img.dataset.illustration==="true"){img.dataset.illustration="false";img.src=p.url;}else{img.hidden=true;frame.title="Retrato no disponible";}};
   img.dataset.illustration=art?"true":"false";img.src=art||p.url;
   if(!credits.has(p.url))credits.set(p.url,{name:row.label,...p,illustrated:!!art});
 }
 function renderPortraitCredits(credits){
   const details=$("portrait-credits"),list=$("portrait-credit-list");list.replaceChildren();details.hidden=!credits.size;
   for(const p of credits.values()){
     const li=add(list,"li");add(li,"span",p.name+" · "+(p.illustrated?"Ilustración IA, no oficial · foto base: ":"")+p.author+" · ");
     const src=add(li,"a","Fuente");src.href=p.source;src.target="_blank";src.rel="noopener noreferrer";
     add(li,"span"," · ");const lic=add(li,"a",p.license);lic.href=p.license_url;lic.target="_blank";lic.rel="noopener noreferrer";
   }
 }
 const state=(v,line,dir)=>v===null||!Number.isFinite(v)?"missing":v===line?"push":((dir==="over"?v>line:v<line)?"hit":"miss");
 const searchable=value=>String(value??"").normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLocaleLowerCase("es-CO");
 const validCard=row=>row&&typeof row.entity==="string"&&row.summary&&Array.isArray(row.values);
 const cleanBoard=()=>{loaded=null;$("search-tools").hidden=true;$("show-more").hidden=true;$("board").replaceChildren();$("credit").textContent="";renderPortraitCredits(new Map());};
 function render(data,p){
   loaded={data,p,cards:Array.isArray(data.cards)?data.cards.filter(validCard):[]};visible=PAGE_SIZE;
   $("search-tools").hidden=!loaded.cards.length;
   $("credit").textContent=(data.credit||"")+(data.captured?" · Captura "+formatTime(data.captured):"");
   renderCards();
 }
 function renderCards(){
   if(!loaded)return;
   const {data,p,cards}=loaded,board=$("board");
   const terms=searchable($("search").value).trim().split(/\s+/).filter(Boolean);
   const matching=cards.filter(row=>terms.every(term=>searchable([row.label,row.team,row.opponent].join(" ")).includes(term)));
   const shown=matching.slice(0,visible);
   board.replaceChildren();renderPortraitCredits(new Map());
   $("clear-search").hidden=!terms.length;
   $("show-more").hidden=matching.length<=visible;
   if(matching.length>visible)$("show-more").textContent="Mostrar "+Math.min(PAGE_SIZE,matching.length-visible)+" más";
   if(!cards.length){
     add(board,"p",data.reason||"No hay partidos con muestra histórica disponible para esta fecha.","empty");
     $("board-status").textContent=formatDay(data.day)+" · Sin fichas con datos";
     return;
   }
   const total=Number.isInteger(data.total)?Math.max(data.total,cards.length):cards.length;
   const coverage=total>cards.length?" · "+cards.length+" cargadas de "+total:"";
   $("board-status").textContent=formatDay(data.day)+" · "+shown.length+" de "+matching.length+" "+(terms.length?"coincidencias":"fichas cargadas")+coverage+" · "+metrics[sport][p.metric][0]+" "+(p.direction==="over"?"> ":"< ")+fmt(Number(p.line));
   if(!shown.length){add(board,"p","No hay coincidencias en las fichas cargadas. Prueba con otro nombre o equipo.","empty");return;}
   const credits=new Map();
   for(const row of shown){
     const a=add(board,"a",null,"trend");a.href=analysisURL(p,row.entity,false,row);
     const header=add(a,"div",null,"trend-header");
     if(p.mode==="player")playerPortrait(header,row,credits);
     const info=add(header,"div",null,"trend-info");add(info,"h3",row.label);add(info,"p",(p.mode==="player"?row.team+" · ":"")+"vs "+row.opponent+" · "+formatTime(row.start));
     const s=add(a,"div",null,"sample");const denominator=p.mode==="player"&&row.qualifications?.length?row.summary.games:row.summary.resolved;add(s,"span",row.summary.hits+"/"+denominator);add(s,"small","cumplen");add(s,"small",row.summary.observed+"/"+row.summary.games+" observados");
     const chart=add(a,"div",null,"trend-chart");
     add(chart,"div",metricLine(p),"trend-market");
     const mini=add(chart,"div",null,"mini"),line=Number(p.line),max=Math.max(1,line,...row.values.filter(v=>typeof v==="number"&&Number.isFinite(v)).map(v=>Math.max(0,v)));
     mini.setAttribute("role","img");
     mini.setAttribute("aria-label",metricLine(p)+"; valores históricos, del más antiguo al reciente: "+row.values.map(fmt).join(", "));
     const plot=add(mini,"div",null,"mini-plot"),labels=add(mini,"div",null,"mini-labels");
     plot.setAttribute("aria-hidden","true");labels.setAttribute("aria-hidden","true");
     const threshold=add(plot,"span",null,"threshold");threshold.style.bottom=100*line/max+"%";
     for(const v of row.values){
       const known=typeof v==="number"&&Number.isFinite(v);
       const bar=add(plot,"i",null,state(v,line,p.direction));bar.style.height=(known?100*Math.max(0,v)/max:0)+"%";bar.title=known?fmt(v)+" "+metricNames[p.metric]:"Sin dato";
       add(labels,"span",fmt(v));
     }
     const numbers=row.values.filter(Number.isFinite),mean=numbers.length?numbers.reduce((a,b)=>a+b,0)/numbers.length:null,rate=denominator>0?100*row.summary.hits/denominator:null;
     const kpis=add(a,"div",null,"trend-kpis");
     for(const [value,label,kind] of [[fmt(mean),"Promedio",""],[rate===null?"—":fmt(rate)+"%","Cumplimiento","positive"],[row.summary.observed+"/"+row.summary.games,"Muestra válida",""]]){const cell=add(kpis,"div");add(cell,"strong",value,kind);add(cell,"small",label);}
   }
   renderPortraitCredits(credits);
 }
 async function refresh(){
   links();const p=params();const n=Number(p.line);
   if(!p.line.trim()||!Number.isFinite(n)||n<0||n>1000){++token;$("refresh").disabled=false;cleanBoard();$("board-status").textContent="Introduce una línea válida entre 0 y 1.000.";return;}
   const current=++token;$("refresh").disabled=true;$("board-status").textContent="Consultando datos guardados…";cleanBoard();
   try{const res=await fetch("/signals/trends/board?"+new URLSearchParams(p),{credentials:"same-origin",cache:"no-store"});const data=await res.json();if(!res.ok)throw Error("Datos temporalmente no disponibles.");if(current===token)render(data,p);}catch(e){if(current===token){$("board-status").textContent="No se pudo consultar la jornada guardada.";$("board").replaceChildren();add($("board"),"p","Puedes abrir el historial o volver a intentarlo. No se muestran valores inventados.","empty");}}finally{if(current===token)$("refresh").disabled=false;}
 }
 document.querySelectorAll("[data-sport]").forEach(b=>b.onclick=()=>{if(sport===b.dataset.sport)return;sport=b.dataset.sport;$("search").value="";metric=sport==="nba"?"pts":"score";$("league-label").hidden=sport==="nba";$("line").value=metrics[sport][metric][1];pressed("[data-sport]","sport",sport);renderMetrics();refresh();});
 document.querySelectorAll("[data-day]").forEach(b=>b.onclick=()=>{day=b.dataset.day;pressed("[data-day]","day",day);refresh();});
 $("league").onchange=refresh;$("refresh").onclick=refresh;
 const stale=()=>{++token;$("refresh").disabled=false;links();cleanBoard();$("board-status").textContent="Pulsa Aplicar para recalcular.";};
 $("golden-query-form").onsubmit=event=>{event.preventDefault();const query=$("golden-query").value.trim();if(query)location.assign("/signals/trends/?"+new URLSearchParams({sport,scope:scope(),consulta:query}));};
 $("search").oninput=()=>{visible=PAGE_SIZE;renderCards();};
 $("clear-search").onclick=()=>{$("search").value="";visible=PAGE_SIZE;renderCards();$("search").focus();};
 $("show-more").onclick=()=>{const previous=visible;visible+=PAGE_SIZE;renderCards();if($("show-more").hidden)$("board").children[previous]?.focus();};
 $("line").addEventListener("keydown",event=>{if(event.key==="Enter"){event.preventDefault();refresh();}});
 $("direction").onchange=stale;$("line").oninput=stale;
 const now=new Date(); $("today").append(" · "+now.toLocaleDateString("es-CO",{timeZone:"America/Bogota",day:"numeric",month:"short",year:"numeric"}));
 const requested=new URLSearchParams(location.search).get("liga");
 if(["epl","laliga"].includes(requested)){sport="football";metric="score";$("league").value=requested;$("league-label").hidden=false;$("line").value=metrics.football.score[1];pressed("[data-sport]","sport",sport);}
 renderMetrics();links();setDestination();
 document.querySelectorAll("[data-home],[data-brand-home]").forEach(a=>a.addEventListener("click",event=>{
   if(event.button!==0||event.ctrlKey||event.altKey||event.shiftKey||event.metaKey)return;
   event.preventDefault();if(location.hash)history.pushState(null,"",homeURL());setDestination();window.scrollTo(0,0);
 }));
 window.addEventListener("hashchange",()=>setDestination(true));
 window.addEventListener("pageshow",()=>{if(view()==="favoritos")renderFavorites();});
 window.addEventListener("storage",e=>{if(e.key==="gta-stars"&&view()==="favoritos")renderFavorites();});
})();



