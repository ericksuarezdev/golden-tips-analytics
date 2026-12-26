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
        server = make_server("127.0.0.1", 0, app, threaded=True)
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        for width, sport, title in [(390, "nba", "Dashboard Principal"),
                                    (1366, "football", "Dashboard Principal")]:
            with TemporaryDirectory() as profile:
                result = subprocess.run([
                    chrome, "--headless", "--disable-gpu", "--no-first-run",
                    "--user-data-dir=" + profile, f"--window-size={width},840",
                    "--virtual-time-budget=12000", "--dump-dom",
                    f"http://127.0.0.1:{server.server_port}/?sport={sport}"
                ], capture_output=True, text=True, timeout=60)
                dom = result.stdout
                print("Archive browser", sport, width, dom.count('data-screen="'))
                self.assertTrue(title in dom, dom[-650:] + result.stderr[-200:])
                self.assertTrue('class="duel"' in dom)
                self.assertTrue('Golden Radar' in dom)
                self.assertTrue('class="trend"' in dom)
                self.assertEqual(dom.count('data-screen="'), 16)
                self.assertTrue('id="seasonSim"' in dom)
