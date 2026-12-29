// node --test tests/nba-profile.test.cjs
const test=require('node:test');
const assert=require('node:assert/strict');
class Element {
  constructor(tag){this.tag=tag;this.children=[]}
  append(child){this.children.push(child)}
  replaceChildren(){this.children=[]}
  add(child){this.append(child)}
  showModal(){this.open=true}
  setAttribute(k,v){this[k]=v}
  querySelector(){return null}
  getContext(){return new Proxy({createRadialGradient:()=>({addColorStop(){}})},{get:(t,k)=>t[k]||(()=>{})})}
  nodes(){return [this,...this.children.flatMap(c=>c.nodes())]}
}
global.window={};
global.Option=Element;
global.document={body:new Element('body'),createElement:t=>new Element(t),addEventListener(){}};
const requests=[];
global.fetch=async path=>{requests.push(path);return {ok:true,json:async()=>path.endsWith('seasons')?
  {nba_window:{start:'2024-07-01',seasons:['2026-27','2025-26','2024-25']},
   seasons:['2024-25','2023-24','2022-23'].map(season=>({competition_id:'nba',season}))}:{players:[['A','Team',15,4,3,1,1,30,60]]}}};
require('../public/nba-profile.js');
test('Líderes, carrera, validación, tiros y filtros',async()=>{
 const panel=window.goldenLeaders(document.body,[{year:'2025-26',rows:[['A','Team',20,5,4,1,2,34,60]]}],['Team','Other'],x=>x);
 panel.nodes().find(n=>n.tag==='button').onclick();
 const modal=document.body.children.at(-1);
 const get=t=>modal.nodes().find(n=>n.textContent===t);
 const click=t=>get(t).onclick();
 click('Carrera');
 await new Promise(resolve=>setImmediate(resolve));
 assert.ok(get('2024-25 · Team'));
 assert.ok(!get('2023-24 · Team'));
 assert.ok(!requests.some(p=>p.includes('2023-24')||p.includes('2022-23')));
 click('Partidos');
 const input=modal.nodes().find(n=>n.tag==='input');
 const sample=JSON.parse(modal.nodes().find(n=>n.tag==='code').textContent);
 const send=async data=>{input.files=[{size:200,text:async()=>JSON.stringify(data)}];await input.onchange()};
 await send([{...sample[0],shots:[[55,2,1,2]]}]);
 assert.ok(modal.nodes().some(n=>n.textContent?.startsWith('Archivo inválido')));
 await send(sample);
 modal.nodes().find(n=>n.tag==='button'&&n.className==='gpLine').onclick();
 for(const t of ['Calor','Zonas','Intentos']){
   click(t);
   assert.ok(modal.nodes().find(n=>n.tag==='canvas')['aria-label'].includes('2 tiros, 1 aciertos'));
 }
 const filter=modal.nodes().find(n=>n['aria-label']==='Resultado');
 filter.value='Fallos';filter.onchange();
 assert.ok(modal.nodes().find(n=>n.tag==='canvas')['aria-label'].includes('0 aciertos'));
 click('Temporada');
 assert.ok(get('1/2 · 50%'));
 click('Carrera');click('2024-25 · Team');
 assert.ok(get('15'));assert.ok(!get('1/2 · 50%'));
});
