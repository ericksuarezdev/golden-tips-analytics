"""Responsive private training and coverage views; synthetic test data only."""
import os
import sys
from datetime import date,datetime,timedelta,timezone
from pathlib import Path
from threading import Thread
from tempfile import TemporaryDirectory
from unittest.mock import patch
from wsgiref.simple_server import make_server

from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from app.db import db_session,init_db
from golden_data import reference_history as ref,bot_training as bot,open_history,detail_stats as detail

PASSWORD="synthetic-browser-test-only"

def main():
    with TemporaryDirectory() as directory:
        target=str(Path(directory)/"bot.db")
        init_db(target)
        open_history.init_local(target)
        with db_session(target) as db:
            for name in ("provision_reference_history.sql","provision_detail_stats.sql"):
                for stmt in (ROOT/"scripts"/name).read_text().split(";"):
                    if stmt.strip(): db.execute(stmt)
            db.execute("CREATE TABLE IF NOT EXISTS model_cache(name TEXT PRIMARY KEY,updated TEXT NOT NULL,data TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS golden_day_observations(source TEXT,league TEXT,kind TEXT,start_time TEXT,external_id TEXT,observed_at TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS golden_competition_editions(sport TEXT,starts TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS golden_player_prop_observations(observed_at TEXT)")
        now=datetime.now(timezone.utc)
        with db_session(target) as db:
            db.execute("INSERT INTO golden_day_observations VALUES(?,?,?,?,?,?)",
                       ("the-odds-api","nba","scores",now.isoformat(),"synthetic-1",(now-timedelta(hours=49)).isoformat()))
            db.execute("INSERT INTO golden_day_observations VALUES(?,?,?,?,?,?)",
                       ("the-odds-api","nba","odds",now.isoformat(),"synthetic-1",now.isoformat()))
            db.execute("INSERT INTO golden_player_prop_observations VALUES(?)",(now.isoformat(),))
            db.execute("INSERT INTO model_cache VALUES(?,?,?)",
                       ("golden-day-v1-nba-scores",now.isoformat(),"{}"))
            db.execute("INSERT INTO golden_detail_runs VALUES(?,?,?,?,?,?,?)",
                       ("dunkapi","nba",now.date().isoformat(),"partial",2,40,now.isoformat()))
        now_day=ref.today_local(now)
        license_url="https://dunkapi.com/docs/usage-rights"
        summary=detail.game_record("dunkapi","nba","synthetic-score",now_day,"A","B",100,90,{},detail.DUNK_SUMMARY_URL,license_url,"fixture",now)
        full=detail.game_record("dunkapi","nba","synthetic-box",now_day,"C","D",110,100,{"home":{"pts":110},"away":{"pts":100}},"https://dunkapi.com/docs/get-game",license_url,"fixture",now)
        detail.save(target,[summary],[],score_only=True)
        detail.save(target,[full],[detail.player_record(full,"p1","Synthetic Player","C",{"pts":10},now)])
        season=ref.seasons(now_day)[-1]
        season_start=date(int(season[:4]),7,1)
        sample_day=max(season_start,min(now_day,season_start+timedelta(days=3)))
        m,r=ref.build("openfootball-json","epl",season,
                      ('{"matches":[{"date":"'+sample_day.isoformat()+'","team1":"A","team2":"B","score":{"ft":[2,1]}}]}').encode(),
                      "https://example.invalid",{},now)
        ref.save(target,m,r)
        start=now_day-timedelta(days=700)
        rows=[("wiki-nba","nba","nba",str(i),(start+timedelta(days=i//2)).isoformat(),
              "A" if i%2 else "C","B" if i%2 else "D",100+i%3,101) for i in range(1300)]
        rows.extend(("openfootball-json","football","epl",str(i),(start+timedelta(days=i//2)).isoformat(),
                     "A" if i%2 else "C","B" if i%2 else "D",i%3,1) for i in range(1300))
        bot.save_report(target,bot.train(rows,now))
        with patch.dict(os.environ,{"GOLDEN_PERSONAL_MODE":"1","APP_PASSWORD":PASSWORD,
                         "GOLDEN_DAY_DATABASE_URL":target,"GOLDEN_ARCHIVE_REFRESH":"0","AUTO_SYNC":"0","RENDER":"false"}):
            import run
            import signal_portal
            with patch("signal_portal.is_postgres",return_value=True),patch("golden_data.open_history.is_postgres",return_value=True):
                server=make_server("127.0.0.1",0,run.app)
                thread=Thread(target=server.serve_forever,daemon=True);thread.start()
                try:
                    with sync_playwright() as p:
                        browser=p.chromium.launch()
                        try:
                            for width in (390,1440):
                                context=browser.new_context(viewport={"width":width,"height":900},
                                    http_credentials={"username":"admin","password":PASSWORD})
                                page=context.new_page();errors=[]
                                page.on("pageerror",lambda error:errors.append(str(error)))
                                page.goto(f"http://127.0.0.1:{server.server_port}/signals/training/")
                                expect(page.locator("#scopes article")).to_have_count(2)
                                page.select_option("#sport","nba")
                                expect(page.locator("#scopes article")).to_have_count(1)
                                expect(page.locator("#scopes article")).to_contain_text("Log loss · modelo")
                                expect(page.locator("#scopes article")).to_contain_text("Log loss · referencia")
                                expect(page.locator("#scopes article")).to_contain_text("Último marcador:")
                                expect(page.locator("#scopes article")).to_contain_text("Mejora Brier relativa")
                                page.get_by_text("Calibración de probabilidades",exact=True).click()
                                expect(page.get_by_text("Error de calibración medio",exact=True)).to_be_visible()
                                expect(page.locator("#scopes tbody tr")).to_have_count(5)
                                expect(page.locator("#scopes tbody tr").first).to_contain_text("—")
                                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                                page.goto(f"http://127.0.0.1:{server.server_port}/archivo/historial/")
                                expect(page.get_by_text("Premier League",exact=True)).to_be_visible()
                                expect(page.get_by_role("heading",name="Calidad y captura de datos")).to_be_visible()
                                expect(page.locator('[data-league="nba"]')).to_contain_text("Última observación hace 48 h o más")
                                expect(page.locator('[data-league="tennis"]')).to_contain_text("Sin observaciones guardadas")
                                expect(page.locator('[data-cache-league="nba"]')).to_contain_text("Registro reciente")
                                expect(page.locator('[data-cache-league="epl"]')).to_contain_text("Sin consulta registrada")
                                expect(page.locator("#collector-status")).to_contain_text("Ciclo parcial")
                                expect(page.locator("#nba-data-coverage .capture-card")).to_have_count(2)
                                expect(page.locator("#nba-data-coverage .capture-card").first).to_contain_text("1 / 2")
                                expect(page.locator("#nba-data-coverage .capture-card").first).to_contain_text("Filas jugador-partido")
                                expect(page.locator("#nba-data-coverage .capture-card").nth(1)).to_contain_text("0 / 0")
                                expect(page.locator("#capture-props")).to_contain_text("Última observación hace menos de 48 h")
                                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                                assert not errors,errors
                                print(f"Golden Bot and history {width}px: OK")
                                context.close()
                        finally:
                            browser.close()
                finally:
                    server.shutdown();thread.join(timeout=5);server.server_close()

if __name__=="__main__":
    main()

