"use strict";
const $=id=>document.getElementById(id);
const base="/api/analytics/signals/journal";
const names={home:"Local",draw:"Empate",away:"Visitante"};
const stateNames={pending:"Pendiente de resultado verificable",ready_to_settle:"Resultado disponible",settled:"Liquidado",review_required:"Revisión requerida"};
const events=new Map();
const pct=x=>new Intl.NumberFormat("es-CO",{style:"percent",maximumFractionDigits:1}).format(x);
const num=x=>new Intl.NumberFormat("es-CO",{maximumFractionDigits:4}).format(x);
const date=x=>new Intl.DateTimeFormat("es-CO",{dateStyle:"medium",timeStyle:"short"}).format(new Date(x));
async function api(path="",options={}){
    const response=await fetch(base+path,{credentials:"same-origin",cache:"no-store",...options});
    if(response.status===401||response.status===429)throw Error("Acceso no disponible. Inicia sesión o espera.");
    let data;try{data=await response.json();}catch{throw Error("Servicio no disponible.");}
    if(!response.ok)throw Error(data.error||"No se pudo completar la consulta.");
    return data;
}
function option(value,text){
    const el=document.createElement("option");el.value=value;el.textContent=text;return el;
}
function showEvent(){
    const e=events.get($("event").value);
    $("selection").replaceChildren();$("odds").replaceChildren();
    if(!e){$("event-detail").textContent="";return;}
    $("event-detail").textContent=date(e.event_start)+" · Fuente: "+e.source+" · "+(e.sport==="football"?"90 minutos":"Partido completo");
    for(const selection of e.selections){
        $("selection").append(option(selection,names[selection]));
        const div=document.createElement("div"),label=document.createElement("label"),input=document.createElement("input");
        label.htmlFor="odds-"+selection;label.textContent=names[selection];
        input.type="number";input.min="1.0001";input.max="10000";input.step="any";input.required=true;input.id=label.htmlFor;
        div.append(label,input);$("odds").append(div);
    }
}
async function loadEvents(){
    $("forecast-fields").disabled=true;
    try{
        const result=await api("/events");events.clear();$("event").replaceChildren();
        for(const e of result.events){
            events.set(String(e.event_id),e);
            $("event").append(option(String(e.event_id),e.home_team+" vs "+e.away_team+" · "+date(e.event_start)));
        }
        $("event-status").textContent=result.events.length?result.events.length+" eventos aptos para registro"+(result.limited?" (vista limitada).":"."):"No hay eventos próximos con calendario reciente y fuente admitida. No se inventan datos.";
        const calendar=result.calendar_only||{};
        const only=(calendar.football||0)+(calendar.nba||0);
        if(only){
            $("event-status").textContent+=" Jornada: "+only+(result.calendar_only_limited?"+":"")+" partidos con calendario reciente ("+(calendar.football||0)+" fútbol, "+(calendar.nba||0)+" NBA). Solo calendario; liquidación de este proveedor aún no validada.";
        }
        $("forecast-fields").disabled=!events.size;showEvent();
    }catch(e){$("event-status").textContent=e.message;}
}
$("event").addEventListener("change",showEvent);
function iso(id){
    const d=new Date($(id).value);
    if(!Number.isFinite(d.getTime()))throw Error("Fecha inválida.");
    return d.toISOString();
}
$("forecast-form").addEventListener("submit",async event=>{
    event.preventDefault();
    const e=events.get($("event").value);if(!e)return;
    let data;
    try{data={event_id:e.event_id,model_version:$("version").value.trim(),trained_until:iso("trained"),
        selection:$("selection").value,probability:Number($("probability").value)/100,
        quote_source:$("quote-source").value.trim(),odds_observed_at:iso("odds-time"),
        market_odds:e.selections.map(s=>Number($("odds-"+s).value)),
        authorized_use:$("authorized").checked,authorization_ref:$("permission").value.trim()};}
    catch(error){$("record-status").textContent=error.message;return;}
    $("record").disabled=true;$("record-status").textContent="Registrando…";
    try{
        const result=await api("",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});
        $("record-status").textContent="Registrado a las "+date(result.forecast_at)+". No certificado.";
        $("metrics-version").value=data.model_version;$("metrics-sport").value=e.sport;
        $("authorized").checked=false;await loadJournal();
    }catch(error){$("record-status").textContent=error.message;}
    finally{$("record").disabled=false;}
});
async function settle(id,button){
    button.disabled=true;$("journal-status").textContent="Comprobando resultado observado…";
    try{
        await api("/settle",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({forecast_id:id})});
        await loadJournal();
    }catch(error){$("journal-status").textContent=error.message;button.disabled=false;}
}
async function loadJournal(){
    try{
        const data=await api();$("records").replaceChildren();
        $("journal-status").textContent=data.total?data.total+" registros en total"+(data.limited?" · mostrando los últimos 100.":"."):"Todavía no hay pronósticos prospectivos registrados.";
        for(const row of data.records){
            const entry=document.createElement("div"),details=document.createElement("div"),title=document.createElement("strong"),extra=document.createElement("span"),status=document.createElement("span");
            entry.className="entry";title.textContent=row.home_team+" vs "+row.away_team;
            extra.className="muted";extra.textContent=row.model_version+" · "+names[row.selection]+" · "+pct(row.probability)+" · "+date(row.forecast_at);
            status.className="tag";status.textContent=stateNames[row.state]||"Estado desconocido";
            if(row.state==="settled")status.textContent+=" · "+(row.outcome===1?"Acierto":"Error");
            details.append(title,extra,status);entry.append(details);
            if(row.state==="ready_to_settle"){
                const button=document.createElement("button");button.type="button";button.textContent="Liquidar";button.addEventListener("click",()=>settle(row.forecast_id,button));entry.append(button);
            }
            $("records").append(entry);
        }
    }catch(error){$("records").replaceChildren();$("journal-status").textContent=error.message;}
}
$("refresh").addEventListener("click",()=>{loadJournal();loadEvents();});
$("metrics-form").addEventListener("submit",async event=>{
    event.preventDefault();$("metrics-status").textContent="Evaluando…";$("metrics-values").replaceChildren();
    const params=new URLSearchParams({sport:$("metrics-sport").value,model_version:$("metrics-version").value.trim()});
    try{
        const result=await api("/metrics?"+params);
        const states=result.states,metrics=result.metrics;
        $("metrics-status").textContent=(metrics?(metrics.status==="insufficient_sample"?"Muestra insuficiente.":"Evaluación descriptiva."):"Sin resultados liquidados verificables.")+" No certificada. "+states.pending+" pendientes, "+states.ready_to_settle+" por liquidar, "+states.review_required+" en revisión.";
        if(metrics){
            for(const [label,value] of [["Muestra",metrics.samples],["Brier modelo",metrics.model_brier],["Brier mercado",metrics.market_brier],["Log loss modelo",metrics.model_log_loss],["Log loss mercado",metrics.market_log_loss]]){
                const card=document.createElement("div"),name=document.createElement("span"),val=document.createElement("strong");
                card.className="metric";name.textContent=label;val.textContent=num(value);card.append(name,val);$("metrics-values").append(card);
            }
        }
    }catch(error){$("metrics-status").textContent=error.message;}
});
loadEvents();loadJournal();

