"""Chromium coverage for private Golden Trends with synthetic fixtures only."""
import os
import sys
from datetime import datetime,timedelta,timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
from wsgiref.simple_server import make_server
from playwright.sync_api import sync_playwright,expect
import json

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from app.db import db_session
sys.path.insert(0,str(ROOT/"tests"))
from test_profile_context import make_fixture

PASSWORD="synthetic-trends-test-only"

def main():
    with TemporaryDirectory() as tmp:
        target=str(Path(tmp)/"trends.db")
        now=datetime.now(timezone.utc)
        games=[]
        for i in range(12):
            players=[{"name":"Player "+str(j),"team":"Alpha","team_key":"a","pts":20,"reb":5,"ast":4,"minutes":32,"fgm":7,"fga":14,"tpm":2,"tpa":5,"ftm":4,"fta":5} for j in range(5)]
            players += [{"name":"Unique Beta Player" if j==4 else "Player "+str(j),"team":"Beta","team_key":"b","pts":18,"reb":6 if j==4 else 4,"ast":3,"minutes":30} for j in range(5)]
            home=25 if i%2==0 else 29
            games.append({"id":str(i),"home":"Alpha","away":"Beta","home_key":"a","away_key":"b",
                          "start":(now-timedelta(days=i+1)).isoformat(),"status":"finished","score":[100,90],
                          "box":{"players":players,"periods":[{"label":"Q1","home":home,"away":20}]}})
        tomorrow=(now.astimezone(ZoneInfo("America/Bogota"))+timedelta(days=1)).replace(hour=20,minute=0,second=0,microsecond=0)
        games.append({"id":"fixture-tomorrow","home":"Alpha","away":"Beta","home_key":"a","away_key":"b","start":tomorrow.isoformat(),"status":"upcoming"})
        with db_session(target) as db:
            db.execute("CREATE TABLE model_cache(name TEXT PRIMARY KEY,updated TEXT,data TEXT)")
            db.execute("INSERT INTO model_cache VALUES (?,?,?)",("gd-supplemental-v1-sportscore-nba-data",now.isoformat(),json.dumps({"games":games,"partial":False})))
            db.execute("""CREATE TABLE golden_reference_finals(source TEXT,competition TEXT,sport TEXT,season TEXT,
                game_date TEXT,home_team TEXT,away_team TEXT,home_score INTEGER,away_score INTEGER,home_half INTEGER,away_half INTEGER)""")
            db.execute("INSERT INTO golden_reference_finals VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                ("openfootball-json","epl","football","2026-27",(now-timedelta(days=2)).date().isoformat(),"Club A","Club B",2,1,1,0))
            db.execute("""CREATE TABLE golden_player_prop_observations(source TEXT,event_id TEXT,observed_at TEXT,start_time TEXT,
                home_team TEXT,away_team TEXT,metric TEXT,player TEXT,line REAL,payload TEXT)""")
            db.execute("INSERT INTO golden_player_prop_observations VALUES (?,?,?,?,?,?,?,?,?,?)",
                ("the-odds-api","synthetic-event",now.isoformat(),tomorrow.isoformat(),"Alpha","Beta","player_rebounds","Unique Beta Player",5.5,json.dumps({"metric":"player_rebounds","player":"Unique Beta Player","line":5.5,"oldest":(now-timedelta(minutes=12)).isoformat(),"book_count":2,"over_price":1.91,"under_price":1.95})))
            db.execute("""CREATE TABLE golden_open_games(source TEXT,external_id TEXT,sport TEXT,season INTEGER,
                game_date TEXT,home_team TEXT,away_team TEXT,home_score INTEGER,away_score INTEGER,metrics TEXT)""")
            db.execute("""CREATE TABLE golden_mlb_player_games(source TEXT,external_id TEXT,player_id TEXT,
                player_name TEXT,team TEXT,metrics TEXT,observed_at TEXT)""")
            for idx,stats in enumerate(({"b_h":2,"b_d":1,"b_t":0,"b_hr":0,"p_k":5},{"b_h":0,"b_d":0,"b_t":0,"b_hr":0})):
                day=(now.astimezone(ZoneInfo("America/Bogota"))-timedelta(days=idx+2)).date()
                db.execute("INSERT INTO golden_open_games VALUES(?,?,?,?,?,?,?,?,?,?)",
                    ("retrosheet",f"mlb{idx}","mlb",day.year,day.isoformat(),"BOS","NYA",5,3,"{}"))
                db.execute("INSERT INTO golden_mlb_player_games VALUES(?,?,?,?,?,?,?)",
                    ("retrosheet",f"mlb{idx}","mlb-player","Test MLB Player","BOS",json.dumps(stats),now.isoformat()))
        make_fixture(target,now)
        with patch.dict(os.environ,{"GOLDEN_PERSONAL_MODE":"1","APP_PASSWORD":PASSWORD,"GOLDEN_DAY_DATABASE_URL":target}):
            from signal_portal import portal
            from personal_access import protect_personal
            with patch("signal_portal.is_postgres",return_value=True):
                server=make_server("127.0.0.1",0,protect_personal(portal))
                thread=Thread(target=server.serve_forever,daemon=True);thread.start()
                try:
                    with sync_playwright() as p:
                        path=os.getenv("GOLDEN_CHROMIUM_PATH")
                        browser=p.chromium.launch(**({"executable_path":path,"args":["--no-sandbox"]} if path else {}))
                        try:
                            url=f"http://127.0.0.1:{server.server_port}/signals/trends/"
                            unauth=browser.new_context()
                            assert unauth.request.get(url).status==401
                            for suffix in ("options","catalog","series","props","board","player-profile"):
                                assert unauth.request.get(url+suffix).status==401
                            assert unauth.request.get(url.replace("trends/","portraits/bey.jpg")).status==401
                            assert unauth.request.get(url.replace("trends/","home/")).status==401
                            assert unauth.request.get(url.replace("trends/","home.js")).status==401
                            unauth.close()
                            for width in (320,390,1440):
                                context=browser.new_context(viewport={"width":width,"height":950},
                                    http_credentials={"username":"admin","password":PASSWORD})
                                page=context.new_page();errors=[]
                                page.on("pageerror",lambda error:errors.append(str(error)))
                                # Real authenticated new dashboard and deep link, using persisted synthetic data.
                                page.goto(url.replace("trends/","home/"))
                                expect(page.get_by_role("heading",name="Inicio",exact=True)).to_be_visible()
                                expect(page.locator('[data-metric="pts"]')).to_be_visible()
                                page.locator('[data-day="1"]').click()
                                expect(page.locator("#board .trend").first).to_be_visible()
                                page.locator('[data-metric="reb"]').click()
                                expect(page.locator("#line")).to_have_value("5.5")
                                expect(page.locator("#board .trend")).to_have_count(1)
                                expect(page.locator("#board .trend h3")).to_have_text("Unique Beta Player")
                                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
                                page.locator("#search").fill("Unique Beta Player")
                                first=page.locator("#board .trend").first
                                selected=first.locator("h3").inner_text()
                                assert "metric=reb" in first.get_attribute("href")
                                first.click()
                                expect(page.locator("#subject")).to_contain_text(selected)
                                expect(page.locator("#metric")).to_have_value("reb")
                                expect(page.locator("#line")).to_have_value("5.5")
                                expect(page.locator("#chart .sample")).to_have_count(5)
                                expect(page.locator("#rival-h2h")).to_be_visible()
                                expect(page.locator("#context-quotes")).to_be_visible()
                                page.locator("#context-quotes-load").click()
                                expect(page.locator("#context-quotes-result")).to_contain_text("1,91")
                                expect(page.locator("#context-quotes-result")).to_contain_text("1,95")
                                expect(page.locator("#profile-export")).to_be_enabled()
                                page.evaluate("""() => {
                                    window.goldenExportText=[];
                                    const old=CanvasRenderingContext2D.prototype.fillText;
                                    CanvasRenderingContext2D.prototype.fillText=function(t,...args){
                                        window.goldenExportText.push(String(t));return old.call(this,t,...args);
                                    };
                                }""")
                                with page.expect_download() as quote_card:
                                    page.locator("#profile-export").click()
                                assert quote_card.value.path().read_bytes().startswith(b"\x89PNG")
                                exported=page.evaluate("window.goldenExportText.join(' | ')")
                                assert "Cuotas observadas 1,91 más / 1,95 menos" in exported
                                assert "Media " in exported and "Mediana " in exported and "FGA/PJ" in exported
                                assert "Minutos y disponibilidad futuros no confirmados" in exported

                                expect(page.locator("#observed-insights")).to_contain_text("Limitaciones y riesgos")
                                page.locator("#rival-h2h").click()
                                expect(page.locator('#windows button[data-value="h2h"]')).to_have_attribute("aria-pressed","true")
                                expect(page.locator("#rival-reset")).to_be_visible()
                                page.locator("#rival-reset").click()
                                expect(page.locator('#windows button[data-value="5"]')).to_have_attribute("aria-pressed","true")
                                # Synthetic profile response exercises local attributed illustration and toggle.
                                def portrait_pilot(route):
                                    response=route.fetch()
                                    payload=response.json()
                                    payload.update(name="Cooper Flagg",portrait={"url":"/signals/portraits/cooper-flagg.jpg","author":"Hameltion","license":"CC0","license_url":"https://creativecommons.org/publicdomain/zero/1.0/","source":"https://commons.wikimedia.org/wiki/File:Duke_at_UNC,_Mar_2025,_Flagg.jpg","illustration":{"url":"/signals/portraits/art-cooper-flagg.jpg","kind":"ai-editorial"}})
                                    route.fulfill(response=response,json=payload)
                                page.route("**/player-profile?**",portrait_pilot)
                                page.goto(url+"?sport=nba&scope=nba-recent&consulta=Unique%20Beta%20Player%20L5%20puntos")
                                expect(page.locator("#profile-credit")).to_contain_text("Ilustración IA, no oficial")
                                expect(page.locator("#profile-photo img")).to_have_attribute("data-illustration","true")
                                page.locator("#profile-credit button").click()
                                expect(page.locator("#profile-credit")).to_contain_text("Foto: Hameltion")
                                page.locator("#profile-credit button").click()
                                expect(page.locator("#profile-photo img")).to_have_attribute("data-illustration","true")
                                page.unroute("**/player-profile?**",portrait_pilot)
                                page.goto(url+"?vista=player&sport=nba&scope=nba-recent&entity=missing-id&metric=pts")
                                expect(page.locator("#empty")).to_contain_text("Selecciona una entidad")
                                page.goto(url)
                                expect(page.locator("#subject")).to_have_text("Alpha")
                                expect(page.locator('#sports button[data-value="nba"]')).to_have_attribute("aria-pressed","true")
                                expect(page.locator('#sports button[data-value="football"]')).to_be_visible()
                                expect(page.locator("#scope option")).to_have_count(4)
                                expect(page.locator("#analysis")).to_be_visible()
                                expect(page.locator("#daily-board")).to_be_hidden()
                                expect(page.get_by_role("navigation",name="Vistas de análisis").locator("a")).to_have_count(4)
                                if width <= 850:
                                    expect(page.locator(".mobile-dock")).to_be_visible()
                                    assert page.locator(".mobile-dock a").count()==5
                                else:
                                    expect(page.locator(".navigation")).to_be_visible()
                                    expect(page.locator(".navigation nav a")).to_have_count(5)
                                    expect(page.locator(".mobile-dock")).to_be_hidden()
                                expect(page.locator("#chart .sample")).to_have_count(10)
                                page.locator('[data-workspace-tab="board"]').click()
                                expect(page.locator("#daily-board")).to_be_visible()
                                expect(page.locator("#analysis")).to_be_hidden()
                                expect(page.locator("#windows")).to_be_hidden()
                                expect(page.locator("#search")).to_be_hidden()
                                page.locator('#board-days button[data-value="1"]').click()
                                expect(page.locator("#board .fixture")).to_have_count(1)
                                expect(page.locator("#board .fixture>h3")).to_contain_text("Alpha — Beta")
                                page.select_option("#board-streak","5")
                                expect(page.locator("#board .trendcard")).to_have_count(0)
                                page.select_option("#board-streak","all")
                                expect(page.locator("#board .trendcard")).to_have_count(2)
                                first_card=page.locator("#board .trendcard").first
                                expect(first_card.locator(".board-market")).to_contain_text("Más de")
                                expect(first_card.locator(".board-mini-values span")).to_have_count(5)
                                expect(first_card.locator(".board-mini-plot .threshold")).to_have_count(1)
                                page.locator('[data-workspace-tab="odds"]').click()
                                expect(page.locator("#props-panel")).to_be_visible()
                                expect(page.locator("#filters")).to_be_hidden()
                                # The exact fixture query must not borrow an adjacent
                                # game's line, even if the teams coincide.
                                response=context.request.get(url+"props",params={"home":"Alpha","away":"Beta","start":tomorrow.isoformat()})
                                assert response.ok and len(response.json()["rows"])==1
                                assert response.json()["rows"][0]["line"]==5.5
                                response=context.request.get(url+"props",params={"home":"Alpha","away":"Beta","start":(tomorrow+timedelta(minutes=10)).isoformat()})
                                assert response.ok and response.json()["rows"]==[]
                                page.locator('[data-workspace-tab="intelligence"]').click()
                                expect(page.locator("#intelligence a")).to_have_count(3)
                                expect(page.locator("#props-panel")).to_be_hidden()
                                page.locator('[data-workspace-tab="explore"]').click()
                                expect(page.locator("#analysis")).to_be_visible()
                                expect(page.locator("#daily-board")).to_be_hidden()
                                page.select_option("#period","q1")
                                page.locator("#line").fill("26.5")
                                expect(page.locator("#summary .primary strong")).to_have_text("50%")
                                page.locator('#modes button[data-value="match"]').click()
                                page.select_option("#metric","ast")
                                page.locator("#line").fill("30.5")
                                expect(page.locator("#summary .primary strong")).to_have_text("100%")
                                expect(page.locator("#chart .second")).to_have_count(10)
                                page.locator('#modes button[data-value="player"]').click()
                                expect(page.locator("#subject")).to_contain_text("Player")
                                page.locator('#metric-shortcuts button[data-value="pra"]').click()
                                expect(page.locator("#metric")).to_have_value("pra")
                                expect(page.locator('#metric-shortcuts button[data-value="pra"]')).to_have_attribute("aria-pressed","true")
                                page.locator("#line").fill("28.5")
                                expect(page.locator("#summary .primary strong")).to_have_text("100%")
                                expect(page.locator("#chart .sample")).to_have_count(10)
                                expect(page.locator("#streak-strip")).to_contain_text("10 seguidos")
                                expect(page.locator("#shotmix")).to_be_visible()
                                expect(page.locator("#mix-coverage")).to_contain_text("10 de 10 partidos")
                                expect(page.locator("#mix-rows tr")).to_have_count(3)
                                expect(page.locator("#mix-rows tr").first).to_contain_text("10 pts")
                                expect(page.locator("#player-profile")).to_be_visible()
                                expect(page.locator("#profile-kpis .stat")).to_have_count(8)
                                sections=page.locator("#player-profile details")
                                expect(sections).to_have_count(2)
                                expect(page.locator("#profile-teammate")).to_be_hidden()
                                sections.first.locator("summary").click()
                                sections.last.locator("summary").click()
                                expect(page.locator("#profile-teammate")).to_be_visible()
                                page.locator("#profile-teammate").select_option(index=1)
                                expect(page.locator("#profile-cohorts")).to_contain_text("Sin jugar")
                                expect(page.locator("#profile-cohorts")).to_contain_text("PTS / 36 min")
                                expect(page.locator("#profile-bars>div")).to_have_count(10)
                                expect(page.locator("#sc-link a")).to_have_attribute("href","https://sportscore.com/")
                                page.locator("#profile-teammate2").select_option(index=1)
                                expect(page.locator("#profile-cohorts")).to_contain_text("Con ambos")
                                expect(page.locator(".profile-pair-table button")).to_have_count(9)
                                expect(page.locator('button[data-pair="pair_pp"] b')).to_have_text("10 PJ")
                                page.locator('button[data-pair="pair_pp"]').click()
                                expect(page.locator("#profile-group")).to_have_value("pair_pp")
                                expect(page.locator('button[data-pair="pair_pp"]')).to_have_attribute("aria-pressed","true")
                                expect(page.locator("#profile-bars>div")).to_have_count(10)
                                expect(page.locator("#profile-export")).to_be_enabled()
                                page.evaluate("""() => {
                                    window.goldenExportText=[];
                                    const old=CanvasRenderingContext2D.prototype.fillText;
                                    CanvasRenderingContext2D.prototype.fillText=function(t,...args){
                                        window.goldenExportText.push(String(t));return old.call(this,t,...args);
                                    };
                                }""")
                                with page.expect_download() as dl:
                                    page.locator("#profile-export").click()
                                data=dl.value.path().read_bytes()
                                assert data.startswith(b"\x89PNG\r\n\x1a\n") and len(data)>10000
                                assert dl.value.suggested_filename.endswith(".png")
                                exported=page.evaluate("window.goldenExportText.join(' | ')")
                                assert "No incluye cuota de mercado verificada" in exported
                                assert "Racha de cumplimiento" in exported and "3PA/PJ" in exported

                                expect(page.locator("#profile-events")).to_contain_text("Sin destinatarios verificados")
                                expect(page.locator("#profile-events")).to_contain_text("Tiro por partido (box score)")
                                expect(page.locator("#profile-role")).to_contain_text("Productividad por 36 minutos")
                                expect(page.locator("#profile-role .profile-scenario")).to_contain_text("PRA")
                                expect(page.locator("#profile-scenario-minutes")).to_have_value("32")
                                expect(page.locator('.profile-scenario-card[data-minutes="32"] strong')).to_have_text("29")
                                page.locator("#profile-scenario-minutes").evaluate("(e)=>{e.value='36';e.dispatchEvent(new Event('input',{bubbles:true}));}")
                                expect(page.locator('.profile-scenario-card[data-minutes="36"] strong')).to_have_text("32,63")
                                expect(page.locator(".profile-scenario-card")).to_have_count(3)
                                expect(page.locator("#profile-cohorts")).to_contain_text("3P A/I")
                                page.select_option("#profile-group","unknown")
                                expect(page.locator("#profile-event-sample")).to_contain_text("Sin registro · 0 partidos")
                                expect(page.locator("#profile-role")).to_contain_text("Sin estadísticas y minutos válidos")
                                expect(page.locator("#profile-role tbody tr")).to_have_count(0)
                                expect(page.locator(".profile-scenario-card")).to_have_count(0)
                                expect(page.locator("#profile-export")).to_be_disabled()
                                page.select_option("#profile-group","all")
                                expect(page.locator("#profile-event-sample")).to_contain_text("Toda la muestra · 10 partidos")
                                expect(page.locator("#profile-export")).to_be_enabled()
                                # Synthetic persisted DunkAPI data: verify advanced data follows
                                # the requested cohort, not the overall sample.
                                page.select_option("#scope","nba-dunk")
                                expect(page.locator("#profile-name")).to_have_text("Context Player")
                                page.select_option("#profile-teammate","peer")
                                expect(page.locator("#profile-event-sample")).to_contain_text("Con compañero · 1 partido")
                                expect(page.locator('#profile-role tr[data-metric="pts"] .profile-rate-value')).to_have_text("21,6")
                                expect(page.locator("#profile-role .profile-scenario")).to_contain_text("Puntos · 1 partido")
                                expect(page.locator("#profile-scenario-minutes")).to_have_value("30")
                                expect(page.locator('.profile-scenario-card[data-minutes="30"] strong')).to_have_text("18")
                                expect(page.locator(".profile-scenario")).to_contain_text("Muestra limitada")
                                expect(page.locator('#profile-role tr[data-metric="pts"]')).to_contain_text("Muestra limitada")
                                expect(page.locator("#profile-events")).to_contain_text("Peer Player")
                                expect(page.locator("#profile-events")).not_to_contain_text("Other Player")
                                expect(page.locator('#profile-events [data-zone="corner_3"] b')).to_have_text("2/3")
                                expect(page.locator("#profile-events")).to_contain_text("2/6 rebotes vinculados")
                                page.select_option("#profile-group","without")
                                expect(page.locator("#profile-event-sample")).to_contain_text("No jugó (confirmado) · 1 partido")
                                expect(page.locator('#profile-role tr[data-metric="pts"] .profile-rate-value')).to_have_text("21,18")
                                expect(page.locator("#profile-scenario-minutes")).to_have_value("34")
                                expect(page.locator('.profile-scenario-card[data-minutes="34"] strong')).to_have_text("20")
                                expect(page.locator("#profile-events")).to_contain_text("Other Player")
                                expect(page.locator("#profile-events")).not_to_contain_text("Peer Player")
                                expect(page.locator('#profile-events [data-zone="above_break_3"] b')).to_have_text("3/7")
                                expect(page.locator("#profile-events")).to_contain_text("3/8 rebotes vinculados")
                                page.select_option("#profile-group","unknown")
                                expect(page.locator('#profile-role tr[data-metric="tpm"]')).to_contain_text("Sin dato")
                                expect(page.locator("#profile-events")).to_contain_text("Sin destinatarios verificados")
                                expect(page.locator("#profile-events")).not_to_contain_text("Other Player")
                                page.select_option("#profile-group","all")
                                expect(page.locator("#profile-event-sample")).to_contain_text("Toda la muestra · 3 partidos")
                                expect(page.locator("#profile-events")).to_contain_text("Peer Player")
                                expect(page.locator("#profile-events")).to_contain_text("Other Player")
                                expect(page.locator("#profile-events")).to_contain_text("5/14 rebotes vinculados")
                                page.select_option("#profile-teammate2","other")
                                expect(page.locator(".profile-pair-table button")).to_have_count(9)
                                expect(page.locator('button[data-pair="pair_ap"] b')).to_have_text("1 PJ")
                                expect(page.locator('button[data-pair="pair_pu"] b')).to_have_text("1 PJ")
                                page.locator('button[data-pair="pair_ap"]').click()
                                expect(page.locator("#profile-event-sample")).to_contain_text("1.º no jugó · 2.º jugó · 1 partido")
                                expect(page.locator("#profile-events")).to_contain_text("Other Player")
                                expect(page.locator("#profile-events")).not_to_contain_text("Peer Player")
                                page.select_option("#profile-group","pair_pu")
                                expect(page.locator("#profile-events")).to_contain_text("Peer Player")
                                expect(page.locator("#profile-events")).not_to_contain_text("Other Player")
                                page.locator('button[data-pair="pair_aa"]').click()
                                expect(page.locator("#profile-export")).to_be_disabled()
                                expect(page.locator("#profile-event-sample")).to_contain_text("1.º no jugó · 2.º no jugó · 0 partidos")
                                page.select_option("#profile-teammate2","")
                                expect(page.locator(".profile-pair-table")).to_have_count(0)
                                expect(page.locator("#profile-group option")).to_have_count(4)

                                assert context.request.get(url.replace("trends/","portraits/bey.jpg")).status==200
                                assert context.request.get(url.replace("trends/","portraits/luka-doncic.jpg")).status==200
                                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), page.evaluate("""() => ({viewport:innerWidth,documentWidth:document.documentElement.scrollWidth,internal:[...document.querySelectorAll('body *')].filter(e=>e.scrollWidth>e.clientWidth+1 && e.clientWidth>0 && !e.closest('.chart-wrap,.metric-chips,.sport-strip')).map(e=>[e.tagName,e.id,e.className,e.clientWidth,e.scrollWidth]).slice(0,15),overflow:[...document.querySelectorAll('body *')].filter(e=>e.getBoundingClientRect().right>innerWidth+1 && !e.closest('.chart-wrap,.metric-chips,.sport-strip')).map(e=>[e.tagName,e.id,e.className,Math.round(e.getBoundingClientRect().right)]).slice(0,15)})""")
                                page.locator('#sports button[data-value="football"]').click()
                                expect(page.locator("#scope")).to_have_value("epl-history")
                                expect(page.locator("#subject")).to_have_text("Club A")
                                expect(page.locator("#result")).to_be_visible()
                                expect(page.locator('#sports button[data-value="football"]')).to_have_attribute("aria-pressed","true")
                                expect(page.locator("#nav-jornada")).to_have_attribute("href","/jornada/?liga=epl")
                                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), page.evaluate("""() => ({viewport:innerWidth,documentWidth:document.documentElement.scrollWidth,internal:[...document.querySelectorAll('body *')].filter(e=>e.scrollWidth>e.clientWidth+1 && e.clientWidth>0 && !e.closest('.chart-wrap,.metric-chips,.sport-strip')).map(e=>[e.tagName,e.id,e.className,e.clientWidth,e.scrollWidth]).slice(0,15),overflow:[...document.querySelectorAll('body *')].filter(e=>e.getBoundingClientRect().right>innerWidth+1 && !e.closest('.chart-wrap,.metric-chips,.sport-strip')).map(e=>[e.tagName,e.id,e.className,Math.round(e.getBoundingClientRect().right)]).slice(0,15)})""")
                                page.locator('#sports button[data-value="mlb"]').click()
                                expect(page.locator("#scope")).to_have_value("mlb-history")
                                expect(page.locator("#subject")).to_have_text("BOS")
                                page.locator('#modes button[data-value="player"]').click()
                                expect(page.locator("#subject")).to_have_text("Test MLB Player")
                                expect(page.locator("#metric")).to_have_value("b_h")
                                expect(page.locator("#summary .primary strong")).to_have_text("50%")
                                page.select_option("#metric","p_k")
                                expect(page.locator("#summary .primary strong")).to_have_text("100%")
                                expect(page.locator("#summary")).to_contain_text("1 sin dato")
                                expect(page.locator("#credit")).to_contain_text("Retrosheet")
                                expect(page.locator("#player-profile")).to_be_hidden()
                                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                                # Natural language uses actual catalog identities and explicit no-play records.
                                page.goto(url+"?sport=nba&scope=nba-dunk&consulta=Context%20Player%20sin%20Peer%20Player%20L5%20m%C3%A1s%20de%2018%2C5%20puntos")
                                expect(page.locator("#query-status")).to_contain_text("No jugó (confirmado): Peer Player")
                                expect(page.locator("#subject")).to_have_text("Context Player")
                                expect(page.locator("#metric")).to_have_value("pts")
                                expect(page.locator("#line")).to_have_value("18.5")
                                expect(page.locator('#windows button[data-value="5"]')).to_have_attribute("aria-pressed","true")
                                expect(page.locator("#profile-teammate")).to_have_value("peer")
                                expect(page.locator('#profile-teammate option[value="peer"]')).to_contain_text("1 con / 1 sin jugar")
                                expect(page.locator("#profile-status")).to_contain_text("Ningún compañero tiene 5 partidos con dato válido")
                                expect(page.locator("#profile-group")).to_have_value("without")
                                expect(page.locator("#profile-cohorts")).to_contain_text("Sin jugar")
                                expect(page.locator("#profile-teammate")).to_be_visible()
                                expect(page.locator("#summary .primary strong")).to_have_text("100%")
                                expect(page.locator("#summary .primary")).to_contain_text("1/1 resueltos")
                                expect(page.locator("#summary")).to_contain_text("Frecuencia del grupo confirmado")
                                expect(page.locator("#chart .sample")).to_have_count(1)
                                expect(page.locator("#chart .sample .v")).to_have_text("20")
                                expect(page.locator("#rates")).to_contain_text("1/3 resueltos")
                                expect(page.locator("#context")).to_contain_text("1 sin participación verificable")
                                expect(page.locator("#warning")).to_contain_text("Muestra insuficiente")
                                page.locator("#line").fill("20")
                                expect(page.locator("#summary .primary")).to_contain_text("0/0 resueltos")
                                expect(page.locator("#summary")).to_contain_text("1 igual a línea")
                                page.goto(url+"?sport=nba&scope=nba-dunk&consulta=Context%20Player%20con%20Peer%20Player%20L5%20m%C3%A1s%20de%2018%2C5%20puntos")
                                expect(page.locator("#summary .primary strong")).to_have_text("0%")
                                expect(page.locator("#chart .sample .v")).to_have_text("18")
                                assert page.locator("#summary").evaluate("(el) => !!(el.compareDocumentPosition(document.querySelector('#player-profile')) & Node.DOCUMENT_POSITION_FOLLOWING)")
                                page.goto(url+"?sport=nba&scope=nba-dunk&consulta=Context%20Player%20sin%20Other%20Player%20L5%20puntos")
                                expect(page.locator("#summary .primary")).to_contain_text("0/0 resueltos")
                                expect(page.locator("#chart .sample")).to_have_count(0)
                                expect(page.locator("#context")).to_contain_text("2 sin participación verificable")
                                page.goto(url+"?sport=nba&scope=nba-dunk&consulta=Context%20Player%20sin%20Nonexistent%20Name%20L5%20puntos")
                                expect(page.locator("#query-status")).to_contain_text("No encontré")
                                expect(page.locator("#result")).to_be_hidden()
                                page.goto(url+"?sport=nba&scope=nba-dunk&consulta=Contex%20Player%20L10%20rebotes")
                                expect(page.locator("#query-status")).to_contain_text("coincidencia aproximada")
                                expect(page.locator("#subject")).to_have_text("Context Player")
                                expect(page.locator("#metric")).to_have_value("reb")
                                page.goto(url+"?sport=nba&scope=nba-recent&consulta=Player%20L5%20puntos")
                                expect(page.locator("#query-status")).to_contain_text("Nombre ambiguo")
                                expect(page.locator("#result")).to_be_hidden()
                                page.goto(url+"?sport=nba&scope=nba-dunk&consulta=Context%20Player%20H2H%20contra%20Beta%20puntos")
                                expect(page.locator("#opponent")).to_have_value("Beta")
                                expect(page.locator('#windows button[data-value="h2h"]')).to_have_attribute("aria-pressed","true")
                                expect(page.locator("#observed-insights")).to_be_visible()
                                # Qualified player board: 12 registered games, therefore L10 qualifies but L20 cannot.
                                page.goto(url+"?vista=player&sport=nba&scope=nba-recent&metric=pts&line=19.5&day_offset=1#daily-board")
                                expect(page.locator("#board-streak")).to_have_value("qualified")
                                for old in ("all","3","5"):
                                    expect(page.locator(f'#board-streak option[value="{old}"]')).to_be_disabled()
                                expect(page.locator("#board .trendcard")).to_have_count(5)
                                checks=page.locator("#board .trendcard").first.locator(".board-window-check")
                                expect(checks).to_have_count(3)
                                expect(checks.nth(0).locator(".board-window-strip i")).to_have_count(5)
                                expect(checks.nth(1).locator(".board-window-strip i")).to_have_count(10)
                                expect(checks.nth(2).locator(".board-window-strip i")).to_have_count(20)
                                expect(checks.nth(2)).to_contain_text("12/20 observados")
                                expect(page.locator("#board .trendcard").first.locator(".board-qualifications")).to_contain_text("L10 · 10/10")
                                page.select_option("#board-streak","8/10")
                                expect(page.locator("#board .trendcard").first.locator(".board-mini-values span")).to_have_count(10)
                                page.select_option("#board-streak","18/20")
                                expect(page.locator("#board")).to_contain_text("Ningún participante cumple")
                                page.select_option("#board-streak","4/5")
                                expect(page.locator("#board .trendcard").first.locator(".board-mini-values span")).to_have_count(5)
                                page.select_option("#board-streak","8/10")
                                expect(page.locator("#board .trendcard").first.locator(".board-mini-values span")).to_have_count(10)
                                page.locator("#board .trendcard").first.click()
                                expect(page.locator('#windows button[data-value="10"]')).to_have_attribute("aria-pressed","true")
                                expect(page.locator("#chart .sample")).to_have_count(10)
                                assert not errors,errors
                                print(f"Golden Trends {width}px: OK",flush=True)
                                context.close()
                        finally:browser.close()
                finally:server.shutdown();thread.join(timeout=5);server.server_close()
if __name__=="__main__":main()




