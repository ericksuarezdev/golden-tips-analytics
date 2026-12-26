"use strict";
const labels=["Dashboard","Calendario y Partidos","Resultados","Clasificaciones","Equipos","Rachas","Comparación Equipos","Jugadores","Comparador de jugadores","Simulador Predictivo","Cuotas","Gráficos Rendimiento","Validación Modelos","Favoritos","Alertas","Gestión de Datos"];
const glyphs=["M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z","M4 6h16v15H4z M4 11h16 M8 3v5 M16 3v5","M3 12h18 M5 8h14 M7 16h10","M4 21v-9h4v9z M10 21V4h4v17z M16 21V8h4v13z","M4 20v-3q0-8 12-4v7 M14 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M17 5q6 3 0 6 M18 14q4 0 4 5","M3 19L9 9l5 4 7-10 M15 3h6v6","M3 9h17l-5-5 M21 15H4l5 5","M14 18q-6-10-12 0 M11 7a3 3 0 1 1-6 0 3 3 0 1 1 6 0 M20 14a3 3 0 1 1-6 0 3 3 0 1 1 6 0 M19 17l3 4","M4 4h16v16H4z M12 4v16","M4 19a10 10 0 1 1 16 0 M12 15l4-7 M7 11L5 9 M12 5v2 M19 10l-2 1","M5 19L19 5 M7 7h.1 M17 17h.1","M3 19l6-7 4 3 8-10 M16 5h5v5","M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M8 12l3 3 5-6","M12 2l3 7 7 .5-5.5 5 1.6 7L12 18l-6.1 3.5 1.6-7-5.5-5L9 9z","M4 17h16l-2-4V9a6 6 0 0 0-12 0v4z M10 21h4","M3 6a9 3 0 1 0 18 0 9 3 0 1 0-18 0v12a9 3 0 0 0 18 0V6 M3 12q9 6 18 0"];
const icon=i=>`<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="${glyphs[i]}"/></svg>`;
const go=(i,t=labels[i],cls="")=>`<button class="${cls}" data-view="${i}">${icon(i)}${t}</button>`;
const logo=()=>`<a href="/" class="logo"><img alt="" src="${document.querySelector('link[rel=icon]').href}"><span>GOLDEN TIPS<small>ANALYTICS · V16</small></span></a>`;
let refreshView,matchIndex=0,activeGroup="",lookup=[],updateCompare;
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
 const seasonOptions=current.filter(s=>s.competition_id===league).map(s=>[s.season,s.season]);
 const other=seasons.find(s=>nba?s.competition_id==="epl"&&s.season==="2025-26":s.competition_id==="nba");
 const nav=[0,1,6,7,3,9,11,12,13,15];
 const link=`<a href="/radar/">${icon(5)}Golden Radar</a>`;
 const menu=nav.map(i=>(i===6?link:"")+go(i)).join("");
 const n=results.length,avg=n?results.reduce((a,m)=>a+m.hg+m.ag,0)/n:0;
 const ok=model?.status==="evaluated";
 const kpis=summary([["Partidos analizados",n],["Precisión del modelo",ok?pct(model.accuracy):"—"],["Brier score",ok?model.brier.toFixed(3):"—"],[nba?"Puntos / partido":"Goles / partido",n?avg.toFixed(2):"—"]]);
 const match=results[matchIndex],team=t=>teams.find(x=>x.name===t);
 const badges=t=>`<div class="streak">${form(t).map(v=>`<b class="s${v}">${v}</b>`).join("")}</div>`;
 const perf=t=>recent(t).slice(0,8).reverse().map(m=>m.home===t?m.hg:m.ag);
 const block=(title,sub,body)=>`<section class="box"><header><h2>${title}</h2><small>${sub}</small></header>${body}</section>`;
 const side=(t,label)=>`<div><small>${label} · ELO ${Math.round(team(t).elo)}</small><strong>${esc(t)}</strong>${badges(t)}</div>`;
 const outcomes=[results.filter(m=>m.hg>m.ag).length,results.filter(m=>m.hg===m.ag).length,results.filter(m=>m.hg<m.ag).length].map(v=>v/(n||1));
 const duel=match?block("ϟ  Duelo destacado · "+esc(comp),esc(match.day),`<div class="duel">${side(match.home,"LOCAL")}<div><small>MARCADOR</small><strong>${match.hg} – ${match.ag}</strong></div>${side(match.away,"VISITANTE")}</div>
 <div class="split"><span>Local ${pct(outcomes[0])}</span>${nba?"":"<span>Empate "+pct(outcomes[1])+"</span>"}<span>Visitante ${pct(outcomes[2])}</span></div>
 <div class="distribution">${outcomes.map(p=>`<i style="width:${100*p}%"></i>`).join("")}</div><small>Frecuencias históricas de la competición · ${n} partidos</small>`):panel("Duelo destacado","Sin resultados disponibles");
 const trend=match?block("Tendencia de rendimiento","Últimos 8 partidos",`<p class="legend"><span>● ${esc(match.home)}</span>　● Media por equipo</p>`+chart(perf(match.home),avg/2)):"";
 const ranks=(all=false)=>table(["#","Equipo","PJ","Dif.",...(all?["Forma"]:[]),nba?"V":"Pts"],teams.slice(0,all?teams.length:6).map((t,i)=>row([String(i+1).padStart(2,"0"),(all?star(t.name):"")+esc(t.name),t.played,(t.gf>t.ga?"+":"")+(t.gf-t.ga),...(all?[badges(t.name)]:[]),`${t.points}<div class="pts" style="width:${100*t.points/Math.max(teams[0].points,1)}%"></div>`])));
 const ranking=block("Clasificación · "+esc(comp),esc(season),'<div class="compact">'+ranks()+'</div>');
 const games=block("Calendario y partidos","Recientes",results.slice(0,6).map((m,i)=>`<button class="game" data-match="${i}"><small>${m.day}</small><span>${esc(m.home)}</span><b>${m.hg} – ${m.ag}</b><span>${esc(m.away)}</span></button>`).join(""));
 screens[0][1]=kpis+`<div class="columns"><div>${duel}${trend}</div><div>${ranking}${games}</div></div>`;
 screens[3][1]=block("Clasificación calculada",esc(season),"<p>"+esc(standingsNote)+"</p>"+ranks(true));
 screens[11][1]=trend+screens[11][1];
 screens[12][1]=kpis+screens[12][1];
 screens[15][1]+=history+'<p>El archivo se actualiza con cada publicación de datos. Los favoritos se guardan en este navegador.</p><a href="/beta/">Abrir la beta anterior</a>';
 screens[6][1]+='<div id="comparison"></div>';
 updateCompare=()=>{
  const a=team(byId("stA").value),b=team(byId("stB").value);
  if(!a||!b||a===b||!a.played||!b.played){byId("comparison").textContent="Elige equipos diferentes con partidos jugados.";return}
  byId("comparison").innerHTML=block(esc(a.name)+" vs "+esc(b.name),"Temporada",["Elo","Anotados por partido","Recibidos por partido","Victorias (%)"].map((label,i)=>{
   const [u,v]=[a,b].map(t=>[t.elo,t.gf/t.played,t.ga/t.played,100*formWins(t)/t.played][i]);
   return `<div class="compare"><div class="split"><b>${fmt(u)}</b>${label}<b>${fmt(v)}</b></div><div class="distribution"><i style="width:${100*u/(u+v||1)}%"></i><i></i><i style="flex:1"></i></div></div>`
  }).join(""));
 };
 function formWins(t){return recent(t.name).filter(m=>(m.home===t.name?m.hg-m.ag:m.ag-m.hg)>0).length}
 lookup=[...teams.map(t=>[t.name,4]),...players.map(p=>[p[0],7])];
 const related=[[1,2,14],[4,5,6],[7,8],[9,10],[13,14,15]];
 refreshView=i=>{
   byId("pageTitle").textContent=i?labels[i]:"Dashboard Principal";
   byId("intro").hidden=!!i;
   byId("subnav").innerHTML=(related.find(g=>g.includes(i))||[]).map(v=>go(v)).join("");
   document.querySelectorAll("[data-view]").forEach(el=>el.setAttribute("aria-pressed",String(+el.dataset.view===i)));
   byId("more").hidden=true;
   byId("matchFilter").parentElement.hidden=![1,2].includes(i);
   document.title=byId("pageTitle").textContent+" · Golden Tips";
 };
 requestAnimationFrame(()=>{refreshView(view);updateCompare()});
 return `<div class="archive">
 <aside>${logo()}<div id="finder"><input id="query" autocomplete="off" placeholder="Buscar equipo o jugador…" aria-label="Buscar equipo o jugador"><div id="hits" hidden></div></div><nav>${menu}</nav><footer>● Archivo histórico<p>Acceso abierto · Sin registro</p></footer></aside>
 <main><div class="toolbar">${logo()}<div class="sports">${["Fútbol","NBA"].map((s,i)=>`<button aria-pressed="${Number(nba)===i}" ${Number(nba)===i?"":`data-players-season="${other?.competition_id}/${other?.season}"`}>${s}</button>`).join("")}</div>
 <div class="selectors"><select id="competition" aria-label="Competición">${options(leagues,league)}</select><select id="campaign" aria-label="Temporada">${options(seasonOptions,season)}</select></div>
 <small class="status">◎ Archivo histórico · ${n} partidos</small></div>
 <div class="inner"><div class="headline"><div><b>CENTRO DE INTELIGENCIA</b><h1 id="pageTitle">Dashboard Principal</h1><p id="intro">Resumen estadístico, duelos destacados y validación predictiva sobre datos históricos.</p></div>${go(9,"Simular partido","primary")}</div>
 <div id="subnav"></div>${controls}${coverage}
 ${screens.map(([,body],i)=>`<div class="st-view" data-screen="${i}" ${view===i?"":"hidden"}>${body}</div>`).join("")}
 ${creditLine}</div></main>
 <nav id="more" hidden>${menu}<a href="/beta/">Beta anterior</a></nav>
 <nav class="dock">${go(0,"Análisis")}${go(1,"Partidos")}${go(9,"Simular")}${go(3,"Tabla")}<button id="moreBtn">${icon(0)}Más</button></nav></div>`;
};

function chooseSeason(v){
 const s=byId("seasonGroup");s.value=v;
 if(s.value)s.dispatchEvent(new Event("change",{bubbles:true}));
}
document.addEventListener("change",e=>{
 const id=e.target.id;
 if(id==="competition"){
   const eligible=[...byId("seasonGroup").options].filter(o=>o.value.startsWith(e.target.value+"/"));
   chooseSeason((eligible.find(o=>o.value.endsWith("/"+byId("campaign").value))||eligible[0]).value);
 }
 if(id==="campaign")chooseSeason(byId("competition").value+"/"+e.target.value);
 if(["stA","stB"].includes(id))updateCompare();
});
document.addEventListener("input",e=>{
 if(e.target.id!=="query")return;
 const q=e.target.value.trim().toLowerCase(),list=byId("hits");
 list.hidden=!q;
 list.innerHTML=lookup.map(([name,k],i)=>name.toLowerCase().includes(q)?`<button data-pick="${i}">${esc(name)} <small>${k===4?"Equipo":"Jugador"}</small></button>`:"").filter(Boolean).slice(0,8).join("")||"<p>Sin coincidencias en esta temporada.</p>";
});
document.addEventListener("click",e=>{
 const el=e.target.closest("button");
 if(!byId("hits"))return;
 if(!e.target.closest("#finder"))byId("hits").hidden=true;
 if(!el)return;
 const d=el.dataset;
 if(el.id==="moreBtn")byId("more").hidden=!byId("more").hidden;
 if(d.view!=null){refreshView(+d.view);window.scrollTo(0,0)}
 if(d.match!=null){matchIndex=+d.match;renderPage();window.scrollTo(0,0)}
 if(d.pick!=null){
  const [name,k]=lookup[+d.pick];
  if(k===4){byId("stTeam").value=name;byId("stTeam").dispatchEvent(new Event("change",{bubbles:true}))}
  else{byId("playerFilter").value=name;byId("playerFilter").dispatchEvent(new Event("input",{bubbles:true}))}
  byId("hits").hidden=true;byId("query").value="";
  if(k===4){document.querySelector('aside [data-view="6"]').click();document.querySelector('#subnav [data-view="4"]').click()}
  else document.querySelector('aside [data-view="7"]').click();
 }
});
