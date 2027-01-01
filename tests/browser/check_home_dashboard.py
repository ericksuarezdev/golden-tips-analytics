"""Offline browser regression for the private dashboard's presentation and local search."""
from pathlib import Path
import os
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[2]
BASE = "http://golden.test"
CARDS = [
    {
        "entity": f"player-{i}", "label": "José Álvarez" if i == 9 else f"Jugador {i}",
        "team": "Oro", "opponent": "Azul" if i != 9 else "Verde", "opponent_id": "opponent-"+str(i),
        "start": "2026-12-30T23:00:00Z", "values": [8, 0, None, 14.5, 20],
        "summary": {"hits": 1, "resolved": 3, "observed": 4, "games": 5},
        "portrait": {"url": "/signals/portraits/curry.jpg" if i == 0 else "/signals/portraits/missing.jpg",
                     "author": "Fixture", "license": "CC BY 2.0",
                     "source": "https://commons.wikimedia.org/wiki/File:Fixture.jpg",
                     "license_url": "https://creativecommons.org/licenses/by/2.0/"} if i in (0, 1) else None,
    }
    for i in range(12)
]


def check(browser, width):
    context = browser.new_context(viewport={"width": width, "height": 844})
    page = context.new_page()
    requests, errors = [], []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.route(BASE + "/signals/home/**", lambda r: r.fulfill(
        status=200, content_type="text/html", body=(ROOT / "public/home.html").read_text()))
    page.route(BASE + "/signals/home.js", lambda r: r.fulfill(
        status=200, content_type="application/javascript", body=(ROOT / "public/home.js").read_text()))

    def board(route):
        q = parse_qs(urlparse(route.request.url).query)
        requests.append(q)
        cards = CARDS if q.get("day_offset") == ["0"] else []
        route.fulfill(json={"day": "2026-12-30", "total": 20 if cards else 0, "cards": cards,
                            "credit": "Fixture de pruebas", "reason": "Sin muestra" if not cards else ""})

    page.route(BASE + "/signals/trends/board?*", board)
    page.route(BASE + "/signals/portraits/curry.jpg", lambda r: r.fulfill(
        status=200, content_type="image/svg+xml", body='<svg xmlns="http://www.w3.org/2000/svg" width="56" height="64"><rect width="56" height="64" fill="gold"/></svg>'))
    page.route(BASE + "/signals/portraits/missing.jpg", lambda r: r.fulfill(status=404, body="Missing"))
    page.goto(BASE + "/signals/home/")
    expect(page.locator("#board .trend")).to_have_count(6)
    assert requests[0]["pattern"] == ["4/5"]
    expect(page.locator("#board-status")).to_contain_text("12 cargadas de 20")
    expect(page.locator("#show-more")).to_have_text("Mostrar 6 más")
    first = page.locator("#board .trend").first
    expect(first.locator(".trend-market")).to_have_text("Más de 14,5 puntos")
    expect(first.locator(".trend-kpis strong")).to_have_text(["10,63", "33,33%", "4/5"])
    assert "rival_context=opponent-0" in first.get_attribute("href")
    expect(page.locator("#golden-query")).to_be_visible()
    expect(first.locator(".mini")).to_have_attribute("aria-label", "Más de 14,5 puntos; valores históricos, del más antiguo al reciente: 8, 0, —, 14,5, 20")
    expect(first.locator(".player-portrait img")).to_have_attribute("src", "/signals/portraits/curry.jpg")
    first.scroll_into_view_if_needed()
    expect(first.locator(".player-portrait img")).not_to_have_class("portrait-pending")
    expect(page.locator("#board .trend").nth(2).locator(".portrait-initials")).to_have_text("J2")
    expect(page.locator("#board .trend").nth(2).locator("img")).to_have_count(0)
    expect(page.locator("#portrait-credits")).to_be_visible()
    expect(first.locator(".mini-labels")).to_contain_text("—")
    expect(first.locator(".mini-labels span").nth(1)).to_have_text("0")
    expect(first.locator(".mini-plot .threshold")).to_have_count(1)
    assert first.locator(".mini-plot .threshold").evaluate("(e)=>parseFloat(e.style.bottom)") == 72.5
    assert first.locator(".mini-plot .missing").evaluate("(e)=>e.getBoundingClientRect().height") == 0
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    sports = page.get_by_role("group", name="Deporte")
    expect(sports.locator("[data-directory]")).to_be_visible()
    expect(page.locator(".quick-actions, .tools")).to_have_count(0)
    assert page.locator("[data-board]").get_attribute("href").endswith("#daily-board")
    assert page.locator('[data-day="0"]').evaluate("(e)=>getComputedStyle(e).backgroundColor!==getComputedStyle(e).color")
    assert page.locator('[data-day="1"]').evaluate("(e)=>getComputedStyle(e).backgroundColor!==getComputedStyle(e).color")
    search = page.get_by_role("searchbox")
    search.fill("jose alvarez")
    expect(page.locator("#board .trend")).to_have_count(1)
    expect(page.locator("#board h3")).to_have_text("José Álvarez")
    assert "entity=player-9" in page.locator("#board .trend").get_attribute("href")
    search.fill("verde")
    expect(page.locator("#board .trend")).to_have_count(1)
    search.fill("no existe")
    expect(page.locator("#board .empty")).to_contain_text("No hay coincidencias")
    page.locator("#clear-search").click()
    expect(search).to_be_focused()
    expect(page.locator("#board .trend")).to_have_count(6)
    page.locator("#show-more").click()
    expect(page.locator("#board .trend")).to_have_count(12)
    expect(page.locator("#show-more")).to_be_hidden()
    assert len(requests) == 1, requests
    page.locator("#line").fill("20")
    expect(page.locator("#board .trend")).to_have_count(0)
    expect(page.locator("#search-tools")).to_be_hidden()
    page.locator("#line").press("Enter")
    expect(page.locator("#board .trend")).to_have_count(6)
    assert requests[-1]["line"] == ["20"]
    expect(first.locator(".trend-market")).to_have_text("Más de 20 puntos")
    page.locator("#direction").select_option("under")
    page.locator("#refresh").click()
    expect(first.locator(".trend-market")).to_have_text("Menos de 20 puntos")
    page.locator('[data-metric="reb"]').click()
    expect(first.locator(".trend-market")).to_have_text("Menos de 5,5 rebotes")
    page.locator('[data-day="1"]').click()
    expect(page.locator("#board .empty")).to_have_text("Sin muestra")
    expect(page.locator("#search-tools")).to_be_hidden()
    expect(page.locator("#show-more")).to_be_hidden()
    page.locator('[data-day="0"]').click()
    page.locator('[data-sport="football"]').click()
    expect(page.locator("#league")).to_be_visible()
    expect(page.locator("#board .trend")).to_have_count(6)
    assert requests[-1]["mode"] == ["team"]
    expect(first.locator(".trend-market")).to_have_text("Menos de 1,5 goles")
    expect(page.locator("#board .player-portrait")).to_have_count(0)
    expect(page.locator("#portrait-credits")).to_be_hidden()
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    nav = page.locator(".dock" if width <= 850 else ".side nav")
    assert nav.locator("a").evaluate_all("(links)=>links.map(a=>a.lastChild.textContent.trim())") == ["Inicio", "En vivo", "Análisis", "Favoritos", "Perfil"]
    expect(nav.locator("[data-jornada]")).to_have_attribute("href", "/jornada/?liga=epl")
    page.evaluate("localStorage.setItem('gta-stars', JSON.stringify(['Oro', 'Azul', '<img src=x>']))")
    before = len(requests)
    nav.locator("[data-favorites]").click()
    expect(page.locator("#favorites-title")).to_be_visible()
    expect(page.locator("#home-dashboard")).to_be_hidden()
    expect(page.locator("#favorites-list li")).to_have_count(3)
    expect(page.locator("#favorites-list li").last).to_have_text("<img src=x>")
    expect(page.locator("#favorites-list img")).to_have_count(0)
    expect(page.locator("[data-manage-favorites]")).to_have_attribute("href", "/archivo/?sport=football&liga=epl&vista=favoritos")
    expect(nav.locator("[data-favorites]")).to_have_attribute("aria-current", "page")
    page.reload()
    expect(page.locator("#favorites-list li")).to_have_count(3)
    assert len(requests) == before, requests
    nav.locator("[data-profile]").click()
    expect(page.locator("#profile-title")).to_be_visible()
    expect(page.locator("#perfil a[href='/signals/journal/']")).to_be_visible()
    expect(page.locator("#perfil .profile-group")).to_have_count(3)
    expect(page.locator("#perfil a[href='/archivo/historial/#calidad']")).to_be_hidden()
    page.locator("#perfil details summary").click()
    expect(page.locator("#perfil a[href='/archivo/historial/#calidad']")).to_be_visible()
    expect(nav.locator("[data-profile]")).to_have_attribute("aria-current", "page")
    nav.locator("[data-home]").click()
    expect(page.locator("#home-dashboard")).to_be_visible()
    expect(page.locator("#league")).to_have_value("epl")
    expect(page.locator("#board .trend")).to_have_count(6)
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    before = len(requests)
    sports.locator("[data-directory]").click()
    expect(page.locator("#directory-title")).to_be_visible()
    expect(page.locator("#directory-title")).to_be_focused()
    expect(page.locator("#home-dashboard")).to_be_hidden()
    cards = page.locator("#fichas .sport-card")
    expect(cards).to_have_count(8)
    expect(cards.locator("strong")).to_have_text(["NBA", "Fútbol", "Euroliga", "NFL", "NHL", "MLB", "Tenis", "Tenis de mesa"])
    expect(page.locator("[data-directory-sport='euroleague']")).to_have_attribute("href", "/archivo/historial/#euroleague")
    expect(page.locator("[data-directory-sport='mlb']")).to_contain_text("Estado del archivo individual")
    expect(page.locator("[data-directory-sport='tennis']")).to_have_attribute("href", "/archivo/historial/#expanded-coverage")
    expect(nav.locator("[data-home]")).to_have_attribute("aria-current", "page")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    assert len(requests) == before, requests
    page.reload()
    expect(page.locator("#directory-title")).to_be_visible()
    assert len(requests) == before, requests
    page.goto(BASE + "/signals/home/?liga=epl#fichas-deportivas")
    expect(page.locator("#directory-title")).to_be_visible()
    assert len(requests) == before, requests
    page.locator("#fichas [data-home]").click()
    expect(page.locator("#home-dashboard")).to_be_visible()
    expect(page.locator("#league")).to_have_value("epl")
    expect(page.locator("#board .trend")).to_have_count(6)
    assert len(requests) == before + 1, requests
    assert not errors, errors
    context.close()


if __name__ == "__main__":
    with sync_playwright() as p:
        executable = os.environ.get("CHROMIUM_BIN")
        browser = p.chromium.launch(**({"executable_path": executable, "args": ["--no-sandbox"]} if executable else {}))
        try:
            for width in (320, 390, 768, 1440):
                check(browser, width)
                print(f"Dashboard OK at {width}px", flush=True)
        finally:
            browser.close()
