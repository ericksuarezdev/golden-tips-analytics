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
 let allSources=[],activeSport="nba",mode="team",windowSize="10",catalog=null,catToken=0,seriesToken=0,summaryText="",requestTimer,boardToken=0,lastBoardKey="",boardDay="0",boardData=null;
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
   for(const id of ["nav-data","mobile-data"])$(id).href=league?"/datos/?liga="+league:"/datos/";
 }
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
   profileToken++;$("player-profile").hidden=true;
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
        xg:sport==="nhl"?(mode==="match"?5.5:2.5):(mode==="match"?2.5:1.5),gsax:0,gsax_5v5:0,high_danger_gsax:0,xga:2.5,passing_yards:199.5,rushing_yards:39.5,receiving_yards:39.5,receptions:3.5,rush_rec:49.5};
   $("line").value=neutral[m]??0.5;
 }
 function search(keep){
   const q=$("search").value.trim().toLocaleLowerCase("es"), previous=keep??$("entity").value;
   fill("entity",(catalog?.entities||[]).filter(x=>x.label.toLocaleLowerCase("es").includes(q)),null,previous);
   $("entity").disabled=!$("entity").options.length;
 }
 function currentRequest(){
   return {scope:$("scope").value,mode,entity:$("entity").value,metric:$("metric").value,
      period:$("period").value,window:windowSize,venue:$("venue").value,opponent:$("opponent").value,
      season:$("season").value,line:$("line").value,direction:$("direction").value};
 }
 function schedule(){
   const parent=$("schedule");parent.replaceChildren();
   if(!catalog?.events.length){node(parent,"p","Sin próximos encuentros confirmados en esta fuente. El archivo histórico sigue disponible.","muted");return;}
   for(const event of catalog.events){const b=node(parent,"button",null,"event");node(b,"b",event.home+" — "+event.away);node(b,"small",time(event.start));
     b.onclick=async()=>{mode="team";pressed("modes",mode);await loadCatalog(event.home_key,event.away_key);};}
 }
 async function loadCatalog(entity, opponent, useArchiveFallback=false){
   const t=++catToken; catalog=null;$("metric-shortcuts").replaceChildren();updateNavigation();boardToken++;lastBoardKey="";boardData=null;$("board").replaceChildren();$("board-credit").textContent="";$("credit").textContent="";invalidate("Consultando cobertura…");$("status").textContent="Cargando catálogo…";
   for(const id of ["entity","opponent","season","metric","period"])$(id).disabled=true;
   $("search").value="";
   try{
     const data=await get("catalog",{scope:$("scope").value,mode});
     if(t!==catToken)return;
     catalog=data;search(entity);
     fill("opponent",data.opponents,"Cualquiera",opponent);
     fill("season",data.seasons.map(s=>({id:s,label:s})),"Todas");
     fill("metric",Object.entries(data.metrics).map(([id,label])=>({id,label})),null,mode==="player"?(data.metrics.pts?"pts":"passing_yards"):"score");
     periods();setDefaultLine();updateMetricChips();
     $("credit").textContent=data.credit+captureCaption(data);
     for(const id of ["opponent","season","metric","period"])$(id).disabled=!$(id).options.length;
     schedule();
     if(!data.entities.length||!Object.keys(data.metrics).length){
       const fallback=sports[activeSport]?.archive;
       if(useArchiveFallback&&fallback&&fallback!==$("scope").value&&[...$("scope").options].some(o=>o.value===fallback)&&mode!=="player"){
         $("scope").value=fallback;return loadCatalog(undefined,undefined,false);
       }
       node($("board"),"p","Sin muestra verificable en esta vista.","muted");
       $("status").textContent="Cobertura no disponible para esta selección.";
       invalidate(mode==="player"?"No hay registros individuales verificables en esta fuente. Selecciona otra fuente con cobertura individual.":"Sin datos confirmados en esta fuente. Elige otro archivo histórico.");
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
 const profileZone={restricted_area:"Área restringida",paint:"Pintura",midrange:"Media distancia",corner_3:"Triple de esquina",above_break_3:"Triple sobre el arco"};
 function paintProfileBars(){
   const g=profileData?.groups?.[$("profile-group").value],out=$("profile-bars");out.replaceChildren();
   if(!g?.series.length){node(out,"p","No hay partidos confirmados en este grupo.","muted");return;}
   const max=Math.max(1,...g.series.map(r=>r.value??0));
   for(const r of [...g.series].reverse()){
      const cell=node(out,"div");node(cell,"b",fmt(r.value));const meter=node(cell,"div",null,"meter");
      const bar=node(meter,"i",null,state(r.value,Number(profileParams.line),profileParams.direction));bar.style.height=Math.max(3,100*(r.value??0)/max)+"%";
      node(cell,"span",date(r.day).slice(0,5));cell.title=r.opponent+" · "+fmt(r.minutes)+" min";
   }
 }
 async function loadProfile(params,reset=false){
   const token=++profileToken,section=$("player-profile"),active=params.mode==="player"&&["nba-recent","nba-dunk"].includes(params.scope);
   section.hidden=!active;if(!active)return;
   const identity=params.scope+"|"+params.entity;
   if(reset||identity!==profileIdentity){profileIdentity=identity;$("profile-teammate").replaceChildren();node($("profile-teammate"),"option","Elegir jugador").value="";$("profile-min").value="0";}
   const teammate=$("profile-teammate").value, min_minutes=$("profile-min").value||"0";
   $("profile-status").textContent="Consultando perfil…";$("profile-cohorts").replaceChildren();$("profile-cohort-chart").hidden=true;
   $("profile-kpis").replaceChildren();$("profile-events").replaceChildren();$("profile-photo").replaceChildren();$("profile-credit").replaceChildren();$("profile-name").textContent=chosen("entity");$("profile-team").textContent="";
   try{
      const data=await get("player-profile",{...params,min_minutes,teammate});
      if(token!==profileToken||identity!==currentRequest().scope+"|"+currentRequest().entity)return;
      profileData=data;profileParams=params;
      $("profile-name").textContent=data.name||chosen("entity");$("profile-team").textContent=data.teams.join(" · ")||"Sin partidos en esta selección";
      const photo=$("profile-photo");photo.replaceChildren();
      if(data.portrait){const pic=node(photo,"img",null,"profile-portrait");pic.src=data.portrait.url;pic.alt="Retrato de "+data.name;
        pic.onerror=()=>{photo.replaceChildren();node(photo,"div",initials(data.name),"profile-photo-fallback");};
        const credit=$("profile-credit");node(credit,"span","Foto: "+data.portrait.author+" · ");node(credit,"a",data.portrait.license).href=data.portrait.license_url;node(credit,"span"," · ");node(credit,"a","Fuente").href=data.portrait.source;
      }else{node(photo,"div",initials(data.name||chosen("entity")),"profile-photo-fallback");$("profile-credit").textContent="Retrato autorizado no disponible.";}
      for(const [k,label] of [["pts","Puntos"],["reb","Rebotes"],["ast","Asistencias"],["minutes","Minutos"],["tpm","Triples"],["pra","PRA"],["oreb","Reb. ofensivos"],["dreb","Reb. defensivos"]]){
        const v=data.all.stats[k];stat($("profile-kpis"),label,fmt(v.mean),v.n+" partidos");
      }
      fill("profile-teammate",data.teammates.map(x=>({id:x.id,label:x.label+" · "+x.shared+" PJ juntos"})),"Elegir jugador",teammate);
      if(teammate&&!data.teammates.some(x=>x.id===teammate)){const opt=node($("profile-teammate"),"option","Compañero anterior · sin registro");opt.value=teammate;$("profile-teammate").value=teammate;}
      $("profile-status").textContent=data.all.games+" partidos jugados · mínimo "+data.min_minutes+" min. Ausencia confirmada = registro explícito de no participación; sin registro no significa lesión. No mide minutos simultáneos en cancha.";
      if(data.groups){
         const table=node($("profile-cohorts"),"table",null,"profile-table"),head=node(node(table,"thead"),"tr");
         for(const label of ["Métrica","Con","Sin jugar","No consta"])node(head,"th",label);
         const body=node(table,"tbody");
         const total=node(body,"tr");node(total,"th","Partidos");
         for(const k of ["with","without","unknown"])node(total,"td",data.groups[k].games);
         for(const [k,label] of [["pts","PTS"],["reb","REB"],["ast","AST"],["tpm","3PM"],["minutes","MIN"]]){
            const tr=node(body,"tr");node(tr,"th",label);for(const typ of ["with","without","unknown"]){const v=data.groups[typ].stats[k],td=node(tr,"td",fmt(v.mean));node(td,"small","n="+v.n);}
         }
         const rate=node(body,"tr");node(rate,"th","Frecuencia histórica");
         for(const k of ["with","without","unknown"]){const g=data.groups[k].summary,td=node(rate,"td",pct(g.rate));node(td,"small",g.hits+"/"+g.resolved);}
         $("profile-cohort-chart").hidden=false;paintProfileBars();
      }
      const e=data.events,grid=$("profile-events");
      const shots=node(grid,"div");node(shots,"h4","Tiros por zona");node(shots,"p",e.shot_games+" partidos reconciliados con box score","profile-note");
      if(!e.shot_games)node(shots,"p","Sin jugadas con ubicación verificadas en esta fuente.","muted");
      if(e.shot_games&&Object.keys(e.zones).length){
        const map=node(shots,"div",null,"zone-display");map.setAttribute("aria-label","Zonas de tiro agrupadas, no coordenadas individuales");
        for(const [zone,label] of [["restricted_area","Área restringida"],["paint","Pintura"],["midrange","Media distancia"],["corner_3","Esquinas (ambas)"],["above_break_3","Sobre el arco"]]){
          const v=e.zones[zone],cell=node(map,"div",label,"zone-cell");cell.dataset.zone=zone;
          if(v?.attempts){cell.style.background="rgba(232,189,89,"+(.08+.35*Math.min(1,v.made/v.attempts))+")";node(cell,"b",v.made+"/"+v.attempts);node(cell,"small",pct(v.made/v.attempts));}
          else node(cell,"b","—");
        }
        node(shots,"p","Esquema por zonas agregadas: anotados/intentos y precisión. No representa posiciones exactas.","profile-note");
      }
      const assist=node(grid,"div");node(assist,"h4","A quién asiste");node(assist,"p",e.assist_games+" partidos reconciliados","profile-note");
      const recipients=Object.values(e.recipients).sort((a,b)=>b.count-a.count);
      if(!recipients.length)node(assist,"p",e.assist_games?"Sin asistencias registradas en estos partidos.":"Sin destinatarios verificados.","muted");
      for(const item of recipients){const row=node(assist,"div",null,"profile-event-row");node(row,"span",item.name);node(row,"b",item.count);}
      const rebound=node(grid,"div");node(rebound,"h4","Contexto del rebote");node(rebound,"p","Zona del tiro fallado inmediatamente anterior; no es la ubicación del rebote.","profile-note");
      if(!e.rebound_games)node(rebound,"p","Sin contexto espacial verificado. Consulta rebotes ofensivos y defensivos.","muted");
      for(const [zone,n] of Object.entries(e.rebound_context)){const row=node(rebound,"div",null,"profile-event-row");node(row,"span",profileZone[zone]||zone);node(row,"b",n);}
      const availability=node(grid,"div");node(availability,"h4","Cobertura avanzada");node(availability,"p","Fuente DunkAPI: jugadas por partido. Captura limitada por créditos gratuitos. No hay historial clínico ni coordenadas reales del rebote confirmadas.","profile-note");
   }catch(e){if(token===profileToken)$("profile-status").textContent="Perfil no disponible: "+e.message;}
 }
 $("profile-teammate").onchange=()=>loadProfile(currentRequest());
 $("profile-min").onchange=()=>loadProfile(currentRequest());
 $("profile-group").onchange=paintProfileBars;
 function render(data,params){
   const s=data.summary,line=Number(params.line),dir=params.direction,selection=chosen("entity"),metric=chosen("metric");
   $("subject").textContent=selection;$("subject-mark").textContent=initials(selection);
   $("subtitle").textContent=modeNames[mode]+" · "+metric+" · "+(dir==="over"?"Más de ":"Menos de ")+fmt(line)+" · "+chosen("period");
   $("analysis-source").textContent=chosen("scope");
   $("credit").textContent=data.credit+captureCaption(catalog?.scope===params.scope&&catalog.capture_run?catalog:data);
   $("empty").hidden=true;$("result").hidden=false;
   const summary=$("summary");summary.replaceChildren();
   stat(summary,"Frecuencia histórica",pct(s.rate),s.hits+"/"+s.resolved+" resueltos",true);
   stat(summary,"Promedio",fmt(s.mean),"Mediana "+fmt(s.median));
   stat(summary,"Rango",s.min===null?"—":fmt(s.min)+" – "+fmt(s.max),s.observed+" observaciones");
   stat(summary,s.minutes===null?"Partidos de muestra":"Minutos promedio",s.minutes===null?fmt(s.games):fmt(s.minutes),
      s.missing+" sin dato · "+s.pushes+" igual a línea");
   const rates=$("rates");rates.replaceChildren();
   for(const [label,v] of [["L5",data.windows["5"]],["L10",data.windows["10"]],["L20",data.windows["20"]],["H2H",data.h2h]]){
      const b=node(rates,"div",null,"window");node(b,"small",label);node(b,"strong",pct(v?.rate));node(b,"small",v?v.hits+"/"+v.resolved+" válidos":"Elige rival");
   }
   const strip=$("streak-strip");strip.replaceChildren();
   const a=node(strip,"span","Racha actual observada: ");node(a,"b",s.streak.current+" seguidos");
   const b=node(strip,"span","Mayor en la ventana: ");node(b,"b",s.streak.longest+" seguidos");
   renderShotMix(data.shooting);
   loadProfile(params);
   const rows=data.rows.slice(0,40).reverse(), chart=$("chart");chart.replaceChildren();chart.style.minWidth=rows.length?"max(100%, "+(rows.length*47+42)+"px)":"100%";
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
   for(const r of data.rows.slice(0,40)){const row=node(list,"div",null,"listrow");
      node(row,"span",date(r.day));node(row,"b",(r.venue==="home"?"L · ":"V · ")+r.opponent);
      node(row,"span",fmt(r.value));const kind=state(r.value,line,dir);node(row,"span",kind==="na"?"Sin dato":kind==="push"?"Igual":kind==="hit"?"Cumple":"No cumple","pill "+kind);
   }
   $("context").textContent="Rachas sobre registros disponibles: un dato ausente, empate con la línea o incumplimiento corta la racha. "+(s.interval?"Intervalo descriptivo 95%: "+pct(s.interval[0])+" – "+pct(s.interval[1])+". ":"")+
      (mode==="match"?"Barra apilada cuando hay dos valores verificables: equipo seleccionado y rival. ":"")+"L = local · V = visitante. Se excluyen iguales a la línea del porcentaje.";
   $("warning").textContent=(s.resolved<5?"Muestra insuficiente: menos de 5 resultados resueltos. ":"")+(data.partial?"Captura parcial. ":"")+(data.truncated?"La consulta se limita a los últimos 1.000 encuentros. ":"")+"Frecuencia retrospectiva, no probabilidad estimada ni pronóstico. EV no disponible.";
   $("copy").disabled=!s.observed;
   summaryText="Golden Tendencias · "+selection+" | "+metric+" | "+(dir==="over"?"Más de ":"Menos de ")+fmt(line)+
       "\n"+pct(s.rate)+" ("+s.hits+"/"+s.resolved+" resueltos), promedio "+fmt(s.mean)+", "+s.missing+" sin dato, "+s.pushes+" iguales. Racha observada "+s.streak.current+". "+
       "\n"+$("credit").textContent+"\nFrecuencia histórica, no pronóstico.";
 }
 async function loadSeries(){
   const t=++seriesToken, params=currentRequest();
   $("copy").disabled=true;
   if(catalog&&params.metric)loadBoard(params);
   if(!catalog||!params.entity||!params.metric){invalidate("Selecciona una entidad con cobertura.");return;}
   if(params.window==="h2h"&&!params.opponent){invalidate("Selecciona contra qué rival quieres consultar el H2H.");return;}
   if(!params.line.trim()||!Number.isFinite(Number(params.line))){invalidate("Introduce una línea numérica válida.");return;}
   $("status").textContent="Consultando muestra…";
   $("result").hidden=true;$("empty").hidden=false;$("empty").textContent="Consultando resultados…";
   try{const data=await get("series",params);if(t!==seriesToken)return;render(data,params);$("status").textContent=data.summary.games+" partidos en la ventana.";}
   catch(e){if(t===seriesToken){invalidate(e.message);$("status").textContent="Consulta no disponible.";}}
 }
 function queue(){seriesToken++;clearTimeout(requestTimer);$("copy").disabled=true;requestTimer=setTimeout(loadSeries,200);}
 function paintBoard(data,params){
   const parent=$("board");parent.replaceChildren();
   const selection=$("board-streak").value;
   const visible=data.cards.filter(r=>selection==="all" || (r.summary.streak.current>=Number(selection) && (selection!=="5"||r.summary.observed===5)));
   $("board-credit").textContent=(data.credit?data.credit+" · ":"")+visible.length+" de "+data.cards.length+" fichas cargadas"+(data.total>data.cards.length?" ("+data.total+" con datos; límite de 60)":"")+" · "+date(data.day)+(data.captured?" · Captura "+time(data.captured):"");
   if(!visible.length){node(parent,"p",data.cards.length?"Ninguna ficha cargada cumple el filtro de racha.":data.reason||"Sin cobertura para esta fecha.","muted");return;}
   const fixtures=new Map();
   for(const r of visible){
     let group=fixtures.get(r.fixture_key);
     if(!group){const shell=node(parent,"article",null,"fixture"),h=node(shell,"h3",r.home+" — "+r.away);node(h,"span",time(r.start));group=node(shell,"div",null,"fixture-cards");fixtures.set(r.fixture_key,group);}
     const card=node(group,"button",null,"trendcard"),info=node(card,"div");
     node(info,"h3",r.label);node(info,"small",mode==="player"?r.team+" · rival "+r.opponent:r.opponent);
     const counts=node(card,"div",null,"trend-count");node(counts,"span",r.summary.hits+"/"+r.summary.resolved,"big");node(counts,"small",pct(r.summary.rate));
     const mini=node(info,"div",null,"mini"),max=Math.max(1,...r.values.filter(v=>v!==null).map(Math.abs),Math.abs(Number(params.line)));
     for(const v of r.values){const bar=node(mini,"i",null,state(v,Number(params.line),params.direction));bar.style.height=(v===null?12:Math.max(7,100*Math.abs(v)/max))+"%";bar.title=fmt(v);}
     const detail=node(card,"div",null,"trend-detail");node(detail,"span",r.summary.streak.current+" seguidos","trend-streak");node(detail,"span",r.summary.observed+"/"+r.summary.games+" observados · "+r.summary.missing+" sin dato"+(r.summary.pushes?" · "+r.summary.pushes+" iguales":""));
     card.onclick=()=>{$("search").value="";search(r.entity);$("opponent").value="";windowSize="5";pressed("windows","5");queue();$("analysis").scrollIntoView({behavior:"smooth",block:"start"});};
   }
 }
 async function loadBoard(params){
   const q={scope:params.scope,mode:params.mode,metric:params.metric,period:params.period,line:params.line,direction:params.direction,day_offset:boardDay,venue:params.venue,season:params.season};
   const key=JSON.stringify(q);if(lastBoardKey===key)return;lastBoardKey=key;boardData=null;
   const token=++boardToken,parent=$("board");parent.replaceChildren();$("board-credit").textContent="";
   $("board-context").textContent=chosen("metric")+" · "+(params.direction==="over"?"Más de ":"Menos de ")+fmt(Number(params.line))+" · "+chosen("period")+" · "+chosen("venue")+" · "+chosen("season")+". No confirma alineaciones ni pronostica resultados.";
   if(!params.line.trim()||!Number.isFinite(Number(params.line))){node(parent,"p","Introduce una línea válida.","muted");return;}
   node(parent,"p","Consultando jornada…","muted");
   try{
     const data=await get("board",q);if(token!==boardToken)return;boardData={data,params};paintBoard(data,params);
   }catch(e){if(token===boardToken){parent.replaceChildren();node(parent,"p",e.message,"muted");lastBoardKey="";}}
 }
 async function loadProps(){
   const parent=$("props");parent.replaceChildren();node(parent,"p","Consultando observaciones…","muted");
   try{const data=await get("props");parent.replaceChildren();if(!data.rows.length){node(parent,"p","No hay cuotas vigentes en la captura actual. No se muestran cuotas caducadas ni se inventan precios.","muted");return;}
      for(const r of data.rows){const card=node(parent,"article",null,"prop");node(card,"h3",r.player);
         node(card,"small",r.home_team+" — "+r.away_team+" · "+time(r.start_time));
         const labels={player_points:"Puntos",player_rebounds:"Rebotes",player_assists:"Asistencias",player_threes:"Triples",player_points_rebounds_assists:"PRA",player_points_q1:"Puntos Q1",player_rebounds_q1:"Rebotes Q1",player_assists_q1:"Asistencias Q1"};
         const market=r.metric.replace(/_alternate$/,"");
         node(card,"p",(labels[market]||market.replace(/^player_/,"").replaceAll("_"," "))+" · "+fmt(r.line));
         const quotes=node(card,"div",null,"quotes");const a=node(quotes,"span","Más ");node(a,"b",fmt(r.over));const b=node(quotes,"span","Menos ");node(b,"b",fmt(r.under));
         node(card,"small","Prob. implícita bruta: "+pct(1/r.over)+" / "+pct(1/r.under)+" · "+r.book_count+" casas");
         node(card,"small","Precio más antiguo: "+time(r.oldest));
      }
   }catch(e){parent.replaceChildren();node(parent,"p","Cuotas temporalmente no disponibles.","muted");}
 }
 $("scope").onchange=()=>{updateNavigation();loadCatalog();};
 $("modes").querySelectorAll("button").forEach(b=>b.onclick=()=>{mode=b.dataset.value;pressed("modes",mode);loadCatalog()});
 $("windows").querySelectorAll("button").forEach(b=>b.onclick=()=>{windowSize=b.dataset.value;pressed("windows",windowSize);if(windowSize==="h2h")$("advanced-filters").open=true;queue()});
 $("metric").onchange=metricChanged;$("period").onchange=()=>{if($("period").value!=="game"){const nba=$("scope").value.startsWith("nba"),match=mode==="match";$("line").value=$("metric").value==="score"?(nba?($("period").value.startsWith("q")?(match?53.5:26.5):(match?108.5:54.5)):(match?1.5:0.5)):0.5;}else{setDefaultLine();}queue()};
 for(const id of ["entity","direction","venue","season","opponent"])$(id).onchange=queue;
 $("search").oninput=()=>{search();queue()};$("line").oninput=queue;
 for(const [id,delta] of [["down",-.5],["up",.5]])$(id).onclick=()=>{$("line").value=Math.max(-10000,Math.min(10000,(Number($("line").value)||0)+delta));queue()};
 $("board-days").querySelectorAll("button").forEach(b=>b.onclick=()=>{boardDay=b.dataset.value;pressed("board-days",boardDay);if(catalog&&$("metric").value)loadBoard(currentRequest());});
 $("board-streak").onchange=()=>{if(boardData)paintBoard(boardData.data,boardData.params);};
 $("refresh-props").onclick=loadProps;
 $("copy").onclick=async()=>{if(!summaryText)return;try{await navigator.clipboard.writeText(summaryText);$("status").textContent="Resumen copiado.";}catch{$("status").textContent="No se pudo acceder al portapapeles.";}};
 async function init(){
   try{const data=await get("options");allSources=data.sources;renderSportButtons();setSports("nba");await loadCatalog(undefined,undefined,true);}
   catch(e){$("status").textContent=e.message;invalidate("No se pudo abrir el explorador.");}
   loadProps();
 }
 init();
})();


