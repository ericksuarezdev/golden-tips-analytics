"""V7 presentation regression tests (no external providers)."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from app import create_app

class V7Tests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"APP_PASSWORD":"private-test-only-password","AUTO_SYNC":"0"})
        self.env.start()
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.app = create_app({"TESTING":True,"COMMERCIAL_ENABLED":True,"SECRET_KEY":"test-secret",
                               "PUBLIC_REAL_DATA":False,"DATABASE_TARGET":str(root/"real.db"),
                               "DEMO_TARGET":str(root/"demo.db")})
        self.c = self.app.test_client()
    def tearDown(self):
        self.tmp.cleanup()
        self.env.stop()
    def test_portal_assets_and_sports(self):
        r = self.c.get("/inicio")
        self.assertIn(b"elite-portal.css?v=10",r.data)
        for sport in ("football","nba"):
            self.assertIn(("sport-"+sport).encode(),r.data)
        for sport in ("tennis","nfl","nhl","mlb"):
            self.assertNotIn(("sport-"+sport).encode(),r.data)
        for path in ("elite-portal.css","elite-dashboard.css","assets/stadium.png"):
            with self.c.get("/static/"+path) as response:
                self.assertEqual(response.status_code,200)
    def test_admin_dashboard_and_mode_isolation(self):
        self.c.get("/inicio")
        with self.c.session_transaction() as session:
            token=session["csrf"]
        self.c.post("/acceso",data={"username":"admin","password":"private-test-only-password","_csrf":token})
        r=self.c.get("/api/")
        self.assertIn(b"elite-dashboard.css?v=10",r.data)
        self.assertIn(b'class="version">V10',r.data)
        demo=self.c.get("/api/analytics/overview",headers={"X-Data-Mode":"demo"}).json
        real=self.c.get("/api/analytics/overview",headers={"X-Data-Mode":"real"}).json
        self.assertGreater(demo["total_events"],0)
        self.assertEqual(real["total_events"],0)
        self.assertEqual(len(demo["coverage"]),6)
    def test_fixtures_and_tabs_are_in_served_script(self):
        with self.c.get("/static/v4.js") as r:
            for component in (b"fixtures-grid",b"data-window",b"v7Coverage",b"data-action"):
                self.assertIn(component,r.data)

if __name__=="__main__": unittest.main()
