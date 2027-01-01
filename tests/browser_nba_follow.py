"""Run from repository root with Playwright, Chromium and Jinja installed."""
import os
from playwright.sync_api import sync_playwright
from jinja2 import Environment
from pathlib import Path
tpl=Environment(autoescape=True).from_string(Path('public/matchday.html').read_text())
game=dict(home="Local",away="Visitante",when="01/01/2027 · 20:00",start="2027-01-02T01:00:00Z",player_preview=[dict(team="Local",total=1,players=[dict(name="Jugador A",entity="a",count=4,minutes=27)])])
def render(private=True,league='nba',games=[]):
 return tpl.render(league=league,leagues={league:['NBA']},golden_home='/signals/home/' if private else '/',upcoming=games,finals=[])
assert 'id="nbaFollow"' not in render(False) and 'id="nbaFollow"' not in render(league='epl')
with sync_playwright() as p:
 b=p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'))
 page=b.new_page(viewport=dict(width=360,height=800)); errors=[]
 page.on("pageerror",lambda e: errors.append(str(e)))
 page.route('**/*',lambda r:r.fulfill(body=Path("public/matchday.js").read_text(),content_type='text/javascript') if 'matchday.js' in r.request.url else r.fulfill(body=render(games=[game] if 'game' in r.request.url else []),content_type='text/html') if r.request.resource_type=='document' else r.abort())
 page.set_default_timeout(2500)
 page.goto('http://test/game')
 calls=[]
 def respond(route):
  calls.append(route.request.post_data_json)
  route.fulfill(json=dict(games=[dict(teams=["AAA","BBB"],scores=[0,7],period=2,clock="5:30",stamp="2027-01-01T01:00:00Z",captured="2027-01-01T01:00:00Z",players=[dict(team="AAA",name="Test",pts=0,reb=None,field=[0,2])])]))
 page.route("**/signals/nba/live",respond)
 assert not calls
 page.click("#liveRefresh")
 page.wait_for_selector("#liveGames td")
 assert calls==[{}]
 assert page.locator("#liveGames td").all_text_contents()[1:3]==["0","—"]
 assert page.evaluate("document.querySelector('#nbaLive').scrollWidth<=document.querySelector('#nbaLive').clientWidth")
 assert "Campo 0/2" in page.text_content("#liveGames")
 page.clock.install()
 page.click("#liveBurst")
 page.click("#liveBurst")
 page.clock.fast_forward(31000)
 assert len(calls)==1
 page.click("#liveBurst")
 for _ in range(2):
  page.clock.fast_forward(31000)
  page.wait_for_selector("#liveBurst",state="visible")
 page.clock.fast_forward(31000)
 assert len(calls)==3
 page.evaluate("document.querySelector('.followPick').click()")
 def f(k,v):page.fill('#follow'+k,str(v))
 def result():return page.inner_text('#followResult')
 assert '27' in page.inner_text('#followBase')
 f('Min',12);f('Total',30);f('Stat0',10)
 assert '25 al cierre' in result() and 'Faltan 10' in result(),result()
 f('Stat3',4);assert 'superan' in result()
 f('Stat3',2);page.select_option('#followMetric','4');assert 'Completa' in result()
 f('Stat1',0);f('Stat2',5);assert 'Faltan 5' in result()
 page.click('#followSave');page.goto('http://test/empty');page.click('#nbaFollow summary')
 assert 'Faltan 5' in result(),result()
 page.select_option("#followQuarter","4");f("Clock","02:00");assert "limitada" in result() and "17,5 al cierre" in result(),result()
 f("Clock","12:01");assert "Indica cuarto" in result()
 f("Clock","0:00");assert "al cierre" not in result()
 f("Clock","2:00")
 f('Fouls',6);assert 'detenida' in result() and 'al cierre' not in result()
 assert page.evaluate("document.querySelector('#nbaFollow').scrollWidth<=document.querySelector('#nbaFollow').clientWidth")
 assert not errors,errors
 print("Mobile OK")
