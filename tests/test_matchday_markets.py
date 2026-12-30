"""Regression checks for descriptive team-line calculations, independent of UI."""
from pathlib import Path
import subprocess
import unittest


class TeamMarketTests(unittest.TestCase):
    def test_windows_and_market_outcomes(self):
        script = (Path(__file__).resolve().parents[1] / "public" / "matchday.js").read_text()
        helpers = script[script.index("  function fixtureSeason"):script.index("  function teamMarkets")]
        assertion = r"""
const assert=require("node:assert/strict");
const row=(day,h,a,hg,ag,year="2026-27")=>({day,h,a,home:h,away:a,hg,ag,year});
const games=[
 row("2026-12-29","local","away",2,1),
 row("2026-12-25","rival","local",0,0),
 row("2026-12-28","other","away",4,0),
 row("2026-12-27","local","other",1,3),
 row("2026-12-30","local","away",10,10),
 row("2026-06-25","local","away",1,0,"2025-26"),
 row("2025-12-26","away","local",2,0,"2025-26")
];
assert.equal(fixtureSeason("2026-06-30"),"2025-26");
assert.equal(fixtureSeason("2026-07-01"),"2026-27");
const season=teamHistory(games,["local","away"],"season",false,"2026-12-30");
assert.deepEqual(season[0].map(m=>m.day),["2026-12-29","2026-12-27","2026-12-25"]);
assert.deepEqual(season[1].map(m=>m.day),["2026-12-29","2026-12-28"]);
assert.equal(teamHistory(games,["local","away"],"h2h",false,"2026-12-30")[0].length,3);
assert.equal(teamHistory(games,["local","away"],"h2h",true,"2026-12-30")[0].length,2);
assert.equal(teamHistory(games.filter(m=>m.year==="2025-26"),["local","away"],"season",false,"2026-12-30")[0].length,0);
const a=marketHistory(season[0],"local","total",3,"over");
assert.deepEqual([a.n,a.hit,a.push,a.miss,a.streak,a.streakType],[3,1,1,1,1,"push"]);
assert.equal(a.median,3);assert.equal(a.min,0);assert.equal(a.max,4);
assert.equal(a.mean,7/3);
const b=marketHistory(season[0],"local","for",1,"under");
assert.deepEqual(b.rows.map(m=>m.value),[2,1,0]);
assert.deepEqual([b.hit,b.push,b.miss],[1,1,1]);
const c=marketHistory(season[0],"local","margin",0,"over");
assert.deepEqual(c.rows.map(m=>m.value),[1,-2,0]);
assert.deepEqual([c.hit,c.push,c.miss],[1,1,1]);
const nba=[row("2026-12-29","local","away",115,105),row("2026-12-27","away","local",112,111)];
assert.deepEqual(marketHistory(nba,"local","total",220,"over").rows.map(r=>r.status),["push","hit"]);
assert.deepEqual(marketHistory(nba,"local","against",110,"under").rows.map(r=>r.value),[105,112]);
const repeated=marketHistory([row("2026-12-29","local","away",0,0),row("2026-12-25","local","rival",0,1)],"local","for",0.5,"under");
assert.deepEqual([repeated.hit,repeated.streak,repeated.streakType,repeated.mean,repeated.sd],[2,2,"hit",0,0]);
const empty=marketHistory([],"local","for",1,"over");
assert.equal(empty.n,0);assert.equal(empty.mean,null);
assert.equal(marketHistory(season[0],"local","for",NaN,"over"),null);
assert.equal(marketHistory([row("2026-12-29","local","away",null,0)],"local","for",1,"over").n,0);
assert.equal(marketMetrics(true)[0].initial,220.5);
assert.equal(marketMetrics(false)[0].initial,2.5);
"""
        subprocess.run(["node", "-e", helpers + "\n" + assertion], check=True)


if __name__ == "__main__":
    unittest.main()
