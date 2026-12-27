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
    page.locator(".sports button").filter(has_text="NBA").click()
    expect(page.locator("#competition")).to_have_value("nba", timeout=45_000)
    expect(page.locator(".sports button").filter(has_text="NBA")).to_have_attribute("aria-pressed","true")
    expect(page.locator("#pageTitle")).to_have_text("Comparar equipos" if width <= 850 else "NBA")
    expect(page.locator("#intro")).to_contain_text("NBA" if width <= 850 else "Archivo")
    expect(page.locator(".st-view[data-screen='6']" if width <= 850 else ".st-view[data-screen='0']")).to_be_visible()
    expect(page.locator(".dock a")).to_have_attribute("href","/jornada/?liga=nba")
    expect(page.locator('#more a[href="/datos/?liga=nba#comparar"]')).to_have_count(1)
    no_overflow(page)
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
              when="27/12/2026 · 13:00",tracker_id="test-event")
    def serve(route):
        done="score" in game
        with app.test_request_context("/jornada/"):
            html=render_template("matchday.html",league="epl",leagues={"epl":("Premier League","test")},
                upcoming=[] if done else [game],finals=[game] if done else [],
                stamp=str,odds_status="test",scores_status="test",scores_time=None,odds_time=None)
        route.fulfill(status=200,content_type="text/html; charset=utf-8",body=html)
    page.route(BASE+"/jornada/**",serve)
    page.route(BASE+"/archivo/golden-data/seasons",lambda r:r.fulfill(json={
        "seasons":[{"competition_id":"epl","season":"2026-27"}]}))
    games=[dict(day="2026-12-"+str(n),home=game["home"],away=game["away"],
                hg=2,ag=1,status="finished") for n in (10,15,20,20,28)]
    page.route(BASE+"/archivo/golden-data/season?*", lambda r:r.fulfill(json={"matches":games}))
    page.goto(BASE+"/jornada/?liga=epl")
    page.locator(".gameCard summary").click()
    expect(page.locator(".coverageScore strong")).to_have_text("48 / 100")
    expect(page.locator(".note")).to_contain_text("3 partidos recientes")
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

def test_compare(browser,width):
    from pathlib import Path
    from datetime import datetime, timezone, timedelta
    from flask import Flask, render_template
    app=Flask(__name__,template_folder=str(Path(__file__).resolve().parents[2]/"public"))
    page=browser.new_page(viewport={"width":width,"height":844})
    players=[dict(name="Nombre de jugador de prueba muy largo",team="Equipo A",count=2,
                  games=[dict(day="25/12")],shooting=[dict(label="Campo",n=0,pct=None)]),
             dict(name="Jugador B",team="Equipo B",count=1,games=[dict(day="24/12")],
                  shooting=[dict(label="Campo",n=1,hits=3,attempts=5,pct=60)])]
    def serve(route):
        with app.test_request_context("/datos/"):
            html=render_template("multi_source.html",scope="nba",titles={"nba":"NBA"},
                stamp=str,credit=["SportScore","/","/"],captured="2026-12-27",window=5,
                roster=[("a","Jugador A"),("b","Jugador B")],left="a",right="b",pair=players,
                stats=[("Puntos",12,24,50,100)],players=[],max_sample=2)
        route.fulfill(status=200,content_type="text/html; charset=utf-8",body=html)
    page.route(BASE+"/datos/**",serve)
    page.goto(BASE+"/datos/?liga=nba")
    expect(page.locator("#comparar")).to_contain_text("Muestra parcial")
    expect(page.locator(".duel").last).to_contain_text("Sin datos")
    no_overflow(page)
    page.close()

with sync_playwright() as p:
    browser=p.chromium.launch()
    for width in (320,390,768,1366):
        test_archive(browser,width)
        test_matchday(browser,width)
        test_tracker(browser,width)
        test_compare(browser,width)
        print(f"{width}px: fútbol/NBA, navegación y ancho correctos")
    browser.close()
