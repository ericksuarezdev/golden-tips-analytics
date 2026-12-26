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
    if (state.mode !== "real") return panel("Archivo de fútbol · OpenFootball",
      "Las temporadas verificadas están separadas de la demostración.",
      '<button class="btn primary" data-mode="real">Ver datos reales</button>');
    const {seasons} = await api("/golden-data/seasons");
    if (!seasons.length) return empty("Sin temporadas","No hay registros autorizados.");
    const groups = seasons.map(s=>[s.competition_id+"/"+s.season,s.name+" · "+s.season]);
    if (!groups.some(([id])=>id===group)) group=groups[0][0];
    const [league,season]=group.split("/");
    const {teams,matches,brier,evaluated}=await api("/golden-data/season?league="+encodeURIComponent(league)+"&season="+encodeURIComponent(season));
    const names=teams.map(t=>[t.name,t.name]);
    const results=matches.filter(m=>m.status==="finished").reverse();
    const upcoming=matches.filter(m=>m.status==="scheduled");
    const alerts=upcoming.filter(m=>favorites.has(m.home)||favorites.has(m.away));
    const fixtures=items=>items.length?table(["Fecha","Local","Marcador","Visitante"],items.map(m=>
      row([esc(m.day),esc(m.home),m.hg==null?"—":m.hg+" : "+m.ag,esc(m.away)]))):"<p>Sin partidos disponibles.</p>";
    const star=name=>`<button class="fav" data-star="${esc(name)}" aria-label="Favorito ${esc(name)}" aria-pressed="${favorites.has(name)}">${favorites.has(name)?"★":"☆"}</button>`;
    const rank=table(["Equipo","PJ","Pts","GF","GC","Elo"], teams.map(t=>
      row([star(t.name)+esc(t.name),t.played,t.points,t.gf,t.ga,t.played?fmt(t.elo):"—"])));
    const controls=`<div class="filters"><label>Competición y temporada<select id="seasonGroup">${options(groups,group)}</select></label>
      <label>Filtrar partidos<input type="search" id="matchFilter" placeholder="Equipo o fecha"></label></div>`;
    const simulator=`<form id="seasonSim" class="filters">
      <label>Local<select name="home">${options(names,selected)}</select></label>
      <label>Visitante<select name="away">${options(names,rival||teams[1]?.name)}</select></label>
      <label>Cuota decimal local<input type="number" name="price" min="1.01" step=".01" placeholder="Opcional"></label>
      <button class="btn primary">Simular</button></form><output id="forecast" aria-live="polite"></output>`;
    const html='<div class="archive">'+heading("Archivo de fútbol","OpenFootball · CC0 · "+results.length+" de "+matches.length+" con resultado · Último marcador "+(results[0]?.day||"—"))+
      controls+panel("Clasificación calculada","3 puntos por victoria, diferencia de goles y goles a favor. Incluye eliminatorias disponibles, sin sanciones oficiales.",rank)+
      panel("Comparador y Monte Carlo","10.000 simulaciones Poisson. Media del ataque propio y la defensa rival por partido. Sin ajuste por sede.",simulator)+
      panel("Validación temporal · Elo","Inicio 1500 · K 20 · Probabilidad previa al partido, sin ventaja local. Brier binario sobre partidos sin empate. Menor es mejor.",
        mini("Brier · "+evaluated+" partidos",fmt(brier)))+
      panel("Alertas de favoritos","★ Guarda equipos en este navegador. Próximos partidos de la selección actual.",fixtures(alerts.slice(0,5)))+
      '<div id="seasonGames">'+panel("Calendario","Fechas sujetas a cambios",fixtures(upcoming))+panel("Resultados","Solo marcadores registrados",fixtures(results))+"</div></div>";
    currentTeams=teams;
    return html;
  };
  let currentTeams=[];
  document.addEventListener("change",e=>{
    if(e.target.id==="seasonGroup"){group=e.target.value;selected=rival=null;renderPage();}
  });
  document.addEventListener("input",e=>{
    if(e.target.id!=="matchFilter")return;
    const q=e.target.value.trim().toLowerCase();
    document.querySelectorAll("#seasonGames tbody tr").forEach(tr=>tr.hidden=!tr.textContent.toLowerCase().includes(q));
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
    if(Math.min(home,away)<.01||Math.max(home,away)>10){out.textContent="Tasas fuera del rango del modelo.";return;}
    out.textContent="Simulando…";
    try {
      const r=await api("/v4/simulation",{home,away,n:10000});
      const price=Number(form.get("price"));
      out.textContent=`Goles estimados ${fmt(home)} / ${fmt(away)} · Local ${pct(r.home)} · Empate ${pct(r.draw)} · Visitante ${pct(r.away)}`+
        (price?` · Implícita ${pct(1/price)} · Valor esperado por unidad ${fmt(price*r.home-1)}`:"");
    } catch(err){out.textContent=err.message;}
  });
})();
