const test=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const code=fs.readFileSync(require.resolve('../public/matchday.js'),'utf8');
class El{
  constructor(){this.children=[];this.style={}}
  append(c){this.children.push(c)}
  prepend(c){this.children.unshift(c)}
  setAttribute(k,v){this[k]=v}
  replaceChildren(){this.children=[]}
  all(){return [this,...this.children.flatMap(c=>c.all())]}
}
async function setup(league){
  const box=new El();
  const card={dataset:{league},open:true,closest:()=>({dataset:{day:'20/12/2026'}}),
    querySelectorAll:q=>q==='.fixture span'?[{textContent:'Uno'},{textContent:'Dos'}]:[],
    querySelector:()=>box,addEventListener:(k,f)=>card.toggle=f};
  const rows=Array.from({length:12},(_,i)=>({day:'2026-12-'+String(i+1).padStart(2,'0'),
    home:i%2?'Dos':'Uno',away:i%2?'Uno':'Dos',hg:2,ag:1,status:'finished'}));
  rows.push(rows[0],{...rows[0],day:'2026-12-20'},{...rows[0],day:'2026-12-21'},
    {...rows[0],day:'2026-12-18',status:'scheduled'});
  const document={querySelector:()=>null,querySelectorAll:()=>[card],createElement:()=>new El()};
  const fetch=async path=>({ok:true,json:async()=>path.endsWith('seasons')?
    {seasons:['2026','2025'].map(season=>({competition_id:league,season}))}:
    {matches:path.endsWith('2026')?rows:[{...rows[0],day:'2025-12-01'}]}});
  vm.runInNewContext(code,{window:{},document,fetch,AbortController,setTimeout,clearTimeout,URLSearchParams});
  card.toggle();
  await new Promise(resolve=>setImmediate(resolve));
  return box.all().find(e=>e.className==='trends');
}
test('Forma, sede, fechas, duplicados y temporada',async()=>{
  const panel=await setup('football');
  const find=t=>panel.all().find(e=>e.textContent===t);
  const first=()=>panel.all().find(e=>e.className==='vsRow').children[0].textContent;
  assert.equal(first(),'40 %');
  assert.ok(find('Ambos marcaron'));
  for(const [label,n] of [['10',10],['20',13],['Temporada',12],['H2H',10]]){
    find(label).onclick();
    assert.ok(find(n+' PJ · 12/12/2026'));
  }
  const check=panel.all().find(e=>e.type==='checkbox');
  check.checked=true;check.onchange();
  assert.equal(first(),'100 %');
  assert.ok(find('7 PJ · 11/12/2026'));
});
test('NBA usa puntos y omite goles',async()=>{
  const texts=(await setup('nba')).all().map(e=>e.textContent);
  assert.ok(texts.includes('Puntos a favor'));
  assert.ok(!texts.includes('Ambos marcaron'));
});
