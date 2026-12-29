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

PASSWORD="synthetic-trends-test-only"

def main():
    with TemporaryDirectory() as tmp:
        target=str(Path(tmp)/"trends.db")
        now=datetime.now(timezone.utc)
        games=[]
        for i in range(12):
            players=[{"name":"Player "+str(j),"team":"Alpha","team_key":"a","pts":20,"reb":5,"ast":4,"minutes":32,"fgm":7,"fga":14,"tpm":2,"tpa":5,"ftm":4,"fta":5} for j in range(5)]
            players += [{"name":"Player "+str(j),"team":"Beta","team_key":"b","pts":18,"reb":4,"ast":3,"minutes":30} for j in range(5)]
            home=25 if i%2==0 else 29
            games.append({"id":str(i),"home":"Alpha","away":"Beta","home_key":"a","away_key":"b",
                          "start":(now-timedelta(days=i+1)).isoformat(),"status":"finished","score":[100,90],
                          "box":{"players":players,"periods":[{"label":"Q1","home":home,"away":20}]}})
        tomorrow=(now.astimezone(ZoneInfo("America/Bogota"))+timedelta(days=1)).replace(hour=20,minute=0,second=0,microsecond=0)
        games.append({"id":"fixture-tomorrow","home":"Alpha","away":"Beta","home_key":"a","away_key":"b","start":tomorrow.isoformat(),"status":"upcoming"})
        with db_session(target) as db:
            db.execute("CREATE TABLE model_cache(name TEXT PRIMARY KEY,updated TEXT,data TEXT)")
            db.execute("INSERT INTO model_cache VALUES (?,?,?)",("gd-supplemental-v1-sportscore-nba-data",now.isoformat(),json.dumps({"games":games,"partial":False})))
            db.execute("""CREATE TABLE golden_player_prop_observations(source TEXT,event_id TEXT,observed_at TEXT,start_time TEXT,
                home_team TEXT,away_team TEXT,metric TEXT,player TEXT,line REAL,payload TEXT)""")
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
                            for suffix in ("options","catalog","series","props","board"):
                                assert unauth.request.get(url+suffix).status==401
                            unauth.close()
                            for width in (320,390,1440):
                                context=browser.new_context(viewport={"width":width,"height":950},
                                    http_credentials={"username":"admin","password":PASSWORD})
                                page=context.new_page();errors=[]
                                page.on("pageerror",lambda error:errors.append(str(error)))
                                page.goto(url)
                                expect(page.locator("#subject")).to_have_text("Alpha")
                                expect(page.locator("#chart .sample")).to_have_count(10)
                                page.locator('#board-days button[data-value="1"]').click()
                                expect(page.locator("#board .fixture")).to_have_count(1)
                                expect(page.locator("#board .fixture>h3")).to_contain_text("Alpha — Beta")
                                page.select_option("#board-streak","5")
                                expect(page.locator("#board .trendcard")).to_have_count(0)
                                page.select_option("#board-streak","all")
                                expect(page.locator("#board .trendcard")).to_have_count(2)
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
                                page.select_option("#metric","pra")
                                page.locator("#line").fill("28.5")
                                expect(page.locator("#summary .primary strong")).to_have_text("100%")
                                expect(page.locator("#chart .sample")).to_have_count(10)
                                expect(page.locator("#streak-strip")).to_contain_text("10 seguidos")
                                expect(page.locator("#shotmix")).to_be_visible()
                                expect(page.locator("#mix-coverage")).to_contain_text("10 de 10 partidos")
                                expect(page.locator("#mix-rows tr")).to_have_count(3)
                                expect(page.locator("#mix-rows tr").first).to_contain_text("10 pts")
                                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                                assert not errors,errors
                                print(f"Golden Trends {width}px: OK",flush=True)
                                context.close()
                        finally:browser.close()
                finally:server.shutdown();thread.join(timeout=5);server.server_close()
if __name__=="__main__":main()

