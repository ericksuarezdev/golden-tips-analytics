"use strict";
(() => {
  if (!document.querySelector('[data-page="archive"]')) return;
  titles.archive = "Ligas y favoritos";
  let group, selected, rival, favorites = new Set();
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
    const {seasons} = await api("/golden-data/seasons");
    if (!seasons.length) return empty("Sin temporadas","No hay registros autorizados.");
    const groups = seasons.map(s=>[s.competition_id+"/"+s.season,s.name+" · "+s.season]);
    if (!groups.some(([id])=>id===group)) group=groups[0][0];
    const [league,season]=group.split("/");
    const nba=league==="nba";
    const {teams,matches,model,players,credit,player_source}=await api("/golden-data/season?league="+encodeURIComponent(league)+"&season="+encodeURIComponent(season));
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
    const metrics=nba?["WAR","RAPTOR","Ataque","Defensa","Min","Posesiones"]:["Goles","Penales"];
    const playerNames=players.map(([name,team],i)=>[i,name+" · "+team]);
    const comparison=players.length>1?`<div class="filters">
      <label>Jugador A<select id="gtaPlayerA">${options(playerNames,0)}</select></label>
      <label>Jugador B<select id="gtaPlayerB">${options(playerNames,1)}</select></label></div>
      <div id="gtaDuel" aria-live="polite">${duel(players,metrics,0,1)}</div>`:"";
    currentPlayers=players;
    currentMetrics=metrics;
    const roster=players.length?panel(nba?"RAPTOR por equipo":"Goleadores",
      nba?"Acumulados de temporada regular":"Solo goles registrados. No incluye autogoles.",
      comparison+'<label>Buscar jugador o equipo<input type="search" id="playerFilter"></label><div id="seasonPlayers">'+
      table(nba?["Jugador","Equipo","WAR","RAPTOR","Ataque","Defensa","Min","Posesiones"]:["Jugador","Equipo","Goles","Penales"],
        players.map(p=>row(p.map(esc))))+'</div><p>'+esc(player_source)+'</p>'):"";
    const html='<div class="archive">'+heading(nba?"NBA · Histórico":"Archivo de fútbol",results.length+" de "+matches.length+" con resultado · Último marcador "+(results[0]?.day||"—"))+
      controls+'<p class="source-credit">'+esc(credit)+"</p>"+panel("Clasificación calculada",nba?"Temporada regular · orden por victorias y diferencia de puntos":"3 puntos por victoria, diferencia de goles y goles a favor. Incluye eliminatorias disponibles, sin sanciones oficiales.",rank)+
      panel(nba?"Comparador · Margen normal":"Comparador y Monte Carlo",nba?"Diferencia esperada y desviación observada en la temporada. Sin ajuste por sede.":"10.000 simulaciones Poisson. Media del ataque propio y la defensa rival por partido. Sin ajuste por sede.",simulator)+roster+
      panel("Backtesting · Regresión logística sobre Elo","Victoria local frente a empate o derrota. Elo inicial 1500, K 24. Entrenamiento cronológico al 75% tras tres partidos por equipo. Brier menor indica menos error.",
        model?.status==="evaluated"?'<div class="result-values">'+mini("Entrenamiento",model.train)+mini("Prueba",model.test)+mini("Brier",model.brier.toFixed(3))+mini("Brier de frecuencia base",model.baseline_brier.toFixed(3))+mini("Aciertos",pct(model.accuracy))+"</div>":"Muestra insuficiente para validar.")+
      panel("Alertas de favoritos","★ Guarda equipos en este navegador. Próximos partidos de la selección actual.",fixtures(alerts.slice(0,5)))+
      '<div id="seasonGames">'+panel("Calendario","Fechas sujetas a cambios",fixtures(upcoming))+panel("Resultados","Solo marcadores registrados",fixtures(results))+"</div></div>";
    const margins=results.map(m=>m.hg-m.ag);
    const avg=margins.reduce((sum,n)=>sum+n,0)/margins.length;
    currentTeams=teams;
    marginSD=nba?Math.sqrt(margins.reduce((sum,n)=>sum+(n-avg)**2,0)/margins.length):null;
    return html;
  };
  let currentTeams=[],marginSD=null,currentPlayers=[],currentMetrics=[];
  function duel(players,metrics,a,b){
    if(a===b)return "<p>Selecciona dos jugadores distintos.</p>";
    return table(["Métrica",esc(players[a][0]),esc(players[b][0])],metrics.map((name,i)=>
      row([name,fmt(players[a][i+2]),fmt(players[b][i+2])])));
  }
  document.addEventListener("change",e=>{
    if(["gtaPlayerA","gtaPlayerB"].includes(e.target.id)){
      byId("gtaDuel").innerHTML=duel(currentPlayers,currentMetrics,+byId("gtaPlayerA").value,+byId("gtaPlayerB").value);
    }
    if(e.target.id==="seasonGroup"){group=e.target.value;selected=rival=null;renderPage();}
  });
  document.addEventListener("input",e=>{
    if(!["matchFilter","playerFilter"].includes(e.target.id))return;
    const q=e.target.value.trim().toLowerCase();
    document.querySelectorAll(e.target.id==="matchFilter"?"#seasonGames tbody tr":"#seasonPlayers tbody tr").forEach(tr=>tr.hidden=!tr.textContent.toLowerCase().includes(q));
  });
  document.addEventListener("click",e=>{
    const name=e.target.closest("[data-star]")?.dataset.star;
    if(!name)return;
    if(favorites.has(name))favorites.delete(name);else favorites.add(name);
    try {localStorage.setItem("gta-stars",JSON.stringify([...favorites]));} catch {}
    renderPage();
  });
  document.addEventListener("submit",async e=>{
    if(e.target.id!=="seasonSim")return;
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
