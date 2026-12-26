import unittest
from werkzeug.test import Client
from run import app


class PublicEntry(unittest.TestCase):
    def test_isolated_archive(self):
        c = Client(app)
        self.assertIn(b'/archivo/', c.get('/').data)
        self.assertIn(b'let view="radar"', c.get('/radar/').data)
        for path in ('', 'archive.js', 'stitch-theme.css', 'seasons.js'):
            with c.get('/archivo/' + path) as response:
                self.assertEqual(response.status_code, 200)
        for path in ('/api/intelligence/v1/coverage', '/archivo/golden-data/players',
                     '/archivo/golden-data/upcoming', '/archivo/../run.py'):
            self.assertEqual(c.get(path).status_code, 404)
        path = '/archivo/golden-data/seasons'
        self.assertEqual(c.post(path).status_code, 405)
        items = c.get(path).json['seasons']
        for nba in (False, True):
            item = next(i for i in items if i['competition_id'].startswith('nba') == nba)
            result = c.get('/archivo/golden-data/season', query_string={
                'league': item['competition_id'], 'season': item['season']})
            self.assertEqual(len(result.json['matches']), item['total'])
            self.assertTrue(result.json['teams'])
            self.assertTrue(result.json['credit'])

    def test_browser(self):
        import shutil
        import subprocess
        from tempfile import TemporaryDirectory
        from threading import Thread
        from werkzeug.serving import make_server
        chrome = shutil.which("google-chrome")
        if not chrome:
            self.skipTest("Chrome unavailable")
        from werkzeug.wrappers import Response
        # Append the interaction harness only inside this ephemeral test server.
        harness = r"""
        function exercise(){
          const q=s=>document.querySelector(s);
          if(!q("#matchList button")||!q("#forecast .distribution"))return;
          observer.disconnect();
          const click=s=>q(s).click();
          const check=(ok,name)=>{if(!ok)throw Error(name)};
          const open=i=>click('aside [data-view="'+i+'"]');
          try {
            const key=(el,key)=>el.dispatchEvent(new KeyboardEvent("keydown",{key,bubbles:true}));
            const query=q("#query"), hits=q("#hits");
            query.focus();
            query.value="á";
            query.dispatchEvent(new Event("input",{bubbles:true}));
            const choices=hits.querySelectorAll("button");
            check(choices.length===8,"accent folding and result cap");
            key(query,"ArrowDown");
            check(document.activeElement===choices[0],"search focus");
            key(choices[0],"Escape");
            check(hits.hidden&&document.activeElement===query,"dismiss search");
            query.value="";
            query.dispatchEvent(new Event("input",{bubbles:true}));
            check(hits.hidden&&!hits.childElementCount,"empty query");
            if(innerWidth<=850){
              const trigger=q("#moreBtn"), menu=q("#more");
              click("#moreBtn");
              check(trigger.getAttribute("aria-expanded")==="true"&&menu.contains(document.activeElement),"open more");
              check(menu.getBoundingClientRect().top>=0&&menu.getBoundingClientRect().bottom<=innerHeight,"menu bounds");
              check(q('#more [data-view="11"]').getBoundingClientRect().height>=44,"touch target");
              key(document.activeElement,"Escape");
              check(menu.hidden&&document.activeElement===trigger,"close more");
              click("#moreBtn");click('#more [data-view="11"]');
              check(menu.hidden&&trigger.getAttribute("aria-expanded")==="false"&&document.activeElement===q("#pageTitle"),"mobile navigation");
            }
            open(1);click('[data-inspect="1"]');click('[data-transfer="9"]');
            check(!q('[data-screen="9"]').hidden,"simulation");
            const sum=[...document.querySelectorAll("#forecast .distribution i")].reduce((n,e)=>n+parseFloat(e.style.width),0);
            check(Math.abs(sum-100)<0.001,"distribution");
            open(1);click('[data-transfer="6"]');check(q("#comparison svg"),"radar");
            open(3);click('[data-scope="1"]');check(q("#ranked tbody tr"),"table");
            open(7);click('[data-person="1"]');click('[data-vs="1"]');
            check(q("#gtaPlayerA").value==="1","player");
            open(11);
            for(const n of ["5","10","20"]){
              q("#formCount").value=n;
              q("#formCount").dispatchEvent(new Event("change",{bubbles:true}));
              check(q("#recentPanel tbody").rows.length===Number(n),"sample "+n);
            }
            q("#formVenue").value="home";
            q("#formVenue").dispatchEvent(new Event("change",{bubbles:true}));
            check([...document.querySelectorAll("#recentPanel tbody tr")].every(r=>r.cells[3].textContent==="Local"),"home filter");
            open(12);check(q(".curve"),"calibration");
            open(13);check(q('[data-screen="13"] .duo'),"favorites");
            open(0);
            check(q("#pageTitle").textContent===q("#competition").selectedOptions[0].textContent,"competition title");
            const board=q("#scoreboard"), first=board.textContent;
            click('[data-step="1"]');
            check(q('[data-match="1"]').getAttribute("aria-current")==="true" && board.textContent!==first,"next result");
            click('[data-match="0"]');
            check(board.textContent===first && q("#scoreboard")===board,"restore result in place");
            check(document.documentElement.scrollWidth<=innerWidth,"dashboard width");
            document.body.dataset.tested="complete";
          } catch(err){document.body.dataset.tested=String(err);}
        }
        const observer=new MutationObserver(exercise);
        observer.observe(document.body,{subtree:true,childList:true});
        """
        def check_app(environ, start_response):
            if environ["PATH_INFO"] == "/archivo/dashboard-live.js":
                with Client(app).get(environ["PATH_INFO"]) as response:
                    return Response(response.data + harness.encode(), mimetype="text/javascript")(environ, start_response)
            return app(environ, start_response)
        server = make_server("127.0.0.1", 0, check_app, threaded=True)
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        for width, sport, title in [(320, "football", "Resumen de temporada"), (390, "nba", "Resumen de temporada"),
                                    (1366, "football", "Resumen de temporada")]:
            with TemporaryDirectory() as profile:
                result = subprocess.run([
                    chrome, "--headless", "--disable-gpu", "--no-first-run",
                    "--user-data-dir=" + profile, f"--window-size={width},840",
                    "--virtual-time-budget=12000", "--dump-dom",
                    f"http://127.0.0.1:{server.server_port}/?sport={sport}"
                ], capture_output=True, text=True, timeout=60)
                dom = result.stdout
                print("Archive browser", sport, width, dom.count('data-screen="'))
                import re
                outcome = re.search(r'data-tested="([^"]+)"', dom)
                self.assertEqual(outcome[1] if outcome else "missing", "complete", result.stderr[-250:])
                self.assertTrue(title in dom, dom[-650:] + result.stderr[-200:])
                self.assertTrue('class="duel"' in dom)
                self.assertTrue('Golden Radar' in dom)
                self.assertTrue('class="trend"' in dom)
                self.assertEqual(dom.count('data-screen="'), 16)
                self.assertTrue('id="seasonSim"' in dom)

    def test_validation_summary(self):
        from app.engine.intelligence import validation_details
        result = validation_details([(0.21, 1), (0.29, 0), (0.9, 1)],
                                    ["2025-01-01", "2025-01-05", "2025-02-01"])
        self.assertEqual([g["n"] for g in result["calibration"]], [2, 1])
        self.assertAlmostEqual(result["calibration"][0]["predicted"], .25)
        self.assertEqual(result["calibration"][0]["observed"], .5)
        self.assertEqual([m["accuracy"] for m in result["monthly"]], [.5, 1])
        self.assertGreater(result["log_loss"], 0)
