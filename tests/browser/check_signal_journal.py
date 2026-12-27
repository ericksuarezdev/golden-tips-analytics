"""Authenticated UI smoke test. Synthetic local DB, no outbound provider traffic."""
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Thread
from unittest.mock import patch
from wsgiref.simple_server import make_server

from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from app.db import db_session, init_db

PASSWORD="synthetic-browser-test-only"


def main():
    with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ,{
        "GOLDEN_PERSONAL_MODE":"1","APP_PASSWORD":PASSWORD,"AUTO_SYNC":"0",
        "GOLDEN_ARCHIVE_REFRESH":"0"}):
        target=str(Path(directory)/"journal.db")
        init_db(target)
        now=datetime.now(timezone.utc)
        with db_session(target) as con:
            con.execute("""INSERT INTO events(sport,league,home_team,away_team,start_time,
                source,external_id,status,updated_at) VALUES(?,?,?,?,?,?,?,?,?)""",
                ("nba","Synthetic","Synthetic Home","Synthetic Away",(now+timedelta(hours=3)).isoformat(),
                 "espn_nba","browser-synthetic","STATUS_SCHEDULED",(now-timedelta(minutes=2)).isoformat()))
        import run
        with patch("signal_portal._journal_target",return_value=target):
            server=make_server("127.0.0.1",0,run.app)
            thread=Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                with sync_playwright() as play:
                    browser=play.chromium.launch()
                    try:
                        for width in (390,1440):
                            context=browser.new_context(viewport={"width":width,"height":900},
                                timezone_id="UTC",http_credentials={"username":"admin","password":PASSWORD})
                            page=context.new_page()
                            errors=[]
                            page.on("pageerror",lambda err: errors.append(str(err)))
                            page.goto(f"http://127.0.0.1:{server.server_port}/signals/journal/")
                            expect(page.locator("#forecast-fields")).to_be_enabled()
                            expect(page.locator("#event option")).to_have_count(1)
                            page.locator("#version").fill("synthetic-"+str(width))
                            page.locator("#trained").fill((now-timedelta(days=1)).strftime("%Y-%m-%dT%H:%M"))
                            page.locator("#probability").fill("61")
                            page.locator("#quote-source").fill("Synthetic")
                            page.locator("#odds-time").fill((now-timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M"))
                            page.locator("#odds-home").fill("1.9")
                            page.locator("#odds-away").fill("1.9")
                            page.locator("#permission").fill("Synthetic fixture")
                            page.locator("#authorized").check()
                            page.locator("#record").click()
                            expect(page.locator("#record-status")).to_contain_text("Registrado")
                            expect(page.locator("#records")).to_contain_text("synthetic-"+str(width))
                            page.locator("#metrics-form button").click()
                            expect(page.locator("#metrics-status")).to_contain_text("Sin resultados liquidados")
                            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"),"Page overflow"
                            assert not errors,errors
                            print(f"Private journal UI {width}px: synthetic record and metrics OK")
                            context.close()
                    finally:
                        browser.close()
            finally:
                server.shutdown();thread.join(timeout=5);server.server_close()


if __name__=="__main__":
    main()
