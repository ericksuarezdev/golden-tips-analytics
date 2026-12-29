"use strict";
(() => {
  const labels=["Puntos","Rebotes","Asistencias","Robos","Tapones","Minutos","Partidos"];
  const keys=["pts","reb","ast","stl","blk","min"];
  const num=x=>Number.isFinite(x)?x.toLocaleString("es-CO",{maximumFractionDigits:1}):"—";
  function add(parent,tag,text="",cls=""){
    const el=document.createElement(tag);
    el.className=cls;
    el.textContent=text;
    parent.append(el);
    return el;
  }
  function button(parent,label,action,cls=""){
    const b=add(parent,"button",label,cls);
    b.type="button";
    b.onclick=action;
    return b;
  }
  function picker(parent,label,options,value,change){
    const select=add(parent,"select");
    select.setAttribute("aria-label",label);
    options.forEach(([id,name])=>select.add(new Option(name,id)));
    select.value=value;
    select.onchange=()=>change(select.value);
    return select;
  }
  function pair(parent,label,value){
    const row=add(parent,"div",label,"gpLine");
    add(row,"strong",value);
  }
  window.goldenLeaders=(box,squads,teams,key)=>{
    const panel=add(box,"section","","gp");
    add(panel,"h3","Líderes por equipo");
    const rosters=squads.map(s=>({...s,lists:teams.map(t=>s.rows.filter(p=>key(p[1])===key(t)))}))
      .filter(s=>s.lists.some(list=>list.length));
    if(!rosters.length){
      add(panel,"p","Sin perfiles disponibles para estos equipos.");
      return panel;
    }
    const draw=year=>{
      body.replaceChildren();
      const {lists}=rosters.find(s=>s.year===year);
      add(body,"p","Promedios del archivo · Plantillas históricas, sin confirmar para este partido.");
      const names=add(body,"div","","gpGrid");
      teams.forEach(t=>add(names,"strong",t));
      labels.slice(0,5).forEach((label,i)=>{
        const group=add(body,"details");
        group.open=i===0;
        add(group,"summary",label);
        const grid=add(group,"div","","gpGrid");
        lists.forEach(list=>{
          const col=add(grid,"div");
          const rows=list.filter(p=>Number.isFinite(p[i+2])).sort((a,b)=>b[i+2]-a[i+2]);
          if(!rows.length)add(col,"small","Sin registros");
          rows.slice(0,5).forEach(p=>{
            const b=button(col,p[0],()=>openProfile(p,year,"nba"));
            add(b,"strong",num(p[i+2]));
          });
        });
      });
      add(body,"small","Hasta cinco por categoría · Toca un nombre para explorar su ficha.");
    };
    picker(panel,"Temporada de líderes",rosters.map(s=>[s.year,s.year]),rosters[0].year,draw);
    const body=add(panel,"div");
    draw(rosters[0].year);
    return panel;
  };
  document.addEventListener("click",e=>{
    const trigger=e.target.closest("[data-athlete]");
    if(trigger)openProfile(...JSON.parse(decodeURIComponent(trigger.dataset.athlete)));
  });
  const records=new Map();
  function openProfile(player,year,league){
    const dialog=add(document.body,"dialog","","gp gpModal");
    dialog.setAttribute("aria-label","Ficha de "+player[0]);
    dialog.onclose=()=>dialog.remove();
    const top=add(dialog,"div","","gpTop");
    button(top,"Cerrar ×",()=>dialog.close());
    add(top,"small","GOLDEN TIPS   /   NBA   ·   "+(league==="nba"?"REGULAR":"PLAYOFFS"));
    add(top,"h2",player[0]);
    const meta=add(top,"p");
    const nav=add(dialog,"div","","gpNav");
    const body=add(dialog,"div","","gpBody");
    const career=[{year,p:player}];
    let tab=0,current=career[0],status="Consultando temporadas…",metric=0,mode="Intentos",filter="Todos",game="";
    const tabs=["Temporada","Partidos","Carrera","Tiros"].map((label,i)=>button(nav,label,()=>{tab=i;render()}));
    function render(){
      const {p,year:y}=current;
      const id=JSON.stringify([league,y,p[0],p[1]]);
      const games=records.get(id)||[];
      meta.textContent=p[1]+"  ·  "+y;
      tabs.forEach((b,i)=>b.setAttribute("aria-pressed",String(i===tab)));
      body.replaceChildren();
      if(tab===2){
        add(body,"h3","Trayectoria en el archivo");
        add(body,"p","Coincidencias por nombre y fase. Selecciona una fila para ver su temporada.");
        const table=add(body,"div","","gpCareer");
        ["Año · Equipo","PJ","MIN","PTS","REB","AST"].forEach(s=>add(table,"small",s));
        career.forEach(item=>{
          const b=button(table,item.year+" · "+item.p[1],()=>{current=item;game="";tab=0;render()});
          [8,7,2,3,4].forEach(i=>add(table,"span",num(item.p[i])));
          b.setAttribute("aria-pressed",String(item===current));
        });
        add(body,"p",status);
        add(body,"small","PJ partidos · MIN minutos · PTS puntos · REB rebotes · AST asistencias. Promedios por partido salvo PJ.");
        return;
      }
      if(career.length>1)picker(body,"Temporada y equipo",career.map((c,i)=>[i,c.year+" · "+c.p[1]]),career.indexOf(current),i=>{current=career[i];game="";render()});
      if(tab===0){
        add(body,"h3","Promedios por partido");
        const stats=add(body,"div","","gpStats");
        labels.slice(0,3).forEach((label,i)=>add(add(stats,"div",label),"strong",num(p[i+2])));
        labels.slice(3).forEach((label,i)=>pair(body,label,num(p[i+5])));
        add(body,"p","Promedios del archivo · Wikipedia en inglés, CC BY-SA 4.0. Consulta Fuentes y datos para ver las revisiones.");
        if(games.length)advanced(body,games);
        else add(body,"p","El desglose de tiros y las métricas adicionales requieren registros individuales.");
      }else if(!games.length){
        add(body,"h3",tab===1?"Sin partidos individuales":"Sin tiros registrados");
        add(body,"p","El archivo solo incluye promedios. Puedes cargar registros propios para este jugador, equipo y temporada.");
      }else if(tab===1){
        picker(body,"Estadística",keys.map((k,i)=>[i,labels[i]]),metric,i=>{metric=+i;render()});
        add(body,"p","Datos locales · Marcador del equipo primero");
        games.forEach(g=>{
          const b=button(body,g.date+" · "+g.rival+"  "+g.score.join("–"),()=>{game=g.date;tab=3;render()},"gpLine");
          add(b,"strong",num(g[keys[metric]])+" ↗");
        });
      }else{
        picker(body,"Partido",[["","Toda la muestra"],...games.map(g=>[g.date,g.date+" · "+g.rival])],game,x=>{game=x;render()});
        const controls=add(body,"div","","gpNav");
        ["Intentos","Calor","Zonas"].forEach(m=>button(controls,m,()=>{mode=m;render()}).setAttribute("aria-pressed",String(mode===m)));
        if(mode!=="Zonas")picker(body,"Resultado",["Todos","Aciertos","Fallos"].map(x=>[x,x]),filter,x=>{filter=x;render()});
        const selected=games.filter(g=>!game||game===g.date);
        if(game)add(body,"p",keys.slice(0,3).map((k,i)=>labels[i]+" "+num(selected[0][k])).join(" · "));
        court(body,selected.flatMap(g=>g.shots||[]),mode,filter);
      }
      const info=add(body,"details");
      add(info,"summary",games.length?"Cambiar o borrar datos locales":"Cargar mis partidos");
      add(info,"p","JSON de hasta 2 MB. Solo en esta página hasta recargar. La carga reemplaza la muestra local de esta ficha. Coordenadas en pies desde la esquina izquierda de fondo, x de 0 a 50, y de 0 a 47. Tiro [x, y, acierto 1 o 0, valor 2 o 3].");
      const sample=[{date:y.slice(0,4)+"-12-01",rival:"Ejemplo",score:[100,98],pts:2,reb:1,ast:0,stl:0,blk:0,min:5,oreb:1,tov:1,pf:1,pm:-1,ft:[0,0],shots:[[25,7,1,2],[4,23,0,3]]}];
      add(info,"code",JSON.stringify(sample));
      const file=add(info,"input");
      file.type="file";file.accept=".json";file.setAttribute("aria-label","Registros JSON");
      const msg=add(info,"p");msg.setAttribute("role","status");
      file.onchange=async()=>{
        const f=file.files[0];if(!f)return;
        try{
          if(f.size>2097152)throw Error();
          records.set(id,validate(JSON.parse(await f.text()),y));
          game="";render();
        }catch{msg.textContent="Archivo inválido. Revisa el formato, las fechas, los valores y las coordenadas."}
      };
      if(games.length)button(info,"Borrar muestra",()=>{records.delete(id);game="";render()});
    }
    render();dialog.showModal();
    async function get(path){
      const res=await fetch("/archivo/golden-data/"+path);
      if(!res.ok)throw Error();
      return res.json();
    }
    (async()=>{
      const {seasons,nba_window}=await get("seasons");
      const active=nba_window?.seasons;
      if(!Array.isArray(active)){status="Ventana activa no verificada; se conserva solo la ficha seleccionada.";return;}
      if(!active.includes(year)){status="Archivo anterior, fuera de las tres temporadas activas; no se combina con rendimientos actuales.";return;}
      const years=seasons.filter(s=>s.competition_id===league&&active.includes(s.season)&&s.season!==year);
      const results=await Promise.allSettled(years.map(async s=>{
        const data=await get("season?"+new URLSearchParams({league,season:s.season}));
        return data.players.filter(p=>p[0]===player[0]).map(p=>({p,year:s.season}));
      }));
      for(const r of results)if(r.status==="fulfilled")career.push(...r.value);
      career.sort((a,b)=>b.year.localeCompare(a.year));
      status=(results.some(r=>r.status==="rejected")||!active.every(y=>y===year||years.some(s=>s.season===y)))?"Ventana activa · Consulta parcial: "+active.join(" · ")+". Solo temporadas con datos disponibles.":"Ventana activa · "+active.join(" · ")+" · Solo temporadas con promedios disponibles.";
    })().catch(()=>status="No se pudo consultar el resto de temporadas.").finally(()=>{if(dialog.open&&(tab===2||tab===0&&!body.querySelector("details[open]")))render()});
  }
  function validate(rows,year){
    const dates=new Set();
    const count=n=>Number.isInteger(n)&&n>=0&&n<=500;
    const two=a=>Array.isArray(a)&&a.length===2&&a.every(count);
    if(!Array.isArray(rows)||!rows.length||rows.length>150)throw Error();
    for(const g of rows){
      const d=new Date(g.date);
      if(d.toISOString().slice(0,10)!==g.date||dates.has(g.date)||
        g.date<year.slice(0,4)+"-07-01"||g.date>String(Number(year.slice(0,4))+1)+"-06-30"||
        typeof g.rival!=="string"||!g.rival.trim()||g.rival.length>80||!two(g.score)||
        !["pts","reb","ast"].every(k=>count(g[k]))||g.pts>g.score[0]||
        !["stl","blk","oreb","tov","pf"].every(k=>!(k in g)||count(g[k]))||g.oreb>g.reb||
        ("pm" in g&&!Number.isInteger(g.pm))||("min" in g&&!(Number.isFinite(g.min)&&g.min>=0&&g.min<=100))||
        ("ft" in g&&(!two(g.ft)||g.ft[0]>g.ft[1])))throw Error();
      dates.add(g.date);
      if("shots" in g){
        if(!Array.isArray(g.shots)||g.shots.length>150||!g.shots.every(s=>Array.isArray(s)&&s.length===4&&s.every(Number.isFinite)&&
          s[0]>=0&&s[0]<=50&&s[1]>=0&&s[1]<=47&&[0,1].includes(s[2])&&[2,3].includes(s[3])))throw Error();
        const points=g.shots.reduce((n,s)=>n+s[2]*s[3],0);
        if(points>g.pts||(g.ft&&points+g.ft[0]!==g.pts))throw Error();
      }
    }
    return rows.sort((a,b)=>b.date.localeCompare(a.date));
  }
  const pct=(n,total)=>total?num(100*n/total)+"%":"—";
  const made=list=>list.reduce((n,s)=>n+s[2],0);
  function advanced(body,games){
    add(body,"h3","Muestra local · "+games.length+" partidos");
    const avg=f=>games.reduce((n,g)=>n+f(g),0)/games.length;
    const all=k=>games.every(g=>k in g);
    for(const [k,label] of Object.entries({oreb:"Rebotes ofensivos",pf:"Faltas",tov:"Pérdidas",pm:"+/−"}))
      if(all(k))pair(body,label,num(avg(g=>g[k])));
    if(all("oreb"))pair(body,"Rebotes defensivos",num(avg(g=>g.reb-g.oreb)));
    if(all("tov")&&avg(g=>g.tov))pair(body,"Asistencias por pérdida",num(avg(g=>g.ast)/avg(g=>g.tov)));
    if(all("stl")&&all("blk"))[2,3].forEach(n=>pair(body,n===2?"Dobles-dobles":"Triples-dobles",games.filter(g=>keys.slice(0,5).filter(k=>g[k]>=10).length>=n).length));
    if(all("ft"))pair(body,"Tiros libres",pct(avg(g=>g.ft[0]),avg(g=>g.ft[1])));
    if(!all("shots"))return;
    const shots=games.flatMap(g=>g.shots);
    for(const v of [2,3,0]){
      const list=shots.filter(s=>!v||s[3]===v);
      pair(body,v?v+" puntos":"De campo",made(list)+"/"+list.length+" · "+pct(made(list),list.length));
    }
    pair(body,"Efectividad de campo",pct(made(shots)+0.5*made(shots.filter(s=>s[3]===3)),shots.length));
    if(all("ft"))pair(body,"Tiro verdadero estimado",pct(avg(g=>g.pts),2*(shots.length/games.length+0.44*avg(g=>g.ft[1]))));
  }
  function court(body,shots,mode,filter){
    const list=shots.filter(s=>mode==="Zonas"||filter==="Todos"||s[2]===Number(filter==="Aciertos"));
    add(body,"p","Muestra local · "+made(shots)+" de "+shots.length+" de campo · "+pct(made(shots),shots.length));
    if(!list.length)return add(body,"p","Sin lanzamientos para esta selección.");
    const c=add(body,"canvas");c.width=1000;c.height=940;
    const ctx=c.getContext("2d");ctx.scale(20,20);
    const circle=(x,y,r)=>{ctx.beginPath();ctx.arc(x,y,r,0,2*Math.PI)};
    ctx.strokeStyle="#ae9974";ctx.lineWidth=.14;
    ctx.strokeRect(17,0,16,19);circle(25,19,6);ctx.stroke();
    circle(25,5.25,.8);ctx.stroke();
    ctx.beginPath();ctx.moveTo(22,4);ctx.lineTo(28,4);ctx.stroke();
    ctx.beginPath();ctx.moveTo(3,0);ctx.lineTo(3,14.2);
    ctx.arc(25,5.25,23.75,Math.acos(-22/23.75),Math.acos(22/23.75),true);
    ctx.lineTo(47,0);ctx.stroke();
    if(mode==="Zonas"){
      const groups=Array.from({length:9},()=>[]);
      list.forEach(s=>groups[Math.min(2,Math.floor(s[1]*3/47))*3+Math.min(2,Math.floor(s[0]*3/50))].push(s));
      ctx.font="bold 2px sans-serif";ctx.textAlign="center";
      groups.forEach((a,i)=>{
        const x=i%3*50/3,y=Math.floor(i/3)*47/3;
        ctx.fillStyle=a.length>=5?"rgba(248,193,80,"+(.12+.58*made(a)/a.length)+")":"#72839326";
        ctx.fillRect(x+.1,y+.1,16.46,15.46);ctx.fillStyle="white";
        ctx.fillText(a.length>=5?pct(made(a),a.length):"—",x+8.33,y+7);
        ctx.fillText(made(a)+"/"+a.length,x+8.33,y+10);
      });
      add(body,"p","Aciertos / intentos por zona · Dorado más intenso indica mayor acierto. Se oculta el porcentaje con menos de cinco tiros.");
    }else{
      list.forEach(([x,y,hit])=>{
        if(mode==="Calor"){
          const gradient=ctx.createRadialGradient(x,y,0,x,y,4);
          gradient.addColorStop(0,"#ffca4866");gradient.addColorStop(1,"#fa682000");
          ctx.fillStyle=gradient;ctx.fillRect(x-4,y-4,8,8);
        }else if(hit){ctx.fillStyle="#54eabc";circle(x,y,.65);ctx.fill()}
        else{ctx.strokeStyle="#ff857e";ctx.lineWidth=.32;ctx.beginPath();ctx.moveTo(x-.6,y-.6);ctx.lineTo(x+.6,y+.6);ctx.moveTo(x+.6,y-.6);ctx.lineTo(x-.6,y+.6);ctx.stroke()}
      });
      add(body,"p",list.length+" tiros visibles · "+(mode==="Calor"?"Mayor intensidad indica más lanzamientos cercanos.":"● Acierto en verde   × Fallo en coral"));
    }
    c.setAttribute("aria-label",mode+" · "+list.length+" tiros, "+made(list)+" aciertos");
  }
})();
