"""Exercise the exact browser model with deterministic, synthetic fixtures."""
from pathlib import Path
import shutil
import subprocess
import unittest


class NbaSimulationTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js required")
    def test_temporal_guards(self):
        script = (Path(__file__).resolve().parents[1] / "public/matchday.js").read_text()
        model = script[script.index("function nbaSimulation("):script.index("function nbaSimulationPanel(")]
        subprocess.run(["node", "-e", model + """
const assert=require("node:assert/strict");
const day=i=>new Date(Date.UTC(2026,9,i+1)).toISOString().slice(0,10);
const games=[];
for(let i=0;i<60;i++){
  for(let j=0;j<10;j++){
    const h="T"+(2*j),a="T"+(2*j+1);
    games.push({h,a,day:day(i),hg:115,ag:101});
  }
}
const run=(rows,date=day(60))=>nbaSimulation(rows,["T0","T1"],date);
const result=run(games);
assert.equal(result.runs,50000);
assert.equal(result.home+result.away,50000);
assert.equal(result.home,50000);
assert.equal(result.brier,0);
assert.equal(result.lastTest,day(59));
assert.equal(result.n,500);
const varied=run(games.map((g,i)=>({...g,hg:i%3===0?95:115})));
assert.ok(varied.home>0&&varied.away>0);
assert.ok(varied.brier>0&&varied.brier<1);
assert.deepEqual(run(games.slice().reverse()),result);
const later=[60,61].map(i=>({day:day(i),h:"T0",a:"T1",hg:80,ag:150}));
assert.deepEqual(run([...games,...later]),result);
assert.equal(run(games,day(71)),null);
assert.equal(run(games.slice(0,150)),null);
assert.equal(run(games.filter(g=>g.h!=="T0")),null);
assert.equal(run([...games,...games]),null);
assert.equal(run(games.map(g=>({...g,hg:g.ag}))),null);
"""], check=True, timeout=10)
