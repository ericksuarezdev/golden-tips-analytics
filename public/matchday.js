"use strict";
// Personal picks remain in this browser. Only dated, pregame selections count.
const goldenTracker = (() => {
  const entries = new Map();
  const fallback = new Map();
  function key(game) {
    const teams=[...game.querySelectorAll(".fixture span")].map(x=>x.textContent.trim());
    const d=game.dataset;
    if (!d.track || teams.length!==2) return null;
    return "golden:pick:v1:"+JSON.stringify([d.sportLeague,d.track,...teams]);
  }
  function read(k) {
    if(fallback.has(k)) return fallback.get(k);
    try {return JSON.parse(localStorage.getItem(k))} catch {return null}
  }
  function save(game,choice) {
    const k=key(game);
    if(!k)return false;
    const pick=choice===null?null:{choice,at:Date.now()};
    fallback.set(k,pick);
    let stored=true;
    try {
      if(pick) localStorage.setItem(k,JSON.stringify(pick));
      else localStorage.removeItem(k);
      fallback.delete(k);
    } catch {stored=false}
    refresh();
    return stored;
  }
  function refresh() {
    const panel=document.querySelector("#tracker");
    if(!panel)return;
    const tally=[0,0,0];
    entries.clear();
    document.querySelectorAll("[data-track]").forEach(game=>{
      game.removeAttribute("data-mine");
      game.querySelector(".trackResult")?.remove();
      const k=key(game);
      if(!k || entries.has(k))return;
      const p=read(k), d=game.dataset, start=Date.parse(d.kickoff);
      const nba=d.sportLeague==="nba";
      if(!p || !Number.isFinite(p.at) || p.at<=0 || p.at>Date.now() || !(p.at<start)
          || !(nba?["0","1"]:["0","1","2"]).includes(p.choice))return;
      entries.set(k,p);
      game.dataset.mine="1";
      if(!d.final){tally[0]++;return}
      const [a,b]=d.final.split(",").map(Number);
      if(![a,b].every(n=>Number.isInteger(n)&&n>=0) || (a===b && nba) || start>Date.now()){
        tally[0]++;return;
      }
      const winner=a>b?0:a===b?1:nba?1:2;
      const hit=winner===Number(p.choice);
      tally[hit?1:2]++;
      const teams=[...game.querySelectorAll(".fixture span")].map(x=>x.textContent.trim());
      const labels=nba?teams:[teams[0],"Empate",teams[1]];
      const result=document.createElement("p");
      result.className="trackResult "+(hit?"hit":"miss");
      result.textContent=(hit?"Acierto":"Fallo")+" · Elegiste "+labels[Number(p.choice)];
      game.append(result);
    });
    const counts=panel.querySelector("[data-counts]");
    counts.replaceChildren();
    ["Pendientes","Aciertos","Fallos"].forEach((label,i)=>{
      const span=document.createElement("strong");
      span.textContent=label+" · "+tally[i];counts.append(span);
    });
    panel.hidden=false;
    document.dispatchEvent(new Event("golden:picks"));
  }
  refresh();
  return {save, get:game=>entries.get(key(game))?.choice};
})();

(() => {
  const filters = document.querySelector("#filters");
  if (!filters) return;
  const query = filters.querySelector("input");
  const date = filters.querySelector("select");
  const buttons = [...filters.querySelectorAll("[data-mode]")];
  const dayButtons = [...filters.querySelectorAll("[data-date-filter]")];
  const sections = [...document.querySelectorAll("[data-phase]")];
  const games = [...document.querySelectorAll("[data-day]")];
  const normalize = s => s.normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().trim();
  const names = games.map(g => normalize([...g.querySelectorAll(".fixture span")].map(s=>s.textContent).join(" ")));
  const dates = [...new Set([...games.map(g => g.dataset.day),...dayButtons.map(b => b.dataset.dateFilter)])];
  dates.sort((a,b)=>a.split("/").reverse().join("").localeCompare(b.split("/").reverse().join("")));
  dates.forEach(day => date.add(new Option(day,day)));
  let mode = "all";
  const requestedDay = new URLSearchParams(location.search).get("dia");
  if (requestedDay === "manana" && dayButtons.length >= 2) {
    date.value = dayButtons[1].dataset.dateFilter;
    mode = "next";
  } else if (requestedDay === "hoy" && dayButtons.length) {
    date.value = dayButtons[0].dataset.dateFilter;
  }
  function render() {
    const term = normalize(query.value);
    let count = 0;
    games.forEach((game,i) => {
      const visible = (!date.value || date.value === game.dataset.day) && names[i].includes(term)
        && (mode === "all" || (mode==="mine" && game.dataset.mine==="1") || game.closest("[data-phase]").dataset.phase === mode
            || (mode === "prices" && game.querySelector(".price")));
      game.hidden = !visible;
      if (visible) count++;
    });
    sections.forEach(section => {
      const total = section.querySelectorAll("[data-day]:not([hidden])").length;
      section.hidden = !total && (mode !== "all" || !!term || !!date.value);
      section.querySelector("output").textContent = total;
    });
    buttons.forEach(b => b.setAttribute("aria-pressed",String(mode === b.dataset.mode)));
    dayButtons.forEach(b => b.setAttribute("aria-pressed",String(date.value === b.dataset.dateFilter)));
    document.querySelector("#counter").textContent = count ? count+" de "+games.length+" partidos"  : mode==="mine" ? "No hay elecciones para estos filtros. Abre un próximo partido para elegir." : "Sin coincidencias. Prueba otra fecha o limpia los filtros.";
    document.querySelector(".columns").classList.toggle("single",sections.some(s=>s.hidden));
  }
  buttons.forEach(b => b.onclick = () => {mode = b.dataset.mode; render()});
  dayButtons.forEach((b,i) => b.onclick = () => {date.value = b.dataset.dateFilter; mode = i===1 ? "next" : "all"; render()});
  query.oninput = date.onchange = render;
  filters.querySelector("#clear").onclick = () => {
    mode = "all"; query.value = date.value = ""; render(); query.focus();
  };
  document.addEventListener("golden:picks", render);
  render();
  filters.hidden = false;
})();


// Previa de la jornada. El archivo público solo se consulta al abrir una ficha.
(() => {
  const aliases = new Map(Object.entries({
    "la clippers":"los angeles clippers","brighton":"brighton hove albion",
    "brighton and hove albion":"brighton hove albion","wolves":"wolverhampton wanderers",
    "tottenham":"tottenham hotspur","nottingham":"nottingham forest",
    "athletic bilbao":"athletic club","athletic club bilbao":"athletic club",
    "atletico madrid":"atletico de madrid","club atletico de madrid":"atletico de madrid",
    "real madrid cf":"real madrid","celta vigo":"celta de vigo","rc celta":"celta de vigo",
    "rc celta de vigo":"celta de vigo","betis":"real betis","real betis balompie":"real betis",
    "real sociedad de futbol":"real sociedad","rayo vallecano de madrid":"rayo vallecano",
    "rcd espanyol de barcelona":"espanyol","deportivo alaves":"alaves"
  }));
  function key(name) {
    const clean=name.normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase()
      .replace(/\b(fc|afc|cf|cd|ud|rcd|ca|sad)\b/g," ").replace(/[^a-z0-9]+/g," ").trim();
    return aliases.get(clean)||clean;
  }
  function node(parent,tag,txt="",cls=""){
    const element=document.createElement(tag);
    element.textContent=txt;
    if(cls)element.className=cls;
    parent.append(element);
    return element;
  }
  const cache=new Map();
  function read(path){
    if(!cache.has(path)){
      const controller=new AbortController();
      const timer=setTimeout(()=>controller.abort(),18000);
      cache.set(path,fetch("/archivo/golden-data/"+path,{signal:controller.signal})
        .then(r=>{if(!r.ok)throw Error("archivo");return r.json()})
        .catch(e=>{cache.delete(path);throw e}).finally(()=>clearTimeout(timer)));
    }
    return cache.get(path);
  }
  // Source-separated records are reconciled by day and unordered team identity.
  // Conflicting orientation or score is excluded from the analytical sample.
  function reconcileGames(items,nba,day,windowStart){
    const kept=new Map(), conflicts=new Set();
    for(const {match:m,year,reference=false} of items){
      if((!reference&&m.status!=="finished")||typeof m.day!=="string"||
        !/^\d{4}-\d{2}-\d{2}$/.test(m.day)||m.day>=day||
        (nba&&(!windowStart||m.day<windowStart))||
        typeof m.home!=="string"||typeof m.away!=="string"||
        ![m.hg,m.ag].every(v=>Number.isInteger(v)&&v>=0))continue;
      const h=key(m.home),a=key(m.away);
      if(h===a||!h||!a||(nba&&m.hg===m.ag))continue;
      const id=[m.day,...[h,a].sort()].join("|");
      if(conflicts.has(id))continue;
      const old=kept.get(id);
      if(old&&(old.h!==h||old.a!==a||old.hg!==m.hg||old.ag!==m.ag)){
        conflicts.add(id);kept.delete(id);continue;
      }
      if(!old||reference)kept.set(id,{...m,h,a,year,reference});
    }
    const games=[...kept.values()].sort((a,b)=>b.day.localeCompare(a.day)||
      a.h.localeCompare(b.h)||a.a.localeCompare(b.a));
    return {games,conflicts:conflicts.size,referenceCount:games.filter(g=>g.reference).length};
  }
  async function history(league,day){
    const [archiveResult,refResult]=await Promise.allSettled([
      read("seasons"),
      read("references?"+new URLSearchParams({league,before:day}))
    ]);
    const archive=archiveResult.status==="fulfilled"?archiveResult.value:{};
    const candidate=refResult.status==="fulfilled"?refResult.value:null;
    const reference=candidate&&["available","empty"].includes(candidate.status)&&
      Array.isArray(candidate.matches)?candidate:null;
    const recent=candidate?.recent?.status==="available"&&Array.isArray(candidate.recent.matches)?candidate.recent:null;
    const {seasons=[],nba_window=reference?.window}=archive;
    const nba=league==="nba";
    const expected=nba?(Array.isArray(nba_window?.seasons)?nba_window.seasons.filter(y=>day>=y.slice(0,4)+"-07-01"):[]):null;
    const years=seasons.filter(s=>s.competition_id===league&&(nba?expected.includes(s.season):s.season.slice(0,4)<=day.slice(0,4)))
      .map(s=>s.season).sort().reverse().slice(0,3);
    const batches=await Promise.allSettled(years.map(y=>read("season?"+new URLSearchParams({league,season:y}))));
    const squads=[], entries=[], credits=new Set(),loaded=new Set();
    let archiveLoaded=0;
    batches.forEach((batch,i)=>{
      if(batch.status!=="fulfilled")return;
      const season=batch.value;
      if(!Array.isArray(season.matches))return;
      archiveLoaded++;
      loaded.add(years[i]);
      if(nba && season.players?.length)squads.push({year:years[i],rows:season.players});
      if(season.credit)credits.add(season.credit);
      season.matches.forEach(match=>entries.push({match,year:years[i]}));
    });
    if(reference){
      for(const c of reference.credits||[])if(typeof c==="string")credits.add(c);
      reference.matches.forEach(match=>{
        if(typeof match.season!=="string"||(nba&&!expected.includes(match.season)))return;
        entries.push({match,year:match.season,reference:true});
      });
    }
    if(!reference&&!recent&&(archiveResult.status!=="fulfilled"||(years.length&&!archiveLoaded)))throw Error("archivo");
    const {games,conflicts,referenceCount}=reconcileGames(entries,nba,day,nba_window?.start);
    games.forEach(m=>{if(m.reference)loaded.add(m.year)});
    return {squads,games,credits,loaded:[...loaded].sort().reverse(),referenceCount,conflicts,recent,
      referenceStatus:reference?.status||"unavailable",
      partial:archiveResult.status!=="fulfilled"||archiveLoaded<years.length||
        !reference||conflicts>0||(nba&&(!expected.length||expected.some(y=>!loaded.has(y))))};
  }
  const date=d=>d.split("-").reverse().join("/");
  // Derive the requested season from the fixture, not the newest available archive.
  function fixtureSeason(day){
    const y=Number(day.slice(0,4))-(Number(day.slice(5,7))<7?1:0);
    return y+"-"+String(y+1).slice(-2);
  }
  function teamHistory(games,ids,range,venue,day){
    const season=fixtureSeason(day);
    return ids.map((t,i)=>games.filter(m=>m.day<day&&
      (venue?(i?m.a:m.h)===t:m.h===t||m.a===t)&&
      (range!=="season"||m.year===season)&&
      (range!=="h2h"||[m.h,m.a].includes(ids[1-i]))
    ).sort((a,b)=>b.day.localeCompare(a.day)||a.h.localeCompare(b.h)||a.a.localeCompare(b.a))
      .slice(0,range==="season"?games.length:range==="h2h"?10:Number(range)));
  }
  function marketMetrics(nba){
    const unit=nba?"Puntos":"Goles",max=nba?300:40;
    return [
      {id:"total",label:unit+" totales del partido",min:0,max:2*max,initial:nba?220.5:2.5},
      {id:"for",label:unit+" del equipo",min:0,max,initial:nba?110.5:1.5},
      {id:"against",label:unit+" concedidos",min:0,max,initial:nba?110.5:1.5},
      {id:"margin",label:"Diferencia del marcador",min:-max,max,initial:0}
    ];
  }
  function marketHistory(list,team,metric,line,side){
    if(!Number.isFinite(line)||!["total","for","against","margin"].includes(metric)||
      !["over","under"].includes(side))return null;
    const rows=[];
    for(const m of list){
      if(m.h!==team&&m.a!==team||![m.hg,m.ag].every(v=>Number.isInteger(v)&&v>=0))continue;
      const home=m.h===team;
      const [own,rival]=home?[m.hg,m.ag]:[m.ag,m.hg];
      const value=metric==="total"?own+rival:metric==="for"?own:metric==="against"?rival:own-rival;
      const status=value===line?"push":(side==="over"?value>line:value<line)?"hit":"miss";
      rows.push({day:m.day,opponent:home?m.away:m.home,home,value,status});
    }
    const n=rows.length;
    if(!n)return {rows,n,hit:0,push:0,miss:0,streak:0,mean:null,median:null,sd:null,min:null,max:null};
    const values=rows.map(r=>r.value).sort((a,b)=>a-b);
    const mean=values.reduce((a,b)=>a+b,0)/n;
    const median=(values[Math.floor((n-1)/2)]+values[Math.floor(n/2)])/2;
    let streak=0;
    for(const r of rows){if(r.status!==rows[0].status)break;streak++}
    const hit=rows.filter(r=>r.status==="hit").length,push=rows.filter(r=>r.status==="push").length;
    return {rows,n,hit,push,miss:n-hit-push,streak,streakType:rows[0].status,mean,median,
      sd:Math.sqrt(values.reduce((a,v)=>a+(v-mean)**2,0)/n),min:values[0],max:values.at(-1)};
  }
  function teamMarkets(parent,teams,ids,nba,day){
    const panel=node(parent,"section","","teamMarket");
    node(panel,"h4","Tendencias con línea ajustable");
    node(panel,"p","Compara la misma línea hipotética para ambos equipos.");
    const metrics=marketMetrics(nba);
    let selected=metrics[0],lists=[[],[]];
    const controls=node(panel,"div","","teamMarketControls");
    function field(labelText,tag,aria){
      const label=node(controls,"label");
      node(label,"span",labelText);
      const input=node(label,tag);
      input.setAttribute("aria-label",aria);
      return input;
    }
    const market=field("Métrica","select","Mercado histórico del equipo");
    for(const metric of metrics){const option=node(market,"option",metric.label);option.value=metric.id}
    const side=field("Condición","select","Condición de la línea");
    for(const [value,label] of [["over","Más de"],["under","Menos de"]]){
      const option=node(side,"option",label);option.value=value;
    }
    const line=field("Línea","input","Línea histórica de equipo");
    line.type="number";line.inputMode="decimal";line.step="0.5";
    const configure=()=>{line.min=String(selected.min);line.max=String(selected.max);line.value=String(selected.initial)};
    configure();
    const out=node(panel,"div","","teamMarketResults");out.setAttribute("aria-live","polite");
    const fmt=n=>n.toLocaleString("es-CO",{maximumFractionDigits:1});
    const labels={hit:"Cumplió",miss:"No cumplió",push:"Igualó"};
    function draw(){
      out.replaceChildren();
      const value=line.valueAsNumber;
      if(!Number.isFinite(value)||value<selected.min||value>selected.max||!Number.isInteger(value*2)){
        line.setAttribute("aria-invalid","true");
        node(out,"p","Ingresa una línea válida en pasos de 0,5 entre "+selected.min+" y "+selected.max+".","draw");
        return;
      }
      line.removeAttribute("aria-invalid");
      const stats=lists.map((list,i)=>marketHistory(list,ids[i],selected.id,value,side.value));
      const values=stats.flatMap(s=>s.rows.map(r=>r.value));
      const low=Math.min(value,...values),high=Math.max(value,...values);
      const scale=v=>high===low?50:100*(v-low)/(high-low);
      const grid=node(out,"div","","teamMarketGrid");
      stats.forEach((s,i)=>{
        const card=node(grid,"section","","teamMarketCard");
        node(card,"h5",teams[i]);
        if(!s.n){node(card,"p","Sin resultados válidos para este filtro.");return}
        const top=node(card,"div","","teamMarketSummary");
        node(top,"strong",s.hit+"/"+s.n,"teamMarketRate");
        node(top,"span",fmt(100*s.hit/s.n)+" % observado");
        node(card,"small","Cumplió "+s.hit+" · No cumplió "+s.miss+" · Igualó "+s.push,"teamMarketOutcomes");
        node(card,"small","Racha registrada: "+s.streak+" · "+labels[s.streakType]);
        const summary=node(card,"div","","teamMarketNumbers");
        for(const [label,v] of [["Media",s.mean],["Mediana",s.median],["Desv.",s.sd],["Rango",fmt(s.min)+"–"+fmt(s.max)]]){
          const item=node(summary,"div");node(item,"small",label);node(item,"b",typeof v==="number"?fmt(v):v);
        }
        if(s.n<5||Date.parse(day)-Date.parse(s.rows[0].day)>45*86400000)
          node(card,"small","Muestra pequeña o último resultado hace más de 45 días.","draw");
        const detail=node(card,"details");detail.open=true;
        node(detail,"summary","Últimos "+Math.min(10,s.n)+" registros");
        node(detail,"small","Marcador dorado = línea "+fmt(value)+" · Escala "+fmt(low)+" a "+fmt(high));
        s.rows.slice(0,10).forEach(r=>{
          const row=node(detail,"div","","teamMarketPlotRow");
          const name=node(row,"div",r.opponent);
          node(name,"small",date(r.day)+" · "+(r.home?"Local":"Visitante"));
          const track=node(row,"div","","teamMarketTrack");
          track.setAttribute("aria-hidden","true");
          node(track,"i","","lineMark").style.left=scale(value)+"%";
          node(track,"i","","valueMark "+r.status).style.left=scale(r.value)+"%";
          const actual=node(row,"div",fmt(r.value),"teamMarketValue "+r.status);
          node(actual,"small",labels[r.status]);
        });
      });
      node(out,"small","El denominador incluye igualdades; se cuentan aparte y no como acierto. Racha = misma condición consecutiva en el archivo filtrado. Desv. = desviación poblacional. Sin cuota ni probabilidad futura.");
      if(selected.id==="margin")node(out,"small","Diferencia = marcador del equipo menos el del rival; no aplica reglas de hándicap de una casa.");
    }
    market.onchange=()=>{selected=metrics.find(m=>m.id===market.value)||metrics[0];configure();draw()};
    side.onchange=draw;line.oninput=draw;
    return {panel,update(rows){lists=rows;draw()}};
  }
  function trends(box,games,teams,nba,day,loaded){
    const panel=node(box,"section","","trends");
    node(panel,"h3","Comparar equipos");
    const ids=teams.map(key);
    const options=node(panel,"div","","jumpLinks");
    const windows=[["5","Últimos 5"],["10","10"],["20","20"],["season","Temporada"],["h2h","H2H"]];
    let range="5",venue=false;
    const buttons=windows.map(([id,label])=>{
      const b=node(options,"button",label);
      b.type="button";
      b.setAttribute("aria-label",/^\d+$/.test(id)?"Últimos "+id+" partidos":label);
      b.onclick=()=>{range=id;draw()};
      return b;
    });
    const home=node(panel,"label");
    const check=node(home,"input");
    check.type="checkbox";
    node(home,"span","Solo local vs. visitante");
    check.onchange=()=>{venue=check.checked;draw()};
    const out=node(panel,"div");
    out.setAttribute("aria-live","polite");
    const markets=teamMarkets(panel,teams,ids,nba,day);
    const fmt=n=>n.toLocaleString("es-CO",{maximumFractionDigits:1});
    function draw(){
      buttons.forEach((b,i)=>b.setAttribute("aria-pressed",String(windows[i][0]===range)));
      out.replaceChildren();
      const lists=teamHistory(games,ids,range,venue,day);
      markets.update(lists);
      node(out,"small",range==="season"?"Temporada del partido · "+fixtureSeason(day):
        range==="h2h"?"Hasta 10 cruces directos":"Hasta "+range+" partidos por equipo");
      const head=node(out,"div","","formGrid");
      lists.forEach((list,i)=>{
        const col=node(head,"div",teams[i]);
        node(col,"small",list.length?list.length+" PJ · "+date(list[0].day):"Sin partidos");
      });
      if(lists.some(l=>!l.length)){
        node(out,"p","Faltan resultados para comparar. Prueba otro filtro.");
        return;
      }
      const stats=lists.map((list,i)=>{
        let scored=0,allowed=0,wins=0,both=0,over=0;
        for(const m of list){
          const [x,y]=m.h===ids[i]?[m.hg,m.ag]:[m.ag,m.hg];
          scored+=x;allowed+=y;wins+=Number(x>y);
          both+=Number(x>0&&y>0);over+=Number(x+y>=3);
        }
        const n=list.length;
        return [100*wins/n,scored/n,allowed/n,(scored+allowed)/n,100*both/n,100*over/n];
      });
      const unit=nba?"Puntos":"Goles";
      const titles=["Victorias",unit+" a favor",unit+" en contra","Total por partido"];
      if(!nba)titles.push("Ambos marcaron","Más de 2,5 goles");
      titles.forEach((title,j)=>{
        const row=node(out,"div","","vsRow");
        const values=stats.map(s=>s[j]);
        const percent=j===0||j>=4;
        const max=percent?100:Math.max(...values,1);
        const label=v=>fmt(v)+(percent?" %":"");
        node(row,"b",label(values[0]));node(row,"span",title);node(row,"b",label(values[1]));
        const bars=node(out,"div","","vsBars");
        values.forEach(v=>node(node(bars,"div"),"i").style.width=100*v/max+"%");
      });
      node(out,"small","PJ = partidos. Fecha del último resultado. Medias por partido y frecuencias históricas. El total suma a ambos equipos.");
      if(lists.some(l=>l.length<5||Date.parse(day)-Date.parse(l[0].day)>45*86400000))
        node(out,"small","Precaución · Muestra inferior a 5 partidos o sin resultados en los últimos 45 días.","draw");
    }
    draw();
    return panel;
  }
  // Elo experimental, relativo exclusivamente a los resultados observados de esta liga.
  // Todos los partidos del mismo día utilizan el rating al inicio de ese día.
  function powerHistory(games,ids,day){
    const ratings=new Map(),counts=new Map(),last=new Map(),series=[];
    const rating=t=>ratings.get(t)??1500;
    const count=t=>counts.get(t)??0;
    const ordered=games.filter(m=>m.day<day).slice().sort((a,b)=>
      a.day.localeCompare(b.day)||a.h.localeCompare(b.h)||a.a.localeCompare(b.a));
    for(let i=0;i<ordered.length;){
      const d=ordered[i].day,delta=new Map();
      do{
        const m=ordered[i++];
        const expect=1/(1+10**((rating(m.a)-rating(m.h))/400));
        const actual=m.hg>m.ag?1:m.hg<m.ag?0:0.5;
        const change=20*(actual-expect);
        delta.set(m.h,(delta.get(m.h)??0)+change);
        delta.set(m.a,(delta.get(m.a)??0)-change);
        for(const t of [m.h,m.a]){
          counts.set(t,count(t)+1);
          last.set(t,d);
        }
      }while(i<ordered.length&&ordered[i].day===d);
      for(const [t,v] of delta)ratings.set(t,rating(t)+v);
      if(ids.some(t=>delta.has(t))&&ids.every(t=>count(t)>=10))
        series.push({day:d,values:ids.map(rating)});
    }
    return {ratings:ids.map(rating),counts:ids.map(count),last:ids.map(t=>last.get(t)),series:series.slice(-10)};
  }
  function powerPanel(box,data,teams,ids,day){
    const panel=node(box,"section","","powerPanel");
    node(panel,"h3","Golden Power · Fuerza histórica");
    const power=powerHistory(data.games,ids,day);
    node(panel,"small","Elo experimental · "+(data.loaded.join(" · ")||"Sin temporadas disponibles"));
    const fresh=power.last.every(d=>d&&Date.parse(day)-Date.parse(d)<=45*86400000);
    if(data.partial)node(panel,"small","Archivo parcial: el indicador puede cambiar al recuperar temporadas.","draw");
    if(ids[0]===ids[1]||power.counts.some(n=>n<10)||!fresh){
      node(panel,"p","Fuerza no disponible: se necesitan al menos 10 partidos por equipo y un resultado en los 45 días previos.");
      power.counts.forEach((n,i)=>node(panel,"small",teams[i]+" · "+n+" PJ"+(power.last[i]?" · "+date(power.last[i]):"")));
      return panel;
    }
    const cards=node(panel,"div","","powerCards");
    power.ratings.forEach((r,i)=>{
      const card=node(cards,"div",teams[i]);
      node(card,"strong",String(Math.round(r)));
      node(card,"small",power.counts[i]+" PJ · "+date(power.last[i]));
    });
    const diff=Math.round(Math.abs(power.ratings[0]-power.ratings[1]));
    node(panel,"p",diff===0?"Fuerza similar en este archivo.":teams[power.ratings[0]>power.ratings[1]?0:1]+" · diferencia de "+diff+" puntos Elo.");
    node(panel,"small","Evolución en los últimos "+power.series.length+" días con partido de alguno de los equipos.");
    const plot=node(panel,"canvas","","powerChart");
    plot.width=440;plot.height=196;
    plot.setAttribute("aria-hidden","true");
    const values=power.series.flatMap(s=>s.values);
    const min=Math.floor(Math.min(1500,...values)/50)*50-50;
    const max=Math.ceil(Math.max(1500,...values)/50)*50+50;
    if(typeof plot.getContext==="function"){
      const ctx=plot.getContext("2d");
      if(ctx){
        const left=45,right=425,top=15,bottom=158;
        const x=i=>power.series.length===1?(left+right)/2:left+i*(right-left)/(power.series.length-1);
        const y=r=>bottom-(r-min)/(max-min)*(bottom-top);
        ctx.font="12px system-ui";ctx.textAlign="right";ctx.textBaseline="middle";
        for(const r of [min,1500,max]){
          ctx.strokeStyle=r===1500?"#617182":"#344455";
          ctx.beginPath();ctx.moveTo(left,y(r));ctx.lineTo(right,y(r));ctx.stroke();
          ctx.fillStyle="#c2cfdd";ctx.fillText(String(r),left-5,y(r));
        }
        ["#f5cc68","#82e5c9"].forEach((color,j)=>{
          ctx.strokeStyle=color;ctx.fillStyle=color;ctx.lineWidth=2.5;ctx.beginPath();
          power.series.forEach((s,i)=>i?ctx.lineTo(x(i),y(s.values[j])):ctx.moveTo(x(i),y(s.values[j])));
          ctx.stroke();
          power.series.forEach((s,i)=>{ctx.beginPath();ctx.arc(x(i),y(s.values[j]),3,0,Math.PI*2);ctx.fill()});
        });
        ctx.textAlign="left";ctx.fillStyle="#c2cfdd";
        ctx.fillText(date(power.series[0].day).slice(0,5),left,180);
        if(power.series.length>1){
          ctx.textAlign="right";ctx.fillText(date(power.series.at(-1).day).slice(0,5),right,180);
        }
      }
    }
    const details=node(panel,"details");
    node(details,"summary","Ver valores y método");
    const table=node(details,"table");
    const headers=node(node(table,"thead"),"tr");
    ["Fecha",...teams].forEach(t=>node(headers,"th",t).setAttribute("scope","col"));
    const body=node(table,"tbody");
    power.series.forEach(s=>{
      const row=node(body,"tr");
      node(row,"td",date(s.day));
      s.values.forEach(v=>node(row,"td",String(Math.round(v))));
    });
    node(details,"p","Base 1.500 para cada equipo, K=20; actualiza por victoria, empate (0,5) o derrota según la fuerza previa del rival. Sin ventaja local ni margen del marcador. Usa todos los resultados de la liga cargados antes de la fecha del encuentro; los resultados del mismo día se procesan juntos. La muestra mínima es un criterio experimental, no garantía de precisión.");
    node(panel,"small","No es una probabilidad de victoria ni una señal de apuesta. Depende de la cobertura del archivo; no compara distintas ligas.");
    return panel;
  }
  // Vecinos históricos basados únicamente en la información anterior a cada fecha.
  function similarHistory(games,ids,day,nba){
    const recent=new Map(),candidates=[],msDay=86400000;
    const cut=Date.parse(day);
    const ordered=games.filter(m=>m.day<day).slice().sort((a,b)=>
      a.day.localeCompare(b.day)||a.h.localeCompare(b.h)||a.a.localeCompare(b.a));
    function form(t,d){
      const rows=recent.get(t)||[];
      if(rows.length<5||Date.parse(d)-Date.parse(rows[0].day)>60*msDay)return null;
      let scored=0,allowed=0,formRate=0;
      for(const m of rows){
        const [x,y]=m.h===t?[m.hg,m.ag]:[m.ag,m.hg];
        scored+=x;allowed+=y;formRate+=x>y?1:x===y?1/3:0;
      }
      return [scored/5,allowed/5,formRate/5];
    }
    function vector(h,a,d){
      const home=form(h,d),away=form(a,d);
      return h!==a&&home&&away?[...home,...away]:null;
    }
    for(let i=0;i<ordered.length;){
      const d=ordered[i].day,start=i;
      // Primero capturar características de TODA la jornada; luego actualizar resultados.
      while(i<ordered.length&&ordered[i].day===d){
        const m=ordered[i++],age=(cut-Date.parse(d))/msDay;
        if(age>0&&age<=365){
          const features=vector(m.h,m.a,d);
          if(features)candidates.push({m,features});
        }
      }
      for(let j=start;j<i;j++){
        const m=ordered[j];
        for(const t of [m.h,m.a]){
          const rows=recent.get(t)||[];
          rows.push(m);
          if(rows.length>5)rows.shift();
          recent.set(t,rows);
        }
      }
    }
    const target=vector(ids[0],ids[1],day);
    if(!target||!candidates.length)return {target,eligible:candidates.length,matches:[]};
    // Escalas estimadas exclusivamente en los candidatos anteriores al partido.
    // Suelos para no amplificar ruido cuando la variación observada es mínima.
    const scales=target.map((_,j)=>{
      const mean=candidates.reduce((s,c)=>s+c.features[j],0)/candidates.length;
      const sd=Math.sqrt(candidates.reduce((s,c)=>s+(c.features[j]-mean)**2,0)/candidates.length);
      return Math.max(sd,j%3===2?0.15:nba?5:0.5);
    });
    const ranked=candidates.map(c=>({...c,distance:Math.sqrt(c.features.reduce((s,v,j)=>s+((v-target[j])/scales[j])**2,0)/target.length)}))
      .filter(c=>c.distance<=1).sort((a,b)=>a.distance-b.distance||
        b.m.day.localeCompare(a.m.day)||a.m.h.localeCompare(b.m.h)||a.m.a.localeCompare(b.m.a));
    return {target,eligible:candidates.length,matches:ranked.slice(0,30)};
  }
  function similarPanel(box,data,ids,nba,day){
    const panel=node(box,"section","","similarPanel");
    node(panel,"h3","Golden Similar · Partidos similares");
    node(panel,"small","Misma liga · 365 días anteriores · Forma previa de 5 partidos por equipo");
    const sample=similarHistory(data.games,ids,day,nba);
    if(data.partial)node(panel,"small","Archivo parcial · Los casos pueden cambiar al recuperar temporadas.","draw");
    if(!sample.target){
      node(panel,"p","Sin comparación disponible: se necesitan cinco partidos por equipo en los 60 días anteriores.");
      return panel;
    }
    const n=sample.matches.length;
    node(panel,"small",n+" casos seleccionados de "+sample.eligible+" evaluables.");
    if(n<10){
      node(panel,"p","Menos de 10 casos suficientemente parecidos. No se calculan frecuencias.");
      return panel;
    }
    const rows=sample.matches.map(c=>c.m);
    const home=rows.filter(m=>m.hg>m.ag).length,away=rows.filter(m=>m.hg<m.ag).length;
    const distribution=nba?[["Local",home],["Visitante",away]]:[["Local",home],["Empate",n-home-away],["Visitante",away]];
    const cards=node(panel,"div","","similarCards");
    distribution.forEach(([label,count])=>{
      const card=node(cards,"div",label);
      node(card,"strong",Math.round(100*count/n)+" %");
      node(card,"small",count+"/"+n);
    });
    const avg=rows.reduce((s,m)=>s+m.hg+m.ag,0)/n;
    node(panel,"p","Total medio observado · "+avg.toFixed(1)+" "+(nba?"puntos":"goles"));
    if(!nba){
      const btts=rows.filter(m=>m.hg>0&&m.ag>0).length;
      const over=rows.filter(m=>m.hg+m.ag>2.5).length;
      node(panel,"p","Ambos marcaron · "+btts+"/"+n+"  |  Más de 2,5 goles · "+over+"/"+n);
    }
    node(panel,"small","Frecuencias históricas de los vecinos, no probabilidades calibradas del próximo partido.");
    const detail=node(panel,"details");
    node(detail,"summary","Ver "+n+" partidos y método");
    const table=node(detail,"table");
    const headers=node(node(table,"thead"),"tr");
    ["Fecha / encuentro","Final","Distancia"].forEach(t=>node(headers,"th",t).setAttribute("scope","col"));
    const body=node(table,"tbody");
    sample.matches.forEach(({m,distance})=>{
      const row=node(body,"tr");
      const name=node(row,"td",m.home+" – "+m.away);
      node(name,"small",date(m.day));
      node(row,"td",m.hg+"–"+m.ag);
      node(row,"td",distance.toFixed(2));
    });
    node(detail,"p","Se comparan seis variables: medias a favor y en contra e índice de resultados (victoria=1, empate=1/3, derrota=0) para cada equipo, según su rol local o visitante en el encuentro; la forma incluye todas las sedes. Se necesitan cinco partidos en los 60 días previos. Solo se calculan características con fechas anteriores a cada encuentro.");
    node(detail,"p","Distancia cuadrática media normalizada por la desviación de cada variable entre candidatos (suelo 0,15 para forma, "+(nba?"5 puntos":"0,5 goles")+" para marcadores). Menor distancia = más similitud. Máximo 1,00; hasta 30 casos, mínimo 10. En empate se prioriza la fecha más reciente. No ajusta por lesiones ni cambios de plantilla.");
    node(panel,"small","Método experimental; casos relacionados entre sí y cobertura no completa pueden sesgar la muestra.");
    return panel;
  }
  function recentSourcePanel(box,data,teams,ids,nba,day){
    if(!data.recent)return null;
    const panel=node(box,"section","","recentSource");
    node(panel,"h3","Forma reciente · SportScore");
    const when=new Date(data.recent.captured);
    const stamp=Number.isFinite(when.getTime())?when.toLocaleString("es-CO",{timeZone:"America/Bogota",dateStyle:"short",timeStyle:"short"}):"Fecha no disponible";
    node(panel,"small","Caché de "+data.recent.lookback+" días · Actualizada "+stamp+" (Colombia)"+(data.recent.partial?" · Cobertura parcial":""));
    const entries=data.recent.matches.map(match=>({match,year:match.season}));
    const {games,conflicts}=reconcileGames(entries,nba,day,data.recent.start);
    const samples=ids.map(t=>games.filter(g=>g.h===t||g.a===t).slice(0,5));
    const grid=node(panel,"div","","formGrid");
    samples.forEach((list,i)=>{
      const t=ids[i],col=node(grid,"div",teams[i]);
      node(col,"small",list.length?list.length+" registros recientes":"Sin registros en esta fuente");
      if(!list.length)return;
      let wins=0,own=0,rival=0;
      for(const g of list){
        const local=g.h===t,[x,y]=local?[g.hg,g.ag]:[g.ag,g.hg];
        wins+=Number(x>y);own+=x;rival+=y;
        const row=node(col,"small");
        node(row,"b",(x>y?"V ":x<y?"D ":"E ")+x+" – "+y,x>y?"win":x<y?"loss":"draw");
        node(row,"span",(local?"vs. ":"en ")+(local?g.away:g.home));
        node(row,"div",date(g.day));
      }
      const f=n=>(n/list.length).toLocaleString("es-CO",{maximumFractionDigits:1});
      node(col,"small",wins+"/"+list.length+" victorias · Media "+f(own)+" a favor / "+f(rival)+" en contra.","recentSourceMean");
    });
    if(conflicts)node(panel,"small",conflicts+" encuentros excluidos por discrepancia interna.","draw");
    node(panel,"small","Muestra independiente. No se mezcla con la referencia, Golden Power, Golden Similar ni las tendencias anteriores.");
    node(panel,"a","Fuente: SportScore").href="https://sportscore.com/";
    return panel;
  }
  // Bootstrap paired scoring errors. Each fixture uses strictly earlier dates.
  function nbaSimulation(games,ids,day){
    const ms=86400000,cut=Date.parse(day);
    if(!Number.isFinite(cut)||!ids[0]||!ids[1]||ids[0]===ids[1])return null;
    const counts=new Map(),form=new Map(),errors=[],checks=[];
    const fixtures=games.filter(m=>{
      const age=(cut-Date.parse(m.day))/ms;
      return age>0&&age<=430&&m.h&&m.a&&m.h!==m.a&&m.hg!==m.ag&&
        [m.hg,m.ag].every(x=>Number.isInteger(x)&&x>0&&x<=250);
    }).sort((x,y)=>x.day.localeCompare(y.day)||x.h.localeCompare(y.h)||x.a.localeCompare(y.a));
    for(const m of fixtures)for(const t of [m.h,m.a]){
      const k=m.day+"|"+t;
      counts.set(k,(counts.get(k)||0)+1);
    }
    function base(h,a,time){
      const pair=[form.get(h),form.get(a)];
      if(pair.some(r=>!r||r.length<10||time-r[0].time>60*ms||time-r[9].time>10*ms))return null;
      return pair.map((r,i)=>r.reduce((s,v,j)=>s+v.forPts+pair[1-i][j].against,0)/20);
    }
    function scenarios(means,time){
      if(!means)return [];
      const valid=[];
      let used=0;
      for(let j=errors.length-1;j>=0&&used<500;j--){
        const e=errors[j];
        if(time<=e.time)continue;
        if(time-e.time>365*ms)break;
        used++;
        const h=Math.round(means[0]+e.home),a=Math.round(means[1]+e.away);
        if(h!==a&&h>0&&a>0)valid.push([h,a]);
      }
      return valid;
    }
    for(const m of fixtures){
      if([m.h,m.a].some(t=>counts.get(m.day+"|"+t)!==1))continue;
      const time=Date.parse(m.day),means=base(m.h,m.a,time);
      if(means){
        const sample=scenarios(means,time);
        if(sample.length>=100){
          const p=sample.filter(([x,y])=>x>y).length/sample.length;
          checks.push({day:m.day,error:(p-Number(m.hg>m.ag))**2});
        }
        errors.push({time,home:m.hg-means[0],away:m.ag-means[1]});
      }
      for(const [t,forPts,against] of [[m.h,m.hg,m.ag],[m.a,m.ag,m.hg]]){
        const rows=form.get(t)||[];
        rows.push({time,forPts,against,day:m.day});
        if(rows.length>10)rows.shift();
        form.set(t,rows);
      }
    }
    const sample=scenarios(base(...ids,cut),cut),test=checks.slice(-100);
    if(sample.length<100||test.length<100)return null;
    let state=938741,home=0,close=0,total=0;
    const scores=new Map(),runs=50000;
    for(let i=0;i<runs;i++){
      state=(Math.imul(1664525,state)+1013904223)>>>0;
      const [x,y]=sample[Math.floor(state/4294967296*sample.length)];
      home+=Number(x>y);
      close+=Number(Math.abs(x-y)<=5);
      total+=x+y;
      const score=x+" – "+y;
      scores.set(score,(scores.get(score)||0)+1);
    }
    const [mode,hits]=[...scores].sort((a,b)=>b[1]-a[1])[0];
    return {runs,home,away:runs-home,close,total:total/runs,mode,hits,n:sample.length,
      last:ids.map(t=>form.get(t)[9].day),brier:test.reduce((s,c)=>s+c.error,0)/test.length,
      firstTest:test[0].day,lastTest:test.at(-1).day};
  }

  function nbaSimulationPanel(box,data,teams,ids,day){
    const panel=node(box,"section","","coverageScore nbaSim");
    node(panel,"h3","Simulador NBA");
    node(panel,"p","50.000 escenarios · Modelo experimental sin ajustar por lesiones ni alineaciones.");
    const button=node(panel,"button","Simular partido");
    button.type="button";
    const output=node(panel,"div");
    output.setAttribute("role","status");
    button.onclick=()=>{
      const r=nbaSimulation(data.games,ids,day);
      button.hidden=true;
      if(!r){
        node(output,"p","Muestra insuficiente. Se necesitan 10 partidos por equipo en 60 días, el último en los 10 días previos, al menos 100 escenarios históricos válidos y 100 partidos de prueba.");
        return;
      }
      const pct=n=>(100*n/r.runs).toFixed(1).replace(".",",")+" %";
      node(output,"p","Victorias simuladas · Local y visitante");
      for(const [i,n] of [r.home,r.away].entries()){
        const row=node(output,"div","","simTeam");
        node(row,"span",teams[i]);
        node(row,"strong",pct(n));
        const bar=node(output,"progress");
        bar.max=r.runs;bar.value=n;bar.setAttribute("aria-label","Victorias de "+teams[i]);
        node(output,"small","Último resultado incluido · "+date(r.last[i]));
      }
      node(output,"p","Margen de 5 puntos o menos · "+pct(r.close));
      node(output,"p","Total medio · "+r.total.toFixed(1)+" puntos");
      node(output,"p","Marcador más repetido · "+r.mode+" ("+pct(r.hits)+")");
      node(output,"small","Frecuencias del modelo sin calibrar. El marcador más repetido puede ser poco frecuente.");
      if(data.partial)node(output,"p","Archivo parcial. Pueden faltar resultados.");
      const details=node(output,"details");
      node(details,"summary","Método y prueba histórica");
      node(details,"p","Para cada equipo se promedian sus puntos a favor y los recibidos por el rival en sus últimos 10 partidos. Se suman pares de errores de marcadores anteriores de la liga, conservando el orden local y visitante.");
      node(details,"p","Se toman hasta 500 pares del último año y se excluyen marcadores empatados o no positivos. Se repiten al azar "+r.n+" pares válidos con semilla fija. Las repeticiones no amplían la muestra real.");
      node(details,"p","Brier para victoria local · "+r.brier.toFixed(3)+" en los 100 últimos partidos evaluables de la liga, del "+date(r.firstTest)+" al "+date(r.lastTest)+". Menor es mejor. Asignar 50 % a ambos equipos da 0,250.");
      node(details,"small","La prueba usa la proporción exacta de escenarios previos a cada fecha. El archivo puede incluir correcciones posteriores.");
    };
    return panel;
  }

  function display(box,data,teams,nba,odds,day){
    const {games,loaded,partial,credits}=data;
    const [a,b]=teams.map(key);
    const h2h=games.filter(m=>(m.h===a&&m.a===b)||(m.h===b&&m.a===a)).slice(0,10);
    const result=(m,t)=>(m.h===t?m.hg-m.ag:m.ag-m.hg);
    const wins=(list,t)=>list.filter(m=>result(m,t)>0).length;
    const recent=[a,b].map(t=>games.filter(m=>m.h===t||m.a===t).slice(0,5));
    box.replaceChildren();
    const age=m=>(Date.parse(day)-Date.parse(m.day))/86400000;
    const fresh=recent.map(list=>list.filter(m=>age(m)>0 && age(m)<=45));
    const direct=h2h.filter(m=>age(m)>0 && age(m)<=365).slice(0,5);
    const formPoints=6*(fresh[0].length+fresh[1].length);
    const directPoints=4*direct.length;
    const priced=odds.length===(nba?2:3) && odds.every(o=>Number.isFinite(o.p)&&o.p>0&&o.p<=1)
      && Math.abs(odds.reduce((sum,o)=>sum+o.p,0)-1)<0.001;
    const coverage=formPoints+directPoints+(priced?20:0);
    const score=node(box,"section","","coverageScore");
    node(score,"h3","Golden Score · Cobertura");
    node(score,"strong",coverage+" / 100");
    node(score,"p","Mide los datos disponibles para este partido. No representa la probabilidad de ganar.");
    const breakdown=node(score,"details");
    node(breakdown,"summary","Cómo se calcula");
    node(breakdown,"p","Forma · "+formPoints+"/60. Seis puntos por partido en los 45 días previos, hasta cinco por equipo.");
    node(breakdown,"p","H2H · "+directPoints+"/20. Cuatro puntos por cruce en los 365 días previos, hasta cinco.");
    node(breakdown,"p","Cuotas · "+(priced?20:0)+"/20. Se requiere un mercado completo al cargar la jornada.");
    node(breakdown,"small","Criterio experimental. Un mismo partido puede aportar a forma y H2H.");
    if(partial)node(score,"p","Faltan temporadas. La cobertura puede cambiar al recuperar el archivo.");
    if(!fresh[0].length || !fresh[1].length)
      node(score,"p","Sin partidos recientes en el archivo para "+teams.filter((_,i)=>!fresh[i].length).join(" y ")+".");
    const simulation=nba&&nbaSimulationPanel(box,data,teams,[a,b],day);
    const power=powerPanel(box,data,teams,[a,b],day);
    const similar=similarPanel(box,data,[a,b],nba,day);
    node(box,"h3","Enfrentamientos directos · H2H");
    node(box,"small",(nba?"NBA · Fase regular":"Liga seleccionada")+" · "+(loaded.join(" · ")||"Sin temporadas disponibles"));
    if(partial)node(box,"small","Cobertura parcial: pueden faltar resultados o fuentes.");
    if(data.referenceStatus==="available")node(box,"small","Golden Data · "+data.referenceCount+" resultados de referencia conciliados en la liga.");
    else if(data.referenceStatus==="empty")node(box,"small","Golden Data · Sin resultados de referencia en la ventana.");
    else node(box,"small","Golden Data · Lectura de referencias no disponible; se muestra el archivo local.");
    if(data.conflicts)node(box,"small",data.conflicts+" encuentros excluidos por discrepancias entre fuentes.","draw");
    if(h2h.length){
      node(box,"small","Victorias por equipo"+(nba?"":" y empates"));
      const balance=node(box,"div","","balance");
      const stat=(name,n)=>node(node(balance,"div",name),"b",n);
      stat(teams[0],wins(h2h,a));
      if(!nba)stat("Empates",h2h.filter(m=>m.hg===m.ag).length);
      stat(teams[1],wins(h2h,b));
      node(box,"small",h2h.length+" partidos en la muestra · Local a la izquierda");
      h2h.forEach(m=>{
        node(box,"small",date(m.day)+(nba?" · "+(m.hg+m.ag)+" puntos en total": " · Marcador final"),"scoreDate");
        const row=node(box,"div","","scoreLine");
        node(row,"span",m.home);node(row,"b",m.hg+" – "+m.ag);node(row,"span",m.away);
      });
    }else node(box,"p","Sin enfrentamientos directos en el archivo consultado.");
    const note=node(box,"section","","note");
    node(note,"h3","Golden Insights · Recomendaciones");
    const ranked=(priced?odds:[]).slice().sort((x,y)=>y.p-x.p);
    if(ranked.length>1){
      const gap=ranked[0].p-ranked[1].p;
      node(note,"p",gap<0.05?"Mercado parejo. Hay menos de 5 puntos porcentuales entre las dos primeras opciones.":"Favorito del mercado · "+ranked[0].name+" ("+(ranked[0].p*100).toFixed(1)+" % sin margen).");
    }else node(note,"p","Sin cuotas suficientes para identificar un favorito del mercado.");
    if(h2h.length>=3){
      const mean=h2h.reduce((s,m)=>s+m.hg+m.ag,0)/h2h.length;
      node(note,"p","Revisa el total de "+(nba?"puntos":"goles")+". En estos "+h2h.length+" cruces, ambos equipos sumaron en promedio "+mean.toFixed(1)+" por partido.");
    }else node(note,"p","Hay menos de tres cruces registrados. Evita sacar conclusiones del H2H por sí solo.");
    fresh.forEach((list,i)=>{
      if(list.length<3)return;
      const id=i===0?a:b;
      const scored=list.reduce((sum,m)=>sum+(m.h===id?m.hg:m.ag),0);
      const allowed=list.reduce((sum,m)=>sum+(m.h===id?m.ag:m.hg),0);
      node(note,"p",teams[i]+" · "+list.length+" partidos recientes. Promedios de "+(scored/list.length).toFixed(1)+" "+(nba?"puntos":"goles")+" a favor y "+(allowed/list.length).toFixed(1)+" en contra.");
    });
    const old=fresh.some(list=>list.length<5);
    if(old||partial||recent.some(list=>list.length<5)){
      node(note,"p","Faltan resultados recientes o completos. Consulta las últimas novedades antes de decidir tu pronóstico.");
    }else{
      const [x,y]=recent.map((list,i)=>wins(list,i?b:a));
      node(note,"p",Math.abs(x-y)>=2?"Compara la forma de "+teams[x>y?0:1]+". Ganó "+Math.max(x,y)+" de sus últimos 5 partidos registrados frente a "+Math.min(x,y)+" de su rival.":"La diferencia de victorias en los últimos cinco es mínima. Revisa también quién juega en casa.");
    }
    node(note,"small","Orientación estadística. El mercado y el historial no garantizan el resultado.");
    if(nba)node(note,"a","Comparar jugadores recientes ↗").href="/datos/?liga=nba#comparar";
    const recentSource=recentSourcePanel(box,data,teams,[a,b],nba,day);
    const compare=trends(box,games,teams,nba,day,loaded);
    const leaders=nba && window.goldenLeaders?.(box,data.squads,teams,key);
    const formTitle=node(box,"h3","Últimos partidos registrados");
    node(box,"small","V victoria · E empate · D derrota. Primero aparece el marcador del equipo de la columna.");
    const grid=node(box,"div","","formGrid");
    recent.forEach((list,i)=>{
      const col=node(grid,"div",teams[i]),t=i?b:a;
      if(!list.length)node(col,"small","Sin registros");
      list.forEach(m=>{
        const diff=result(m,t),local=m.h===t;
        const line=node(col,"small");
        node(line,"b",(diff>0?"V ":diff<0?"D ":"E ")+(local?m.hg+" – "+m.ag:m.ag+" – "+m.hg),diff>0?"win":diff<0?"loss":"draw");
        node(line,"span",(local?"vs. ":"en ")+(local?m.away:m.home));
        node(line,"div",date(m.day));
      });
    });
    const links=document.createElement("div");
    links.className="jumpLinks";
    for(const [label,target] of [...(simulation?[["Simular",simulation]]:[]),["Comparar",compare],["Tendencias",compare.querySelector(".teamMarket")],...(recentSource?[["Forma reciente",recentSource]]:[]),["Fuerza",power],["Similares",similar],["Recomendaciones",note],...(leaders?[["Jugadores",leaders]]:[]),["Forma",formTitle],["Cuotas",box.nextElementSibling]]){
      const jump=node(links,"button",label);
      jump.onclick=()=>{
        target.tabIndex=-1;
        target.focus({preventScroll:true});
        target.scrollIntoView({block:"start"});
      };
    }
    box.prepend(links);
    const source=node(box,"details");
    node(source,"summary","Fuentes y criterios");
    node(source,"p",(nba?"Hasta 10 cruces finalizados antes de la fecha del partido, en la ventana NBA de tres temporadas activas, sin sustituir faltantes por temporadas anteriores.":"Hasta 10 cruces finalizados antes de la fecha del partido, en la ventana de referencia de hasta cinco años; el archivo local aporta hasta tres temporadas.")+" La cobertura puede ser parcial. Se marca la forma como desactualizada tras 45 días sin resultados. Las cuotas provienen de The Odds API.");
    credits.forEach(c=>node(source,"p",c));
    node(source,"a","Consultar archivo y fuentes ↗").href=nba?"/?sport=nba":"/";
  }
  document.querySelectorAll(".gameCard[data-league]").forEach(card=>{
    const league=card.dataset.league;
    const teams=[...card.querySelectorAll(".fixture span")].map(s=>s.textContent.trim());
    const day=card.closest("[data-day]").dataset.day.split("/").reverse().join("-");
    const choices=[...card.querySelectorAll("[data-choice]")];
    const odds=choices.filter(btn=>btn.querySelector("[data-p]")).map(btn=>({name:btn.firstChild.textContent,p:Number(btn.querySelector("[data-p]").dataset.p)}));
    const storageKey="golden:vote:"+JSON.stringify([league,day,...teams]);
    const status=card.querySelector(".vote");
    const game=card.closest("[data-day]");
    const undo=card.querySelector(".undoPick");
    const open=()=>Date.now()<Date.parse(game.dataset.kickoff);
    function lock(){
      if(open())return false;
      choices.forEach(btn=>btn.disabled=true);
      undo.hidden=true;
      status.textContent="Elección cerrada · Actualiza la jornada para consultar el resultado.";
      return true;
    }
    function select(value,save){
      const selected=choices.find(btn=>btn.dataset.choice===value);
      if(!selected || lock())return;
      choices.forEach(btn=>btn.setAttribute("aria-pressed",String(btn===selected)));
      const saved=!save || goldenTracker.save(game,value);
      undo.hidden=false;
      status.textContent="Tu elección · "+selected.firstChild.textContent+(saved?" · Guardada en este navegador":" · Solo en esta página");
    }
    const current=goldenTracker.get(game);
    if(current!=null)select(current,false);
    else try{
      const old=localStorage.getItem(storageKey);
      if(choices.some(b=>b.dataset.choice===old)){
        select(old,false);
        status.textContent="Elección anterior sin fecha. Confírmala de nuevo antes del inicio para incluirla.";
      }
    }catch{}
    undo.onclick=()=>{
      if(lock())return;
      try{localStorage.removeItem(storageKey)}catch{}
      const removed=goldenTracker.save(game,null);
      choices.forEach(btn=>btn.setAttribute("aria-pressed","false"));
      undo.hidden=true;
      status.textContent=removed?"Elección eliminada.":"No se pudo confirmar el borrado en este navegador.";
    };
    choices.forEach(btn=>btn.onclick=()=>select(btn.dataset.choice,true));
    card.addEventListener("toggle",lock);
    lock();
    const box=card.querySelector(".history");
    async function load(){
      box.textContent="Cargando enfrentamientos…";
      try{display(box,await history(league,day),teams,league==="nba",odds,day)}
      catch{
        box.textContent="No se pudo consultar el historial. ";
        node(box,"button","Reintentar","retry").onclick=load;
      }
    }
    card.addEventListener("toggle",()=>{
      if(card.open&&!card.dataset.loaded){card.dataset.loaded="1";load()}
    });
  });
})();

// Manual observations stay separate from provider data and the match model.
(function(){
  "use strict";
  const panel=document.getElementById("nbaFollow");
  if(!panel)return;
  const get=id=>document.getElementById("follow"+id);
  const metrics=["Puntos","Rebotes","Asistencias","Triples","PRA"];
  const fields=["Name","State","Quarter","Clock","Min","Total","Fouls","Metric","Goal"];
  metrics.forEach((title,i)=>{
    get("Metric").add(new Option(title,String(i)));
    if(i===4)return;
    const label=document.createElement("label"),input=document.createElement("input");
    label.textContent=title;
    input.type="number";
    input.min="0";
    input.max="150";
    input.placeholder="Sin dato";
    input.id="followStat"+i;
    fields.push("Stat"+i);
    label.append(input);
    get("Stats").append(label);
  });
  const key="golden:nba:manual:v1",list=get("List");
  let records=[];
  try{
    const data=JSON.parse(sessionStorage.getItem(key));
    if(Array.isArray(data))records=data.filter(r=>r&&typeof r.Name==="string"&&Array.isArray(r.log)&&r.log.every(x=>typeof x==="string"));
  }catch{}
  function options(index){
    list.length=1;
    records.forEach((r,i)=>list.add(new Option(r.Name,String(i))));
    list.value=index;
  }
  function line(root,str){
    const p=document.createElement("p");
    p.textContent=str;
    root.append(p);
  }
  function load(index,label="",base=""){
    options(index);
    const r=records[index]||{Name:label,State:"Sin confirmar",Metric:"0",Goal:"20",base,log:[]};
    fields.forEach(id=>get(id).value=r[id]??"");
    get("Name").readOnly=index!=="";
    get("Base").textContent=r.base||"";
    get("Message").textContent="";
    get("Log").replaceChildren();
    r.log.forEach(x=>line(get("Log"),x));
    draw();
  }
  const value=id=>get(id).value===""?null:get(id).valueAsNumber;
  const fmt=n=>n.toLocaleString("es-CO",{maximumFractionDigits:1});
  function draw(){
    const box=get("Result");
    box.replaceChildren();
    const invalid=fields.find(id=>!get(id).validity.valid);
    if(invalid){
      line(box,"Revisa el campo "+get(invalid).parentElement.firstChild.textContent+".");
      return;
    }
    const min=value("Min"),total=value("Total"),fouls=value("Fouls"),goal=value("Goal");
    const stats=[0,1,2,3].map(i=>value("Stat"+i));
    if(stats[3]!=null&&stats[0]!=null&&3*stats[3]>stats[0]){
      line(box,"Los triples anotados superan los puntos registrados.");
      return;
    }
    stats.push(stats.slice(0,3).includes(null)?null:stats[0]+stats[1]+stats[2]);
    const idx=Number(get("Metric").value),current=stats[idx];
    if(current==null||goal==null){
      line(box,idx===4?"Completa puntos, rebotes, asistencias y objetivo para calcular PRA.":"Ingresa el valor observado y el objetivo. Usa 0 solo si lo confirmaste.");
      return;
    }
    const quarter=Number(get("Quarter").value),clock=get("Clock").value.trim();
    let remaining=null;
    if(quarter||clock){
      if(!quarter||!(/^(?:[0-9]|0[0-9]|1[01]):[0-5][0-9]$|^12:00$/).test(clock)){
        line(box,"Indica cuarto y reloj de 0:00 a 12:00, o deja ambos vacíos.");
        return;
      }
      const [m,s]=clock.split(":").map(Number);
      remaining=(4-quarter)*12+m+s/60;
      if(min!=null&&min>48-remaining+0.05){
        line(box,"Los minutos jugados exceden el tiempo transcurrido.");
        return;
      }
    }
    const end=remaining===0||get("State").value==="Finalizado"||fouls===6||min===48;
    if(!end&&total!=null&&min!=null&&total<min){
      line(box,"Los minutos previstos deben cubrir los ya jugados.");
      return;
    }
    line(box,metrics[idx]+" · "+current+" / "+goal+" · "+(current>=goal?"Objetivo alcanzado":end?"Objetivo sin alcanzar":"Faltan "+(goal-current)));
    const bar=document.createElement("progress");
    bar.max=goal;
    bar.value=Math.min(current,goal);
    bar.setAttribute("aria-label","Avance del objetivo");
    box.append(bar);
    if(fouls>=5)line(box,fouls===6?"Seis faltas · Proyección detenida.":"Cinco faltas · Riesgo de jugar menos minutos.");
    if(!end){
      if(min==null||total==null)line(box,"Añade minutos jugados y previstos para estimar el cierre.");
      else{
        const left=Math.min(total-min,remaining??48);
        if(left<total-min)line(box,"Previsión limitada por el reloj del partido.");
        line(box,fmt(left)+" min por jugar según tu previsión.");
        if(min<6)line(box,"Muy temprano para extrapolar.");
        else line(box,"Al ritmo actual · "+fmt(current*(min+left)/min)+" al cierre");
        if(left>0&&current<goal)line(box,"Ritmo necesario · "+fmt((goal-current)/left)+" por minuto");
      }
    }
    return (quarter?"C"+quarter+" "+clock+" · ":"")+(min==null?"—":fmt(min))+" min · "+get("State").value+" · "+stats.map(x=>x??"—").join(" / ")+" · PTS / REB / AST / 3PM / PRA";
  }
  panel.addEventListener("input",e=>{
    if(e.target===list)return;
    if(e.target===get("Name"))get("Base").textContent="";
    get("Message").textContent="Cambios sin guardar";
    draw();
  });
  list.onchange=()=>load(list.value);
  get("New").onclick=()=>load("");
  get("Save").onclick=()=>{
    const summary=draw(),name=get("Name").value.trim();
    if(!name||!summary){
      get("Message").textContent=!name?"Indica jugador y partido.":"Revisa los datos antes de guardar.";
      return;
    }
    const index=list.value===""?records.length:Number(list.value);
    if(records[index]&&records[index].Name!==name){
      get("Message").textContent="Usa Otro jugador para separar los registros de cada partido.";
      return;
    }
    if(records.some((r,i)=>i!==index&&r.Name===name)){
      get("Message").textContent="Ya existe. Selecciónalo en Seguimiento.";
      return;
    }
    const time=new Date().toLocaleTimeString("es-CO",{timeZone:"America/Bogota",hour12:false});
    records[index]={...Object.fromEntries(fields.map(id=>[id,get(id).value])),Name:name,base:get("Base").textContent,
      log:[time+" COL · "+summary,...(records[index]?.log||[])].slice(0,20)};
    load(String(index));
    try{
      sessionStorage.setItem(key,JSON.stringify(records));
      get("Message").textContent="Guardado en esta pestaña · Últimos 20 cortes";
    }catch{get("Message").textContent="Solo en memoria. Se pierde al actualizar."}
  };
  document.querySelectorAll(".followPick").forEach(btn=>{
    btn.hidden=false;
    btn.onclick=()=>{
      const {label,minutes,count}=btn.dataset;
      const index=records.findIndex(r=>r.Name===label);
      load(index<0?"":String(index),label,"Media histórica · "+minutes+" min en "+count+" partidos. No es una proyección.");
      panel.open=true;
      panel.scrollIntoView({block:"start"});
      get("State").focus({preventScroll:true});
    };
  });
  load(records.length?"0":"");
  panel.hidden=false;
})();

(function(){
  "use strict";
  const panel=document.getElementById("nbaLive");
  if(!panel)return;
  const refresh=document.getElementById("liveRefresh"),out=document.getElementById("liveGames");
  const status=document.getElementById("liveStatus"),burst=document.getElementById("liveBurst");
  let pending=0,scheduled=null,selected=null;
  const initial=burst.textContent;
  function stop(){
    clearTimeout(scheduled);
    pending=0;
    burst.textContent=initial;
  }
  function schedule(){
    if(!pending||document.hidden){stop();return}
    burst.textContent="Detener · "+pending+" actualizaciones pendientes";
    scheduled=setTimeout(()=>{if(!document.hidden&&pending){pending--;query(selected,true)}else stop()},30000);
  }
  burst.onclick=()=>{
    if(pending){stop();return}
    if(!refresh.disabled){pending=2;schedule()}
  };
  document.addEventListener("visibilitychange",()=>{if(document.hidden)stop()});
  window.addEventListener("pagehide",stop);
  const time=stamp=>new Date(stamp).toLocaleTimeString("es-CO",{timeZone:"America/Bogota",hour12:false});
  function add(parent,tag,value){
    const el=document.createElement(tag);
    el.textContent=value??"—";
    parent.append(el);
    return el;
  }
  function show(game){
    const section=add(out,"section","");
    const score=game.teams.map((t,i)=>t+" "+(game.scores[i]??"—")).join(" · ");
    add(section,"h3",score);
    const period=game.period>4?"Prórroga "+(game.period-4):"C"+(game.period??"—");
    add(section,"small",period+" · "+(game.clock??"Reloj sin dato")+" · Marcador "+time(game.stamp)+" COL");
    if(!game.players.length){
      add(section,"p","Sin estadísticas individuales recientes verificadas.");
      if(game.withheld||out.childElementCount>1||out.dataset.multiple==="yes"){
        const btn=add(section,"button","Consultar este partido · 2 créditos");
        btn.type="button";
        btn.onclick=()=>query(game.id);
      }
      return;
    }
    add(section,"small","Jugadores a las "+time(game.captured)+" COL · — sin dato");
    for(const team of game.teams){
      const players=game.players.filter(p=>p.team===team);
      if(!players.length)continue;
      const table=add(section,"table","");
      const head=table.createTHead().insertRow();
      for(const name of [team,"MIN","PTS","REB","AST","3P","F"])add(head,"th",name).scope="col";
      const body=table.createTBody();
      for(const player of players){
        const tr=body.insertRow();
        add(tr,"th",player.name).scope="row";
        for(const key of ["minutes","pts","reb","ast","tpm","pf"])add(tr,"td",player[key]);
      }
      const shots=players.filter(p=>p.field||p.three||p.free);
      if(shots.length){
        const detail=add(section,"details","");
        add(detail,"summary",team+" · Lanzamientos");
        const pair=v=>v?v.join("/"):"—";
        for(const p of shots)add(detail,"small",p.name+" · Campo "+pair(p.field)+" · 3P "+pair(p.three)+" · TL "+pair(p.free));
      }
    }
  }
  async function query(id,auto=false){
    if(refresh.disabled)return;
    if(!auto)stop();
    selected=id;
    burst.hidden=true;
    refresh.disabled=true;
    status.textContent="Consultando la jornada…";
    const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),20000);
    try{
      const response=await fetch("/signals/nba/live",{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify(id?{game_id:id}:{}),signal:controller.signal});
      const data=await response.json();
      if(!response.ok){status.textContent=data.error||"Consulta no disponible.";return}
      out.replaceChildren();
      out.dataset.multiple=data.games.length>1?"yes":"no";
      status.textContent=data.games.length?"Datos provisionales · Corte de la consulta":"Sin partidos en vivo con datos recientes verificados.";
      data.games.forEach(show);
      if(data.games.length){
        burst.hidden=false;
        schedule();
      }
    }catch{
      status.textContent="No se pudo consultar DunkAPI. Puedes usar el registro manual.";
    }finally{
      clearTimeout(timer);
      if(burst.hidden)stop();
      refresh.disabled=false;
    }
  }
  refresh.onclick=()=>query();
  panel.hidden=false;
})();
