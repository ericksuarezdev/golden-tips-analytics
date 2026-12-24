"use strict";
const video=document.getElementById("clip"), file=document.getElementById("videoFile"),status=document.getElementById("videoStatus"),rows=document.getElementById("tagRows");
let objectUrl=null,tags=[],nextId=1,projectVideo=null,awaitingVideo=false;
const seconds=n=>{n=Math.max(0,Math.floor(n||0));return String(Math.floor(n/60)).padStart(2,"0")+":"+String(n%60).padStart(2,"0")};
function setStatus(s){status.textContent=s}
function loaded(){return Boolean(objectUrl)&&video.readyState>=1&&Number.isFinite(video.duration)}
function seek(t){if(loaded())video.currentTime=Math.max(0,Math.min(video.duration,t))}
file.addEventListener("change",()=>{const f=file.files[0];if(!f)return;if(awaitingVideo){
 if(projectVideo&&projectVideo.name&&projectVideo.name!==f.name&&!confirm("El nombre del archivo no coincide con el proyecto. ¿Usar este video de todos modos?")){file.value="";return}
 awaitingVideo=false;
 }else if(tags.length){if(!confirm("Cambiar el video elimina las etiquetas de esta sesión. ¿Continuar?")){file.value="";return}tags=[];nextId=1;render()}
 projectVideo={name:f.name,size:f.size,duration:null};if(objectUrl)URL.revokeObjectURL(objectUrl);objectUrl=URL.createObjectURL(f);video.src=objectUrl;video.load();setStatus("Cargando archivo local…")});
video.addEventListener("loadedmetadata",()=>{
 projectVideo={...projectVideo,duration:Number.isFinite(video.duration)?video.duration:null};
 setStatus(tags.some(t=>t.t>video.duration)?"Video listo; algunas etiquetas exceden su duración. Verifica que elegiste el archivo original.":"Video listo. Pausa o reproduce y etiqueta una jugada.");
});
video.addEventListener("error",()=>setStatus("El navegador no puede reproducir este formato."));
video.addEventListener("timeupdate",()=>document.getElementById("position").textContent=seconds(video.currentTime));
document.getElementById("back10").onclick=()=>seek(video.currentTime-10);
document.getElementById("forward10").onclick=()=>seek(video.currentTime+10);
document.getElementById("playPause").onclick=()=>{if(loaded()){if(video.paused)video.play().catch(()=>setStatus("No se pudo reproducir."));else video.pause()}};
function render(){rows.replaceChildren();const summary=document.getElementById("tagSummary");summary.replaceChildren();document.getElementById("tagCount").textContent=tags.length+" jugadas";const counts=new Map();for(const tag of [...tags].sort((a,b)=>a.t-b.t)){counts.set(tag.type,(counts.get(tag.type)||0)+1);const tr=document.createElement("tr");for(const val of [seconds(tag.t),tag.type,tag.team,tag.note]){const td=document.createElement("td");td.textContent=val;tr.append(td)}const actions=document.createElement("td");const go=document.createElement("button");go.textContent="Ir";go.className="btn";go.onclick=()=>seek(tag.t);const rm=document.createElement("button");rm.textContent="Eliminar";rm.className="btn";rm.onclick=()=>{tags=tags.filter(t=>t.id!==tag.id);render()};actions.append(go,rm);tr.append(actions);rows.append(tr)}if(!tags.length){const tr=document.createElement("tr"),td=document.createElement("td");td.colSpan=5;td.textContent="Todavía no hay jugadas etiquetadas.";tr.append(td);rows.append(tr)}for(const [label,count] of counts){const d=document.createElement("p");d.textContent=label+": "+count;summary.append(d)}}
document.getElementById("tagButtons").addEventListener("click",e=>{const button=e.target.closest("[data-tag]");if(!button)return;if(!loaded()){setStatus("Carga un video compatible primero.");return}if(tags.length>=2000){setStatus("Límite de 2000 etiquetas. Exporta y limpia para continuar.");return}tags.push({id:nextId++,t:Math.round(video.currentTime*100)/100,type:button.dataset.tag,team:document.getElementById("videoTeam").value.trim(),note:document.getElementById("videoNote").value.trim()});render()});
document.getElementById("clearTags").onclick=()=>{if(tags.length&&confirm("¿Eliminar las etiquetas de esta pestaña?")){tags=[];render()}};
function cell(v){let x=String(v??"");if(/^[\s]*[=+\-@]/.test(x))x="'"+x;return '"'+x.replaceAll('"','""')+'"'}
document.getElementById("downloadTags").onclick=()=>{if(!tags.length){setStatus("Etiqueta una jugada antes de exportar.");return}const data=[["segundos","categoria","equipo","observacion"],...tags.map(t=>[t.t,t.type,t.team,t.note])].map(row=>row.map(cell).join(",")).join("\r\n");const url=URL.createObjectURL(new Blob(["\ufeff",data],{type:"text/csv;charset=utf-8"}));const a=document.createElement("a");a.href=url;a.download="golden-video-etiquetas.csv";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};

function downloadJSON(obj,name){
 const url=URL.createObjectURL(new Blob([JSON.stringify(obj,null,2)],{type:"application/json"}));
 const a=document.createElement("a");a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
document.getElementById("downloadProject").onclick=()=>{
 if(!tags.length){setStatus("Etiqueta una jugada antes de guardar el proyecto.");return}
 downloadJSON({format:"golden-tips-video-project",version:1,video:projectVideo,tags:tags.map(({t,type,team,note})=>({t,type,team,note}))},"golden-tips-video-proyecto.json");
};
document.getElementById("projectFile").addEventListener("change",async e=>{
 const f=e.target.files[0];e.target.value="";if(!f)return;
 try{
  if(f.size>2_000_000)throw Error("Proyecto demasiado grande.");
  const data=JSON.parse(await f.text());
  if(data?.format!=="golden-tips-video-project"||data.version!==1||!Array.isArray(data.tags)||data.tags.length>2000)throw Error("Formato de proyecto no válido.");
  const categories=new Set([...document.querySelectorAll("[data-tag]")].map(x=>x.dataset.tag));
  const validated=data.tags.map((t,i)=>{
   if(!t||typeof t.t!=="number"||!Number.isFinite(t.t)||t.t<0||t.t>86400||!categories.has(t.type)||typeof t.team!=="string"||t.team.length>100||typeof t.note!=="string"||t.note.length>250)throw Error("Etiqueta inválida en el proyecto.");
   return {id:i+1,t:t.t,type:t.type,team:t.team,note:t.note};
  });
  if(tags.length&&!confirm("¿Reemplazar las etiquetas de esta pestaña con el proyecto?"))return;
  if(objectUrl){URL.revokeObjectURL(objectUrl);objectUrl=null}
  video.pause();video.removeAttribute("src");video.load();file.value="";
  tags=validated;nextId=tags.length+1;
  projectVideo=data.video&&typeof data.video.name==="string"?{name:data.video.name.slice(0,250),size:Number.isSafeInteger(data.video.size)?data.video.size:null,duration:Number.isFinite(data.video.duration)?data.video.duration:null}:null;
  awaitingVideo=true;render();setStatus("Proyecto abierto. Selecciona el video original"+(projectVideo?.name?" ("+projectVideo.name+")":"")+".");
 }catch(err){setStatus("No se abrió el proyecto: "+err.message)}
});
