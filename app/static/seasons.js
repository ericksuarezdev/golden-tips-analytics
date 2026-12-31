"use strict";
(() => {
  if (!document.querySelector('[data-page="archive"]')) return;
  titles.archive = "Ligas y favoritos";
  const entry=new URLSearchParams(location.search);
  let view=entry.get("vista")==="favoritos"?13:0, updateTeam;
  let group, selected, rival, includeLegacyNBA=false, favorites = new Set();
  try { favorites = new Set(JSON.parse(localStorage.getItem("gta-stars") || "[]")); } catch {}
  const options = (items, active) => items.map(([key,label]) =>
    `<option value="${esc(key)}" ${key===active?"selected":""}>${esc(label)}</option>`).join("");
  const table = (headers, rows) => '<div class="table-wrap"><table><thead><tr>' +
    headers.map(h=>"<th>"+h+"</th>").join("")+"</tr></thead><tbody>"+rows.join("")+"</tbody></table></div>";
  const row = cells => "<tr>"+cells.map(c=>"<td>"+c+"</td>").join("")+"</tr>";

  window.v4Pages.archive = async () => {
    if (state.mode !== "real" && !(publicViewer && !realAllowed)) return panel("Archivo de fútbol y NBA",
      "Las temporadas verificadas están separadas de la demostración.",
      '<button class="btn primary" data-mode="real">Ver datos reales</button>');
    const requestId=renderPage.token;
    const payload = await api("/golden-data/seasons");
    const active=Array.isArray(payload.nba_window?.seasons)?payload.nba_window.seasons:[];
    const allSeasons=payload.seasons.map(s=>({...s,legacy:s.competition_id.startsWith("nba")&&active.length>0&&!active.includes(s.season)}));
    if (!allSeasons.length) return empty("Sin temporadas","No hay registros autorizados.");
    const legacyNBA=allSeasons.some(s=>s.legacy),hasActiveNBA=allSeasons.some(s=>s.competition_id.startsWith("nba")&&active.includes(s.season));
    const seasons=allSeasons.filter(s=>!s.legacy||includeLegacyNBA||!hasActiveNBA);
    const groups = seasons.map(s=>[s.competition_id+"/"+s.season,s.name+" · "+s.season+(s.legacy?" · Archivo anterior":"")]);
    const latestNBA=groups.find(([key])=>key.startsWith("nba/"));
    if(!group&&["epl","laliga","nba"].includes(entry.get("liga"))){
      group=groups.find(([key])=>key.startsWith(entry.get("liga")+"/"))?.[0];
    }
    if(!group&&state.sport==="nba"&&latestNBA)group=latestNBA[0];
    if (!group && window.livePanel && groups.some(([key])=>key==="epl/2025-26")) group="epl/2025-26";
    if (!groups.some(([id])=>id===group)) group=groups[0][0];
    const [league,season]=group.split("/");
    const nba=league==="nba"||league==="nba-playoffs";
    const {teams,matches,model,players,credit,player_source,revisions={}}=await api("/golden-data/season?league="+encodeURIComponent(league)+"&season="+encodeURIComponent(season));
    if(requestId!==renderPage.token)return "";
    const names=teams.map(t=>[t.name,t.name]);
    const results=matches.filter(m=>m.status==="finished").reverse();
    const upcoming=matches.filter(m=>m.status==="scheduled");
    const alerts=upcoming.filter(m=>favorites.has(m.home)||favorites.has(m.away));
    const fixtures=items=>items.length?table(["Fecha","Local","Marcador","Visitante"],items.map(m=>
      row([esc(m.day),esc(m.home),m.hg==null?"—":m.hg+" : "+m.ag,esc(m.away)]))):"<p>Sin partidos disponibles.</p>";
    const star=name=>`<button class="fav" data-star="${esc(name)}" aria-label="Favorito ${esc(name)}" aria-pressed="${favorites.has(name)}">${favorites.has(name)?"★":"☆"}</button>`;
    const rank=table(nba?["Equipo","PJ","Victorias","PF","PC","Elo"]:["Equipo","PJ","Pts","GF","GC","Elo"], teams.map(t=>
      row([star(t.name)+esc(t.name),t.played,t.points,t.gf,t.ga,t.played?fmt(t.elo):"—"])));
    const controls=`<div class="filters"><label>Competición y temporada<select id="seasonGroup">${options(groups,group)}</select></label>
      <label>Filtrar partidos<input type="search" id="matchFilter" placeholder="Equipo o fecha"></label></div>`;
    const simulator=`<form id="seasonSim" class="filters">
      <label>Local<select name="home">${options(names,selected)}</select></label>
      <label>Visitante<select name="away">${options(names,rival||teams[1]?.name)}</select></label>
      <label>Cuota decimal local<input type="number" name="price" min="1.01" step=".01" placeholder="Opcional"></label>
      <button class="btn primary">Simular</button></form><output id="forecast" aria-live="polite"></output>`;
    const modern=nba&&season>="2021-22";
    const metrics=modern?["PTS","REB","AST","ROB","TAP","MIN","PJ"]:nba?["WAR","RAPTOR","Ataque","Defensa","Min","Posesiones"]:["Goles","Penales"];
    const playerNames=players.map(([name,team],i)=>[i,name+" · "+team]);
    const comparison=players.length>1?`<div class="filters">
      <label>Jugador A<select id="gtaPlayerA">${options(playerNames,0)}</select></label>
      <label>Jugador B<select id="gtaPlayerB">${options(playerNames,1)}</select></label></div>
      <div id="gtaDuel" aria-live="polite">${duel(players,metrics,0,1)}</div>`:"";
    currentPlayers=players;
    currentMetrics=metrics;
    const roster=players.length?panel(modern?"Promedios por partido":nba?"RAPTOR por equipo":"Goleadores",
      modern?"Puntos, rebotes, asistencias, robos, tapones y minutos por partido. PJ indica el total disputado.":nba?"Acumulados de temporada regular":"Solo goles registrados. No incluye autogoles.",
      '<label>Buscar jugador o equipo<input type="search" id="playerFilter"></label><div id="seasonPlayers">'+
      table(["Jugador","Equipo",...metrics],
        players.map(p=>row(p.map(esc))))+'</div><p>'+esc(player_source)+'</p>'):"";
    const playoff=league==="nba-playoffs";
    const tab=(title,body)=>panel(title,"",body);
    const summary=counts=>'<div class="st-metrics">'+counts.map(([key,value])=>
      `<div><small>${esc(key)}</small><strong>${esc(value)}</strong></div>`).join("")+'</div>';
    const bars=(items,max)=>'<div class="st-bars">'+items.map(([team,n])=>
      `<div><span>${esc(team)}</span><meter min="0" max="${max}" value="${n}"></meter><b>${fmt(n)}</b></div>`).join("")+'</div>';
    const recent=t=>results.filter(m=>m.home===t||m.away===t);
    const form=t=>recent(t).slice(0,5).reverse().map(m=>{
      const d=(m.hg-m.ag)*(m.home===t?1:-1);
      return d>0?"V":d<0?"D":"E";
    });
    const chooseTeam=(id,label,i)=>`<label>${label}<select id="${id}">${options(names,teams[i]?.name)}</select></label>`;
    const winners=teams.filter(t=>t.played).sort((a,b)=>b.elo-a.elo);
    const creditLine='<p class="source-credit">'+esc(credit)+'</p>';
    const alternateSeason=nba?seasons.find(s=>s.competition_id==="nba"&&active.includes(s.season)&&s.season!==season):seasons.find(s=>s.competition_id==="epl"&&s.season==="2025-26");
    const noPlayers=!alternateSeason?"<p>Sin registros individuales autorizados.</p>":`<p>Esta temporada no incluye datos individuales autorizados.</p><button type="button" class="btn primary" data-players-season="${esc(alternateSeason.competition_id+"/"+alternateSeason.season)}">Ver ${esc(alternateSeason.name+" "+alternateSeason.season)}</button>`;
    const standingsNote=playoff?"Victorias acumuladas en eliminatorias. No incluye temporada regular.":nba?
      "Temporada regular · orden por victorias y diferencia de puntos":
      "Tres puntos por victoria. Incluye eliminatorias disponibles y no aplica sanciones oficiales.";
    const performance=teams.map(t=>[t.name,form(t.name)]);
    const saved=teams.filter(t=>favorites.has(t.name));
    const sources=Object.entries(revisions).map(([name,id])=>
      `<a rel="noopener noreferrer" target="_blank" href="https://en.wikipedia.org/w/index.php?oldid=${encodeURIComponent(id)}">${esc(name)} ↗</a>`).join("");
    const seasonLink=s=>s?`<button class="st-year" data-players-season="${esc(s.competition_id+"/"+s.season)}">${s.total} ↗</button>`:"—";
    const history=nba&&active.length?panel("NBA · Tres temporadas activas","Archivo clásico: partidos cotejados por fase. Una temporada sin registros en este archivo no se reemplaza por otra más antigua.",
      table(["Temporada","Regular","Cobertura","Playoffs"],active.map(year=>{
        const regular=seasons.find(s=>s.competition_id==="nba"&&s.season===year);
        return row([esc(year),seasonLink(regular),regular?pct(regular.total/1230):"Sin datos",
          seasonLink(seasons.find(r=>r.season===year&&r.competition_id==="nba-playoffs"))]);
      }))+ '<p><a href="/datos/?liga=nba">Consultar Golden Data actualizado ↗</a></p>'):"";
    const screens=[
      ["Resumen",summary([["Equipos",teams.length],["Finalizados",results.length],["Programados",upcoming.length],modern&&!playoff?["Sin cotejar",1230-results.length]:["Sin confirmar",matches.length-results.length-upcoming.length]])+
        '<div class="st-split">'+tab("Últimos resultados",fixtures(results.slice(0,5)))+
        tab("Líderes por Elo",bars(winners.slice(0,5).map(t=>[t.name,t.elo]),Math.ceil(winners[0]?.elo||1500)))+'</div>'+
        history+(nba?"":tab("Próximos encuentros",fixtures(upcoming.slice(0,6))))],
      ["Calendario",panel("Calendario","Fechas de la fuente, sujetas a cambios.",fixtures(upcoming))],
      ["Resultados",panel("Resultados","Solo encuentros con marcador registrado.",fixtures(results))],
      ["Clasificación",panel("Clasificación calculada",standingsNote,rank)],
      ["Equipos",tab("Ficha de equipo",chooseTeam("stTeam","Equipo",0)+'<div id="stTeamBody"></div>')],
      ["Rachas",panel("Últimos cinco partidos","De izquierda a derecha, del más antiguo al más reciente. V victoria · E empate · D derrota.",
        table(["Equipo","Forma"],performance.map(([name,seq])=>row([esc(name),seq.map(x=>`<b class="st-form st-${x}">${x}</b>`).join("")||"—"]))))],
      ["Cara a cara",tab("Enfrentamientos directos",'<div class="filters">'+chooseTeam("stA","Equipo A",0)+chooseTeam("stB","Equipo B",1)+'</div><div id="stMeet"></div>')],
      ["Jugadores",roster||tab("Jugadores",noPlayers)],
      ["Comparador",tab("Comparar jugadores",comparison||noPlayers)],
      ["Simulador",panel(nba?"Margen normal":"Monte Carlo",nba?"Margen estimado con la dispersión de la temporada. Sin ajuste por sede.":"10.000 simulaciones Poisson con medias de ataque y defensa de la temporada.",simulator)],
      ["Cuotas",panel("Valor esperado","Introduce tu estimación y la cuota decimal. No se consultan casas de apuestas.",
        '<form class="filters" id="stEV"><label>Probabilidad (%)<input name="prob" type="number" min="0" max="100" step="any" required></label><label>Cuota decimal<input name="odds" type="number" min="1.01" step="any" required></label><button class="btn primary">Calcular</button></form><output id="stReturn" aria-live="polite"></output>')],
      ["Ratings",panel("Rating Elo","Valor inicial 1500 · K 24 · solo partidos finalizados.",bars(winners.map(t=>[t.name,t.elo]),Math.ceil(winners[0]?.elo||1500)))],
      ["Backtesting",panel("Regresión logística sobre Elo","Victoria local frente a empate o derrota. Entrenamiento cronológico al 75% tras tres partidos por equipo. Un Brier menor indica menos error.",
        model?.status==="evaluated"?summary([["Entrenamiento",model.train],["Prueba",model.test],["Brier",model.brier.toFixed(3)],["Brier de frecuencia base",model.baseline_brier.toFixed(3)],["Aciertos",pct(model.accuracy)]]) : "Muestra insuficiente para validar.")],
      ["Favoritos",panel("Mis equipos","Marca la estrella para guardar equipos en este navegador.",
        '<div class="st-stars">'+teams.map(t=>'<span>'+star(t.name)+esc(t.name)+'</span>').join("")+'</div>')+
        tab("Resultados de favoritos",fixtures(results.filter(m=>favorites.has(m.home)||favorites.has(m.away)).slice(0,10)))],
      ["Alertas",panel("Próximos partidos de favoritos","Avisos en este navegador para la temporada seleccionada.",
        saved.length?fixtures(alerts):'<button class="btn primary" data-view="13">Elegir favoritos</button>')],
      ["Fuentes",tab("Cobertura de la temporada",summary([["Partidos",matches.length],["Marcadores",results.length],["Perfiles",players.length]])+
        '<p class="source-credit">'+esc(player_source||"Sin fuente individual en esta temporada.")+'</p>'+
        '<div class="st-sources">'+sources+'</div><p>Último marcador registrado · '+esc(results[0]?.day||"—")+'</p>')]
    ];
    const nav='<nav class="st-nav" aria-label="Secciones del archivo">'+screens.map(([name],i)=>
      `<button type="button" data-view="${i}" aria-pressed="${view===i}">${name}</button>`).join("")+'</nav>';
    const windowNote=nba&&active.length?`<p class="source-credit" id="nba-window-note">${active.includes(season)?"Ventana NBA activa":"Archivo anterior · fuera de la ventana NBA activa"}: ${esc([...active].reverse().join(" · "))}. Los registros antiguos se conservan por separado.</p>`:"";
    const legacyToggle=nba&&legacyNBA&&hasActiveNBA?`<p><button type="button" class="btn" id="nba-legacy-toggle" aria-pressed="${includeLegacyNBA}">${includeLegacyNBA?"Ocultar archivo anterior":"Mostrar archivo anterior"}</button></p>`:"";
    const coverage=windowNote+legacyToggle+(modern&&!playoff?`<p class="source-credit">Fase regular · ${results.length} de 1.230 partidos cotejados. Clasificación parcial.</p>`:"");
    const switcher=latestNBA&&!nba?`<button type="button" class="btn" data-players-season="${esc(latestNBA[0])}">NBA · ${esc(latestNBA[1].split(" · ").pop())} ↗</button>`:"";
    const html='<div class="archive">' +heading(playoff?"NBA · Playoffs":nba?"NBA · Temporada regular":"Archivo de fútbol",
      "Último marcador · "+(results[0]?.day||"—"),switcher)+coverage+controls+nav+
      screens.map(([,body],i)=>`<div class="st-view" data-screen="${i}" ${view===i?"":"hidden"}>${body}</div>`).join("")+creditLine+"</div>";
    updateTeam=()=>{
      const team=byId("stTeam").value;
      const t=teams.find(item=>item.name===team);
      byId("stTeamBody").innerHTML=summary([["PJ",t.played],[nba?"PF":"GF",t.gf],[nba?"PC":"GC",t.ga],["Elo",t.played?fmt(t.elo):"—"]])+fixtures(recent(team));
      const a=byId("stA").value,b=byId("stB").value;
      byId("stMeet").innerHTML=a===b?"Elige dos equipos distintos.":fixtures(recent(a).filter(m=>m.home===b||m.away===b));
    };
    requestAnimationFrame(()=>{if(requestId===renderPage.token&&byId("stTeam"))updateTeam();});
    const margins=results.map(m=>m.hg-m.ag);
    const avg=margins.reduce((sum,n)=>sum+n,0)/margins.length;
    currentTeams=teams;
    marginSD=nba?Math.sqrt(margins.reduce((sum,n)=>sum+(n-avg)**2,0)/margins.length):null;
    if(window.livePanel) return window.livePanel({screens,matches,metrics,saved,view,league,season,nba,playoff,seasons,teams,results,upcoming,players,model,creditLine,coverage,controls,history,form,recent,star,standingsNote,fixtures,summary,table,row,options});
    return html;
  };
  let currentTeams=[],marginSD=null,currentPlayers=[],currentMetrics=[];
  function duel(players,metrics,a,b){
    if(a===b)return "<p>Selecciona dos jugadores distintos.</p>";
    return table(["Métrica",esc(players[a][0]),esc(players[b][0])],metrics.map((name,i)=>
      row([name,fmt(players[a][i+2]),fmt(players[b][i+2])])));
  }
  document.addEventListener("change",e=>{
    if(["stTeam","stA","stB"].includes(e.target.id))updateTeam();
    if(["gtaPlayerA","gtaPlayerB"].includes(e.target.id)){
      byId("gtaDuel").innerHTML=duel(currentPlayers,currentMetrics,+byId("gtaPlayerA").value,+byId("gtaPlayerB").value);
    }
    if(e.target.id==="seasonGroup"){group=e.target.value;selected=rival=null;renderPage();}
  });
  document.addEventListener("input",e=>{
    if(!["matchFilter","playerFilter"].includes(e.target.id))return;
    if(e.target.id==="matchFilter"&&![1,2].includes(view))document.querySelector('#subnav [data-view="2"],.st-nav [data-view="2"]').click();
    const q=e.target.value.trim().toLowerCase();
    document.querySelectorAll(e.target.id==="matchFilter"?"[data-screen='1'] tbody tr,[data-screen='2'] tbody tr":"#seasonPlayers tbody tr").forEach(tr=>tr.hidden=!tr.textContent.toLowerCase().includes(q));
  });
  document.addEventListener("click",e=>{
    if(e.target.closest("#nba-legacy-toggle")){
      includeLegacyNBA=!includeLegacyNBA;
      if(!includeLegacyNBA&&group?.startsWith("nba")){group=undefined;state.sport="nba";}
      selected=rival=null;renderPage();return;
    }
    const alternate=e.target.closest("[data-players-season]");
    if(alternate){
      const picker=byId("seasonGroup");
      picker.value=alternate.dataset.playersSeason;
      if(picker.value)picker.dispatchEvent(new Event("change",{bubbles:true}));
      return;
    }
    const button=e.target.closest(".archive [data-view]");
    if(button){
      view=Number(button.dataset.view);
      document.querySelectorAll(".st-view").forEach(el=>el.hidden=Number(el.dataset.screen)!==view);
      document.querySelectorAll(".st-nav button").forEach(el=>el.setAttribute("aria-pressed",String(Number(el.dataset.view)===view)));
      return;
    }
    const name=e.target.closest("[data-star]")?.dataset.star;
    if(!name)return;
    if(favorites.has(name))favorites.delete(name);else favorites.add(name);
    try {localStorage.setItem("gta-stars",JSON.stringify([...favorites]));} catch {}
    renderPage();
  });
  document.addEventListener("submit",async e=>{
    if(e.target.id==="stEV"){
      e.preventDefault();
      const {prob,odds}=e.target.elements;
      const ev=prob.valueAsNumber/100*odds.valueAsNumber-1;
      byId("stReturn").textContent="Probabilidad implícita "+pct(1/odds.valueAsNumber)+" · Valor esperado "+pct(ev);
      return;
    }
    if(e.target.id!=="seasonSim"||window.livePanel)return;
    e.preventDefault();
    const form=new FormData(e.target), out=byId("forecast");
    selected=form.get("home");rival=form.get("away");
    const [a,b]=[selected,rival].map(name=>currentTeams.find(t=>t.name===name));
    if(a===b||!a?.played||!b?.played){out.textContent="Elige dos equipos distintos con resultados.";return;}
    const rate=(x,y)=>(x.gf/x.played+y.ga/y.played)/2;
    const home=rate(a,b),away=rate(b,a);
    if(marginSD===null&&(Math.min(home,away)<.01||Math.max(home,away)>10)){out.textContent="Tasas fuera del rango del modelo.";return;}
    out.textContent="Simulando…";
    try {
      const price=Number(form.get("price"));
      if(marginSD!==null){
        const r=await api("/analytics/model/margin",{mean:home-away,sd:marginSD});
        out.textContent=`Margen estimado ${fmt(home-away)} · Local ${pct(r.above)} · Visitante ${pct(r.below)}`+
          (price?` · Implícita ${pct(1/price)} · Valor esperado por unidad ${fmt(price*r.above-1)}`:"");
        return;
      }
      const r=await api("/v4/simulation",{home,away,n:10000});
      out.textContent=`Goles estimados ${fmt(home)} / ${fmt(away)} · Local ${pct(r.home)} · Empate ${pct(r.draw)} · Visitante ${pct(r.away)}`+
        (price?` · Implícita ${pct(1/price)} · Valor esperado por unidad ${fmt(price*r.home-1)}`:"");
    } catch(err){out.textContent=err.message;}
  });
})();
