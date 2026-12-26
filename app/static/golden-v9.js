document.addEventListener("DOMContentLoaded",()=>{
  document.querySelectorAll("[data-v9-nav]").forEach(button=>{
    button.addEventListener("click",()=>{
      const destination=document.querySelector('#nav [data-page="'+button.dataset.v9Nav+'"]');
      if(destination){destination.click();document.getElementById("content")?.scrollIntoView({block:"start",behavior:window.matchMedia("(prefers-reduced-motion: reduce)").matches?"auto":"smooth"});}
    });
  });
});

document.addEventListener("DOMContentLoaded",()=>{
  const root=document.getElementById("gd-results");
  if(!root)return;
  let generation=0;
  function table(title,headers,rows,empty){
    const section=document.createElement("section");
    const heading=document.createElement("h3");heading.textContent=title;section.append(heading);
    if(!rows.length){const p=document.createElement("p");p.textContent=empty;section.append(p);return section;}
    const wrap=document.createElement("div");wrap.style.overflowX="auto";
    const t=document.createElement("table");const head=t.createTHead().insertRow();
    headers.forEach(label=>{const th=document.createElement("th");th.textContent=label;th.scope="col";head.append(th);});
    const body=t.createTBody();
    rows.forEach(row=>{const tr=body.insertRow();row.forEach(value=>{tr.insertCell().textContent=value??"—";});});
    const filter=document.createElement("input");
    filter.type="search";filter.placeholder="Filtrar "+title.toLowerCase();filter.setAttribute("aria-label",filter.placeholder);filter.className="gd-filter";
    const count=document.createElement("p");count.setAttribute("aria-live","polite");count.textContent=rows.length+" registros";
    filter.addEventListener("input",()=>{const q=filter.value.trim().toLocaleLowerCase();let visible=0;Array.from(body.rows).forEach(tr=>{tr.hidden=!tr.textContent.toLocaleLowerCase().includes(q);if(!tr.hidden)visible++;});count.textContent=visible+" de "+rows.length+" registros";});
    wrap.append(t);section.append(filter,count,wrap);return section;
  }
  async function load(sport){
    const current=++generation;root.textContent="Consultando datos autorizados…";
    document.querySelectorAll("[data-gd-sport]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.gdSport===sport)));
    async function get(endpoint){
      const response=await fetch("/api/golden-data/"+endpoint+"?sport="+encodeURIComponent(sport),{headers:{"X-Data-Mode":"real"},cache:"no-store"});
      if(!response.ok)throw new Error("HTTP "+response.status);
      return response.json();
    }
    const results=await Promise.allSettled([get("upcoming"),get("players")]);
    if(current!==generation)return;
    root.replaceChildren();
    const [matches,players]=results;
    root.append(table("Próximos 14 días",["Fecha","Competición","Local","Visitante","Fuente"],matches.status==="fulfilled"?(matches.value.matches||[]).map(m=>[m.match_date,m.competition,m.home_team,m.away_team,m.source_id]):[],matches.status==="fulfilled"?"No hay partidos programados en las fuentes autorizadas disponibles.":"Calendario no disponible: comprueba la conexión de Golden Data."));
    root.append(table("Estadísticas individuales · promedios de registros disponibles",["Jugador","Métrica","Promedio","Observaciones"],players.status==="fulfilled"?(players.value.statistics||[]).map(p=>[p.name,p.metric,p.average==null?"—":Number(p.average).toFixed(2),p.observations]):[],players.status==="fulfilled"?"Aún no hay estadísticas individuales autorizadas para este deporte.":"Estadísticas no disponibles: comprueba la conexión de Golden Data."));
  }
  document.querySelectorAll("[data-gd-sport]").forEach(b=>b.addEventListener("click",()=>load(b.dataset.gdSport)));
});

document.addEventListener("DOMContentLoaded",()=>{
 const nav=document.getElementById("nav");if(!nav)return;
 const search=document.createElement("input");search.type="search";search.className="gd-filter nav-filter";search.placeholder="Buscar sección…";search.setAttribute("aria-label","Buscar sección del menú");nav.before(search);
 const items=Array.from(nav.querySelectorAll("button[data-page]"));
 search.addEventListener("input",()=>{const q=search.value.trim().toLocaleLowerCase();items.forEach(b=>{b.hidden=!b.textContent.toLocaleLowerCase().includes(q);});});
 const sync=()=>items.forEach(b=>{if(b.classList.contains("active"))b.setAttribute("aria-current","page");else b.removeAttribute("aria-current");});
 new MutationObserver(sync).observe(nav,{subtree:true,attributes:true,attributeFilter:["class"]});sync();
 const panel=document.getElementById("golden-data-panel"),banner=document.getElementById("modeBanner");
 if(panel&&banner){const update=()=>{panel.hidden=!banner.classList.contains("real")||state.page!=="overview";};new MutationObserver(update).observe(banner,{attributes:true,attributeFilter:["style","class","hidden"]});update();}
});

document.addEventListener("DOMContentLoaded",()=>{
 const nav=document.getElementById("nav"),workspace=document.querySelector(".workspace"),content=document.getElementById("content");
 if(!nav||!workspace||!content)return;
 const pages=[["overview","Inicio","⌂"],["events","Partidos","◷"],["playerStats","Jugadores","▥"],["teams","Equipos","▤"],["models","Modelos","∑"]];
 const bar=document.createElement("nav");bar.className="gta-mobile-dock";bar.setAttribute("aria-label","Navegación rápida");
 pages.forEach(([page,label,symbol])=>{const b=document.createElement("button");b.type="button";b.dataset.target=page;const icon=document.createElement("span");icon.textContent=symbol;icon.setAttribute("aria-hidden","true");const name=document.createElement("small");name.textContent=label;b.append(icon,name);b.addEventListener("click",()=>{nav.querySelector('[data-page="'+page+'"]')?.click();window.scrollTo({top:0,behavior:"auto"});});bar.append(b);});
 document.body.append(bar);
 const hero=workspace.querySelector(".v9-hero:first-child");
 const sync=()=>{const active=nav.querySelector(".nav-item.active")?.dataset.page||"overview";const gd=document.getElementById("golden-data-panel");if(gd)gd.hidden=active!=="overview"||state.mode!=="real";if(hero)hero.hidden=active!=="overview";bar.querySelectorAll("button").forEach(b=>{if(b.dataset.target===active)b.setAttribute("aria-current","page");else b.removeAttribute("aria-current");});};
 new MutationObserver(sync).observe(nav,{subtree:true,attributes:true,attributeFilter:["class"]});sync();
});
