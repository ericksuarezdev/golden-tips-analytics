import os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from app import create_app
from app.open_archive import read,LEAGUES,SEASONS
from app.db import db_session

class OpenBetaTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        env=patch.dict(os.environ,{"APP_PASSWORD":"test-admin-pass-123","AUTO_SYNC":"1"})
        env.start();self.addCleanup(env.stop)
        self.target=str(Path(tmp.name)/"data"/"private.db")
        self.app=create_app(dict(TESTING=True,BETA_MODE=True,COMMERCIAL_ENABLED=True,SECRET_KEY="test",
            DATABASE_TARGET=self.target,DEMO_TARGET=str(Path(tmp.name)/"demo.db"),PUBLIC_REAL_DATA=True,COMMERCIAL_API_REAL=True))
        self.c=self.app.test_client()
    def post(self,url,**fields):
        with self.c.session_transaction() as s:token=s["csrf"]
        return self.c.post(url,data={"_csrf":token,**fields})
    def join(self):
        self.c.get("/registro")
        self.assertEqual(self.post("/registro",username="testuser",password="viewer-pass-test-123",consent="yes").status_code,302)
    def test_bundled_data(self):
        self.assertEqual(sum(len(read(s,k)) for s in SEASONS for k in LEAGUES),3380)
        for s in SEASONS:
            for k in LEAGUES:
                r=self.c.get("/inicio",query_string={"league":k,"season":s})
                self.assertEqual(r.status_code,200)
                self.assertIn(b"OpenFootball",r.data)
                self.assertNotIn(b"ESPN",r.data)
                self.assertNotIn(b"NBA",r.data)
                self.assertIn(b"Simular un partido",r.data)
        self.assertEqual(self.c.get("/inicio?league=../../etc").status_code,400)
        self.assertIn(b"3380",self.c.get("/cobertura").data)
    def test_no_legacy_api_or_demo(self):
        self.assertFalse(self.app.config["PUBLIC_REAL_DATA"])
        self.assertFalse(self.app.config["COMMERCIAL_API_REAL"])
        self.assertFalse(Path(self.app.config["DEMO_TARGET"]).exists())
        self.join()
        for path in ["/api/providers/football/fixtures","/api/events","/api/analytics/overview","/api/v10/match/1","/partido/1","/static/index.html","/planes","/comercial","/desarrolladores"]:
            self.assertEqual(self.c.get(path).status_code,404,path)
        self.assertEqual(self.post("/solicitar-plan/standard").status_code,404)
        self.assertEqual(self.c.get("/comercial/beta").status_code,403)
        r=self.c.get("/informe.csv?season=2024-25&league=en.1")
        self.assertEqual(r.data.count(b"OpenFootball CC0"),380)
        self.assertNotIn(b"demo",r.data)
    def test_feedback(self):
        self.join()
        self.c.get("/mi-cuenta");self.c.get("/inicio")
        self.assertEqual(self.c.post("/sugerencias",data={"message":"invalid"}).status_code,403)
        self.assertEqual(self.post("/sugerencias",message="Un comentario de prueba",rating="4",category="feature").status_code,302)
        self.assertIn(b"Un comentario de prueba",self.c.get("/sugerencias").data)
        with db_session(self.target) as con:
            self.assertEqual(con.execute("SELECT count(*) as n FROM beta_activity").fetchone()["n"],1)
            rid=con.execute("SELECT id FROM beta_feedback").fetchone()["id"]
        self.post("/salir");self.c.get("/acceso")
        self.post("/acceso",username="admin",password="test-admin-pass-123")
        self.assertEqual(self.c.get("/comercial/beta").status_code,200)
        self.assertEqual(self.post("/comercial/beta/"+rid,status="resolved").status_code,302)
