"use strict";
const el=id=>document.getElementById(id);
const int=new Intl.NumberFormat("es-CO",{maximumFractionDigits:0});
const decimal=new Intl.NumberFormat("es-CO",{minimumFractionDigits:3,maximumFractionDigits:3});
const percent=new Intl.NumberFormat("es-CO",{style:"percent",maximumFractionDigits:1});
const relativePercent=new Intl.NumberFormat("es-CO",{style:"percent",maximumFractionDigits:2,signDisplay:"exceptZero"});
const points=new Intl.NumberFormat("es-CO",{minimumFractionDigits:1,maximumFractionDigits:1});
const names={epl:"Premier League",laliga:"La Liga",bundesliga:"Bundesliga",championship:"Championship",eredivisie:"Eredivisie",primeira:"Primeira Liga","serie-a":"Serie A","ligue-1":"Ligue 1",nba:"NBA regular","nba-playoffs":"NBA playoffs",nfl:"NFL",mlb:"MLB"};
const sources={"openfootball-json":"OpenFootball","wiki-nba":"Wikipedia","nflverse":"nflverse","retrosheet":"Retrosheet"};
let data=null;
function append(parent,tag,value,cls){
    const node=document.createElement(tag);
    if(value!==null && value!==undefined)node.textContent=value;
    if(cls)node.className=cls;
    parent.append(node);
    return node;
}
function bar(card,label,value,baseline){
    if(!Number.isFinite(value))return;
    const line=append(card,"div",null,"score-title");
    append(line,"span",label);append(line,"strong",decimal.format(value),"nums");
    const track=append(card,"div",null,"track");
    const fill=append(track,"div",null,baseline?"fill base":"fill");
    fill.style.width=(Math.min(1,Math.max(0,value))*100)+"%";
}
function stat(parent,label,value){
    const d=append(parent,"div");
    append(d,"span",label);
    append(d,"strong",value);
}
function pointGap(value,signed=false){
    if(!Number.isFinite(value))return "—";
    const v=Math.abs(value)<.0005?0:value;
    return (signed&&v>0?"+":"")+points.format(v*100)+" pp";
}
function renderScope(x){
    const card=append(el("scopes"),"article",null,"scope");
    const head=append(card,"div",null,"scope-title");
    append(head,"h3",names[x.competition]||x.competition);
    append(head,"span",x.status==="evaluated"?"Evaluado":"Muestra insuficiente",
        "label"+(x.status==="evaluated"?"":" warning"));
    append(card,"p",(sources[x.source]||x.source)+" · "+int.format(x.games)+" finales","meta");
    append(card,"p",x.last_day?"Último marcador: "+x.last_day+
        (Number.isInteger(x.coverage_age_days)?" · hace "+int.format(x.coverage_age_days)+" días":""):"Último marcador no verificable","meta");
    const m=x.metrics;
    if(m){
        bar(card,"Brier · modelo",m.brier,false);bar(card,"Brier · referencia",m.baseline_brier,true);
        const scores=append(card,"div",null,"detail");
        stat(scores,"Log loss · modelo",decimal.format(m.log_loss));stat(scores,"Log loss · referencia",decimal.format(m.baseline_log_loss));
        stat(scores,"Mejora Brier relativa",Number.isFinite(m.brier_skill)?relativePercent.format(m.brier_skill):"—");
        const lowerBrier=m.brier<m.baseline_brier,lowerLog=m.log_loss<m.baseline_log_loss;
        append(card,"p",x.status!=="evaluated"?"Métricas exploratorias: muestra por debajo del mínimo.":
            lowerBrier&&lowerLog?"Menor error retrospectivo en ambas métricas":
            lowerBrier!==lowerLog?"Resultados mixtos frente a la referencia":"No supera la referencia en ambas métricas","meta");
    }else{
        append(card,"p","Todavía no hay una evaluación suficiente.","meta");
    }
    const d=append(card,"div",null,"detail");
    stat(d,"Ajuste",int.format(x.training_samples));stat(d,"Validación",int.format(x.validation_samples));
    stat(d,"Desde",x.validation_from||"—");stat(d,"Exactitud",m?percent.format(m.accuracy):"—");
    if(m && Array.isArray(m.calibration)){
        const details=append(card,"details");append(details,"summary","Calibración de probabilidades");
        const summary=append(details,"div",null,"detail");
        stat(summary,"Error de calibración medio",pointGap(m.calibration_error));
        stat(summary,"Sesgo medio (predicción − resultado)",pointGap(m.calibration_bias,true));
        append(details,"p","Diferencias en puntos porcentuales (pp), ponderadas por la muestra. El sesgo positivo indica sobreestimación; el negativo, subestimación. Los intervalos vacíos no cuentan como acertados.","meta");
        const wrap=append(details,"div",null,"table-wrap");
        const table=append(wrap,"table");const head=append(append(table,"thead"),"tr");
        for(const t of ["Intervalo","N","Prob. media","Frecuencia","Brecha"])append(head,"th",t);
        const body=append(table,"tbody");
        for(let i=0;i<5;i++){
            const b=m.calibration.find(bucket=>Math.round(bucket.low*5)===i);
            const row=append(body,"tr");
            append(row,"td",percent.format(i/5)+"–"+percent.format((i+1)/5));
            append(row,"td",int.format(b?b.n:0));
            for(const key of ["prediction","frequency"]){
                const cell=append(row,"td",b?percent.format(b[key]):"—");
                if(b){
                    const track=append(cell,"div",null,"calibration-track");
                    track.setAttribute("aria-hidden","true");
                    const fill=append(track,"div",null,key==="prediction"?"fill":"fill base");
                    fill.style.width=(100*b[key])+"%";
                }
            }
            append(row,"td",b?pointGap(b.gap,true):"—");
        }
        append(details,"p","Intervalos con límite superior excluido salvo 100%. Las barras usan una escala común de 0 a 100%; los rangos con pocas observaciones son inestables. La calibración retrospectiva no garantiza resultados futuros.","meta");
    }
}
function filter(){
    if(!data)return;
    el("scopes").replaceChildren();
    const rows=data.scopes.filter(x=>el("sport").value==="all"||x.sport===el("sport").value);
    if(!rows.length)append(el("scopes"),"p","No hay modelos para este deporte.");
    for(const x of rows)renderScope(x);
}
el("sport").addEventListener("change",filter);
async function load(){
    el("status").textContent="Consultando el último entrenamiento persistido…";
    el("retry").hidden=true;el("content").hidden=true;
    try{
        const r=await fetch("/signals/training/status",{credentials:"same-origin",cache:"no-store"});
        if(!r.ok)throw new Error("No se pudo consultar el entrenamiento persistido.");
        const x=await r.json();
        if(x.status==="pending"){el("status").textContent="Primer entrenamiento pendiente.";return;}
        if(!Array.isArray(x.scopes)||!Number.isFinite(x.games))throw new Error("Informe de entrenamiento inválido.");
        data=x;
        const evaluated=x.scopes.filter(s=>s.status==="evaluated").length;
        el("version").textContent=x.version+" · Fútbol: "+x.window_start+" – "+x.window_end+" · NBA/NFL: "+x.nba_window_start+" – "+x.window_end+" · MLB: "+(x.seasonal_windows?.mlb||"—")+" – "+x.window_end;
        el("games").textContent=int.format(x.games);el("train").textContent=int.format(x.training_samples);
        el("test").textContent=int.format(x.validation_samples);el("evaluated").textContent=evaluated+" / "+x.scopes.length;
        el("method").textContent=x.method;el("target").textContent="Objetivo: "+x.target;
        el("warning").textContent=x.warning;
        el("status").textContent="Último entrenamiento: "+new Intl.DateTimeFormat("es-CO",{timeZone:"America/Bogota",dateStyle:"medium",timeStyle:"short"}).format(new Date(x.trained_at))+" (Colombia)"
            +(x.report_age_warning?" · Informe no renovado en las últimas 48 h.":"");
        el("content").hidden=false;filter();
    }catch(e){el("status").textContent=e.message||"No disponible.";el("retry").hidden=false;}
}
el("retry").addEventListener("click",load);load();


async function loadNbaAudit(){
    el("audit-status").textContent="Comprobando capturas y finales NBA…";
    el("audit-content").hidden=true;el("audit-retry").hidden=true;
    try{
        const r=await fetch("/signals/training/nba-market-audit",{credentials:"same-origin",cache:"no-store"});
        if(!r.ok)throw new Error("Auditoría NBA temporalmente no disponible.");
        const a=await r.json(),c=a.counts;
        if(a.status==="pending"){
            el("audit-status").textContent="No hay un informe agregado vigente. Se ocultaron las métricas hasta verificar una nueva lectura.";
            el("audit-retry").hidden=false;
            return;
        }
        if(a.status==="limited"){
            el("audit-status").textContent="La ventana supera el límite de evaluación. No se muestran resultados parciales.";
            return;
        }
        if(!c||!Number.isFinite(c.matched))throw new Error("Auditoría NBA inválida.");
        el("audit-count").textContent=int.format(c.matched);
        el("audit-shift").textContent=int.format(c.exact_start)+" / "+int.format(c.minor_shift);
        el("audit-missing").textContent=int.format(c.no_pregame+c.no_final);
        el("audit-conflicts").textContent=int.format(c.identity_conflicts+c.result_conflicts+c.temporal_conflicts+c.invalid_events);
        el("audit-metrics").hidden=!a.metrics;
        if(a.metrics){
            el("audit-brier").textContent=decimal.format(a.metrics.brier);
            el("audit-loss").textContent=decimal.format(a.metrics.log_loss);
        }
        el("audit-status").textContent=a.status==="evaluated"?"Referencia evaluada; no es una validación de Golden Bot.":"Muestra insuficiente: "+int.format(c.matched)+" / "+int.format(a.min_evaluation_samples)+" partidos.";
        if(a.source_mode==="owner_aggregate_cache"){
            const stamp=new Date(a.as_of);
            if(Number.isFinite(stamp.getTime())){
                el("audit-status").textContent+=" Informe agregado verificado: "+new Intl.DateTimeFormat("es-CO",{timeZone:"America/Bogota",dateStyle:"medium",timeStyle:"short"}).format(stamp)+" (Colombia).";
            }
        }
        el("audit-content").hidden=false;
    }catch(e){el("audit-status").textContent=e.message||"Auditoría NBA no disponible.";el("audit-retry").hidden=false;}
}
el("audit-retry").addEventListener("click",loadNbaAudit);loadNbaAudit();
