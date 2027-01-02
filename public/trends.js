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
 let workspaceView="explore",propsRequested=false;
 let allSources=[],activeSport="nba",mode="team",windowSize="10",catalog=null,catToken=0,seriesToken=0,summaryText="",requestTimer,boardToken=0,lastBoardKey="",boardDay="0",boardData=null,boardPatternTouched=false;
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
 const sports={
   nba:{label:"NBA",mark:"🏀",primary:"nba-recent",archive:"nba-history"},
   football:{label:"Fútbol",mark:"⚽",primary:"epl-recent",archive:"epl-history"},
   nfl:{label:"NFL",mark:"🏈",primary:"nfl-history"},
   mlb:{label:"MLB",mark:"⚾",primary:"mlb-history"},
   nhl:{label:"NHL",mark:"🏒",primary:"nhl-puck"}
 };
 const metricNames={score:"Marcador",margin:"Margen",win:"Victoria",pts:"PTS",reb:"REB",ast:"AST",tpm:"3PM",pra:"PRA",pr:"PR",pa:"PA",ra:"RA",stl:"STL",blk:"BLK",to:"TO",oreb:"OREB",dreb:"DREB",fgm:"FGM",fga:"FGA",tpa:"3PA","2pm":"2PM","2pa":"2PA",ftm:"FTM",fta:"FTA",pf:"Faltas",minutes:"MIN",corners:"Córners",shots:"Remates",on_target:"A puerta",xg:"xG"};
 function initials(name){
   return (name||"").split(/[ ·-]+/).filter(Boolean).slice(0,2).map(v=>v[0]).join("").toUpperCase()||"GT";
 }
 function setSports(sport){
   activeSport=sport;pressed("sports",sport);
   const options=allSources.filter(r=>r.sport===sport);
   const selected=options.find(r=>r.id===sports[sport].primary)||options[0];
   fill("scope",options,null,selected?.id);
   updateNavigation();
 }
 function updateNavigation(){
   const scope=$("scope").value;
   const league=activeSport==="nba"?"nba":scope.startsWith("laliga")?"laliga":activeSport==="football"?"epl":null;
   for(const id of ["nav-jornada","dock-jornada"])$(id).href=league?"/jornada/?liga="+league:"#schedule-panel";
   const compare=$("compare-link");compare.hidden=activeSport!=="nba";
   const home="/signals/home/"+(league?"?liga="+league:"");
   for(const [key,hash] of [["data-home",""],["data-favorites","#favoritos"],["data-profile","#perfil"]])document.querySelectorAll("["+key+"]").forEach(a=>a.href=home+hash);
 }
 function syncBoardPattern(){
   const el=$("board-streak"), player=mode==="player";
   for(const opt of el.options){
     const legacy=["all","3","5"].includes(opt.value);
     opt.hidden=opt.disabled=player&&legacy;
   }
   if(player&&["all","3","5"].includes(el.value))el.value="qualified";
 }
 function showWorkspace(){
   const map={"#daily-board":"board","#props-panel":"odds","#schedule-panel":"schedule","#intelligence":"intelligence"};
   const previous=workspaceView;
   workspaceView=map[location.hash]||"explore";
   const mainView=workspaceView==="explore"||workspaceView==="board";
   $("sports").hidden=!mainView&&workspaceView!=="schedule";
   $("filters").hidden=!mainView;
   $("filters").dataset.workspace=workspaceView;
   $("workspace-main").hidden=!mainView;
   document.querySelector(".analysis-column").hidden=workspaceView!=="explore";
   document.querySelector(".trend-column").hidden=workspaceView!=="board";
   $("workspace-secondary").hidden=mainView;
   $("schedule-panel").hidden=workspaceView!=="schedule";
   $("props-panel").hidden=workspaceView!=="odds";
   $("intelligence").hidden=workspaceView!=="intelligence";
   $("workspace-criteria").hidden=!mainView;
   for(const link of document.querySelectorAll("[data-workspace-tab]")){
     const active=link.dataset.workspaceTab===(workspaceView==="schedule"?"board":workspaceView);
     if(active)link.setAttribute("aria-current","page");else link.removeAttribute("aria-current");
   }
   if(workspaceView==="odds"&&!propsRequested){propsRequested=true;loadProps();}
   if(workspaceView==="board"&&catalog&&$("metric").value){if(!boardPatternTouched)$("board-streak").value=mode==="player"?"qualified":"all";loadBoard(currentRequest());}
   if(previous!==workspaceView&&workspaceView==="explore"&&catalog)loadSeries();
 }
 function navigateWorkspace(hash,scrollTop=false){
   if(location.hash!==hash)history.pushState(null,"",hash);
   showWorkspace();
   if(scrollTop)window.scrollTo({top:0,behavior:"auto"});
 }
 document.querySelectorAll("[data-workspace-tab]").forEach(link=>link.addEventListener("click",event=>{
   if(event.button!==0||event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return;
   event.preventDefault();navigateWorkspace(link.getAttribute("href"),true);
 }));
 window.addEventListener("hashchange",showWorkspace);
 window.addEventListener("popstate",showWorkspace);
 function renderSportButtons(){
   const root=$("sports");root.replaceChildren();
   for(const [sport,config] of Object.entries(sports)){
     if(!allSources.some(r=>r.sport===sport))continue;
     const b=node(root,"button");b.dataset.value=sport;b.setAttribute("aria-pressed",String(activeSport===sport));
     const mark=node(b,"span",config.mark);mark.setAttribute("aria-hidden","true");node(b,"strong",config.label);
     b.onclick=()=>{if(activeSport===sport)return;mode="team";pressed("modes",mode);setSports(sport);loadCatalog(undefined,undefined,true);};
   }
 }
 function updateMetricChips(){
   const root=$("metric-shortcuts");root.replaceChildren();
   for(const opt of $("metric").options){
     const b=node(root,"button",metricNames[opt.value]||opt.textContent);
     b.type="button";b.dataset.value=opt.value;b.title=opt.textContent;b.setAttribute("aria-label",opt.textContent);
     b.setAttribute("aria-pressed",String($("metric").value===opt.value));
     b.onclick=()=>{$("metric").value=opt.value;metricChanged();};
   }
 }
 function metricChanged(){pressed("metric-shortcuts",$("metric").value);periods();setDefaultLine();queue();}
 function invalidate(text){
   profileToken++;$("player-profile").hidden=true;$("profile-export").disabled=true;profileData=null;$("sc-link").hidden=true;
   seriesToken++;$("result").hidden=true;$("empty").hidden=false;$("empty").textContent=text;
   $("copy").disabled=true;summaryText="";$("subject").textContent=chosen("entity")||"Sin selección";$("subject-mark").textContent=initials(chosen("entity"));$("subtitle").textContent="";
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
        xg:sport==="nhl"?(mode==="match"?5.5:2.5):(mode==="match"?2.5:1.5),gsax:0,gsax_5v5:0,high_danger_gsax:0,xga:2.5,b_h:0.5,b_tb:1.5,b_ab:3.5,b_pa:3.5,b_hrr:1.5,p_k:4.5,p_ipouts:15.5,p_bfp:20.5,p_h:4.5,passing_yards:199.5,rushing_yards:39.5,receiving_yards:39.5,receptions:3.5,rush_rec:49.5};
   $("line").value=neutral[m]??0.5;
 }
 function search(keep){
   const norm=s=>s.normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLocaleLowerCase("es");const q=norm($("search").value.trim()), previous=keep??$("entity").value;
   fill("entity",(catalog?.entities||[]).filter(x=>norm(x.label).includes(q)),null,previous);
   $("entity").disabled=!$("entity").options.length;
 }

 const normalizeText=value=>String(value??"").normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLocaleLowerCase("es").replace(/[’‘]/g,"'").replace(/\s+/g," ").trim();
 function editDistance(a,b){
   let row=Array.from({length:b.length+1},(_,i)=>i);
   for(let i=0;i<a.length;i++){const next=[i+1];for(let k=0;k<b.length;k++)next.push(Math.min(next[k]+1,row[k+1]+1,row[k]+(a[i]===b[k]?0:1)));row=next;}
   return row[b.length];
 }
 function identify(items,name){
   const q=normalizeText(name),base=x=>normalizeText(x.label.split(" · ")[0]),full=x=>normalizeText(x.label);
   if(!q)return {error:"Escribe un nombre."};
   const result=(found,approx=false)=>found.length===1?{item:found[0],approx}:found.length>1?{error:"Nombre ambiguo: "+found.slice(0,4).map(x=>x.label).join("; ")+". Escribe el nombre completo o incluye el equipo."}:null;
   let found=items.filter(x=>full(x)===q||base(x)===q),r=result(found);if(r)return r;
   found=items.filter(x=>q.split(" ").every(term=>full(x).split(/[\s·-]+/).some(word=>word===term||word.startsWith(term)&&term.length>=4)));
   r=result(found,true);if(r)return r;
   if(q.length>=4&&q.length<=100){
      const distance=x=>{const n=base(x);return Math.min(editDistance(q,n),...n.split(" ").filter(w=>w.length>=4).map(w=>editDistance(q,w)));};
      const ranked=items.map(x=>({x,d:distance(x)})).filter(x=>x.d<=(q.length>=8?2:1)).sort((a,b)=>a.d-b.d);
      r=result(ranked.filter(x=>x.d===ranked[0]?.d).map(x=>x.x),true);if(r)return r;
   }
   return {error:"No encontré «"+name+"» en la fuente seleccionada."};
 }
 function parseIntent(raw){
   let q=normalizeText(raw);const intent={raw,window:"10",venue:"all",metric:null,direction:null,line:null,season:null,opponent:null,teammate:null,group:null,mode:null,sport:null};
   const sportWords=[[/\beuroliga\b|\beuroleague\b|\btenis(?: de mesa)?\b/,"unsupported"],[/\bnba\b/,"nba"],[/\bfutbol\b/,"football"],[/\bnfl\b/,"nfl"],[/\bmlb\b/,"mlb"],[/\bnhl\b/,"nhl"]];
   for(const [re,k] of sportWords)if(re.test(q)){if(intent.sport&&intent.sport!==k)throw Error("Consulta un solo deporte a la vez.");intent.sport=k;q=q.replace(re," ");}
   if(intent.sport==="unsupported")throw Error("La búsqueda individual de ese deporte todavía no tiene catálogo verificable.");
   const explicit=q.match(/\b(?:equipo|jugador|total del partido)\b/);if(explicit){intent.mode=explicit[0]==="equipo"?"team":explicit[0]==="jugador"?"player":"match";q=q.replace(explicit[0]," ");}
   const thresholds=[...q.matchAll(/(?:\b(?:mas de|menos de|over|under)\b|[<>])\s*(-?\d+(?:[.,]\d+)?)/g)];
   if(thresholds.length>1)throw Error("Indica una única línea de evaluación.");
   if(thresholds.length){const m=thresholds[0];intent.line=Number(m[1].replace(",","."));intent.direction=/menos|under|</.test(m[0])?"under":"over";if(!Number.isFinite(intent.line)||Math.abs(intent.line)>10000)throw Error("Línea inválida.");q=q.replace(m[0]," ");}
   else if(/\b(?:mas de|menos de|over|under)\b|[<>]/.test(q))throw Error("Especifica un valor de línea.");
   const windows=[...q.matchAll(/\b(?:l(5|10|20)|ultim[oa]s?\s+(5|10|20)(?:\s+partidos)?|h2h|temporada(?:\s+(\d{4}-\d{2}))?)\b/g)];
   if(windows.length>1)throw Error("Selecciona una ventana de historial.");
   if(windows.length){const m=windows[0];intent.window=m[1]||m[2]||(m[0]==="h2h"?"h2h":"all");if(m[0].startsWith("temporada"))intent.season=m[3]||"latest";q=q.replace(m[0]," ");}
   const venues=[...q.matchAll(/\b(?:como local|de local|en casa|como visitante|de visitante|de visita|fuera de casa)\b/g)];
   if(venues.length>1)throw Error("Indica una sola localía.");
   if(venues.length){intent.venue=/visit|fuera/.test(venues[0][0])?"away":"home";q=q.replace(venues[0][0]," ");}
   const metricPatterns=[[/\b(?:puntos\s*(?:\+|y)\s*rebotes\s*(?:\+|y)\s*asistencias|pra)\b/,"pra"],[/\b(?:remates|tiros)\s+a\s+puerta\b/,"on_target"],[/\b(?:puntos|pts)\b/,"pts"],[/\b(?:rebotes|reb)\b/,"reb"],[/\b(?:asistencias|ast)\b/,"ast"],[/\b(?:triples|3pm)\b/,"tpm"],[/\b(?:goles|marcador)\b/,"score"],[/\b(?:corners|esquinas)\b/,"corners"],[/\b(?:remates|tiros)\b/,"shots"],[/\b(?:minutos|min)\b/,"minutes"]];
   for(const [re,k] of metricPatterns)if(re.test(q)){if(intent.metric)throw Error("Indica un solo mercado, o PRA para puntos + rebotes + asistencias.");intent.metric=k;q=q.replace(re," ");}
   q=q.replace(/\b(?:muestrame|mostrar|dame|consulta|estadisticas de|estadisticas|promedio de|promedio|rendimiento de|como juega|partidos|historico de|en los|en las|en la|durante)\b/g," ").replace(/[?¿!¡]/g," ").replace(/\s+/g," ").trim();
   const segments=q.split(/\s+(contra|vs\.?|con|sin)\s+/);
   intent.name=segments.shift()?.trim()||"";
   while(segments.length){const key=segments.shift(),name=segments.shift()?.trim();if(!name)throw Error("Especifica el nombre del rival o compañero.");if(key==="contra"||key.startsWith("vs")){if(intent.opponent)throw Error("Indica un solo rival.");intent.opponent=name;}else{if(intent.teammate)throw Error("Usa un compañero por consulta; puedes añadir un segundo desde la ficha.");intent.teammate=name;intent.group=key==="sin"?"without":"with";}}
   if(!intent.name||intent.name.length>100)throw Error("Escribe el nombre del jugador o equipo.");
   if(intent.window==="h2h"&&!intent.opponent)throw Error("Para H2H incluye «contra» y el rival.");
   return intent;
 }
 let pendingTeammate=null, queryCohort=null, rivalContext=null, quoteKey="", quoteToken=0, quoteIntent=null, quoteSnapshot=null;
 function applyIntent(intent,data){
   if(intent.error)throw Error(intent.error);
   const selected=identify(data.entities,intent.name);if(!selected.item)throw Error(selected.error);
   if(intent.teammate&&(mode!=="player"||!["nba-recent","nba-dunk"].includes($("scope").value)))throw Error("Con/sin compañero está disponible en fichas individuales NBA con registros de participación.");
   const other=intent.opponent?identify(data.opponents,intent.opponent):null;
   if(other&&!other.item)throw Error(other.error);
   if(intent.metric){let key=intent.metric;if(key==="pts"&&!data.metrics.pts&&data.metrics.score&&activeSport==="nba"&&mode!=="player")key="score";if(!Object.hasOwn(data.metrics,key))throw Error("La métrica solicitada no existe en esta fuente y modalidad.");$("metric").value=key;periods();setDefaultLine();updateMetricChips();}
   if(intent.line!==null){$("line").value=intent.line;$("direction").value=intent.direction;}
   if(intent.season){const chosenSeason=intent.season==="latest"?data.seasons[0]:intent.season;if(!chosenSeason||!data.seasons.includes(chosenSeason))throw Error("No existe una temporada guardada para esa selección.");$("season").value=chosenSeason;}
   $("entity").value=selected.item.id;$("opponent").value=other?.item?.id||"";$("venue").value=intent.venue;
   windowSize=intent.window;pressed("windows",windowSize);
   if(intent.season||intent.opponent||intent.venue!=="all")$("advanced-filters").open=true;
   pendingTeammate=intent.teammate?{name:intent.teammate,group:intent.group,identity:$("scope").value+"|"+selected.item.id}:null;
   $("query-status").textContent="Consulta: "+selected.item.label+(selected.approx?" (coincidencia aproximada; verifica el nombre)":"")+" · "+chosen("metric")+" · "+(intent.line===null?"línea de exploración "+fmt(Number($("line").value)):(intent.direction==="over"?"Más de ":"Menos de ")+fmt(intent.line))+" · "+(intent.season?chosen("season"):intent.window==="h2h"?"H2H":intent.window==="all"?"Historial":"L"+intent.window)+(other?" · contra "+other.item.label:"")+(intent.teammate?" · buscando compañero…":"");
 }
 function renderObservedInsights(data,params){
   const root=$("insight-evidence"),section=$("observed-insights"),s=data.summary;root.replaceChildren();section.hidden=!s.observed;
   if(!s.observed)return;
   const addLine=(label,value)=>{const cell=node(root,"div",null,"insight-line");node(cell,"strong",label);node(cell,"span",value);};
   addLine("Evidencia histórica",s.hits+" de "+s.resolved+" resultados resueltos cumplieron la condición ("+pct(s.rate)+"). Promedio "+fmt(s.mean)+"; línea "+fmt(Number(params.line))+".");
   if(s.resolved>0){const margin=params.direction==="over"?s.mean-Number(params.line):Number(params.line)-s.mean;addLine(margin>0?"Promedio favorable frente a la línea":margin<0?"Promedio desfavorable frente a la línea":"Promedio igual a la línea","Diferencia de "+fmt(Math.abs(margin))+" unidades; rango "+fmt(s.min)+"–"+fmt(s.max)+".");}
   const risks=[];if(s.resolved<10)risks.push("muestra pequeña ("+s.resolved+" resueltos)");if(s.missing)risks.push(s.missing+" sin dato");if(s.pushes)risks.push(s.pushes+" iguales a la línea");if(data.partial)risks.push("cobertura parcial");if(data.truncated)risks.push("historial limitado");if(!params.opponent)risks.push("sin filtro contra el rival");risks.push("no confirma disponibilidad ni minutos futuros");
   addLine("Limitaciones y riesgos",risks.join(" · ")+".");
 }

 function prepareContextQuotes(params){
   const ctx=rivalContext, nameParts=chosen("entity").split(" · "),player=nameParts[0],team=nameParts[1];
   const markets={pts:"player_points",reb:"player_rebounds",ast:"player_assists",tpm:"player_threes",pra:"player_points_rebounds_assists"};
   let event=null;
   if(ctx&&ctx.entity===params.entity&&ctx.scope===params.scope&&params.scope==="nba-recent"&&params.mode==="player"&&params.period==="game"&&team&&markets[params.metric]&&ctx.start&&(catalog?.entities||[]).filter(x=>normalizeText(x.label.split(" · ")[0])===normalizeText(player)).length===1){
      const match=(catalog?.events||[]).filter(e=>Date.parse(e.start)===Date.parse(ctx.start)&&Date.parse(e.start)>Date.now()&&
        ((e.away_key===ctx.id&&normalizeText(e.home)===normalizeText(team))||(e.home_key===ctx.id&&normalizeText(e.away)===normalizeText(team))));
      if(match.length===1)event=match[0];
   }
   const request=event?{event,player,metric:markets[params.metric],line:Number(params.line)}:null;
   const key=request?JSON.stringify(request):"";
   $("context-quotes").hidden=!request;
   if(key!==quoteKey){quoteKey=key;quoteIntent=request;quoteSnapshot=null;quoteToken++;$("context-quotes-load").disabled=false;$("context-quotes-result").textContent="Compara solo el mismo partido, jugador, mercado y línea.";}
 }
 $("context-quotes-load").onclick=async()=>{
   if(!quoteIntent)return;
   quoteSnapshot=null;
   const q=quoteIntent, token=++quoteToken,out=$("context-quotes-result"),button=$("context-quotes-load");button.disabled=true;out.textContent="Consultando observaciones guardadas…";
   try{
      const data=await get("props");if(token!==quoteToken)return;
      const rows=(data.rows||[]).filter(r=>normalizeText(r.player)===normalizeText(q.player)&&normalizeText(r.home_team)===normalizeText(q.event.home)&&normalizeText(r.away_team)===normalizeText(q.event.away)&&Date.parse(r.start_time)===Date.parse(q.event.start)&&r.metric.replace(/_alternate$/,"")===q.metric&&r.line===q.line);
      if(rows.length===1){const r=rows[0];quoteSnapshot={key:quoteKey,row:r};out.textContent="Más de: "+fmt(r.over)+" · Menos de: "+fmt(r.under)+" · "+r.book_count+" casas · Precio más antiguo "+time(r.oldest)+" (The Odds API). No es una probabilidad estimada.";}
      else out.textContent=rows.length?"Hay más de una observación equivalente; revisa la pestaña Cuotas para evitar vincular una incorrecta.":"Sin cuota vigente que coincida exactamente con esta ficha. No se inventan precios.";
   }catch(e){if(token===quoteToken)out.textContent="Cuota temporalmente no disponible.";}
   finally{if(token===quoteToken)button.disabled=false;}
 };
 function paintRivalQuick(params){
   const panel=$("rival-quick"),rival=rivalContext&&rivalContext.entity===params.entity&&rivalContext.scope===params.scope?catalog?.opponents.find(x=>x.id===rivalContext.id):null;
   panel.hidden=!rival;if(!rival)return;
   $("rival-h2h").textContent="H2H contra "+rival.label;$("rival-reset").hidden=!params.opponent;
 }
 $("rival-h2h").onclick=()=>{if(!rivalContext)return;const id=rivalContext.id;if(![...$("opponent").options].some(o=>o.value===id))return;$("opponent").value=id;windowSize="h2h";pressed("windows","h2h");$("advanced-filters").open=true;queue();};
 $("rival-reset").onclick=()=>{$("opponent").value="";windowSize="5";pressed("windows","5");queue();};
 $("golden-query-form").onsubmit=e=>{e.preventDefault();const q=$("golden-query").value.trim();if(q)location.assign("/signals/trends/?"+new URLSearchParams({sport:activeSport,scope:$("scope").value,consulta:q}));};
 function currentRequest(){
   return {scope:$("scope").value,mode,entity:$("entity").value,metric:$("metric").value,
      period:$("period").value,window:windowSize,venue:$("venue").value,opponent:$("opponent").value,
      season:$("season").value,line:$("line").value,direction:$("direction").value};
 }
 function schedule(){
   const parent=$("schedule");parent.replaceChildren();
   if(!catalog?.events.length){node(parent,"p","Sin próximos encuentros confirmados en esta fuente. El archivo histórico sigue disponible.","muted");return;}
   for(const event of catalog.events){const b=node(parent,"button",null,"event");node(b,"b",event.home+" — "+event.away);node(b,"small",time(event.start));
     b.onclick=async()=>{navigateWorkspace("#analysis");mode="team";pressed("modes",mode);await loadCatalog(event.home_key,event.away_key);$("analysis").scrollIntoView({behavior:"smooth",block:"start"});};}
 }
 async function loadCatalog(entity, opponent, useArchiveFallback=false, initial=null){
   const t=++catToken; catalog=null;$("metric-shortcuts").replaceChildren();updateNavigation();boardToken++;lastBoardKey="";boardData=null;$("board").replaceChildren();$("board-credit").textContent="";$("board-photo-list").replaceChildren();$("board-photo-credits").hidden=true;$("credit").textContent="";invalidate("Consultando cobertura…");$("status").textContent="Cargando catálogo…";pendingTeammate=null;queryCohort=null;rivalContext=null;
   for(const id of ["entity","opponent","season","metric","period"])$(id).disabled=true;
   $("search").value="";
   try{
     const data=await get("catalog",{scope:$("scope").value,mode});
     if(t!==catToken)return;
     catalog=data;search(entity);$("sc-link").hidden=!data.credit.includes("SportScore");
     fill("opponent",data.opponents,"Cualquiera",opponent);
     fill("season",data.seasons.map(s=>({id:s,label:s})),"Todas");
     fill("metric",Object.entries(data.metrics).map(([id,label])=>({id,label})),null,mode==="player"?(data.metrics.pts?"pts":data.metrics.b_h?"b_h":"passing_yards"):"score");
     if(initial?.metric&&[...$("metric").options].some(o=>o.value===initial.metric))$("metric").value=initial.metric;
     periods();setDefaultLine();updateMetricChips();
     if(initial){
       if(initial.line!==null&&initial.line.trim()&&Number.isFinite(Number(initial.line))&&Math.abs(Number(initial.line))<=10000)$("line").value=Number(initial.line);
       if(["over","under"].includes(initial.direction))$("direction").value=initial.direction;
       if(["5","10","20","all","h2h"].includes(initial.window)){windowSize=initial.window;pressed("windows",windowSize);}
       if(["0","1"].includes(initial.day)){boardDay=initial.day;pressed("board-days",boardDay);}
       // Deep links must not silently select a different player after cache rotation.
       if(entity&&$("entity").value!==entity)$("entity").selectedIndex=-1;
     }
     $("credit").textContent=data.credit+captureCaption(data);
     for(const id of ["opponent","season","metric","period"])$(id).disabled=!$(id).options.length;
     schedule();
     if(initial?.intent){
       try{applyIntent(initial.intent,data);}catch(e){pendingTeammate=null;$("entity").selectedIndex=-1;$("query-status").textContent=e.message;invalidate("Consulta pendiente de una selección verificable. Puedes corregirla o elegir los filtros manualmente.");return;}
     }
     if(initial?.rival&&entity&&data.opponents.some(x=>x.id===initial.rival))rivalContext={id:initial.rival,entity,scope:$("scope").value,start:initial.event};
     if(!data.entities.length||!Object.keys(data.metrics).length){
       const fallback=sports[activeSport]?.archive;
       if(useArchiveFallback&&fallback&&fallback!==$("scope").value&&[...$("scope").options].some(o=>o.value===fallback)&&mode!=="player"){
         $("scope").value=fallback;return loadCatalog(undefined,undefined,false);
       }
       node($("board"),"p","Sin muestra verificable en esta vista.","muted");
       $("status").textContent="Cobertura no disponible para esta selección.";
       invalidate(data.archive_state==="unavailable"?"El archivo individual MLB no puede consultarse en este momento. No se muestran datos sin verificar.":data.archive_state==="empty"?"El archivo individual MLB aún no tiene registros guardados dentro de la ventana histórica.":mode==="player"?"No hay registros individuales verificables en esta fuente. Selecciona otra fuente con cobertura individual.":"Sin datos confirmados en esta fuente. Elige otro archivo histórico.");
       return;
     }
     $("status").textContent=data.partial?"Cobertura parcial de la fuente.":"Catálogo disponible.";
     await loadSeries();
   }catch(e){if(t===catToken){$("status").textContent=e.message;invalidate("No fue posible cargar esta fuente.");}}
 }
 const state=(v,line,direction)=>v===null?"na":v===line?"push":(direction==="over"?v>line:v<line)?"hit":"miss";
 function stat(parent,label,value,note,primary=false){const box=node(parent,"div",null,"stat"+(primary?" primary":""));node(box,"small",label);node(box,"strong",value);node(box,"span",note);}
 function renderShotMix(mix){
    const section=$("shotmix");section.hidden=!mix;
    if(!mix)return;
    const w=mix.window,s=mix.season;
    $("mix-coverage").textContent=w.complete+" de "+w.games+" partidos con tiros completos en la ventana · Temporada "+(mix.season_id||"—")+": "+s.complete+" de "+s.games+" sin filtros de sede o rival.";
    const bar=$("mixbar"),rows=$("mix-rows");bar.replaceChildren();rows.replaceChildren();
    const total=w.parts.reduce((n,p)=>n+(p.points??0),0);
    bar.hidden=!w.complete||total<=0;
    const kinds={two:["Dobles","two-shot"],three:["Triples","three-shot"],free:["Libres","free-shot"]};
    for(const part of w.parts){
      const [name,cls]=kinds[part.kind],season=s.parts.find(x=>x.kind===part.kind);
      if(total>0&&part.points>0){const seg=node(bar,"span",part.points/total>=.12?fmt(part.points):"",cls);seg.style.flex=String(part.points);seg.title=name+": "+fmt(part.points)+" puntos por partido";}
      const tr=node(rows,"tr"),label=node(tr,"td");node(label,"i",null,"mix-key "+cls);node(label,"strong",name);
      for(const x of [part,season]){const td=node(tr,"td");node(td,"strong",x?.points===null||x?.points===undefined?"—":fmt(x.points)+" pts");node(td,"small",x?.attempts===null||x?.attempts===undefined?"Sin dato":fmt(x.attempts)+" int. · "+pct(x.accuracy));}
    }
 }
 let profileToken=0, profileIdentity="", profileData=null, profileParams=null;
 // Original Golden editorial illustration, generated from the CC0 source by Hameltion.
 // Exact source path + player name gates the pilot; never substitutes another real athlete.


 const approvedPortrait=p=>p&&typeof p.url==="string"&&/^\/signals\/portraits\/[a-z0-9-]+\.jpg$/.test(p.url)&&typeof p.author==="string"&&typeof p.license==="string"&&typeof p.source==="string"&&p.source.startsWith("https://commons.wikimedia.org/wiki/File:")&&typeof p.license_url==="string"&&p.license_url.startsWith("https://creativecommons.org/");
 const artUrl=p=>approvedPortrait(p)&&p.illustration?.kind==="ai-editorial"&&typeof p.illustration.url==="string"&&/^\/signals\/portraits\/art-[a-z0-9-]+\.jpg$/.test(p.illustration.url)&&p.illustration.url===p.url.replace("/portraits/","/portraits/art-")?p.illustration.url:null;
 let preferOriginalPortrait=false;
 function paintPortrait(data){
   const photo=$("profile-photo"),credit=$("profile-credit");
   photo.replaceChildren();credit.replaceChildren();
   const original=data.portrait;
   if(!approvedPortrait(original)){node(photo,"div",initials(data.name||chosen("entity")),"profile-photo-fallback");credit.textContent="Retrato autorizado no disponible.";return;}
   const art=artUrl(original);
   const illustrated=!!art&&!preferOriginalPortrait;
   const pic=node(photo,"img",null,"profile-portrait");pic.src=illustrated?art:original.url;
   pic.alt=(illustrated?"Ilustración editorial de ":"Fotografía de ")+data.name;
   pic.dataset.illustration=illustrated?"true":"false";
   pic.onerror=()=>{if(!photo.contains(pic))return;if(illustrated){preferOriginalPortrait=true;paintPortrait(data);}else{photo.replaceChildren();node(photo,"div",initials(data.name),"profile-photo-fallback");}};
   node(credit,"span",(illustrated?"Ilustración IA, no oficial. Foto base: ":"Foto: ")+original.author+" · ");
   node(credit,"a",original.license).href=original.license_url;node(credit,"span"," · ");node(credit,"a","Fuente").href=original.source;
   if(art){
      const toggle=node(credit,"button",illustrated?"Ver foto original":"Ver ilustración","link-button");toggle.type="button";
      toggle.onclick=()=>{preferOriginalPortrait=!preferOriginalPortrait;paintPortrait(data);};
   }
 }
 const profileZone={restricted_area:"Área restringida",paint:"Pintura",midrange:"Media distancia",corner_3:"Triple de esquina",above_break_3:"Triple sobre el arco"};
 const pairStates=[["p","Jugó"],["a","No jugó"],["u","No consta"]];
 function exportGroup(){
   const key=$("profile-group").value;
   return profileData?.pair_groups?.[key]||profileData?.groups?.[key]||profileData?.all;
 }
 function pairLabel(a,b){return "1.º "+a.toLowerCase()+" · 2.º "+b.toLowerCase();}
 function updatePairButtons(){
   $("profile-cohorts").querySelectorAll("button[data-pair]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.pair===$("profile-group").value)));
 }
 function pairMatrix(data){
   if(!data.pair_groups)return;
   const panel=node($("profile-cohorts"),"section",null,"profile-pair");
   node(panel,"h4","Comparación exacta de dos compañeros");
   const names=[$("profile-teammate"),$("profile-teammate2")].map(el=>el.selectedOptions[0]?.textContent?.split(" · ")[0]||"Compañero");
   node(panel,"p","Filas: "+names[0]+" (1.º) · Columnas: "+names[1]+" (2.º). Toca una celda para ver sus partidos y jugadas.","profile-note");
   const table=node(panel,"table",null,"profile-table profile-pair-table");
   table.setAttribute("aria-label","Participación de los dos compañeros");
   const head=node(node(table,"thead"),"tr");
   node(head,"th","1.º / 2.º");
   for(const [,label] of pairStates)node(head,"th",label).scope="col";
   const body=node(table,"tbody");
   for(const [a,first] of pairStates){
     const tr=node(body,"tr");node(tr,"th",first).scope="row";
     for(const [b,second] of pairStates){
       const key="pair_"+a+b,g=data.pair_groups[key],td=node(tr,"td");
       const button=node(td,"button",null,"pair-cell");
       button.type="button";button.dataset.pair=key;button.setAttribute("aria-pressed","false");
       button.setAttribute("aria-label",pairLabel(first,second)+" · "+g.games+" partidos");
       node(button,"b",g.games+" PJ");
       node(button,"span",g.summary.observed?fmt(g.summary.mean)+" "+(metricNames[profileParams.metric]||"prom."):"Sin dato");
       node(button,"small","n="+g.summary.observed);
       button.onclick=()=>{$("profile-group").value=key;paintProfileBars();paintProfileEvents();};
     }
   }
   node(panel,"p","Media de la métrica elegida; n = partidos con esa métrica registrada. Las celdas son excluyentes. No consta no equivale a ausencia ni lesión.","profile-note");
 }
 function updateExport(){ $("profile-export").disabled=!exportGroup()?.summary?.observed; }
 function paintProfileBars(){
   updateExport();updatePairButtons();
   const g=exportGroup(),out=$("profile-bars");out.replaceChildren();
   if(!g?.series.length){node(out,"p","No hay partidos confirmados en este grupo.","muted");return;}
   const max=Math.max(1,...g.series.map(r=>r.value??0));
   for(const r of [...g.series].reverse()){
      const cell=node(out,"div");node(cell,"b",fmt(r.value));const meter=node(cell,"div",null,"meter");
      const bar=node(meter,"i",null,state(r.value,Number(profileParams.line),profileParams.direction));bar.style.height=Math.max(3,100*(r.value??0)/max)+"%";
      node(cell,"span",date(r.day).slice(0,5));cell.title=r.opponent+" · "+fmt(r.minutes)+" min";
   }
 }
 function paintMinuteScenario(panel,group,labels){
   const section=node(panel,"section",null,"profile-scenario");
   node(section,"h4","Escenarios de minutos");
   const key=profileParams?.metric==="to"?"tov":profileParams?.metric;
   const label=labels.find(([k])=>k===key)?.[1],rate=group.productivity?.[key];
   if(!label||!Number.isInteger(rate?.games)||rate.games<1||!Number.isFinite(rate.minutes)||rate.minutes<=0||
      !Number.isFinite(rate.per36)||rate.per36<0){
      node(section,"p","Sin una tasa por minuto válida para la métrica seleccionada.","profile-note");return;
   }
   const observed=rate.minutes/rate.games;
   node(section,"p",label+" · "+rate.games+(rate.games===1?" partido":" partidos")+" · "+fmt(rate.minutes)+" min válidos · "+fmt(observed)+" min/PJ."+(rate.small_sample?" Muestra limitada.":""),"profile-note");
   const control=node(section,"label",null,"label");
   control.htmlFor="profile-scenario-minutes";
   const labelText=node(control,"span");
   const input=node(control,"input");
   input.id="profile-scenario-minutes";input.type="range";input.min="5";input.max="44";input.step="1";
   input.value=String(Math.max(5,Math.min(44,Math.round(observed))));
   input.setAttribute("aria-label","Minutos hipotéticos del escenario central");
   const cards=node(section,"div",null,"profile-scenario-grid");cards.setAttribute("aria-live","polite");
   function draw(){
      const center=Number(input.value);
      if(!Number.isFinite(center)||center<5||center>44)return;
      labelText.textContent="Minutos hipotéticos: "+center;
      cards.replaceChildren();
      for(const mins of [center-4,center,center+4]){
         const cell=node(cards,"div",null,"profile-scenario-card"+(mins===center?" central":""));
         cell.dataset.minutes=String(mins);
         node(cell,"small",mins+" min");
         node(cell,"strong",fmt(rate.per36*mins/36));
         node(cell,"span",label);
      }
   }
   input.oninput=draw;draw();
   node(section,"p","Sensibilidad = tasa observada por 36 min × minutos hipotéticos ÷ 36. Supone ritmo constante; no estima el tiempo real de juego, el resultado futuro ni su probabilidad.","profile-note");
 }
 function paintExtraLog(panel,log){
   if(!log?.games?.length)return;
   const toggle=node(panel,"button","Historial individual · "+log.games.length+" actuaciones");
   toggle.type="button";
   const box=node(panel,"div");box.hidden=true;
   toggle.setAttribute("aria-expanded","false");
   toggle.onclick=()=>{box.hidden=!box.hidden;toggle.setAttribute("aria-expanded",String(!box.hidden));};
   node(box,"p","DunkAPI · Último partido guardado "+date(log.through)+". Historial parcial con filtros propios. Cada actuación se cuenta una sola vez.","profile-note");
   if(log.conflicts)node(box,"p","Partidos excluidos por diferencias entre registros · "+log.conflicts,"profile-note");
   const label=node(box,"label","Temporada ");
   const select=node(label,"select");
   const season=g=>Number(g.day.slice(0,4))-(Number(g.day.slice(5,7))<7?1:0);
   const years=[...new Set(log.games.map(season))].sort((a,b)=>b-a);
   select.add(new Option("Todas",""));
   for(const y of years)select.add(new Option(y+"–"+String(y+1).slice(-2),String(y)));
   const span=node(node(box,"label"," Muestra "),"select");
   for(const n of [0,5,10,20])span.add(new Option(n?"Últimos "+n:"Todos",String(n)));
   const venue=node(node(box,"label"," Sede "),"select");
   for(const [v,title] of [["","Todas"],["home","Local"],["away","Visitante"]])venue.add(new Option(title,v));
   const metric=profileParams.metric, caption=metricNames[metric]||metric;
   const line=node(node(box,"label"," Línea de "+caption+" "),"input");
   line.type="number";line.step="0.5";line.min="0";line.value=profileParams.line??"";line.style.width="6em";
   const value=g=>{
     const keys=({pra:["pts","reb","ast"],pr:["pts","reb"],pa:["pts","ast"],ra:["reb","ast"],
                  "2pm":["fgm","tpm"],"2pa":["fga","tpa"]})[metric]||[metric];
     if(!keys.every(k=>Number.isFinite(g[k])))return null;
     return keys.reduce((a,k,i)=>a+(i&&metric.startsWith("2")?-g[k]:g[k]),0);
   };
   const body=node(box,"div");
   function draw(){
     const rows=log.games.filter(g=>(!select.value||season(g)===Number(select.value))
       &&(!venue.value||g.home===(venue.value==="home"))).slice(0,Number(span.value)||undefined);
     body.replaceChildren();
     if(!rows.length){node(body,"p","Sin actuaciones para estos filtros.");return;}
     const values=rows.map(value).filter(Number.isFinite);
     if(values.length){
       const mean=values.reduce((a,b)=>a+b,0)/values.length;
       const sd=Math.sqrt(values.reduce((a,b)=>a+(b-mean)**2,0)/values.length);
       node(body,"p",caption+" · Media "+fmt(mean)+" · Desviación "+fmt(values.length>1?sd:null)+" · Con dato "+values.length+"/"+rows.length);
       if(Number.isFinite(line.valueAsNumber)&&line.valueAsNumber>=0){
         const cut=line.valueAsNumber,over=profileParams.direction==="over";
         const hits=values.filter(v=>over?v>cut:v<cut).length;
         const decisions=values.filter(v=>v!==cut).length;
         node(body,"p",(over?"Más de ":"Menos de ")+fmt(cut)+" · "+hits+"/"+decisions+" · "+pct(decisions?hits/decisions:null)+" · Empates excluidos "+(values.length-decisions));
       }
     }else node(body,"p","Sin datos de "+caption);
     const avg=k=>fmt(rows.reduce((sum,g)=>sum+g[k],0)/rows.length);
     node(body,"p",rows.length+" PJ · Medias "+avg("minutes")+" MIN · "+avg("pts")+" PTS · "+avg("reb")+" REB · "+avg("ast")+" AST");
     const scroll=node(body,"div");scroll.style.cssText="max-height:340px;overflow:auto";
     const table=node(scroll,"table",null,"profile-table"),head=node(node(table,"thead"),"tr");
     const columns=[...new Set([metric,"minutes","pts","reb","ast","tpm"])];
     node(head,"th","Fecha y rival");
     for(const k of columns)node(head,"th",metricNames[k]||k);
     const tb=node(table,"tbody");
     for(const g of rows){
       const tr=node(tb,"tr"),cell=node(tr,"th",date(g.day));
       node(cell,"small",(g.home?"vs. ":"en ")+g.opponent);
       node(cell,"small",({box:"Ficha",log:"Historial",both:"Ambos"})[g.origin]||"DunkAPI");
       for(const k of columns)node(tr,"td",fmt(k===metric?value(g):g[k]));
     }
   }
   select.onchange=span.onchange=venue.onchange=line.oninput=draw;draw();
 }
 function paintPatterns(panel,group){
   const v=group.patterns,s=group.summary;
   if(!v||!s)return;
   const metric=metricNames[profileParams.metric]||chosen("metric");
   const toggle=node(panel,"button","Regularidad, minutos y rival · "+metric);
   toggle.type="button";
   const box=node(panel,"div",null,"profile-patterns");
   box.id="profile-patterns";
   box.hidden=true;
   toggle.setAttribute("aria-controls",box.id);
   toggle.setAttribute("aria-expanded","false");
   toggle.onclick=()=>{
     box.hidden=!box.hidden;
     toggle.setAttribute("aria-expanded",String(!box.hidden));
   };
   const note=text=>node(box,"p",text,"profile-note");
   const row=(label,value)=>{
     const el=node(box,"div",null,"profile-event-row");
     node(el,"span",label);node(el,"b",value);
   };
   const split=(label,x)=>{
     if(x?.observed)row(label,fmt(x.mean)+" · n="+x.observed+" · "+(x.resolved?x.hits+"/"+x.resolved:"sin resolver"));
   };
   note("Media · partidos con dato · cumplimiento "+(profileParams.direction==="over"?"por encima de ":"por debajo de ")+fmt(Number(profileParams.line))+". Se excluyen empates del último cociente.");
   row("Cumplimiento histórico",s.resolved?s.hits+"/"+s.resolved+" · "+pct(s.rate):"Sin casos resueltos");
   row("Desviación estándar",fmt(v.spread)+" · n="+s.observed);
   row("Mediana y rango",fmt(s.median)+" · "+fmt(s.min)+" a "+fmt(s.max));
   if(v.field)row("Intentos de campo",pct(1-v.three/v.field)+" dobles · "+pct(v.three/v.field)+" triples · n="+v.field);
   node(box,"h4","Minutos y rotación");
   row("Bajó al menos un 20%",v.drop_games?v.drops+"/"+v.drop_games+" · "+pct(v.drops/v.drop_games):"Sin base previa");
   note("Compara cada actuación con la mediana de las cinco previas observadas en el mismo equipo, dentro de 30 días. La frecuencia no predice la próxima rotación.");
   split("De titular",v.starting);split("Desde la banca",v.bench);
   if(!v.starting.observed&&!v.bench.observed)note("Sin titularidad verificada para esta métrica.");
   for(const [key,label] of [["starting","titular"],["bench","suplente"]]){
     const r=group.events?.rotations?.[key];
     if(r?.n)row("Primer cambio como "+label,r.clock==null?"Muestra corta · n="+r.n:
       "1C "+Math.floor(r.clock/60)+":"+String(r.clock%60).padStart(2,"0")+" · n="+r.n);
   }
   note("Primer cambio observado en el primer cuarto. Se muestra la mediana del reloj desde tres partidos con sustituciones y rol verificados.");
   if(group.peer_starts){
     const start=group.peer_starts,absent=profileData.groups.without.summary;
     split("Compañero titular",start);split("Compañero sin jugar",absent);
     if(Math.min(start.observed,absent.observed)>=5)row("Diferencia de medias",fmt(start.mean-absent.mean));
     else note("Se necesitan cinco observaciones por grupo para comparar al compañero como titular y sin jugar.");
   }
   node(box,"h4","Calendario y defensa");
   split("Días consecutivos",v.back_to_back);split("Un día entre fechas",v.one_day_gap);split("De 2 a 6 días entre fechas",v.long_gap);
   note("Días entre partidos observados del equipo. Puede faltar algún encuentro. No mide el descanso personal.");
   if(v.allowed5!=null){
     note("Referencia del rival más reciente del grupo: "+fmt(v.allowed5)+" puntos recibidos de media en cinco partidos anteriores de los últimos 30 días.");
     if(v.similar?.observed)split("Rivales a ±3 puntos",v.similar);
     else note("Sin otros partidos comparables dentro del grupo.");
   }else note("Faltan cinco resultados previos del rival en 30 días para comparar defensas.");
 }
 function paintProfileRates(group){
   const panel=$("profile-role");panel.replaceChildren();
   if(!group)return;
   paintExtraLog(panel,group.player_log);
   paintPatterns(panel,group);
   node(panel,"h4","Productividad por 36 minutos");
   const labels=[["pts","Puntos"],["reb","Rebotes"],["ast","Asistencias"],["tpm","Triples"],
      ["oreb","Reb. ofensivos"],["dreb","Reb. defensivos"],["stl","Robos"],["blk","Tapones"],
      ["tov","Pérdidas"],["pra","PRA"]];
   if(!labels.some(([key])=>group.productivity?.[key]?.games)){
      node(panel,"p","Sin estadísticas y minutos válidos en este grupo.","muted");return;
   }
   node(panel,"p","Cuenta total ÷ minutos válidos × 36. La media por partido usa exactamente la misma muestra de cada métrica.","profile-note");
   const table=node(panel,"table",null,"profile-table profile-rate-table");
   table.setAttribute("aria-label","Producción por partido y por 36 minutos de la muestra seleccionada");
   const head=node(node(table,"thead"),"tr");
   for(const label of ["Métrica","Por partido","Por 36 min","Muestra"])node(head,"th",label);
   const body=node(table,"tbody");
   for(const [key,label] of labels){
      const v=group.productivity?.[key],row=node(body,"tr");row.dataset.metric=key;
      node(row,"th",label);
      node(row,"td",fmt(v?.per_game));
      const rateCell=node(row,"td");
      node(rateCell,"span",fmt(v?.per36),"profile-rate-value");
      if(Number.isFinite(v?.per_minute))node(rateCell,"small",v.per_minute.toLocaleString("es-CO",{maximumFractionDigits:3})+"/min");
      const sample=node(row,"td",v?.games?v.games+"/"+group.games+" PJ":"—");
      if(v?.games){node(sample,"small",fmt(v.minutes)+" min");if(v.small_sample)node(sample,"small","Muestra limitada","profile-rate-small");}
      else node(sample,"small","Sin dato");
   }
   node(panel,"p","Muestra limitada: menos de 5 partidos válidos o 60 minutos. Normalización descriptiva, no proyección de puntos ni prueba causal de una ausencia.","profile-note");
   paintMinuteScenario(panel,group,labels);
 }
 function paintProfileEvents(){
   const data=profileData,group=exportGroup(),grid=$("profile-events");
   grid.replaceChildren();
   paintProfileRates(group);
   if(!data||!group){$("profile-event-sample").textContent="";return;}
   const label=data.groups?$("profile-group").selectedOptions[0]?.textContent:"Toda la muestra";
   $("profile-event-sample").textContent=label+" · "+group.games+(group.games===1?" partido.":" partidos.")+" Cada métrica indica su propia cobertura; no se mezclan fuentes ni grupos.";
   const shotsBox=node(grid,"div");node(shotsBox,"h4","Tiro por partido (box score)");
   node(shotsBox,"p","Anotados / intentados por partido · porcentaje sobre intentos observados.","profile-note");
   for(const [kind,name] of [["field","Tiros de campo"],["two","Dobles"],["three","Triples"],["free","Libres"]]){
      const v=group.shooting?.[kind],row=node(shotsBox,"div",null,"profile-event-row"),left=node(row,"span",name);
      node(left,"small",v?.games?v.games+"/"+group.games+" partidos":"Sin dato","profile-note");
      node(row,"b",v?.games?fmt(v.made_per_game)+"/"+fmt(v.attempts_per_game)+" · "+pct(v.accuracy):"—");
   }
   const e=group.events;
   if(!e){node(grid,"div","Contexto de jugadas no disponible para esta selección.","muted");return;}
   const shots=node(grid,"div");node(shots,"h4","Tiros por zona");node(shots,"p",e.shot_games+"/"+group.games+" partidos reconciliados con box score","profile-note");
   if(!e.shot_games)node(shots,"p","Sin jugadas con ubicación verificadas en esta fuente.","muted");
   else if(!Object.keys(e.zones).length)node(shots,"p","Sin intentos de campo en los partidos reconciliados.","muted");
   else{
     const map=node(shots,"div",null,"zone-display");map.setAttribute("aria-label","Zonas de tiro agrupadas, no coordenadas individuales");
     for(const [zone,name] of [["restricted_area","Área restringida"],["paint","Pintura"],["midrange","Media distancia"],["corner_3","Esquinas (ambas)"],["above_break_3","Sobre el arco"]]){
       const v=e.zones[zone],cell=node(map,"div",name,"zone-cell");cell.dataset.zone=zone;
       if(v?.attempts){cell.style.background="rgba(232,189,89,"+(.08+.35*Math.min(1,v.made/v.attempts))+")";node(cell,"b",v.made+"/"+v.attempts);node(cell,"small",pct(v.made/v.attempts));}
       else node(cell,"b","—");
     }
     node(shots,"p","Anotados/intentos. No representa posiciones exactas.","profile-note");
   }
   const assist=node(grid,"div");node(assist,"h4","A quién asiste");node(assist,"p",e.assist_games+"/"+group.games+" partidos reconciliados"+(e.assist_games?" · "+e.assists_total+" asistencias":""),"profile-note");
   const recipients=Object.values(e.recipients).sort((a,b)=>b.count-a.count||a.name.localeCompare(b.name));
   if(!recipients.length)node(assist,"p",e.assist_games?(e.assists_total?"Destinatarios sin identidad verificable.":"Sin asistencias registradas en estos partidos."):"Sin destinatarios verificados.","muted");
   for(const item of recipients){const row=node(assist,"div",null,"profile-event-row");node(row,"span",item.name);node(row,"b",item.count+" · "+pct(e.assists_total?item.count/e.assists_total:null));}
   if(e.unmapped_assists){const row=node(assist,"div",null,"profile-event-row");node(row,"span","Identidad no verificable");node(row,"b",e.unmapped_assists);}
   const rebound=node(grid,"div");node(rebound,"h4","Contexto del rebote");node(rebound,"p","Zona del tiro fallado inmediatamente anterior; no es la ubicación del rebote.","profile-note");
   node(rebound,"p",e.rebound_games+"/"+group.games+" partidos con contexto"+(e.rebound_games?" · "+e.rebounds_linked+"/"+e.rebounds_total+" rebotes vinculados":""),"profile-note");
   if(!e.rebound_games)node(rebound,"p","Sin contexto espacial verificado. Consulta rebotes ofensivos y defensivos.","muted");
   for(const [zone,n] of Object.entries(e.rebound_context)){const row=node(rebound,"div",null,"profile-event-row");node(row,"span",profileZone[zone]||zone);node(row,"b",n);}
   if(profileParams?.scope==="nba-dunk")node(rebound,"p","Jugadas DunkAPI limitadas por créditos; no hay coordenadas reales del rebote confirmadas.","profile-note");
 }
 async function loadProfile(params,reset=false,prepared=null){
   const token=++profileToken,section=$("player-profile"),active=params.mode==="player"&&["nba-recent","nba-dunk"].includes(params.scope);
   section.hidden=!active;$("profile-export").disabled=true;profileData=null;if(!active)return;
   const identity=params.scope+"|"+params.entity;
   if(reset||identity!==profileIdentity){preferOriginalPortrait=false;profileIdentity=identity;$("profile-teammate").replaceChildren();node($("profile-teammate"),"option","Elegir jugador").value="";$("profile-min").value="0";fill("profile-teammate2",[],"Ninguno");$("profile-teammate2").disabled=true;}
   const teammate=prepared?.selected??$("profile-teammate").value, teammate2=prepared?.selected2??(teammate?$("profile-teammate2").value:""), min_minutes=prepared?String(prepared.min_minutes):$("profile-min").value||"0";
   $("profile-status").textContent="Consultando perfil…";$("profile-cohorts").replaceChildren();$("profile-cohort-chart").hidden=true;$("profile-event-sample").textContent="";
   $("profile-kpis").replaceChildren();$("profile-role").replaceChildren();$("profile-events").replaceChildren();$("profile-photo").replaceChildren();$("profile-credit").replaceChildren();$("profile-name").textContent=chosen("entity");$("profile-team").textContent="";
   try{
      const data=prepared||await get("player-profile",{...params,min_minutes,teammate,teammate2});
      if(token!==profileToken||identity!==currentRequest().scope+"|"+currentRequest().entity)return;
      profileData=data;profileParams=params;
      $("profile-name").textContent=data.name||chosen("entity");$("profile-team").textContent=data.teams.join(" · ")||"Sin partidos en esta selección";
      paintPortrait(data);
      for(const [k,label] of [["pts","Puntos"],["reb","Rebotes"],["ast","Asistencias"],["minutes","Minutos"],["tpm","Triples"],["pra","PRA"],["oreb","Reb. ofensivos"],["dreb","Reb. defensivos"]]){
        const v=data.all.stats[k];stat($("profile-kpis"),label,fmt(v.mean),v.n+" partidos");
      }
      const teammateOption=x=>({id:x.id,label:x.label+" · "+
        (x.coverage?x.coverage.with+" con / "+x.coverage.without+" sin jugar":
          x.shared+" PJ juntos")+(data.suggested_teammate?.id===x.id?" · sugerido":"")});
      fill("profile-teammate",data.teammates.map(teammateOption),"Elegir jugador",teammate);
       if(prepared&&queryCohort?.identity===identity){
         $("player-profile").querySelector("details").open=true;
         $("profile-min").value=String(data.min_minutes);
       }
      if(teammate&&!data.teammates.some(x=>x.id===teammate)){const opt=node($("profile-teammate"),"option","Compañero anterior · sin registro");opt.value=teammate;$("profile-teammate").value=teammate;}
      const options2=data.teammates.filter(x=>x.id!==teammate).map(teammateOption);
      fill("profile-teammate2",options2,"Ninguno",teammate2);$("profile-teammate2").disabled=!teammate;
      if(teammate2&&!options2.some(x=>x.id===teammate2)){const opt=node($("profile-teammate2"),"option","Compañero anterior · sin registro");opt.value=teammate2;$("profile-teammate2").value=teammate2;}
      $("profile-status").textContent=data.all.games+" partidos jugados · mínimo "+data.min_minutes+" min. Ausencia confirmada = registro explícito de no participación; sin registro no significa lesión. No mide minutos simultáneos en cancha.";
      if(data.cohort_min_games){
        const suggestion=data.suggested_teammate;
        $("profile-status").textContent+=suggestion?
          " Comparación sugerida: "+suggestion.label+" ("+suggestion.coverage.with+
          " con / "+suggestion.coverage.without+" sin jugar; "+
          suggestion.coverage.unknown+" sin confirmar"+(suggestion.minutes_mean!=null?
            " · "+fmt(suggestion.minutes_mean)+" min medios del compañero cuando jugó":"")+
          "). Selección por cobertura, no por rendimiento.":
          " Ningún compañero tiene "+data.cohort_min_games+
          " partidos con dato válido en cada grupo; amplía la ventana si hay más historial.";
      }
      if(data.groups){
         const table=node($("profile-cohorts"),"table",null,"profile-table"),head=node(node(table,"thead"),"tr");
         for(const label of ["Métrica",teammate2?"Con ambos":"Con",teammate2?"Faltó alguno":"Sin jugar","No consta"])node(head,"th",label);
         const body=node(table,"tbody");
         const total=node(body,"tr");node(total,"th","Partidos");
         for(const k of ["with","without","unknown"])node(total,"td",data.groups[k].games);
         for(const [k,label] of [["pts","PTS"],["reb","REB"],["ast","AST"],["tpm","3PM"],["minutes","MIN"]]){
            const tr=node(body,"tr");node(tr,"th",label);for(const typ of ["with","without","unknown"]){const v=data.groups[typ].stats[k],td=node(tr,"td",fmt(v.mean));node(td,"small","n="+v.n);}
         }
         for(const [k,label] of [["pts","PTS / 36 min"],["reb","REB / 36 min"],["ast","AST / 36 min"]]){
            const tr=node(body,"tr");node(tr,"th",label);
            for(const typ of ["with","without","unknown"]){
               const v=data.groups[typ].productivity?.[k],td=node(tr,"td",fmt(v?.per36),"profile-rate-value");
               node(td,"small",v?.games?"n="+v.games+" · "+fmt(v.minutes)+" min":"Sin dato");
               if(v?.small_sample)node(td,"small","Muestra limitada","profile-rate-small");
            }
         }
         for(const [kind,label] of [["field","TC"],["two","2P"],["three","3P"],["free","TL"]]){
            const tr=node(body,"tr");node(tr,"th",label+" A/I");
            for(const typ of ["with","without","unknown"]){
              const v=data.groups[typ].shooting?.[kind],td=node(tr,"td",v?.games?fmt(v.made_per_game)+"/"+fmt(v.attempts_per_game):"—");
              node(td,"small",v?.games?pct(v.accuracy)+" · n="+v.games:"Sin dato");
            }
         }
         const rate=node(body,"tr");node(rate,"th","Frecuencia histórica");
         for(const k of ["with","without","unknown"]){const g=data.groups[k].summary,td=node(rate,"td",pct(g.rate));node(td,"small",g.hits+"/"+g.resolved);}
         node($("profile-cohorts"),"p","A/I = anotados/intentos por partido; % sobre intentos observados; n = partidos válidos. Tasas por 36 minutos sobre los minutos de esa métrica; no prueban impacto causal.","profile-note");
         $("profile-cohort-chart").hidden=false;
         const selectedGroup=prepared&&queryCohort?.identity===identity?queryCohort.group:$("profile-group").value;
         const groups=[{id:"with",label:teammate2?"Con ambos":"Con compañero"},
           {id:"without",label:teammate2?"Alguno no jugó (confirmado)":"No jugó (confirmado)"},
           {id:"unknown",label:"Sin registro"},{id:"all",label:"Toda la muestra"}];
         if(data.pair_groups)for(const [a,first] of pairStates)for(const [b,second] of pairStates)
           groups.push({id:"pair_"+a+b,label:pairLabel(first,second)});
         fill("profile-group",groups,null,selectedGroup);
         pairMatrix(data);
         paintProfileBars();
      }
      paintProfileEvents();
      updateExport();
   }catch(e){if(token===profileToken)$("profile-status").textContent="Perfil no disponible: "+e.message;}
 }
 async function exportProfile(){
   const data=profileData,params=profileParams,g=exportGroup();
   if(!data||!params||!g?.summary?.observed)return;
   const live=currentRequest();if(Object.keys(params).some(k=>params[k]!==live[k]))return;
   const btn=$("profile-export");btn.disabled=true;
   try{
      const canvas=document.createElement("canvas");canvas.width=1080;canvas.height=1530;
      const c=canvas.getContext("2d");
      if(!c)throw Error("Canvas no disponible");
      const colors={gold:"#e8bd59",text:"#f1f4f8",muted:"#abb6c4",line:"#35404c",bg:"#0d1117",accent:"#161e28"};
      const rect=(x,y,w,h,color)=>{c.fillStyle=color;c.fillRect(x,y,w,h);};
      const text=(v,x,y,max=960,size=24,weight=500,color=colors.text,align="left")=>{
        c.font=weight+" "+size+"px system-ui, sans-serif";while(c.measureText(String(v)).width>max&&size>11)c.font=weight+" "+(--size)+"px system-ui, sans-serif";
        c.fillStyle=color;c.textAlign=align;c.fillText(String(v),x,y,max);c.textAlign="left";
      };
      const lines=(v,x,y,max,size=18,color=colors.muted,limit=4)=>{
        const result=[];let row="";c.font="500 "+size+"px system-ui, sans-serif";
        for(const ch of String(v)){if(c.measureText(row+ch).width>max){result.push(row);row=ch;}else row+=ch;}if(row)result.push(row);
        result.slice(0,limit).forEach((value,i)=>text(value,x,y+i*(size+5),max,size,500,color));
        return y+Math.min(result.length,limit)*(size+5);
      };
      rect(0,0,1080,1530,colors.bg);rect(0,0,1080,9,colors.gold);
      const grad=c.createLinearGradient(0,0,1080,425);grad.addColorStop(0,"#252219");grad.addColorStop(1,"#121a24");
      rect(25,30,1030,360,grad);
      text("GOLDEN PLAYERS  /  NBA",54,80,685,26,800,colors.gold);
      text(data.name||$("profile-name").textContent,54,157,650,55,850);
      text(data.teams.join(" · ")||"Equipo no confirmado",54,200,650,29,650,colors.muted);
      const pic=$("profile-photo").querySelector("img");let usedPhoto=false,usedIllustration=false;
      if(pic?.complete&&pic.naturalWidth&&data.portrait){
        rect(750,72,275,282,"#202936");
        const scale=Math.min(275/pic.naturalWidth,282/pic.naturalHeight),w=pic.naturalWidth*scale,h=pic.naturalHeight*scale;
        c.drawImage(pic,750+(275-w)/2,72+(282-h)/2,w,h);usedPhoto=true;usedIllustration=pic.dataset.illustration==="true";
      }else{text(initials(data.name),890,248,240,86,850,colors.gold,"center");text("Foto no disponible",890,300,240,17,500,colors.muted,"center");}
      if(usedIllustration)text("Ilustración IA · no oficial",890,378,270,17,650,colors.gold,"center");
      const comp=[$("profile-teammate"),$("profile-teammate2")].filter(el=>el.value).map(el=>el.selectedOptions[0]?.textContent?.split(" · ")[0]||"Compañero");
      const subset=data.groups?$("profile-group").selectedOptions[0]?.textContent:"Todos los partidos de la ventana";
      text(subset||"Muestra histórica",54,252,650,24,700,colors.gold);
      if(comp.length)text(comp.join(" + "),54,285,650,24,600);
      const labelWindow=params.window==="all"?"Todos":params.window==="h2h"?"H2H":"L"+params.window;
      text(labelWindow+" · "+g.games+" PJ · mín. "+data.min_minutes+" min",54,326,650,24,600);
      text((params.venue==="home"?"Local":params.venue==="away"?"Visitante":"Ambas sedes")+(params.opponent?" · Rival: "+chosen("opponent"):"")+(params.season?" · "+params.season:""),54,359,650,20,500,colors.muted);
      let pos=45;
      for(const [k,label] of [["pts","PTS"],["reb","REB"],["ast","AST"],["minutes","MIN"]]){
        const stat=g.stats[k];rect(pos,412,237,126,colors.accent);
        text(label,pos+17,446,205,23,700,colors.muted);
        text(fmt(stat.mean),pos+17,493,205,37,850,colors.gold);
        text("n="+stat.n,pos+17,522,205,19,500,colors.muted);pos+=251;
      }
      const rates=[["pts","PTS"],["reb","REB"],["ast","AST"]].filter(([k])=>g.productivity?.[k]?.games);
      if(rates.length){
        const line36=rates.map(([k,label])=>{const v=g.productivity[k];return label+" "+fmt(v.per36)+" (n="+v.games+")";}).join(" · ");
        text("Por 36 min: "+line36+(rates.some(([k])=>g.productivity[k].small_sample)?" · muestra limitada":""),45,565,990,18,600,colors.muted);
      }
      const metric=chosen("metric"),line=Number(params.line),rows=g.series.slice(0,10).reverse(),range=Math.max(1,line,...rows.map(r=>r.value??0))*1.18;
      text(metric+" · últimos "+rows.length+" registros",45,599,990,32,800);
      text("Línea analizada: "+fmt(line)+" · "+(params.direction==="over"?"por encima":"por debajo")+" · "+g.summary.hits+"/"+g.summary.resolved+" resueltos ("+pct(g.summary.rate)+")",45,635,990,24,600,colors.muted);
      const plot={x:70,y:682,w:940,h:305},scale=v=>plot.y+plot.h-plot.h*Math.max(0,v)/range;
      for(let i=0;i<=4;i++){const y=plot.y+plot.h*i/4;rect(plot.x,y,plot.w,1,colors.line);}
      if(line>=0){c.setLineDash([10,8]);c.strokeStyle=colors.gold;c.lineWidth=3;c.beginPath();c.moveTo(plot.x,scale(line));c.lineTo(plot.x+plot.w,scale(line));c.stroke();c.setLineDash([]);}
      const cell=plot.w/rows.length;
      rows.forEach((r,i)=>{
        const x=plot.x+cell*(i+.5),v=r.value,kind=state(v,line,params.direction),color=kind==="hit"?"#50d2b1":kind==="miss"?"#f18083":"#8996a5";
        if(v!==null){const h=Math.max(1,plot.y+plot.h-scale(v));rect(x-cell*.28,plot.y+plot.h-h,cell*.56,h,color);}
        text(fmt(v),x,v===null?plot.y+plot.h-9:Math.max(plot.y+10,scale(v)-13),cell-3,23,750,colors.text,"center");
        text(initials(r.opponent),x,1025,cell-3,19,700,colors.muted,"center");
        text(date(r.day).slice(0,5),x,1054,cell-3,18,500,colors.muted,"center");
        text(fmt(r.minutes)+" min",x,1079,cell-3,17,500,colors.muted,"center");
      });
      rect(45,1100,990,2,colors.line);
      const summary=g.summary,shot=g.shooting?.field,threes=g.shooting?.three;
      text("Media "+fmt(summary.mean)+" · Mediana "+fmt(summary.median)+" · Racha de cumplimiento "+summary.streak.current+" · n="+summary.observed,45,1133,990,23,700);
      text("Rango "+fmt(summary.min)+"–"+fmt(summary.max)+" · Iguales "+summary.pushes+" · Sin dato "+summary.missing+" · "+g.games+" PJ en toda la muestra",45,1164,990,20,600,colors.muted);
      text("FGA/PJ "+fmt(shot?.attempts_per_game)+" (n="+(shot?.games||0)+") · 3PA/PJ "+fmt(threes?.attempts_per_game)+" (n="+(threes?.games||0)+")",45,1194,990,20,600,colors.muted);
      const q=quoteSnapshot?.key===quoteKey?quoteSnapshot.row:null,now=Date.now();
      const exact=q&&quoteIntent&&Number(params.line)===quoteIntent.line&&Date.parse(q.start_time)>now&&
        now-Date.parse(q.oldest)>=0&&now-Date.parse(q.oldest)<=12*3600000;
      if(exact){
        text(q.away_team+" vs "+q.home_team+" · "+time(q.start_time)+" COL",45,1227,990,21,750,colors.gold);
        text("Cuotas observadas "+fmt(q.over)+" más / "+fmt(q.under)+" menos · "+q.book_count+" casas · "+time(q.oldest)+" COL (The Odds API)",45,1255,990,18,600,colors.muted);
      }else{
        text("Línea de análisis · No incluye cuota de mercado verificada.",45,1243,990,21,600,colors.muted);
      }
      text("Histórico: no es probabilidad futura. Minutos y disponibilidad futuros no confirmados.",45,1290,990,20,750,colors.gold);
      text((params.scope==="nba-recent"?"Powered by SportScore · https://sportscore.com/":"DunkAPI · https://dunkapi.com/docs/usage-rights")+" · Datos parciales posibles",45,1321,990,19,600,colors.muted);
      if(usedPhoto){
        let y=lines((usedIllustration?"Ilustración IA basada en foto: ":"Foto: ")+data.portrait.author+" · "+data.portrait.license+(usedIllustration?" · original estilizado":" · miniatura sin alterar"),45,1356,990,18,colors.muted,2);
        y=lines(data.portrait.license_url,45,y,990,17,colors.muted,1);
        lines(data.portrait.source,45,y,990,16,colors.muted,3);
      }else{text("Los valores faltantes no se sustituyen con ceros.",45,1356,990,19,500,colors.muted);}
      const blob=await new Promise(resolve=>canvas.toBlob(resolve,"image/png"));
      if(!blob)throw Error("No fue posible crear la imagen");
      const url=URL.createObjectURL(blob),a=document.createElement("a");
      a.href=url;a.download="golden-player-"+(data.name||"nba").normalize("NFD").replace(/[\u0300-\u036f]/g,"").replace(/[^a-zA-Z0-9]+/g,"-").toLowerCase()+".png";
      document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1500);
   }catch(e){$("profile-status").textContent="No se pudo descargar la ficha. "+e.message;}
   finally{updateExport();}
 }
 $("profile-export").onclick=exportProfile;
 $("profile-teammate").onchange=()=>{fill("profile-teammate2",[],"Ninguno");$("profile-group").value="with";loadProfile(currentRequest());};
 $("profile-teammate2").onchange=()=>{$("profile-group").value="with";loadProfile(currentRequest());};
 $("profile-min").onchange=()=>loadProfile(currentRequest());
 $("profile-group").onchange=()=>{paintProfileBars();paintProfileEvents();};
 function render(data,params,cohort=null,prepared=null){
    const group=cohort?prepared.groups[cohort.group]:null;
    const s=group?group.summary:data.summary,line=Number(params.line),dir=params.direction,selection=chosen("entity"),metric=chosen("metric");
    const cohortLabel=cohort?(cohort.group==="without"?"No jugó (confirmado): ":"Jugó: ")+cohort.label:"";
    const windowLabel=params.window==="all"?"Historial":params.window==="h2h"?"H2H":"L"+params.window;
    const sampleLabel=cohort?windowLabel+" · "+cohortLabel:"";
    const scopedRows=group?group.series:data.rows;
    const unknown=group?prepared.groups.unknown.games:0;
    // The primary answer must precede the optional profile when a cohort was requested.
    const profile=$("player-profile"),result=$("result");
    if(cohort)result.append(profile);else result.prepend(profile);
   $("subject").textContent=selection;$("subject-mark").textContent=initials(selection);
   $("subtitle").textContent=modeNames[mode]+" · "+metric+" · "+(dir==="over"?"Más de ":"Menos de ")+fmt(line)+" · "+chosen("period")+(cohort?" · "+sampleLabel:"");
   $("analysis-source").textContent=chosen("scope");$("sc-link").hidden=!data.credit.includes("SportScore");
   $("credit").textContent=data.credit+captureCaption(catalog?.scope===params.scope&&catalog.capture_run?catalog:data);
   $("empty").hidden=true;$("result").hidden=false;
   const summary=$("summary");summary.replaceChildren();
   stat(summary,cohort?"Frecuencia del grupo confirmado":"Frecuencia histórica",pct(s.rate),s.hits+"/"+s.resolved+" resueltos"+(cohort?" · "+unknown+" desconocidos excluidos":""),true);
   stat(summary,"Promedio",fmt(s.mean),"Mediana "+fmt(s.median));
   stat(summary,"Rango",s.min===null?"—":fmt(s.min)+" – "+fmt(s.max),s.observed+" observaciones");
   stat(summary,s.minutes===null?"Partidos de muestra":"Minutos promedio",s.minutes===null?fmt(s.games):fmt(s.minutes),
      s.missing+" sin dato · "+s.pushes+" igual a línea");
   const rates=$("rates");rates.replaceChildren();rates.style.gridTemplateColumns=cohort?"repeat(2,minmax(0,1fr))":"";
    if(cohort){
       const g=prepared.all.summary;
       stat(rates,"Muestra general (referencia)",pct(g.rate),g.hits+"/"+g.resolved+" resueltos · "+prepared.all.games+" partidos elegibles");
       stat(rates,"Participación desconocida",String(unknown),"Fuera del grupo confirmado");
    }else for(const [label,v] of [["L5",data.windows["5"]],["L10",data.windows["10"]],["L20",data.windows["20"]],["H2H",data.h2h]]){
      const b=node(rates,"div",null,"window");node(b,"small",label);node(b,"strong",pct(v?.rate));node(b,"small",v?v.hits+"/"+v.resolved+" válidos":"Elige rival");
   }
   const strip=$("streak-strip");strip.replaceChildren();
   const a=node(strip,"span",cohort?"Racha observada en el grupo: ":"Racha actual observada: ");node(a,"b",s.streak.current+" seguidos");
   const b=node(strip,"span","Mayor en la ventana: ");node(b,"b",s.streak.longest+" seguidos");
   renderShotMix(cohort?null:data.shooting);renderObservedInsights(cohort?{...data,summary:s}:data,params);paintRivalQuick(params);prepareContextQuotes(params);
    loadProfile(params,false,prepared);
    const rows=scopedRows.slice(0,40).reverse(), chart=$("chart");chart.replaceChildren();chart.style.minWidth=rows.length?"max(100%, "+(rows.length*47+42)+"px)":"100%";
   $("chart-count").textContent=rows.length+" de "+s.games+" partidos · últimos registros";
   if(!rows.length){node(chart,"p","No hay encuentros con estos filtros.","muted");}
   else{
      const values=rows.map(r=>r.value).filter(v=>v!==null);
      const min=Math.min(0,line,...values),max=Math.max(1,line,...values);
      const pad=Math.max(0.3,(max-min)*.12), bottom=min-pad*.2,top=max+pad;
      const scale=v=>100*(v-bottom)/(top-bottom),base=scale(0);
      const plot=node(chart,"div",null,"plot");
      const ticks=[min,min+(max-min)/3,min+2*(max-min)/3,max].filter((v,i,a)=>i===0||v!==a[i-1]);
      for(const tick of ticks){const rule=node(plot,"div",null,"gridline");rule.style.bottom=scale(tick)+"%";node(rule,"span",fmt(tick));}
      const zero=node(plot,"div",null,"zero");zero.style.bottom=base+"%";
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
        const meta=node(c,"div",null,"meta");node(meta,"span",initials(r.opponent),"opp-mark");node(meta,"span",r.opponent,"op");node(meta,"span",(r.venue==="home"?"L · ":"V · ")+date(r.day));
        if(r.score?.length===2&&r.score.every(Number.isFinite))node(meta,"span","L "+r.score[0]+"–"+r.score[1]+" V","score");
        if(r.minutes!==null)node(meta,"span",fmt(r.minutes)+" min");
        if(r.shooting?.field)node(meta,"span",r.shooting.field.join("/")+" TC","shooting");
        c.title=(r.team? r.team+" vs ":"")+r.opponent+" · "+date(r.day)+" · "+fmt(v)+(r.shooting?.field?" · "+r.shooting.field.join("/")+" tiros de campo":"");
      }
   }
   const list=$("game-list");list.replaceChildren();
   for(const r of scopedRows.slice(0,40)){const row=node(list,"div",null,"listrow");
      node(row,"span",date(r.day));node(row,"b",(r.venue==="home"?"L · ":"V · ")+r.opponent);
      node(row,"span",fmt(r.value));const kind=state(r.value,line,dir);node(row,"span",kind==="na"?"Sin dato":kind==="push"?"Igual":kind==="hit"?"Cumple":"No cumple","pill "+kind);
   }
   $("context").textContent=(cohort?sampleLabel+": "+prepared.all.games+" partidos elegibles antes de separar por participación; "+unknown+" sin participación verificable, excluidos del grupo. Los filtros de la ficha inferior son independientes. ":"")+"Rachas sobre registros disponibles: un dato ausente, empate con la línea o incumplimiento corta la racha. "+(s.interval?"Intervalo descriptivo 95%: "+pct(s.interval[0])+" – "+pct(s.interval[1])+". ":"")+
      (mode==="match"?"Barra apilada cuando hay dos valores verificables: equipo seleccionado y rival. ":"")+"L = local · V = visitante. Se excluyen iguales a la línea del porcentaje.";
   $("warning").textContent=(s.resolved<5?"Muestra insuficiente: menos de 5 resultados resueltos. ":"")+(data.partial?"Captura parcial. ":"")+(data.truncated?"La consulta se limita a los últimos 1.000 encuentros. ":"")+"Frecuencia retrospectiva, no probabilidad estimada ni pronóstico. EV no disponible.";
   $("copy").disabled=!s.observed;
   summaryText="Golden Tendencias · "+selection+" | "+metric+" | "+(dir==="over"?"Más de ":"Menos de ")+fmt(line)+(cohort?" | "+sampleLabel+" | "+unknown+" desconocidos excluidos":"")+
       "\n"+pct(s.rate)+" ("+s.hits+"/"+s.resolved+" resueltos), promedio "+fmt(s.mean)+", "+s.missing+" sin dato, "+s.pushes+" iguales. Racha observada "+s.streak.current+". "+
       "\n"+$("credit").textContent+"\nFrecuencia histórica, no pronóstico.";
 }
 async function loadSeries(){
   const t=++seriesToken, params=currentRequest();
   $("copy").disabled=true;
   if(workspaceView==="board"){if(catalog&&params.metric)loadBoard(params);return;}
   if(workspaceView!=="explore")return;
   if(!catalog||!params.entity||!params.metric){invalidate("Selecciona una entidad con cobertura.");return;}
   if(params.window==="h2h"&&!params.opponent){invalidate("Selecciona contra qué rival quieres consultar el H2H.");return;}
   if(!params.line.trim()||!Number.isFinite(Number(params.line))){invalidate("Introduce una línea numérica válida.");return;}
   $("status").textContent="Consultando muestra…";
   $("result").hidden=true;$("empty").hidden=false;$("empty").textContent="Consultando resultados…";
   try{
       const data=await get("series",params);if(t!==seriesToken)return;
       const identity=params.scope+"|"+params.entity;
       if(queryCohort?.identity!==identity)queryCohort=null;
       if(pendingTeammate&&pendingTeammate.identity!==identity)pendingTeammate=null;
       if(pendingTeammate){
          const request=pendingTeammate;
          const candidates=await get("player-profile",{...params,min_minutes:"0",teammate:"",teammate2:""});
          if(t!==seriesToken)return;
          const match=identify(candidates.teammates,request.name);
          if(!match.item){
             $("query-status").textContent=match.error+" No se muestra una muestra general como respuesta a esta consulta.";
             invalidate("Corrige el nombre del compañero para obtener un grupo verificable.");
             return;
          }
          pendingTeammate=null;
          queryCohort={identity,group:request.group,id:match.item.id,label:match.item.label,approx:match.approx};
          $("query-status").textContent+=" · "+(request.group==="without"?"No jugó (confirmado): ":"Jugó: ")+match.item.label+(match.approx?" (verifica coincidencia)":"");
       }
       let prepared=null;
       if(queryCohort){
          prepared=await get("player-profile",{...params,min_minutes:"0",teammate:queryCohort.id,teammate2:""});
          if(t!==seriesToken)return;
          if(!prepared.groups?.[queryCohort.group])throw Error("No se pudo verificar el grupo de participación solicitado.");
       }
       render(data,params,queryCohort,prepared);
       $("status").textContent=queryCohort?prepared.groups[queryCohort.group].games+" partidos en el grupo confirmado.":data.summary.games+" partidos en la ventana.";
    }
   catch(e){if(t===seriesToken){invalidate(e.message);$("status").textContent="Consulta no disponible.";}}
 }
 function queue(){profileToken++;profileData=null;$("profile-export").disabled=true;seriesToken++;clearTimeout(requestTimer);$("copy").disabled=true;requestTimer=setTimeout(loadSeries,200);}
 function paintBoard(data,params){
   const parent=$("board");parent.replaceChildren();$("board-photo-list").replaceChildren();$("board-photo-credits").hidden=true;
   const photoCredits=new Map();
   const visible=data.cards;
   $("board-credit").textContent=(data.credit?data.credit+" · ":"")+visible.length+" de "+data.total+" fichas que cumplen"+(Number.isInteger(data.comparable)?" · "+data.comparable+" con historial en la jornada":"")+(data.total>visible.length?" · límite de 60":"")+" · "+date(data.day)+(data.captured?" · Captura "+time(data.captured):"")+(data.coverage_basis==="team_fixtures"?" · NBA: "+data.coverage_unverified+" con cobertura incompleta hasta L20; solo califican ventanas sin huecos en el calendario capturado.":"");
   if(!visible.length){node(parent,"p",data.reason||"Sin cobertura para esta fecha.","muted");return;}
   const fixtures=new Map();
   for(const r of visible){
     let group=fixtures.get(r.fixture_key);
     if(!group){const shell=node(parent,"article",null,"fixture"),h=node(shell,"h3",r.home+" — "+r.away);node(h,"span",time(r.start));group=node(shell,"div",null,"fixture-cards");fixtures.set(r.fixture_key,group);}
     const card=node(group,"button",null,"trendcard"),identity=node(card,"div",null,"board-identity");
     if(mode==="player"){
       const frame=node(identity,"div",null,"board-photo");frame.setAttribute("aria-hidden","true");node(frame,"span",initials(r.label));
       const p=r.portrait;
       if(approvedPortrait(p)){
          const art=artUrl(p),pic=node(frame,"img",null,"portrait-pending");pic.alt="";pic.loading="lazy";pic.decoding="async";
          pic.onload=()=>pic.classList.remove("portrait-pending");
          pic.onerror=()=>{if(art&&pic.dataset.illustration==="true"){pic.dataset.illustration="false";pic.src=p.url;}else{pic.hidden=true;}};
          pic.dataset.illustration=art?"true":"false";pic.src=art||p.url;
          if(art)frame.title="Ilustración IA, no oficial · "+p.author+" · "+p.license;
          photoCredits.set(p.url,{name:r.label,...p,illustrated:!!art});
       }
     }
     const info=node(identity,"div");node(info,"h3",r.label);node(info,"small",mode==="player"?r.team+" · rival "+r.opponent:r.opponent);
     const counts=node(card,"div",null,"trend-count"),qualified=Array.isArray(r.qualifications)&&r.qualifications.length>0;
     const frequency=qualified?r.summary.hits/r.summary.games:r.summary.rate;
     node(counts,"span",r.summary.hits+"/"+(qualified?r.summary.games:r.summary.resolved),"big");node(counts,"small","cumplen · "+pct(frequency));
     const graph=node(card,"div",null,"board-graph"),line=Number(params.line),metric=catalog?.metrics?.[params.metric]||params.metric;
     const condition=(params.direction==="over"?"Más de ":"Menos de ")+fmt(line)+" · "+metric;
     node(graph,"div",condition+" · L"+(r.window||5),"board-market");
     if(qualified){const tags=node(graph,"div",null,"board-qualifications");for(const q of r.qualifications)node(tags,"span","L"+q.window+" · "+q.hits+"/"+q.window); }
     if(mode==="player"&&Array.isArray(r.window_checks)){
       const checks=node(graph,"div",null,"board-window-checks");
       for(const q of r.window_checks){
         const row=node(checks,"div",null,"board-window-check");
         const label=node(row,"div",null,"board-window-label");
         node(label,"span","L"+q.window+" · mínimo "+q.threshold+"/"+q.window);
         node(label,"strong",q.complete?q.hits+"/"+q.window+" · "+pct(q.hits/q.window):q.observed+"/"+q.window+" observados",q.qualified?"hit-text":"");
         const strip=node(row,"div",null,"board-window-strip");
         strip.setAttribute("role","img");
         strip.setAttribute("aria-label","L"+q.window+"; "+q.hits+" cumplen, "+q.observed+" observados; "+(q.complete?(q.qualified?"cumple mínimo":"no cumple mínimo"):"muestra insuficiente"));
         for(let i=q.values.length;i<q.window;i++)node(strip,"i",null,"na");
         for(const v of q.values)node(strip,"i",null,state(v,line,params.direction));
       }
     }
     const mini=node(graph,"div",null,"mini"),numbers=r.values.filter(Number.isFinite),low=Math.min(0,line,...numbers),high=Math.max(low+1,line,...numbers),portion=v=>100*(v-low)/(high-low);
     mini.setAttribute("role","img");mini.setAttribute("aria-label",condition+"; valores: "+r.values.map(fmt).join(", "));
     const plot=node(mini,"div",null,"board-mini-plot"),labels=node(mini,"div",null,"board-mini-values");plot.setAttribute("aria-hidden","true");labels.setAttribute("aria-hidden","true");
     if(r.values.length>5){mini.style.overflowX="auto";plot.style.minWidth=labels.style.minWidth=(r.values.length*26)+"px";}
     const threshold=node(plot,"span",null,"threshold");threshold.style.bottom=portion(line)+"%";
     for(const v of r.values){const known=Number.isFinite(v),bar=node(plot,"i",null,state(known?v:null,line,params.direction));bar.style.height=(known?portion(v):0)+"%";bar.title=fmt(v);node(labels,"span",fmt(v));}
     const bstats=node(card,"div",null,"board-stats");for(const [label,value] of [["Promedio",fmt(r.summary.mean)],["Cumplimiento",pct(frequency)],["Muestra válida",r.summary.observed+"/"+r.summary.games]]){const cell=node(bstats,"div");node(cell,"strong",value);node(cell,"small",label);}
     const detail=node(card,"div",null,"trend-detail");node(detail,"span",r.summary.streak.current+" seguidos","trend-streak");node(detail,"span",r.summary.observed+"/"+r.summary.games+" observados · "+r.summary.missing+" sin dato"+(r.summary.pushes?" · "+r.summary.pushes+" iguales":""));
     card.onclick=()=>{navigateWorkspace("#analysis");rivalContext=r.opponent_id?{id:r.opponent_id,entity:r.entity,scope:params.scope,start:r.start}:null;$("search").value="";search(r.entity);$("opponent").value="";windowSize=String(r.window||5);pressed("windows",windowSize);queue();$("analysis").scrollIntoView({behavior:"smooth",block:"start"});};
   }
   for(const p of photoCredits.values()){const li=node($("board-photo-list"),"li");node(li,"span",p.name+" · "+(p.illustrated?"Ilustración IA, no oficial · foto base: ":"")+p.author+" · ");const source=node(li,"a","Fuente");source.href=p.source;source.target="_blank";source.rel="noopener noreferrer";node(li,"span"," · ");const license=node(li,"a",p.license);license.href=p.license_url;license.target="_blank";license.rel="noopener noreferrer";}
   $("board-photo-credits").hidden=!photoCredits.size;
 }
 async function loadBoard(params){
   syncBoardPattern();
   const q={scope:params.scope,mode:params.mode,metric:params.metric,period:params.period,line:params.line,direction:params.direction,day_offset:boardDay,venue:params.venue,season:params.season,pattern:$("board-streak").value};
   const key=JSON.stringify(q);if(lastBoardKey===key)return;lastBoardKey=key;boardData=null;
   const token=++boardToken,parent=$("board");parent.replaceChildren();$("board-credit").textContent="";$("board-photo-list").replaceChildren();$("board-photo-credits").hidden=true;
   $("board-context").textContent=chosen("metric")+" · "+(params.direction==="over"?"Más de ":"Menos de ")+fmt(Number(params.line))+" · "+chosen("period")+" · "+chosen("venue")+" · "+chosen("season")+". Línea de análisis, no necesariamente de mercado. Frecuencia histórica, no probabilidad futura.";
   if(!params.line.trim()||!Number.isFinite(Number(params.line))){node(parent,"p","Introduce una línea válida.","muted");return;}
   node(parent,"p","Consultando jornada…","muted");
   try{
     const data=await get("board",q);if(token!==boardToken)return;boardData={data,params};paintBoard(data,params);
   }catch(e){if(token===boardToken){parent.replaceChildren();node(parent,"p",e.message,"muted");lastBoardKey="";}}
 }
 async function loadProps(){
   const parent=$("props");parent.replaceChildren();node(parent,"p","Consultando observaciones…","muted");
   const query=new URLSearchParams(location.search);
   const fixture={home:query.get("prop_home")||"",away:query.get("prop_away")||"",start:query.get("prop_start")||""};
   const filtered=Object.values(fixture).some(Boolean);
   $("prop-fixture").hidden=!filtered;
   $("prop-fixture-title").textContent=filtered?fixture.home+" — "+fixture.away+" · "+time(fixture.start):"";
   if(filtered&&(!fixture.home||!fixture.away||!Number.isFinite(Date.parse(fixture.start)))){
      parent.replaceChildren();node(parent,"p","No se identificó un partido válido para la consulta.","muted");return;
   }
   try{const data=await get("props",filtered?fixture:{});parent.replaceChildren();if(!data.rows.length){node(parent,"p",filtered?"Sin líneas ni cuotas vigentes que correspondan exactamente a este partido. Puedes explorar las estadísticas con una línea manual independiente de las cuotas.":"No hay cuotas vigentes en la captura actual. No se muestran cuotas caducadas ni se inventan precios.","muted");return;}
      for(const r of data.rows){const card=node(parent,"article",null,"prop");node(card,"h3",r.player);
         node(card,"small",r.home_team+" — "+r.away_team+" · "+time(r.start_time));
         const labels={player_points:"Puntos",player_rebounds:"Rebotes",player_assists:"Asistencias",player_threes:"Triples",player_points_rebounds_assists:"PRA",player_points_q1:"Puntos Q1",player_rebounds_q1:"Rebotes Q1",player_assists_q1:"Asistencias Q1",player_field_goals:"Tiros de campo anotados",player_frees_made:"Tiros libres anotados",player_frees_attempts:"Tiros libres intentados",player_points_rebounds:"Puntos + rebotes",player_points_assists:"Puntos + asistencias",player_rebounds_assists:"Rebotes + asistencias",player_blocks:"Tapones",player_steals:"Robos",player_blocks_steals:"Tapones + robos",player_turnovers:"Pérdidas"};
         const market=r.metric.replace(/_alternate$/,"");
         node(card,"p",(labels[market]||market.replace(/^player_/,"").replaceAll("_"," "))+" · "+fmt(r.line));
         const quotes=node(card,"div",null,"quotes");const a=node(quotes,"span","Más ");node(a,"b",fmt(r.over));const b=node(quotes,"span","Menos ");node(b,"b",fmt(r.under));
         node(card,"small","Prob. implícita bruta: "+pct(1/r.over)+" / "+pct(1/r.under)+" · "+r.book_count+" casas");
         node(card,"small","Precio más antiguo: "+time(r.oldest));
      }
   }catch(e){parent.replaceChildren();node(parent,"p","Cuotas temporalmente no disponibles.","muted");}
 }
 $("scope").onchange=()=>{updateNavigation();loadCatalog();};
 $("modes").querySelectorAll("button").forEach(b=>b.onclick=()=>{mode=b.dataset.value;if(!boardPatternTouched)$("board-streak").value=mode==="player"?"qualified":"all";syncBoardPattern();pressed("modes",mode);loadCatalog()});
 $("windows").querySelectorAll("button").forEach(b=>b.onclick=()=>{windowSize=b.dataset.value;pressed("windows",windowSize);if(windowSize==="h2h")$("advanced-filters").open=true;queue()});
 $("metric").onchange=metricChanged;$("period").onchange=()=>{if($("period").value!=="game"){const nba=$("scope").value.startsWith("nba"),match=mode==="match";$("line").value=$("metric").value==="score"?(nba?($("period").value.startsWith("q")?(match?53.5:26.5):(match?108.5:54.5)):(match?1.5:0.5)):0.5;}else{setDefaultLine();}queue()};
 for(const id of ["entity","direction","venue","season","opponent"])$(id).onchange=queue;
 $("search").oninput=()=>{search();queue()};$("line").oninput=queue;
 for(const [id,delta] of [["down",-.5],["up",.5]])$(id).onclick=()=>{$("line").value=Math.max(-10000,Math.min(10000,(Number($("line").value)||0)+delta));queue()};
 $("board-days").querySelectorAll("button").forEach(b=>b.onclick=()=>{boardDay=b.dataset.value;pressed("board-days",boardDay);if(catalog&&$("metric").value)loadBoard(currentRequest());});
 $("board-streak").onchange=()=>{boardPatternTouched=true;if(catalog&&$("metric").value)loadBoard(currentRequest());};
 $("refresh-props").onclick=loadProps;
 $("copy").onclick=async()=>{if(!summaryText)return;try{await navigator.clipboard.writeText(summaryText);$("status").textContent="Resumen copiado.";}catch{$("status").textContent="No se pudo acceder al portapapeles.";}};
 async function init(){
   try{
     const data=await get("options");allSources=data.sources;renderSportButtons();
     const query=new URLSearchParams(location.search),raw=query.get("consulta");let intent=null,requestedSport=query.get("sport");
     if(raw){
       $("golden-query").value=raw.slice(0,180);
       try{if(raw.length>180)throw Error("La consulta es demasiado larga.");intent=parseIntent(raw);if(intent.sport)requestedSport=intent.sport;}catch(e){intent={error:e.message};$("query-status").textContent=e.message;}
     }
     setSports(Object.hasOwn(sports,requestedSport)&&allSources.some(r=>r.sport===requestedSport)?requestedSport:"nba");
     const requestedScope=query.get("scope");
     if(requestedScope&&[...$("scope").options].some(o=>o.value===requestedScope))$("scope").value=requestedScope;
     const requestedMode=intent&&!intent.error?(intent.mode||(requestedSport==="football"?"team":"player")):query.get("vista");
     if(["team","match","against","player"].includes(requestedMode)){mode=requestedMode;pressed("modes",mode);if(!boardPatternTouched)$("board-streak").value=mode==="player"?"qualified":"all";}
     const entity=query.get("entity");
     await loadCatalog(entity||undefined,query.get("opponent")||undefined,!requestedScope&&!intent,
       {metric:query.get("metric"),line:query.get("line"),direction:query.get("direction"),window:query.get("window"),day:query.get("day_offset"),intent,rival:query.get("rival_context"),event:query.get("event_context")});
   }
   catch(e){$("status").textContent=e.message;invalidate("No se pudo abrir el explorador.");}
 }
 showWorkspace();
 init();
})();




