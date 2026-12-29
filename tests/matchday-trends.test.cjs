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
async function setup(league,transform=rows=>rows){
  const box=new El(),vote=new El(),undo=new El(),callbacks=[];
  const teamNodes=[{textContent:'Uno'},{textContent:'Dos'}];
  const game={dataset:{day:'20/12/2026',kickoff:'2026-12-20T18:00:00Z'},querySelectorAll:q=>q==='.fixture span'?teamNodes:[]};
  const card={dataset:{league},open:true,closest:()=>game,
    querySelectorAll:q=>q==='.fixture span'?teamNodes:[],
    querySelector:q=>q==='.vote'?vote:q==='.undoPick'?undo:box,
    addEventListener:(k,f)=>{if(k==='toggle')callbacks.push(f)}};
  card.toggle=()=>callbacks.forEach(f=>f());
  const rows=Array.from({length:12},(_,i)=>({day:'2026-12-'+String(i+1).padStart(2,'0'),
    home:i%2?'Dos':'Uno',away:i%2?'Uno':'Dos',hg:2,ag:1,status:'finished'}));
  rows.push(rows[0],{...rows[0],day:'2026-12-20'},{...rows[0],day:'2026-12-21'},
    {...rows[0],day:'2026-12-18',status:'scheduled'});
  const matches=transform(rows);
  const document={querySelector:()=>null,querySelectorAll:q=>q==='.gameCard[data-league]'?[card]:[],createElement:()=>new El()};
  const requests=[];
  const fetch=async path=>{requests.push(path);return {ok:true,json:async()=>path.endsWith('seasons')?
    {nba_window:{start:'2024-07-01',seasons:['2026-27','2025-26','2024-25']},
     seasons:(league==='nba'?['2026-27','2025-26','2023-24']:['2026','2025']).map(season=>({competition_id:league,season}))}:
    {matches:path.endsWith('2026')||path.endsWith('2026-27')?matches:[{...rows[0],day:'2025-12-01'},{...rows[0],day:'2024-06-30'}].filter(m=>league==='nba'||m.day==='2025-12-01')}}};
  vm.runInNewContext(code,{window:{},document,fetch,AbortController,setTimeout,clearTimeout,URLSearchParams});
  card.toggle();
  await new Promise(resolve=>setImmediate(resolve));
  const panel=box.all().find(e=>e.className==='trends');
  panel.requests=requests;
  panel.power=box.all().find(e=>e.className==='powerPanel');
  return panel;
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
  const panel=await setup('nba'),texts=panel.all().map(e=>e.textContent);
  assert.ok(!panel.requests.some(x=>x.includes('2023-24')));
  assert.ok(panel.requests.some(x=>x.includes('2026-27')));
  panel.all().find(e=>e.textContent==='20').onclick();
  assert.ok(panel.all().some(e=>e.textContent==='13 PJ · 12/12/2026'));
  assert.ok(texts.includes('Puntos a favor'));
  assert.ok(!texts.includes('Ambos marcaron'));
});

test('Golden Power excluye resultados futuros, programados y duplicados, y usa Elo cronológico',async()=>{
  const panel=await setup('football',rows=>rows.map(m=>({...m,home:'Uno',away:'Dos'})));
  const cards=panel.power.all().find(e=>e.className==='powerCards');
  assert.ok(cards);
  const [home,away]=cards.children.map(c=>Number(c.children[0].textContent));
  assert.ok(home>1500&&away<1500);
  assert.equal(home+away,3000);
  assert.equal(cards.children[0].children[1].textContent,'13 PJ · 12/12/2026');
  assert.ok(panel.power.all().some(e=>e.textContent==='Ver valores y método'));
  assert.ok(panel.power.all().some(e=>e.textContent.includes('No es una probabilidad')));
  const reversed=await setup('football',rows=>rows.map(m=>({...m,home:'Uno',away:'Dos'})).reverse());
  assert.deepEqual(reversed.power.all().map(e=>e.textContent),panel.power.all().map(e=>e.textContent));
});
test('Golden Power omite fuerza con muestra insuficiente',async()=>{
  const panel=await setup('football',rows=>rows.slice(0,2));
  assert.ok(panel.power.all().some(e=>e.textContent?.includes('Fuerza no disponible')));
  assert.ok(!panel.power.all().some(e=>e.className==='powerCards'));
});

test('Golden Power usa fuerza al comienzo del día para partidos con rivales diferentes',async()=>{
  const panel=await setup('football',rows=>[
    ...rows.slice(0,12).map(m=>({...m,home:'Uno',away:'Dos',hg:1,ag:1})),
    {...rows[0],day:'2026-12-14',home:'Uno',away:'Dos',hg:2,ag:1},
    {...rows[0],day:'2026-12-14',home:'Uno',away:'Tres',hg:2,ag:1},
  ]);
  const cards=panel.power.all().find(e=>e.className==='powerCards');
  // Twelve ties at 1500 except one older win; calculate the expected daily update independently.
  let a=1510,b=1490;
  for(let i=0;i<12;i++){
    const change=20*(0.5-1/(1+10**((b-a)/400)));
    a+=change;b-=change;
  }
  const x=20*(1-1/(1+10**((b-a)/400)));
  const y=20*(1-1/(1+10**((1500-a)/400)));
  assert.equal(Number(cards.children[0].children[0].textContent),Math.round(a+x+y));
  assert.equal(Number(cards.children[1].children[0].textContent),Math.round(b-x));
});
test('Golden Power NBA respeta la ventana activa y no publica ratings antiguos',async()=>{
  const panel=await setup('nba',rows=>rows.map(m=>({...m,day:m.day.replace('2026-12','2026-09')})));
  assert.ok(panel.power.all().some(e=>e.textContent?.includes('Fuerza no disponible')));
  assert.ok(!panel.power.all().some(e=>e.className==='powerCards'));
});
