"use strict";
const titles={}, v4Pages=window.v4Pages={}, state={mode:"real",sport:new URLSearchParams(location.search).get("sport")||"football"};
const byId=id=>document.getElementById(id);
const esc=x=>String(x??"").replace(/[&<>"']/g,c=>("&#"+c.charCodeAt(0)+";"));
const fmt=x=>x==null?"—":Number(x).toLocaleString("es-CO",{maximumFractionDigits:2});
const pct=x=>x==null?"—":fmt(x*100)+"%";
const heading=(title,sub,action)=>'<div class="head"><div><h1>'+esc(title)+'</h1><p>'+esc(sub)+'</p></div>'+action+'</div>';
const panel=(title,sub,body="")=>'<section class="panel"><h2>'+esc(title)+'</h2><p>'+esc(sub)+'</p>'+body+'</section>';
const empty=panel;
function goals(rate){
  const limit=Math.exp(-rate);
  let n=0,p=1;
  do {n++;p*=Math.random();} while(p>limit);
  return n-1;
}
async function api(path,args){
  if(path==="/v4/simulation"){
    let h=0,d=0;
    for(let i=0;i<args.n;i++){
      const diff=goals(args.home)-goals(args.away);
      if(diff>0)h++;else if(!diff)d++;
    }
    return {home:h/args.n,draw:d/args.n,away:(args.n-h-d)/args.n};
  }
  if(path==="/analytics/model/margin"){
    if(!(args.sd>0))throw Error("Faltan resultados para estimar la dispersión.");
    const z=args.mean/args.sd,t=1/(1+0.2316419*Math.abs(z));
    const tail=Math.exp(-z*z/2)/Math.sqrt(2*Math.PI)*t*(0.31938153+t*(-0.356563782+t*(1.781477937+t*(-1.821255978+t*1.330274429))));
    const above=z>=0?1-tail:tail;
    return {above,below:1-above};
  }
  const r=await fetch("/archivo"+path);
  if(!r.ok)throw Error("Archivo no disponible");
  return r.json();
}
async function renderPage(){
  const token=++renderPage.token,root=byId("content");
  root.setAttribute("aria-busy","true");
  try{
    const html=await v4Pages.archive();
    if(token===renderPage.token)root.innerHTML=html;
  }catch(error){
    console.error(error);
    if(token===renderPage.token)root.innerHTML='<p>No se pudo abrir la temporada.</p><a href="">Reintentar</a>';
  }finally{if(token===renderPage.token)root.setAttribute("aria-busy","false");}
}
renderPage.token=0;
document.addEventListener("DOMContentLoaded",renderPage);
