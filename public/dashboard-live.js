"use strict";
const labels=["Resumen","Partidos","Resultados","Clasificaciones","Equipos","Rachas","Comparar equipos","Jugadores","Comparador de jugadores","Simulador","Cuotas","Rendimiento reciente","Evaluación del modelo","Favoritos","Alertas","Fuentes y datos"];
const glyphs=["M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z","M4 6h16v15H4z M4 11h16 M8 3v5 M16 3v5","M3 12h18 M5 8h14 M7 16h10","M4 21v-9h4v9z M10 21V4h4v17z M16 21V8h4v13z","M4 20v-3q0-8 12-4v7 M14 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M17 5q6 3 0 6 M18 14q4 0 4 5","M3 19L9 9l5 4 7-10 M15 3h6v6","M3 9h17l-5-5 M21 15H4l5 5","M14 18q-6-10-12 0 M11 7a3 3 0 1 1-6 0 3 3 0 1 1 6 0 M20 14a3 3 0 1 1-6 0 3 3 0 1 1 6 0 M19 17l3 4","M4 4h16v16H4z M12 4v16","M4 19a10 10 0 1 1 16 0 M12 15l4-7 M7 11L5 9 M12 5v2 M19 10l-2 1","M5 19L19 5 M7 7h.1 M17 17h.1","M3 19l6-7 4 3 8-10 M16 5h5v5","M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M8 12l3 3 5-6","M12 2l3 7 7 .5-5.5 5 1.6 7L12 18l-6.1 3.5 1.6-7-5.5-5L9 9z","M4 17h16l-2-4V9a6 6 0 0 0-12 0v4z M10 21h4","M3 6a9 3 0 1 0 18 0 9 3 0 1 0-18 0v12a9 3 0 0 0 18 0V6 M3 12q9 6 18 0"];
const icon=i=>`<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="${glyphs[i]}"/></svg>`;
const go=(i,t=labels[i],cls="")=>`<button class="${cls}" data-view="${i}">${icon(i)}${t}</button>`;
const crest=name=>{
 const hue=Array.from(name).reduce((h,c)=>(h*31+c.charCodeAt(0))%360,17);
 const words=name.replace(/\b(FC|CF|AC|SC|AFC)\b/g,"").trim().split(/\s+/).filter(s=>s!=="&");
 const code=words.length>1?words.slice(0,2).map(w=>w[0]).join(""):name.slice(0,2);
 return `<span class="crest" style="--h:${hue}" aria-hidden="true">${esc(code.toUpperCase())}</span>`;
};
const monogram=name=>'<span class="monogram" aria-hidden="true">'+esc(name.replace(/\b(FC|CF|AC|SC|AFC)\b/g,"").trim().split(/\s+/).filter(s=>s!=="&").slice(0,2).map(s=>s[0]).join("").toUpperCase()||name.slice(0,2))+'</span>';
const logo=()=>`<a href="${document.body.dataset.personalMode==="1"?"/signals/home/":"/"}" class="logo"><img alt="" src="${document.querySelector('link[rel=icon]').href}"><span>GOLDEN<small>TIPS ANALYTICS</small></span></a>`;
let selectResult,updateRecent,refreshView,matchIndex=0,activeGroup="",lookup=[],updateCompare;
function chart(values,base){
 const max=Math.max(...values,base,1)*1.12;
 const x=i=>32+i*480/Math.max(values.length-1,1), y=v=>150-118*v/max;
 return `<svg class="trend" role="img" aria-label="Anotaciones del local en sus últimos partidos y promedio por equipo" viewBox="0 0 546 186">
 ${[30,70,110,150].map(h=>`<path d="M26 ${h}h488" stroke="#333" stroke-dasharray="3 5"/>`).join("")}
 <path d="M26 ${y(base)}h488" stroke="#ffd700" stroke-width="2" stroke-dasharray="5 4"/>
 <polyline points="${values.map((v,i)=>x(i)+","+y(v)).join(" ")}" fill="none" stroke="#26c289" stroke-width="3"/>
 ${values.map((v,i)=>`<g text-anchor="middle" font-size="13" fill="white"><circle cx="${x(i)}" cy="${y(v)}" r="5" fill="#161616" stroke="#26c289" stroke-width="2"/><text x="${x(i)}" y="${y(v)-11}">${v}</text><text x="${x(i)}" y="178" fill="#aaa">P${i+1}</text></g>`).join("")}</svg>`;
}
window.livePanel=ctx=>{
 const {screens,view,league,season,nba,seasons,teams,results,players,model,creditLine,coverage,controls,history,form,recent,star,standingsNote,summary,table,row,options}=ctx;
 const group=league+"/"+season;
 if(group!==activeGroup){matchIndex=0;activeGroup=group}
 const comp=seasons.find(s=>s.competition_id===league).name;
 const current=seasons.filter(s=>s.competition_id.startsWith("nba")===nba);
 const leagues=[...new Map(current.map(s=>[s.competition_id,s.name]))];
 const seasonOptions=current.filter(s=>s.competition_id===league).map(s=>[s.season,s.season+(s.legacy?" · Archivo anterior":"")]);
 const other=seasons.find(s=>nba?s.competition_id==="epl"&&s.season==="2025-26":s.competition_id==="nba"&&!s.legacy)
   ||seasons.find(s=>nba?s.competition_id==="epl":s.competition_id==="nba");
 const shortDate=day=>new Intl.DateTimeFormat("es-CO",{day:"numeric",month:"short",timeZone:"UTC"}).format(new Date(day));
 const todayUrl="/jornada/?liga="+(nba?"nba":league==="laliga"?"laliga":"epl");
 // Only link a competition-specific source when that scope is actually supported.
 const dataLeague=nba?"nba":["epl","laliga","bundesliga","bundesliga2"].includes(league)?league:null;
 const dataUrl=dataLeague?"/datos/?liga="+dataLeague:"/archivo/historial/";
 const dataLabel=dataLeague?"Golden Data":"Cobertura histórica";
 const personal=document.body.dataset.personalMode==="1";
 const menu=go(0,"Inicio")+`<a href="${todayUrl}">${icon(1)}Jornada y H2H</a>`+`<a href="${dataUrl}">${icon(3)}${dataLabel}</a>`+(nba?'<a href="/datos/?liga=nba#comparar">'+icon(6)+'Comparar jugadores NBA</a>':"")+go(1,"Partidos del archivo")+go(3,"Tabla")+go(13)+'<span class="navTitle">Análisis</span>'+go(6)+go(7)+go(11)+go(9)+'<a href="/radar/">'+icon(5)+'Golden Radar</a>'+(personal?'<a href="/signals/trends/">'+icon(6)+'Golden Trends</a><a href="/signals/training/">'+icon(5)+'Golden Bot</a><a href="/signals/">'+icon(5)+'Golden Signals</a>'+(dataLeague?'<a href="/archivo/historial/">'+icon(3)+'Cobertura histórica</a>':''):'')+'<span class="navTitle">Información</span>'+go(12)+go(15);
 const n=results.length,avg=n?results.reduce((a,m)=>a+m.hg+m.ag,0)/n:0;
 const latestResult=results.reduce((latest,m)=>typeof m.day==="string"&&m.day>latest?m.day:latest,"");
 const coverageDate=latestResult?` · Último marcador: ${esc(latestResult)}`:" · Sin marcadores verificados";
 const ok=model?.status==="evaluated";
 const kpis=summary([["Partidos analizados",n],["Precisión del modelo",ok?pct(model.accuracy):"—"],["Brier score",ok?model.brier.toFixed(3):"—"],[nba?"Puntos / partido":"Goles / partido",n?avg.toFixed(2):"—"]]);
 const team=t=>teams.find(x=>x.name===t);
 const badges=t=>`<div class="streak">${form(t).map(v=>`<b class="s${v}">${v}</b>`).join("")}</div>`;
 const perf=t=>recent(t).slice(0,8).reverse().map(m=>m.home===t?m.hg:m.ag);
 const block=(title,sub,body)=>`<section class="box"><header><h2>${title}</h2><small>${sub}</small></header>${body}</section>`;
 const side=t=>`<div class="club">${crest(t)}<strong>${esc(t)}</strong></div>`;
 const outcomes=[results.filter(m=>m.hg>m.ag).length,results.filter(m=>m.hg===m.ag).length,results.filter(m=>m.hg<m.ag).length].map(v=>v/(n||1));
 const score=m=>`<div class="duel">${side(m.home)}<div class="score"><small>Finalizado</small><strong>${m.hg} – ${m.ag}</strong><time>${shortDate(m.day)} ${esc(m.day.slice(0,4))}</time></div>${side(m.away)}</div>`;
 const trend=m=>`<p class="legend"><span>● ${esc(m.home)}</span>　● Media por equipo</p>`+chart(perf(m.home),avg/2);
 const preview=results.slice(0,10);
 if(matchIndex>=preview.length)matchIndex=0;
 const dayTitle=day=>new Intl.DateTimeFormat("es-CO",{weekday:"long",day:"numeric",month:"short",timeZone:"UTC"}).format(new Date(day));
 const formRow=t=>`<div class="formRow">${star(t)}<span>${esc(t)}</span>${badges(t)}</div>`;
 const detail=m=>score(m)+`<div class="matchActions"><button data-duel="6">${icon(6)}Comparar</button><button data-duel="9">${icon(9)}Simular</button></div>
 <div class="formBox"><div class="caption">Últimos 5 partidos de cada equipo en el archivo</div>${formRow(m.home)}${formRow(m.away)}
 <div class="key"><span>V · Victoria</span>${nba?"":"<span>E · Empate</span>"}<span>D · Derrota</span></div></div>`;
 
 const feature=n?`<section class="feature ${nba?"court":"pitch"}">
 <header><h2>Ficha del partido</h2><div class="pager"><button data-step="-1" aria-label="Partido anterior">‹</button><span id="position">${matchIndex+1} / ${preview.length}</span><button data-step="1" aria-label="Partido siguiente">›</button></div></header>
 <div id="scoreboard" aria-live="polite" aria-atomic="true">${detail(preview[matchIndex])}</div>
 </section>`:panel("Partidos","Sin resultados disponibles en esta temporada.");
 const distribution=n?block("Balance de temporada",fmt(n)+" partidos",`
 <div class="averages"><strong>${fmt(avg)}</strong> ${nba?"puntos":"goles"} por partido</div>
 <div class="distribution">${outcomes.map(p=>`<i style="width:${100*p}%"></i>`).join("")}</div>
 <div class="split"><span>Local ${pct(outcomes[0])}</span>${nba?"":"<span>Empate "+pct(outcomes[1])+"</span>"}<span>Visitante ${pct(outcomes[2])}</span></div>`):"";
 const ranks=(all=false)=>table(["#","Equipo","PJ","Dif.",...(all?["Forma"]:[]),nba?"V":"Pts"],teams.slice(0,all?teams.length:6).map((t,i)=>row([String(i+1).padStart(2,"0"),(all?star(t.name):"")+esc(t.name),t.played,(t.gf>t.ga?"+":"")+(t.gf-t.ga),...(all?[badges(t.name)]:[]),`${t.points}<div class="pts" style="width:${100*t.points/Math.max(teams[0].points,1)}%"></div>`])));
 const ranking=block("Clasificación",go(3,"Ver tabla →","jump"),'<div class="compact">'+ranks()+'</div>');
 const games=n?block("Resultados",go(1,"Ver todos →","jump"),preview.map((m,i)=>{
 const line=(t,v,w)=>`<span class="teamLine ${v>w?"won":""}">${crest(t)}<span>${esc(t)}</span><b>${v}</b></span>`;
 return (i&&m.day===preview[i-1].day?"":`<div class="dateTitle">${dayTitle(m.day)}</div>`)+
 `<button class="resultRow" data-match="${i}" aria-label="${esc(m.home)} ${m.hg}, ${esc(m.away)} ${m.ag}, ${esc(m.day)}. Ver ficha" aria-current="${matchIndex===i}">
 <span class="lines">${line(m.home,m.hg,m.ag)}${line(m.away,m.ag,m.hg)}</span><span aria-hidden="true">›</span></button>`;
 }).join("")):"";
 const curve=n?block(nba?"Puntos anotados":"Goles anotados","Últimos "+perf(preview[matchIndex].home).length+' partidos','<div id="homeTrend">'+trend(preview[matchIndex])+'</div>'):"";
 screens[0][1]=`<div class="hub"><div class="feed">${games}</div><div class="matchPane">${feature}${ranking}${distribution}${curve}</div></div>`;
 selectResult=(index,scroll)=>{
   if(!preview.length)return;
   matchIndex=(index+preview.length)%preview.length;
   const m=preview[matchIndex];
   byId("position").textContent=(matchIndex+1)+" / "+preview.length;
   byId("scoreboard").innerHTML=detail(m);
   const target=byId("homeTrend");
   target.innerHTML=trend(m);
   target.previousElementSibling.querySelector("small").textContent="Últimos "+perf(m.home).length+" partidos";
   document.querySelectorAll("[data-match]").forEach(el=>el.setAttribute("aria-current",String(+el.dataset.match===matchIndex)));
   if(scroll){
     const card=byId("scoreboard").closest("section"),rect=card.getBoundingClientRect();
     if(rect.top<0||rect.bottom>innerHeight-64)card.scrollIntoView({block:"start"});
     if(innerWidth<1050)card.querySelector("button").focus({preventScroll:true});
   }
 };
 screens[3][1]=block("Clasificación calculada",esc(season),"<p>"+esc(standingsNote)+"</p>"+ranks(true));

 screens[12][1]=kpis+screens[12][1];
 screens[15][1]+=history+'<p>Fútbol 2026-27 · Se consulta OpenFootball al abrir el archivo en el servidor, como máximo una vez cada 24 horas por proceso. Si la fuente no ha cambiado o falla la validación, se conserva el último corte disponible. NBA · Archivo de actualización manual. Los favoritos se guardan en este navegador.</p><a href="/beta/">Abrir la beta anterior</a>';
 screens[6][1]+='<div id="comparison"></div>';
 updateCompare=()=>{
  const a=team(byId("stA").value),b=team(byId("stB").value);
  if(!a||!b||a===b||!a.played||!b.played){byId("comparison").textContent="Elige equipos diferentes con partidos jugados.";return}
  byId("comparison").innerHTML=spider(a,b,recent,block)+block(esc(a.name)+" vs "+esc(b.name),"Temporada",["Elo","Anotados por partido","Recibidos por partido","Victorias (%)"].map((label,i)=>{
   const [u,v]=[a,b].map(t=>[t.elo,t.gf/t.played,t.ga/t.played,100*formWins(t)/t.played][i]);
   return `<div class="compare"><div class="split"><b>${fmt(u)}</b>${label}<b>${fmt(v)}</b></div><div class="distribution"><i style="width:${100*u/(u+v||1)}%"></i><i></i><i style="flex:1"></i></div></div>`
  }).join(""));
 };
 function formWins(t){return recent(t.name).filter(m=>(m.home===t.name?m.hg-m.ag:m.ag-m.hg)>0).length}
 buildModules(ctx,{block,badges,comp,team});
 lookup=[...teams.map(t=>[t.name,4]),...players.map(p=>[p[0],7])].map(([name,k])=>[name,k,searchText(name)]);
 const related=[[0,1,3,4],[2,14,1],[5,6,4],[7,8],[9,10],[13,14,15]];
 refreshView=i=>{
   byId("pageTitle").textContent=i?labels[i]:comp;
   byId("intro").hidden=false;byId("intro").textContent=(i?comp+" · ":"Archivo · ")+season+" · "+fmt(n)+" partidos"+coverageDate;
   document.querySelector(".headline b").textContent=({1:"CENTRO DE PARTIDOS",3:"TEMPORADA "+season,6:"ANÁLISIS COMPARATIVO",7:"RENDIMIENTO INDIVIDUAL",9:"MODELO HISTÓRICO",12:"AUDITORÍA ESTADÍSTICA",13:"SEGUIMIENTO",15:"ARCHIVO Y COBERTURA"})[i]||(i?"ANÁLISIS":"Resumen de temporada");
   const tabs=related.find(g=>g.includes(i))||[];
   byId("subnav").innerHTML=tabs.map(v=>go(v,({3:"Tabla",1:"Partidos",0:"Resumen"})[v]||labels[v])).join("")+
    (i===1?go(2,"Resultados"):i===4?go(6,"Comparar"):"");
   byId("finder").classList.remove("expanded");
   document.querySelectorAll("[data-view]").forEach(el=>el.setAttribute("aria-pressed",String(+el.dataset.view===i)));
   toggleMore(false);
   byId("matchFilter").parentElement.hidden=![1,2].includes(i);
   document.title=byId("pageTitle").textContent+" · Golden Tips";
 };
 requestAnimationFrame(()=>{refreshView(view);updateCompare()});
 return `<div class="archive">
 <aside>${logo()}<div id="finder"><input id="query" autocomplete="off" placeholder="Buscar equipo o jugador…" aria-label="Buscar equipo o jugador"><div id="hits" aria-live="polite" hidden></div></div><nav>${menu}</nav><footer>● Archivo histórico<p>${personal?"Acceso privado · Golden Personal":"Acceso abierto · Sin registro"}</p></footer></aside>
 <main><div class="toolbar">${logo()}<div class="sports">${["Fútbol","NBA"].map((s,i)=>`<button aria-pressed="${Number(nba)===i}" ${Number(nba)===i?"":`data-players-season="${other?.competition_id}/${other?.season}"`}>${s}</button>`).join("")}</div>
 <div class="selectors"><select id="competition" aria-label="Competición">${options(leagues,league)}</select><select id="campaign" aria-label="Temporada">${options(seasonOptions,season)}</select></div>
 <div class="quick"><a href="/copas/">${icon(3)} Copas</a></div></div>
 <div class="inner"><div class="headline"><div><b>Resumen de temporada</b><h1 id="pageTitle" tabindex="-1">${esc(comp)}</h1><p id="intro">Archivo histórico · ${esc(season)} · ${fmt(n)} partidos${coverageDate}</p></div><a class="openDay" href="${todayUrl}">${icon(1)}${["epl","laliga","nba"].includes(league)?"Jornada · H2H":"Jornada Premier League"} ↗</a></div>
 <div id="subnav"></div>${controls}${coverage}
 ${screens.map(([,body],i)=>`<div class="st-view" data-screen="${i}" ${view===i?"":"hidden"}>${body}</div>`).join("")}
 ${creditLine}</div></main>
 <nav id="more" aria-label="Más secciones" hidden>${menu}<a href="/copas/">Copas internacionales</a><a href="/beta/">Beta anterior</a></nav>
 <nav class="dock" aria-label="Navegación móvil">${go(0,"Inicio")}<a href="${todayUrl}">${icon(1)}Jornada</a>${go(6,"Comparar")}<button id="searchBtn" aria-label="Buscar equipo o jugador"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/></svg>Buscar</button><button id="moreBtn" aria-controls="more" aria-expanded="false">${icon(2)}Más</button></nav></div>`;
};

function chooseSeason(v){
 const s=byId("seasonGroup");s.value=v;
 if(s.value)s.dispatchEvent(new Event("change",{bubbles:true}));
}
document.addEventListener("change",e=>{
 const id=e.target.id;
 if(["formTeam","formCount","formVenue"].includes(id))updateRecent();
 if(id==="competition"){
   const eligible=[...byId("seasonGroup").options].filter(o=>o.value.startsWith(e.target.value+"/"));
   chooseSeason((eligible.find(o=>o.value.endsWith("/"+byId("campaign").value))||eligible[0]).value);
 }
 if(id==="campaign")chooseSeason(byId("competition").value+"/"+e.target.value);
 if(["stA","stB"].includes(id))updateCompare();
});
document.addEventListener("input",e=>{
 if(e.target.id!=="query")return;
 const q=searchText(e.target.value.trim()),list=byId("hits");
 list.hidden=!q;
 if(!q){list.replaceChildren();return}
 const matches=[];
 for(let i=0;i<lookup.length && matches.length<8;i++){
  const [name,k,key]=lookup[i];
  if(key.includes(q))matches.push(`<button data-pick="${i}">${esc(name)} <small>${k===4?"Equipo":"Jugador"}</small></button>`);
 }
 list.innerHTML=matches.join("")||"<p>Sin coincidencias en esta temporada.</p>";
});
function searchText(value){
 return value.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"");
}
function toggleMore(open){
 const menu=byId("more");
 menu.hidden=!open;
 byId("moreBtn").setAttribute("aria-expanded",String(open));
 if(open){menu.scrollTop=0;menu.querySelector("button,a").focus({preventScroll:true})}
}
document.addEventListener("keydown",e=>{
 if(!byId("more")||e.isComposing)return;
 if(e.key==="Escape"&&byId("finder").classList.contains("expanded")&&byId("hits").hidden){
  byId("finder").classList.remove("expanded");byId("searchBtn").focus();
 }else if(e.key==="Escape"&&!byId("more").hidden){
  toggleMore(false);byId("moreBtn").focus();
 }else if(e.target.closest("#finder")&&!byId("hits").hidden){
  if(e.key==="Escape"){
   byId("hits").hidden=true;byId("query").focus();
  }else if(e.target.id==="query"&&e.key==="ArrowDown"){
   e.preventDefault();byId("hits").querySelector("button")?.focus();
  }
 }
});
document.addEventListener("focusin",e=>{
 if(!byId("more"))return;
 if(!e.target.closest("#more,#moreBtn")&&!byId("more").hidden)toggleMore(false);
 if(!e.target.closest("#finder")){
   byId("hits").hidden=true;byId("finder").classList.remove("expanded");
 }
});
document.addEventListener("click",e=>{
 const el=e.target.closest("button");
 if(!byId("hits"))return;
 if(!e.target.closest("#finder")){
   byId("hits").hidden=true;byId("finder").classList.remove("expanded");
 }
 if(!e.target.closest("#more,#moreBtn")&&!byId("more").hidden)toggleMore(false);
 if(!el)return;
 const d=el.dataset;
 if(el.id==="searchBtn"){
   byId("finder").classList.add("expanded");byId("query").focus();
 }
 if(el.id==="moreBtn")toggleMore(byId("more").hidden);
 if(d.view!=null){
  refreshView(+d.view);window.scrollTo(0,0);
  if(el.closest("#more,.dock"))byId("pageTitle").focus({preventScroll:true});
 }
 if(d.match!=null)selectResult(+d.match,true);
 if(d.step!=null)selectResult(matchIndex+Number(d.step),false);
 if(d.pick!=null){
  const [name,k]=lookup[+d.pick];
  if(k===4){byId("stTeam").value=name;byId("stTeam").dispatchEvent(new Event("change",{bubbles:true}))}
  else{byId("playerFilter").value=name;byId("playerFilter").dispatchEvent(new Event("input",{bubbles:true}))}
  byId("hits").hidden=true;byId("query").value="";
  if(k===4){document.querySelector('aside [data-view="6"]').click();document.querySelector('#subnav [data-view="4"]').click()}
  else document.querySelector('aside [data-view="7"]').click();
  byId("pageTitle").focus({preventScroll:true});
 }
});

let moduleAction=()=>{},moduleInput=()=>{},scenario=()=>{};
function buildModules(ctx,ui){
 const {screens,teams,results,upcoming,model,nba,season,players,metrics,star,saved,summary,table,row,options,recent,standingsNote,creditLine,fixtures,form}=ctx;
 const {block,badges,comp,team}=ui;
 const emptyNote='<p>Sin registros para esta selección.</p>';
 const actions=(items,key)=>`<div class="switches">${items.map((name,i)=>`<button data-${key}="${i}" aria-pressed="${i===0}">${name}</button>`).join("")}</div>`;
 const meter=(title,value,max=1,caption=pct(value))=>`<div class="meter"><div>${esc(title)}<b>${esc(caption)}</b></div><div><i style="width:${Math.max(0,Math.min(100,value*100/(max||1)))}%"></i></div></div>`;
 const unit=nba?"Puntos":"Goles";
 const formHTML=()=> {
  const name=byId("formTeam").value,limit=Number(byId("formCount").value),venue=byId("formVenue").value;
  const series=recent(name).filter(m=>venue==="all"||m[venue]===name).slice(0,limit).reverse();
  const target=byId("recentPanel");
  if(!series.length){target.innerHTML='<p>Sin partidos finalizados para esta selección.</p>';return}
  const scores=series.map(m=>m.home===name?[m.hg,m.ag]:[m.ag,m.hg]);
  const avg=f=>scores.reduce((n,[a,b])=>n+f(a,b),0)/scores.length;
  const gf=avg(a=>a),ga=avg((a,b)=>b),dev=Math.sqrt(avg(a=>(a-gf)**2));
  const count=f=>scores.filter(([a,b])=>f(a,b)).length;
  const wins=count((a,b)=>a>b),losses=count((a,b)=>a<b);
  const threshold=nba?220.5:2.5;
  const max=Math.max(1,...scores.flat());
  const bars=scores.map(([a,b],i)=>`<div title="${esc(series[i].day)} · ${a} – ${b}"><div><i style="height:${a*100/max}%"></i><i style="height:${b*100/max}%"></i></div><small>${i+1}</small></div>`).join("");
  const history=series.map((m,i)=>{
   const [a,b]=scores[i];
   return row([i+1,esc(m.day),esc(m.home===name?m.away:m.home),m.home===name?"Local":"Visita",a,b,a>b?"Victoria":a===b?"Empate":"Derrota"]);
  }).reverse();
  const sequence=`<p>${esc(series[0].day)} a ${esc(series.at(-1).day)} · ${series.length} de ${limit} partidos solicitados · ${wins} V / ${series.length-wins-losses} E / ${losses} D</p>`;
  const caption=`<p class="legend"><span>● A favor</span>　● En contra</p><div class="recentBars" role="img" aria-label="Anotación de cada partido, del más antiguo al más reciente. Datos en la tabla siguiente.">${bars}</div>`;
  const frequency=(label,fn)=>meter(label,avg(fn),1,count(fn)+"/"+scores.length+" · "+pct(avg(fn)));
  const rates=frequency("Victorias",(a,b)=>a>b)+frequency("Total superior a "+fmt(threshold),(a,b)=>a+b>threshold)+(nba?frequency("Victoria por 10 o más",(a,b)=>a-b>=10)+frequency("Margen de 5 o menos",(a,b)=>Math.abs(a-b)<=5):frequency("Ambos marcan",(a,b)=>a>0&&b>0)+frequency("Portería a cero",(a,b)=>b===0));
  target.innerHTML=sequence+summary([[unit+" a favor / PJ",fmt(gf)],[unit+" en contra / PJ",fmt(ga)],["Margen medio",fmt(gf-ga)],["Desv. estándar",fmt(dev)]])+
   `<div class="duo">${block("Anotación por partido",scores.length+" PJ",caption)}${block("Frecuencias históricas","Muestra elegida",rates)}</div>`+
   block(esc(name),"Detalle",table(["N.º","Fecha","Rival","Sede","Favor","Contra","Resultado"],history)+
   '<p>La desviación estándar mide cuánto varía la anotación del equipo. El total suma ambos marcadores. Las frecuencias describen esta muestra histórica y no predicen el siguiente partido.</p>');
 };
 const formSelect=(id,title,items)=>`<label>${title}<select id="${id}">${options(items,items[0]?.[0])}</select></label>`;
 screens[11][1]=block("Rendimiento reciente",esc(season),`<div class="filters" id="formControls">${formSelect("formTeam","Equipo",teams.map(t=>[t.name,t.name]))}${formSelect("formCount","Últimos partidos",["5","10","20"].map(n=>[n,n]))}${formSelect("formVenue","Sede",[["all","Todas"],["home","Local"],["away","Visitante"]])}</div>`)+'<div id="recentPanel" aria-live="polite"></div>'+screens[11][1];
 updateRecent=formHTML;
 const records=[...results,...upcoming];
 const unresolved=ctx.matches.filter(m=>m.status==="unknown").length;
 screens[15][1]=block("Calidad de los datos",esc(season),summary([["Finalizados",results.length],["Programados",upcoming.length],["Sin marcador",unresolved],["Perfiles",players.length]])+'<p>Los registros sin marcador se excluyen de clasificaciones, tendencias y simulaciones. El total corresponde al archivo disponible y puede ser parcial.</p>')+screens[15][1];
 const score=m=>m.hg==null?"vs":m.hg+" – "+m.ag;
 const matchButton=(m,i)=>`<button data-inspect="${i}" class="fixture"><span>${esc(m.home)} · ${esc(m.away)}<small>${esc(m.day)} · ${m.hg==null?"Programado":"Final"}</small></span><b>${score(m)}</b></button>`;
 let filter=0,chosen=0;
 const inspector=m=>m?block("Duelo seleccionado",esc(m.day),`<div class="versus"><span>${esc(m.home)}</span><strong>${score(m)}</strong><span>${esc(m.away)}</span></div><p>Forma al cierre del archivo · últimos cinco partidos</p>${[m.home,m.away].map(t=>`<div class="pair"><span>${esc(t)}</span>${badges(t)}</div>`).join("")}
 <div class="paired"><button class="primary" data-transfer="9">Abrir simulador</button><button data-transfer="6">Comparar equipos</button></div>`):emptyNote;
 function matches(){
  const q=byId("matchFilter").value.toLowerCase().trim();
  const ids=records.map((m,i)=>i).filter(i=>{
   const m=records[i];
   return (!filter||(filter===1?m.hg==null:m.hg!=null))&&[m.home,m.away,m.day].join(" ").toLowerCase().includes(q);
  });
  if(!ids.includes(chosen))chosen=ids[0];
  byId("matchList").innerHTML=ids.map(i=>matchButton(records[i],i)).join("")||emptyNote;
  byId("matchCount").textContent=ids.length+" encuentros";
  selectGame(chosen);
 }
 function selectGame(i){
  chosen=i;
  byId("inspect").innerHTML=inspector(records[i]);
  document.querySelectorAll("[data-inspect]").forEach(b=>b.setAttribute("aria-current",String(+b.dataset.inspect===i)));
 }
 screens[1][1]=`<div class="duo calendar"><section class="box"><header><h2>Encuentros</h2><small id="matchCount"></small></header>${actions(["Todos","Programados","Finalizados"],"fixturetype")}<div id="matchList"></div></section><div id="inspect"></div></div>`;
 function ranking(scope){
  const rows=teams.map(t=>{
   const games=recent(t.name).filter(m=>!scope||(scope===1?m.home:m.away)===t.name);
   const pairs=games.map(m=>m.home===t.name?[m.hg,m.ag]:[m.ag,m.hg]);
   const sum=f=>pairs.reduce((a,[u,v])=>a+f(u,v),0);
   const win=sum((u,v)=>+(u>v)),draw=sum((u,v)=>+(u===v)),gf=sum(u=>u),ga=sum((u,v)=>v);
   return {name:t.name,n:games.length,win,draw,gf,ga,d:gf-ga,pts:nba?win:3*win+draw,
    seq:pairs.slice(0,5).reverse().map(([u,v])=>u>v?"V":u<v?"D":"E")};
  }).sort((a,b)=>b.pts-a.pts||b.d-a.d||b.gf-a.gf||a.name.localeCompare(b.name));
  const leader=fn=>rows.filter(t=>t.n).sort((a,b)=>fn(b)-fn(a))[0];
  const cards=[["Líder",leader(t=>t.pts)],["Mayor anotación",leader(t=>t.gf)],["Menos recibidos",leader(t=>-t.ga)],["Mejor diferencia",leader(t=>t.d)]];
  return `<div class="leaders">${cards.map(([name,t])=>`<div><small>${name}</small><b>${esc(t?.name||"—")}</b></div>`).join("")}</div>`+
  table(["#","Equipo","PJ","G",...(nba?[]:["E"]),"P","Favor","Contra","Dif.","Forma",nba?"Victorias":"Pts"],rows.map((t,i)=>row([i+1,star(t.name)+monogram(t.name)+esc(t.name),t.n,t.win,...(nba?[]:[t.draw]),t.n-t.win-t.draw,t.gf,t.ga,t.d,`<div class="streak">${t.seq.map(s=>`<b class="s${s}">${s}</b>`).join("")}</div>`,t.pts])));
 }
 screens[3][1]=block("Clasificación · "+esc(comp),esc(season),actions(["General","Local","Visitante"],"scope")+`<div id="ranked">${ranking(0)}</div><p>${esc(standingsNote)} Cálculo basado en los partidos registrados.</p>`);
 if(players.length){
  const maxes=metrics.map((_,i)=>Math.max(0,...players.map(p=>p[i+2])));
  function profile(k){
   const p=players[k];if(!p)return emptyNote;
   return block(esc(p[0]),"Ficha individual",`<p>${esc(p[1])} · ${esc(season)}</p>${metrics.map((m,i)=>meter(m,p[i+2],maxes[i],fmt(p[i+2]))).join("")}<p>Escala relativa al máximo de cada columna. Los valores negativos se muestran en cifras.</p>${metrics[0]==="PTS"?`<button class="goldOpen" data-athlete="${encodeURIComponent(JSON.stringify([p,season,ctx.league]))}">Temporada, carrera y tiros ↗</button>`:""}<button class="primary" data-vs="${k}" ${players.length<2?"hidden":""}>Comparar con otro jugador</button>`);
  }
  const roster=screens[7][1].replace(/<tbody>[\s\S]*?<\/tbody>/,()=>"<tbody>"+players.map((p,i)=>row([`<button class="player" data-person="${i}">${esc(p[0])}</button>`,...p.slice(1).map(esc)])).join("")+"</tbody>");
  screens[7][1]=`<div class="duo athletes">${roster}<div id="profile">${profile(0)}</div></div>`;
  ui.profile=profile;
 }
 const favoriteList=saved.map(t=>`<div class="pair"><span>${monogram(t.name)}${esc(t.name)}<small>Elo ${fmt(t.elo)} · ${t.played} partidos</small></span>${star(t.name)}</div>`).join("");
 const sourceCard=block("Fuentes de datos",esc(season),`<div class="pair">Partidos con marcador <b>${results.length}</b></div><div class="pair">Perfiles individuales <b>${players.length}</b></div><div class="pair">Último resultado <b>${esc(results[0]?.day||"—")}</b></div>${creditLine}${go(15,"Revisar cobertura")}`);
 screens[13][1]=`<div class="duo">${block("Equipos favoritos",saved.length+" en esta temporada",favoriteList||'<p>Marca una estrella en Clasificaciones para guardar el equipo en este dispositivo.</p>'+go(3))}${sourceCard}</div>`+block("Resultados recientes","Últimos 10",fixtures(results.filter(m=>saved.some(t=>[m.home,m.away].includes(t.name))).slice(0,10)));
 if(model?.status==="evaluated"&&model.calibration){
  const groups=model.calibration;
  const x=p=>38+320*p,y=p=>210-188*p;
  const curve=`<svg class="curve" viewBox="0 0 390 248" role="img" aria-label="Predicción de victoria local frente a frecuencia observada">
   ${[0,.25,.5,.75,1].map(p=>`<path d="M38 ${y(p)}H358" stroke="#333"/><text x="2" y="${y(p)+4}">${100*p}%</text><text x="${x(p)}" y="232" text-anchor="middle">${100*p}%</text>`).join("")}
   <path d="M38 210L358 22" stroke="#888" stroke-dasharray="5 5"/><polyline points="${groups.map(g=>x(g.predicted)+","+y(g.observed)).join(" ")}" fill="none" stroke="gold" stroke-width="2"/>
   ${groups.map(g=>`<circle cx="${x(g.predicted)}" cy="${y(g.observed)}" r="5" fill="gold"><title>${pct(g.predicted)} → ${pct(g.observed)} · n=${g.n}</title></circle>`).join("")}</svg>`;
  screens[12][1]=summary([["Brier score",model.brier.toFixed(3)],["Log loss",model.log_loss.toFixed(3)],["Precisión",pct(model.accuracy)],["Partidos de prueba",model.test]])+
   `<div class="duo">${block("Curva de calibración","Elo + regresión",curve+'<p>Horizontal · probabilidad estimada. Vertical · frecuencia observada. La diagonal representa calibración perfecta.</p>')}${block("Precisión mensual","Aciertos",model.monthly.map(m=>meter(m.month+" · "+m.n+" partidos",m.accuracy)).join(""))}</div>`+
   block("Auditoría del modelo",esc(season),`<p>Victoria local frente a cualquier otro resultado. Se exigen tres partidos previos por equipo. Entrenamiento cronológico con ${model.train} encuentros y evaluación con los ${model.test} siguientes. Brier de referencia ${model.baseline_brier.toFixed(3)}. Un Brier menor indica menos error.</p>`+table(["Pronóstico medio","Frecuencia observada","Partidos"],groups.map(g=>row([pct(g.predicted),pct(g.observed),g.n]))));
 }

 const slider=(key,label,max,value,min=0)=>`<label>${label}<input type="range" id="${key}" min="${min}" max="${max}" value="${value}"><span id="${key}Label">${value}%</span></label>`;
 screens[9][1]=block("Configuración del escenario",nba?"Margen normal":"Poisson",screens[9][1].match(/<form[\s\S]*?<\/form>/)[0].replace('<button class="btn primary">Simular',slider("venue","Ajuste local",15,0,-15)+slider("weight","Peso de los últimos 5",100,0)+'<button class="btn primary">Simular')+
  '<p>Las tasas combinan ataque propio y defensa rival al cierre de la temporada. Los ajustes son manuales. Este escenario histórico no reproduce una predicción previa al partido.</p>')+'<div id="forecast" aria-live="polite"></div>';
 scenario=async()=>{
  const form=byId("seasonSim"),dest=byId("forecast");
  const a=team(form.elements.home.value),b=team(form.elements.away.value);
  if(!a?.played||!b?.played||a===b){dest.textContent="Elige equipos distintos con resultados.";return}
  const w=+byId("weight").value/100,h=+byId("venue").value/100;
  function rate(t,attack){
   const games=recent(t.name).slice(0,5);
   const lately=games.reduce((s,m)=>s+((m.home===t.name)===attack?m.hg:m.ag),0)/games.length;
   return (1-w)*(attack?t.gf:t.ga)/t.played+w*lately;
  }
  const u=(rate(a,true)+rate(b,false))*(1+h)/2,v=(rate(b,true)+rate(a,false))/2;
  const price=form.elements.price.valueAsNumber;
  let probs,extra="";
  if(nba){
   const margins=results.map(m=>m.hg-m.ag);
   const mean=margins.reduce((a,b)=>a+b,0)/margins.length;
   const sd=Math.sqrt(margins.reduce((s,n)=>s+(n-mean)**2,0)/margins.length);
   if(!(sd>0)){dest.textContent="Faltan resultados para estimar la dispersión.";return}
   const r=await api("/analytics/model/margin",{mean:u-v,sd});
   probs=[r.above,0,r.below];
   extra=block("Margen estimado","Puntos",summary([["Local",fmt(u)],["Visitante",fmt(v)],["Diferencia",fmt(u-v)],["Desviación",fmt(sd)]]));
  }else{
   const poisson=rate=>{
    const p=[Math.exp(-rate)];
    for(let i=1;i<=Math.max(40,Math.ceil(rate*3));i++)p.push(p[i-1]*rate/i);
    return p;
   };
   const home=poisson(u),away=poisson(v);
   probs=[0,0,0];
   home.forEach((p,i)=>away.forEach((q,j)=>probs[i>j?0:i===j?1:2]+=p*q));
   const z=u+v;
   const lines=meter("Más de 2,5 goles",1-Math.exp(-z)*(1+z+z*z/2))+meter("Ambos marcan",(1-home[0])*(1-away[0]))+meter("Local sin recibir gol",away[0])+meter("Menos de 3,5 goles",Math.exp(-z)*(1+z+z*z/2+z**3/6));
   const grid=table(["L / V",0,1,2,3,4,5],home.slice(0,6).map((p,i)=>row([i,...away.slice(0,6).map(q=>`<span class="cell" style="background:rgb(38 194 137 / ${Math.min(.7,p*q*4)})">${(100*p*q).toFixed(1)}%</span>`)])));
   extra=`<div class="duo">${block("Matriz de marcadores","0 a 5 goles",grid+'<p>Filas del local y columnas del visitante. La distribución incluye también marcadores superiores.</p>')}${block("Líneas estadísticas","Poisson",lines)}</div>`;
  }
  const top=summary([["Local",pct(probs[0])],...(nba?[]:[["Empate",pct(probs[1])]]),["Visitante",pct(probs[2])]]);
  dest.innerHTML=block("Proyección del resultado",nba?"Dos resultados":"1X2",top+`<div class="distribution">${probs.map(x=>`<i style="width:${x*100}%"></i>`).join("")}</div><p>Medias estimadas · ${esc(a.name)} ${fmt(u)} · ${esc(b.name)} ${fmt(v)}</p>`+(price?`<p>Probabilidad implícita ${pct(1/price)} · Valor esperado por unidad local ${fmt(price*probs[0]-1)}</p>`:""))+extra;
 };
 moduleInput=el=>{
  if(el.id==="matchFilter")matches();
  if(["weight","venue"].includes(el.id))byId(el.id+"Label").textContent=el.value+"%";
  if(el.closest("#seasonSim"))byId("forecast").textContent="Pulsa Simular para actualizar el escenario.";
  if(el.id==="playerFilter"){
   const found=byId("seasonPlayers").querySelector("tbody tr:not([hidden]) [data-person]");
   byId("profile").innerHTML=found?ui.profile(+found.dataset.person):emptyNote;
  }
 };
 moduleAction=el=>{
  const d=el.dataset;
  if(d.scope!=null||d.fixturetype!=null){
   for(const b of el.parentNode.children)b.setAttribute("aria-pressed",String(el===b));
   if(d.scope!=null)byId("ranked").innerHTML=ranking(+d.scope);
   else{filter=+d.fixturetype;matches()}
  }
  if(d.inspect!=null){selectGame(+d.inspect);if(innerWidth<=1100)byId("inspect").scrollIntoView({block:"center"})}
  if(d.person!=null){byId("profile").innerHTML=ui.profile(+d.person);if(innerWidth<851)byId("profile").scrollIntoView({block:"center"})}
  if(d.vs!=null){
   byId("gtaPlayerA").value=d.vs;
   if(byId("gtaPlayerB").value===d.vs)byId("gtaPlayerB").value=d.vs==="0"?"1":"0";
   byId("gtaPlayerA").dispatchEvent(new Event("change",{bubbles:true}));
   document.querySelector('#subnav [data-view="8"]').click();
  }
  if(d.transfer!=null||d.duel!=null){
   const m=records[d.duel!=null?matchIndex:chosen],form=byId("seasonSim");
   byId("stA").value=form.elements.home.value=m.home;
   byId("stB").value=form.elements.away.value=m.away;
   byId("stA").dispatchEvent(new Event("change",{bubbles:true}));
   document.querySelector('aside [data-view="'+(d.duel??d.transfer)+'"]').click();
   form.elements.price.value="";scenario();
  }
 };
 requestAnimationFrame(()=>{if(byId("matchList")){matches();scenario();updateRecent()}});
}
document.addEventListener("input",e=>moduleInput(e.target));
document.addEventListener("click",e=>{const el=e.target.closest("button");if(el)moduleAction(el)});
document.addEventListener("submit",e=>{if(e.target.id==="seasonSim"){e.preventDefault();scenario()}});
function spider(a,b,recent,block){
 const names=["Ataque","Defensa","Victorias","Forma","Elo"];
 const stats=t=>{
  const games=recent(t.name);
  const won=arr=>arr.filter(m=>(m.home===t.name?m.hg-m.ag:m.ag-m.hg)>0).length/arr.length;
  return [t.gf/t.played,1/(1+t.ga/t.played),won(games),won(games.slice(0,5)),t.elo];
 };
 const aa=stats(a),bb=stats(b);
 const pt=(i,r)=>[170+r*Math.sin(i*2*Math.PI/5),139-r*Math.cos(i*2*Math.PI/5)].join(",");
 const poly=(f,color)=>`<polygon points="${names.map((_,i)=>pt(i,95*f(i))).join(" ")}" stroke="${color}" stroke-width="1.6" fill="${color}" fill-opacity="${color==="#444"?0:.2}"/>`;
 const chart=`<svg role="img" aria-label="Perfil relativo de los dos equipos" viewBox="0 0 340 274">${[.25,.5,.75,1].map(k=>poly(()=>k,"#444")).join("")}${[aa,bb].map((v,j)=>poly(i=>v[i]/(Math.max(aa[i],bb[i])||1),j?"#ffd700":"#26c289")).join("")}${names.map((s,i)=>`<text transform="translate(${pt(i,119)})" text-anchor="middle" fill="#ccc" font-size="12">${s}</text>`).join("")}</svg>`;
 return block("Perfil de equipos","Escala relativa",`<p class="legend"><span>● ${esc(a.name)}</span>　● ${esc(b.name)}</p>`+chart+'<p>Mejor valor del par en el borde. Defensa premia recibir menos. Forma mide victorias en los últimos cinco partidos.</p>');
}



