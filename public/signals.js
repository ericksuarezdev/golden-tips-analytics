"use strict";
const byId = id => document.getElementById(id);
const input = byId("history"), button = byId("evaluate"), status = byId("status");
const results = byId("results");
const limit = 2 * 1024 * 1024;
let busy = false;
const number = value => new Intl.NumberFormat("es-CO", {maximumFractionDigits: 4}).format(value);
const percent = value => new Intl.NumberFormat("es-CO", {style:"percent", maximumFractionDigits:1}).format(value);
function selected(){
    const file = input.files[0];
    results.hidden = true;
    button.disabled = busy || !file || file.size > limit || !file.size;
    status.textContent = !file ? "Selecciona tu archivo." : file.size > limit ? "El archivo supera 2 MiB." : !file.size ? "El archivo está vacío." : "Archivo listo para evaluar.";
}
input.addEventListener("change", selected);
function render(data) {
    byId("qualification").textContent = data.status === "insufficient_sample" ?
        "Muestra insuficiente (" + data.samples + " de " + data.minimum_reporting_sample + " registros mínimos). No certificada." :
        "Evaluación descriptiva completada. No certificada.";
    byId("context").textContent = [data.sport,data.market,data.model_version].join(" · ") +
        " | Fuentes declaradas: " + data.sources.join(", ");
    const metrics = byId("metrics");
    metrics.replaceChildren();
    for (const [label,value] of [
        ["Registros",number(data.samples)],["Brier modelo",number(data.model_brier)],
        ["Brier mercado", number(data.market_brier)],["Log loss modelo",number(data.model_log_loss)],
        ["Log loss mercado",number(data.market_log_loss)],["Diferencia Brier",number(data.brier_improvement_vs_market)]
    ]) {
        const card=document.createElement("div"), title=document.createElement("span"), num=document.createElement("strong");
        card.className="metric";title.textContent=label;num.textContent=value;card.append(title,num);metrics.append(card);
    }
    const table=byId("calibration");table.replaceChildren();
    for(const row of data.calibration){
        const tr=document.createElement("tr");
        for(const value of [percent(row.lower)+" – "+percent(row.upper),number(row.n),percent(row.mean_probability),percent(row.observed_frequency)]){
            const td=document.createElement("td");td.textContent=value;tr.append(td);
        }
        table.append(tr);
    }
    byId("warning").textContent=data.warning;
    results.hidden=false;
}
button.addEventListener("click", async () => {
    const file=input.files[0];
    if(busy || !file || file.size>limit || !file.size)return;
    busy=true;button.disabled=true;input.disabled=true;results.hidden=true;status.textContent="Evaluando historial…";
    try{
        const response=await fetch("/api/analytics/signals/evaluate-history",{
            method:"POST",headers:{"Content-Type":"application/json"},body:file,credentials:"same-origin",cache:"no-store"
        });
        if(response.status===401 || response.status===429)throw new Error("Acceso no disponible. Comprueba tu sesión o inténtalo más tarde.");
        const data=await response.json();
        if(!response.ok)throw new Error(data.error || "No fue posible evaluar.");
        render(data);status.textContent="Evaluación completada.";
    }catch(error){status.textContent=error.message || "No fue posible evaluar el archivo."; }
    finally{busy=false;button.disabled=false;input.disabled=false;}
});
