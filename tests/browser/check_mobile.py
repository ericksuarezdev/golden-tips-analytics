"""Real Chromium smoke test for public archive and matchday, no provider traffic."""
from playwright.sync_api import sync_playwright, expect

BASE = "http://127.0.0.1:8123"

def no_overflow(page):
    dims = page.evaluate("() => [document.documentElement.scrollWidth, innerWidth]")
    assert dims[0] <= dims[1] + 1, f"Horizontal page overflow: {dims}"

def test_archive(browser, width):
    page = browser.new_page(viewport={"width":width,"height":844})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(BASE, wait_until="domcontentloaded")
    page.locator(".dock").wait_for(state="attached", timeout=120_000)
    expect(page.locator("#pageTitle")).to_have_text("Premier League", timeout=30_000)
    assert page.locator("body").evaluate("(e) => getComputedStyle(e).backgroundColor") == "rgb(11, 16, 24)"
    no_overflow(page)
    if width <= 850:
        expect(page.locator(".dock")).to_be_visible()
        buttons = page.locator(".dock > *").evaluate_all("(es) => es.map(e => e.getBoundingClientRect().height)")
        assert len(buttons) == 5 and all(h >= 48 for h in buttons), buttons
        page.locator(".dock [data-view='6']").click()
        expect(page.locator("#pageTitle")).to_have_text("Comparar equipos")
        no_overflow(page)
        page.locator("#moreBtn").click()
        expect(page.locator("#more")).to_be_visible()
        page.keyboard.press("Escape")
        expect(page.locator("#more")).to_be_hidden()
    else:
        expect(page.locator(".dock")).to_be_hidden()
    # Preserve the selected competition when opening supplemental Golden Data.
    page.locator("#competition").select_option("bundesliga")
    expect(page.locator('#more a[href="/datos/?liga=bundesliga"]')).to_have_count(1)
    expect(page.locator('#more a[href="/datos/?liga=epl"]')).to_have_count(0)
    no_overflow(page)
    page.locator(".sports button").filter(has_text="NBA").click()
    expect(page.locator("#competition")).to_have_value("nba", timeout=45_000)
    expect(page.locator(".sports button").filter(has_text="NBA")).to_have_attribute("aria-pressed","true")
    expect(page.locator("#pageTitle")).to_have_text("Comparar equipos" if width <= 850 else "NBA")
    expect(page.locator("#intro")).to_contain_text("NBA" if width <= 850 else "Archivo")
    expect(page.locator(".st-view[data-screen='6']" if width <= 850 else ".st-view[data-screen='0']")).to_be_visible()
    expect(page.locator(".dock a")).to_have_attribute("href","/jornada/?liga=nba")
    expect(page.locator("#nba-window-note")).to_contain_text("Ventana NBA activa")
    assert not any("Archivo anterior" in x for x in page.locator("#campaign option").all_text_contents())
    page.locator("#nba-legacy-toggle").click()
    old=page.locator("#campaign option").filter(has_text="Archivo anterior").first
    expect(old).to_be_attached()
    page.locator("#campaign").select_option(old.get_attribute("value"))
    expect(page.locator("#nba-window-note")).to_contain_text("fuera de la ventana NBA activa")
    page.locator("#nba-legacy-toggle").click()
    expect(page.locator("#nba-window-note")).to_contain_text("Ventana NBA activa")
    no_overflow(page)
    assert not errors, errors
    page.goto(BASE+"/archivo/?sport=nba&liga=nba&vista=favoritos")
    expect(page.locator("#pageTitle")).to_have_text("Favoritos",timeout=45_000)
    expect(page.locator("#competition")).to_have_value("nba")
    expect(page.locator(".st-view[data-screen='13']")).to_be_visible()
    assert not errors, errors
    page.close()

def test_matchday(browser, width):
    page=browser.new_page(viewport={"width":width,"height":844})
    for league in ("epl","nba","laliga"):
        page.goto(BASE+"/jornada/?liga="+league)
        expect(page.locator("body")).to_have_class("golden-mobile")
        dock=page.locator(".journey-dock")
        if width <= 850:
            expect(dock).to_be_visible()
            expect(dock.locator("a[aria-current='page']")).to_have_attribute("href","/jornada/?liga="+league)
            assert dock.locator("a").count()==5
        else:
            expect(dock).to_be_hidden()
        no_overflow(page)
    page.close()

def test_personal_journey_dock(browser, width):
    from pathlib import Path
    from flask import Flask, render_template
    app=Flask(__name__,template_folder=str(Path(__file__).resolve().parents[2]/"public"))
    page=browser.new_page(viewport={"width":width,"height":844})
    leagues={"epl":("Premier League","test"),"nba":("NBA","test"),"laliga":("La Liga","test")}
    for league in leagues:
        with app.test_request_context("/jornada/"):
            html=render_template("matchday.html",league=league,leagues=leagues,
                upcoming=[],finals=[],stamp=str,odds_status="test",scores_status="test",
                scores_time=None,odds_time=None,golden_home="/signals/home/")
        page.route(BASE+"/jornada/**",lambda r:r.fulfill(status=200,content_type="text/html; charset=utf-8",body=html))
        page.goto(BASE+"/jornada/?liga="+league)
        dock=page.locator(".journey-dock")
        assert dock.locator("a").all_text_contents()==["Inicio","En vivo","Análisis","Favoritos","Perfil"]
        expect(dock.locator("a").first).to_have_attribute("href","/signals/home/?liga="+league)
        expect(dock.locator("[aria-current='page']")).to_have_attribute("href","/jornada/?liga="+league)
        expect(dock.locator("a").nth(3)).to_have_attribute("href","/signals/home/?liga="+league+"#favoritos")
        if width<=850:
            expect(dock).to_be_visible()
        no_overflow(page)
        page.unroute(BASE+"/jornada/**")
    page.close()

def test_tracker(browser, width):
    from datetime import datetime, timedelta, timezone
    from pathlib import Path
    from flask import Flask, render_template
    app=Flask(__name__,template_folder=str(Path(__file__).resolve().parents[2]/"public"))
    page=browser.new_page(viewport={"width":width,"height":844})
    errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    now=datetime.now(timezone.utc)
    kickoff=now+timedelta(hours=1)
    game=dict(home="Equipo local",away="Equipo rival",start=kickoff.isoformat(),
              when=kickoff.strftime("%d/%m/%Y · %H:%M"),tracker_id="test-event")
    def serve(route):
        done="score" in game
        with app.test_request_context("/jornada/"):
            html=render_template("matchday.html",league="epl",leagues={"epl":("Premier League","test")},
                upcoming=[] if done else [game],finals=[game] if done else [],
                stamp=str,odds_status="test",scores_status="test",scores_time=None,odds_time=None)
        route.fulfill(status=200,content_type="text/html; charset=utf-8",body=html)
    page.route(BASE+"/jornada/**",serve)
    y=kickoff.date().year-(kickoff.date().month<7)
    page.route(BASE+"/archivo/golden-data/seasons",lambda r:r.fulfill(json={
        "seasons":[{"competition_id":"epl","season":f"{y}-{str(y+1)[-2:]}"}]}))
    games=[dict(day=(kickoff.date()-timedelta(days=n)).isoformat(),home=game["home"],
                away=game["away"],hg=2,ag=1,status="finished") for n in (5,10,15,15,0)]
    page.route(BASE+"/archivo/golden-data/season?*",lambda r:r.fulfill(json={"matches":games}))
    recent_day=(kickoff.date()-timedelta(days=4)).isoformat()
    page.route(BASE+"/archivo/golden-data/references?*",lambda r:r.fulfill(json={
        "status":"empty","matches":[],"credits":[],
        "recent":{"status":"available","start":"2020-01-01","captured":now.isoformat(),
                  "partial":True,"lookback":15,"matches":[{
                    "day":recent_day,"home":game["home"],"away":game["away"],"hg":7,"ag":1,
                    "status":"finished","season":f"{y}-{str(y+1)[-2:]}"}]}
    }))

    page.goto(BASE+"/jornada/?liga=epl")
    page.locator(".gameCard summary").click()
    expect(page.locator(".coverageScore strong")).to_have_text("48 / 100")
    expect(page.locator(".recentSource")).to_contain_text("SportScore")
    expect(page.locator(".recentSource").locator(".formGrid b").first).to_have_text("V 7 – 1")
    expect(page.locator(".recentSource")).to_contain_text("Muestra independiente")

    expect(page.locator(".note")).to_contain_text("3 partidos recientes")
    expect(page.locator(".powerPanel")).to_contain_text("Fuerza no disponible")
    expect(page.locator(".similarPanel")).to_contain_text("Sin comparación disponible")
    rates=page.locator(".teamMarketRate")
    expect(rates.first).to_have_text("3/3")
    line=page.get_by_label("Línea histórica de equipo")
    line.fill("3")
    expect(rates.first).to_have_text("0/3")
    expect(page.locator(".teamMarketOutcomes").first).to_contain_text("Igualó 3")
    page.get_by_label("Condición de la línea").select_option("under")
    line.fill("3.5")
    expect(rates.first).to_have_text("3/3")
    page.get_by_label("Mercado histórico del equipo").select_option("for")
    expect(line).to_have_value("1.5")
    expect(rates.first).to_have_text("0/3")
    expect(rates.nth(1)).to_have_text("3/3")
    no_overflow(page)

    games.extend(dict(day=(kickoff.date()-timedelta(days=n)).isoformat(),home=game["home"],
                      away=game["away"],hg=2,ag=1,status="finished") for n in range(16,45))
    page.reload()
    page.locator(".gameCard summary").click()
    expect(page.locator(".powerCards strong")).to_have_count(2)
    expect(page.locator(".powerChart")).to_be_visible()
    page.locator(".powerPanel summary").click()
    expect(page.locator(".powerPanel table")).to_be_visible()
    expect(page.locator(".similarCards strong")).to_have_count(3)
    page.locator(".similarPanel summary").click()
    expect(page.locator(".similarPanel table")).to_be_visible()
    no_overflow(page)
    page.locator("[data-choice='1']").click()
    expect(page.locator("#tracker")).to_contain_text("Pendientes · 1")
    page.locator(".undoPick").click()
    expect(page.locator("#tracker")).to_contain_text("Pendientes · 0")
    page.locator("[data-choice='1']").click()
    page.reload()
    page.locator("[data-mode='mine']").click()
    expect(page.locator("[data-mine]")).to_be_visible()
    page.clock.set_fixed_time(kickoff+timedelta(hours=3))
    page.locator(".gameCard summary").click()
    expect(page.locator("[data-choice='0']")).to_be_disabled()
    game["score"]=[2,2]
    page.reload()
    expect(page.locator(".trackResult")).to_contain_text("Acierto · Elegiste Empate")
    no_overflow(page)
    game["score"]=[2,1]
    page.reload()
    expect(page.locator("#tracker")).to_contain_text("Fallos · 1")
    game["tracker_id"]="other"
    page.reload()
    expect(page.locator(".trackResult")).to_have_count(0)
    assert not errors,errors
    page.close()


def test_player_context(browser, width):
    from datetime import datetime, timedelta, timezone
    from pathlib import Path
    from urllib.parse import urlsplit
    from unittest.mock import patch
    from flask import Flask
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
    from golden_data import multi_source as m

    app=Flask(__name__,template_folder=str(Path(__file__).resolve().parents[2]/"public"))
    app.add_url_rule("/datos/",view_func=m.page)
    now=datetime.now(timezone.utc)
    games=[]
    for i in range(4):
        home,away=("a","b") if i%2==0 else ("b","a")
        labels={"a":"Equipo local de prueba","b":"Equipo rival de prueba"}
        players=[dict(name="Jugador de prueba "+key,team=labels[key],team_key=key,
                      pts=10+i,reb=5,ast=3,minutes=20) for key in ("a","b")]
        games.append(dict(start=(now-timedelta(days=i+1)).isoformat(),status="finished",
                          home_key=home,away_key=away,home=labels[home],away=labels[away],
                          score=[99,90],box=dict(players=players)))
    snapshot=dict(games=games,captured=now.isoformat(),partial=True)
    page=browser.new_page(viewport={"width":width,"height":844})
    def serve(route):
        url=urlsplit(route.request.url)
        with patch.object(m,"schedule"), patch.object(m,"get_snapshot",return_value=snapshot):
            response=app.test_client().get(url.path+"?"+url.query)
        route.fulfill(status=response.status_code,content_type="text/html; charset=utf-8",
                      body=response.get_data(as_text=True))
    page.route(BASE+"/datos/**",serve)
    page.goto(BASE+"/datos/?liga=nba")
    comparison=page.locator("#comparar")
    comparison.locator("select[name='a']").select_option(index=1)
    comparison.locator("select[name='b']").select_option(index=2)
    comparison.locator("select[name='localia']").select_option("home")
    comparison.get_by_role("button",name="Comparar jugadores").click()
    expect(comparison.locator(".duo small").first).to_contain_text("2 de 5 partidos")
    expect(comparison.locator(".duo small").last).to_contain_text("2 de 5 partidos")
    expect(comparison.locator("select[name='localia']")).to_have_value("home")
    player=page.locator("details.player").first
    player.locator("summary").click()
    expect(player.locator("table")).to_contain_text("Rival")
    expect(player.locator("tbody tr")).to_have_count(2)
    assert all("Local" in x for x in player.locator("tbody tr").all_text_contents())
    no_overflow(page)
    page.close()

def test_welcome(browser, width):
    from pathlib import Path
    page=browser.new_page(viewport={"width":width,"height":844})
    welcome=(Path(__file__).resolve().parents[2]/"public"/"welcome.html").read_text()
    page.route(BASE+"/",lambda r:r.fulfill(status=200,content_type="text/html; charset=utf-8",body=welcome))
    page.route(BASE+"/signals/home/",lambda r:r.fulfill(status=401,body="Authentication required."))
    page.goto(BASE+"/")
    expect(page.get_by_role("heading",level=1)).to_be_visible()
    expect(page.get_by_role("link",name="Iniciar sesión")).to_be_visible()
    expect(page.get_by_role("link",name="Iniciar sesión")).to_have_attribute("href","/signals/home/")
    expect(page.get_by_text("Sin datos reales",exact=False)).to_be_visible()
    no_overflow(page)
    with page.expect_response(lambda r:r.url==BASE+"/signals/home/") as result:
        page.get_by_role("link",name="Iniciar sesión").click()
    assert result.value.status==401
    page.close()

def test_workspace_navigation(browser, width):
    from pathlib import Path
    page=browser.new_page(viewport={"width":width,"height":844})
    trends=(Path(__file__).resolve().parents[2]/"public"/"trends.html").read_text()
    page.route(BASE+"/signals/trends/",lambda r:r.fulfill(status=200,content_type="text/html; charset=utf-8",body=trends))
    page.route(BASE+"/signals/trends.js",lambda r:r.fulfill(status=200,content_type="application/javascript",body=""))
    page.goto(BASE+"/signals/trends/")
    nav=page.get_by_role("navigation",name="Vistas de análisis")
    expect(nav).to_be_visible()
    expect(nav.get_by_role("link")).to_have_count(4)
    expect(page.locator(".navigation nav a")).to_have_count(5)
    expect(page.locator("#compare-link")).to_have_attribute("href","/datos/?liga=nba#comparar")
    expect(page.locator("#props-panel")).to_be_hidden()
    expect(page.locator("#intelligence")).to_be_hidden()
    page.locator("#result").evaluate("(el)=>el.hidden=false")
    page.locator("#player-profile").evaluate("(el)=>el.hidden=false")
    details=page.locator("#player-profile details")
    expect(details).to_have_count(2)
    details.first.locator("summary").click()
    expect(page.locator("#profile-teammate")).to_be_visible()
    details.first.locator("summary").click()
    expect(page.locator("#profile-teammate")).to_be_hidden()
    no_overflow(page)
    page.close()

with sync_playwright() as p:
    browser=p.chromium.launch()
    for width in (320,390,768,1366):
        test_welcome(browser,width)
        test_workspace_navigation(browser,width)
        test_archive(browser,width)
        test_matchday(browser,width)
        test_personal_journey_dock(browser,width)
        test_tracker(browser,width)
        test_player_context(browser,width)
        print(f"{width}px: fútbol/NBA, navegación y ancho correctos")
    browser.close()


