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

with sync_playwright() as p:
    browser=p.chromium.launch()
    for width in (320,390,768,1366):
        test_archive(browser,width)
        test_matchday(browser,width)
        print(f"{width}px: fútbol/NBA, navegación y ancho correctos")
    browser.close()
