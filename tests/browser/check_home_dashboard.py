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
        "team": "Oro", "opponent": "Azul" if i != 9 else "Verde",
        "start": "2026-12-30T23:00:00Z", "values": [8, 0, None, 14.5, 20],
        "summary": {"hits": 1, "resolved": 3, "observed": 4, "games": 5},
    }
    for i in range(12)
]


def check(browser, width):
    context = browser.new_context(viewport={"width": width, "height": 844})
    page = context.new_page()
    requests, errors = [], []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.route(BASE + "/signals/home/", lambda r: r.fulfill(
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
    page.goto(BASE + "/signals/home/")
    expect(page.locator("#board .trend")).to_have_count(8)
    expect(page.locator("#board-status")).to_contain_text("12 cargadas de 20")
    expect(page.locator("#show-more")).to_have_text("Mostrar 4 más")
    first = page.locator("#board .trend").first
    expect(first.locator(".mini-labels")).to_contain_text("—")
    expect(first.locator(".mini-labels span").nth(1)).to_have_text("0")
    expect(first.locator(".mini-plot .threshold")).to_have_count(1)
    assert first.locator(".mini-plot .threshold").evaluate("(e)=>parseFloat(e.style.bottom)") == 72.5
    assert first.locator(".mini-plot .missing").evaluate("(e)=>e.getBoundingClientRect().height") == 0
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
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
    expect(page.locator("#board .trend")).to_have_count(8)
    page.locator("#show-more").click()
    expect(page.locator("#board .trend")).to_have_count(12)
    expect(page.locator("#show-more")).to_be_hidden()
    assert len(requests) == 1, requests
    page.locator("#line").fill("20")
    expect(page.locator("#board .trend")).to_have_count(0)
    expect(page.locator("#search-tools")).to_be_hidden()
    page.locator("#line").press("Enter")
    expect(page.locator("#board .trend")).to_have_count(8)
    assert requests[-1]["line"] == ["20"]
    page.locator('[data-day="1"]').click()
    expect(page.locator("#board .empty")).to_have_text("Sin muestra")
    expect(page.locator("#search-tools")).to_be_hidden()
    expect(page.locator("#show-more")).to_be_hidden()
    page.locator('[data-day="0"]').click()
    page.locator('[data-sport="football"]').click()
    expect(page.locator("#league")).to_be_visible()
    expect(page.locator("#board .trend")).to_have_count(8)
    assert requests[-1]["mode"] == ["team"]
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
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
