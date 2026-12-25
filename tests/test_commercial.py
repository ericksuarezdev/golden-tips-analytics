import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from app import create_app
from app.db import db_session

class CommercialTests(unittest.TestCase):
    def setUp(self):
        self.env=patch.dict(os.environ,{"APP_PASSWORD":"a-private-admin-password","AUTO_SYNC":"0"})
        self.env.start()
        self.tmp=tempfile.TemporaryDirectory()
        root=Path(self.tmp.name)
        self.app=create_app({"TESTING":True,"COMMERCIAL_ENABLED":True,"PUBLIC_REAL_DATA":False,"COMMERCIAL_API_REAL":False,
                             "DATABASE_TARGET":str(root/"real.db"),"DEMO_TARGET":str(root/"demo.db"),"SECRET_KEY":"test-only-secret"})
        self.c=self.app.test_client()
    def tearDown(self):
        self.tmp.cleanup()
        self.env.stop()
    def token(self,c=None):
        c=c or self.c
        c.get("/inicio")
        with c.session_transaction() as s: return s["csrf"]
    def post(self,path,fields,c=None):
        c=c or self.c
        with c.session_transaction() as s: token=s.get("csrf")
        return c.post(path,data={**fields,"_csrf":token or self.token(c)})
    def register(self,c=None):
        return self.post("/registro",{"username":"sportsfan","password":"a-private-user-password","consent":"yes"},c)
    def admin(self,c=None):
        return self.post("/acceso",{"username":"admin","password":"a-private-admin-password"},c)
    def test_portal_and_readonly_access(self):
        self.assertEqual(self.c.get("/").location,"/inicio")
        self.assertIn(b"Calendario",self.c.get("/explorar?sport=nba").data)
        self.assertEqual(self.c.get("/api/analytics/overview").status_code,401)
        self.assertEqual(self.c.get("/api/").location,"/acceso")
        self.assertEqual(self.register().status_code,302)
        self.assertIn(b"sportsfan",self.c.get("/mi-cuenta").data)
        self.assertEqual(self.c.get("/api/").status_code,200)
        headers={"X-Data-Mode":"demo"}
        self.assertEqual(self.c.get("/api/analytics/overview",headers=headers).status_code,200)
        self.assertEqual(self.c.get("/api/analytics/overview").status_code,403)
        self.assertEqual(self.c.get("/api/v4/accounts",headers=headers).status_code,403)
        self.assertEqual(self.c.get("/api/providers/football/fixtures",headers=headers).status_code,403)
        self.assertEqual(self.c.post("/api/events",json={},headers=headers).status_code,403)
        self.assertEqual(self.c.post("/api/v4/simulation",json={"home":1,"away":1},headers=headers).status_code,403)
        headers["X-CSRF-Token"]=self.token()
        self.assertEqual(self.c.post("/api/v4/simulation",json={"home":1,"away":1},headers=headers).status_code,403)
        self.assertEqual(self.c.get("/informe.csv").status_code,403)
    def test_registration_csrf_and_account_delete(self):
        self.assertEqual(self.c.post("/registro",data={}).status_code,403)
        self.register()
        with db_session(self.app.config["DATABASE_TARGET"]) as con:
            row=con.execute("SELECT * FROM commercial_users").fetchone()
            self.assertNotEqual(row["password_hash"],"a-private-user-password")
        self.assertEqual(self.post("/mi-cuenta",{"favorite":"nba"}).status_code,302)
        self.assertIn(b"nba",self.c.get("/mi-cuenta").data)
        self.assertEqual(self.post("/mi-cuenta/eliminar",{"password":"a-private-user-password"}).status_code,302)
        self.assertEqual(self.c.get("/mi-cuenta").status_code,403)
    def test_admin_and_campaigns(self):
        self.assertEqual(self.admin().status_code,302)
        self.assertEqual(self.c.get("/comercial").status_code,200)
        bad=self.post("/comercial",{"action":"sponsor","brand":"Test","headline":"Oferta","destination":"javascript:alert(1)","starts":"2020-01-01","ends":"2099-01-01"})
        self.assertIn(b"HTTPS",bad.data)
        self.assertEqual(self.post("/comercial",{"action":"sponsor","brand":"Marca prueba","headline":"Articulos deportivos","destination":"https://example.com/","starts":"2020-01-01","ends":"2099-01-01"}).status_code,302)
        anon=self.app.test_client()
        r=anon.get("/inicio")
        self.assertIn(b"Marca prueba",r.data)
        campaign=re.search(rb"/patrocinador/([a-f0-9]+)",r.data).group(1).decode()
        self.assertEqual(self.post("/patrocinador/"+campaign,{},anon).location,"https://example.com/")
        self.assertEqual(self.post("/comercial",{"action":"sponsor-toggle","id":campaign}).status_code,302)
        self.assertNotIn(b"Marca prueba",anon.get("/inicio").data)
        self.assertEqual(anon.get("/comercial/exportar.csv").status_code,403)
        self.assertIn(b"click",self.c.get("/comercial/exportar.csv").data)
        self.assertEqual(self.post("/comercial",{"action":"income","day":"2020-01-01","category":"Patrocinio","detail":"Acuerdo prueba","amount":"50000"}).status_code,302)
        self.assertIn(b"50000",self.c.get("/comercial/ingresos.csv").data)
    def test_partner_token_quota_and_revocation(self):
        self.admin()
        r=self.post("/comercial",{"action":"client","name":"Empresa prueba","limit":"2"})
        self.assertEqual(r.status_code,200)
        secret=re.search(rb"gta_[A-Za-z0-9_-]+",r.data).group(0).decode()
        with db_session(self.app.config["DATABASE_TARGET"]) as con: client=dict(con.execute("SELECT * FROM commercial_clients").fetchone())
        self.assertNotEqual(client["token_hash"],secret)
        anon=self.app.test_client()
        self.assertEqual(anon.get("/api/partner/v1/events").status_code,401)
        headers={"Authorization":"Bearer "+secret}
        for _ in range(2):
            r=anon.get("/api/partner/v1/events?sport=nba",headers=headers)
            self.assertEqual(r.status_code,200)
            self.assertEqual(r.json["mode"],"demo")
            self.assertTrue(r.json["events"])
        self.assertEqual(anon.get("/api/partner/v1/events",headers=headers).status_code,429)
        self.post("/comercial",{"action":"client-revoke","id":client["id"]})
        self.assertEqual(anon.get("/api/partner/v1/events",headers=headers).status_code,401)
    def test_existing_data_unchanged(self):
        self.admin()
        token=self.token()
        r=self.c.post("/api/events",json={"sport":"nba","league":"Private","home_team":"RealPrivate","away_team":"Other"},headers={"X-CSRF-Token":token})
        self.assertEqual(r.status_code,201)
        anon=self.app.test_client()
        self.assertNotIn(b"RealPrivate",anon.get("/explorar?sport=nba").data)
        self.assertEqual(self.c.get("/api/analytics/overview").json["total_events"],1)
