import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from app.db import db_session
from golden_data import nba_catalog as c

class CatalogTests(unittest.TestCase):
    def test_pagination_and_filters(self):
        rows=[dict(pid=str(i),name=f"Jóse {i:03d}",team="OKC",gp=int(i%2==0)) for i in range(753)]
        result=[]
        for n in range(1,33):
            data,count,page,pages=c.select_page(rows,"jose okc",n)
            self.assertEqual((count,page,pages),(753,n,32))
            result.extend(r["pid"] for r in data)
        self.assertEqual(len(set(result)),753)
        self.assertEqual(c.select_page(rows,"nobody")[1],0)
        self.assertEqual(c.select_page(rows,"",only_played=True)[1],377)
        self.assertEqual(c.select_page(rows,"",999)[2],32)
        historic=[dict(player="Jóse",team="City A",games=7),dict(player="Jóse",team="City B",games=12)]
        self.assertEqual(c.select_page(historic,"jose",model=False)[1],2)

    def test_persistent_checksum_and_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            target=str(Path(tmp)/"model.db")
            rows=[dict(pid=str(i),name=f"Player {i}",team="OKC",gp=int(i<500),
                       poss=10,net=1,offense=2,defense=-1,status="active") for i in range(753)]
            parts={}
            with db_session(target) as db:
                db.execute("CREATE TABLE model_cache(name TEXT PRIMARY KEY,updated TEXT NOT NULL,data TEXT NOT NULL)")
                for i in range(0,753,60):
                    key=f"{c.PREFIX}-{i//60:02d}"
                    body=json.dumps(rows[i:i+60])
                    parts[key]=hashlib.md5(body.encode(),usedforsecurity=False).hexdigest()
                    db.execute("INSERT INTO model_cache VALUES (?,?,?)",(key,"2027-01-01",body))
                m=dict(archive_sha256=c.SHA256,source=c.SOURCE,version="LOKI v3.3 R2",
                       cutoff="2026-12-20",license=c.LICENSE,count=753,parts=parts)
                db.execute("INSERT INTO model_cache VALUES (?,?,?)",(c.PREFIX+"-manifest","2027-01-01",json.dumps(m)))
            self.assertEqual(len(c.luma_rows(target)),753)
            c.luma_rows.cache_clear()
            with db_session(target) as db: db.execute("UPDATE model_cache SET data='[]' WHERE name=?",(c.PREFIX+"-00",))
            with self.assertRaises(ValueError): c.luma_rows(target)
            c.luma_rows.cache_clear()

    def test_illustrations_require_id_and_name(self):
        self.assertEqual(len(c.EDITORIAL),59)
        slots = {(c.SHEETS.get(pid, "01"), pos) for pid, (_, pos) in c.EDITORIAL.items()}
        self.assertEqual(len(slots), len(c.EDITORIAL))
        self.assertEqual(c.SHEETS["1630178"], "04")
        for sheet, _ in slots:
            asset = Path(__file__).resolve().parents[1] / "public" / f"nba-golden-{sheet}.webp"
            self.assertEqual(asset.read_bytes()[8:12], b"WEBP")
        for pid,(name,pos) in c.EDITORIAL.items():
            self.assertEqual(c.editorial_position(dict(pid=pid,name=name)),pos)
            self.assertIsNone(c.editorial_position(dict(pid=pid,name="wrong")))
            self.assertIsNone(c.editorial_position(dict(name=name)))

    def test_render_catalog_links_and_assets(self):
        from flask import Flask, render_template
        app=Flask(__name__,template_folder=str(Path(__file__).resolve().parents[1]/"public"))
        app.add_url_rule("/datos/", endpoint="supplemental",view_func=lambda: "")
        with app.test_request_context():
            html=render_template("nba_catalog.html",model=True,number=1,pages=1,
                cards=[dict(display_name="Stephen Curry",editorial="100% 0%",pid="201939",
                            net=1,offense=2,defense=-1,team="GSW",gp=2,poss=100)])
            self.assertIn("background-position:100% 0%",html)
            self.assertIn("ventana=20",html)
            self.assertIn("jugador=Stephen+Curry",html)

    def test_arc_season_integrity(self):
        for year in c.ARC:
            with self.assertRaises(ValueError):
                c.decode_arc("{}",year)

    def test_historical_model_template(self):
        from flask import Flask, render_template
        app=Flask(__name__,template_folder=str(Path(__file__).resolve().parents[1]/"public"))
        app.add_url_rule("/datos/", endpoint="supplemental",view_func=lambda: "")
        with app.test_request_context():
            html=render_template("nba_catalog.html",model=True,arc=True,source="2024-25",number=1,pages=1,
                cards=[dict(display_name="Example",pid="123",net=1,offense=2,defense=-1,team="GSW")])
            self.assertIn("Impacto ARC",html)
            self.assertNotIn("Partidos al corte",html)
            self.assertNotIn("posesiones al corte",html)

    def test_recent_card(self):
        from flask import Flask, render_template
        app=Flask(__name__,template_folder=str(Path(__file__).resolve().parents[1]/"public"))
        app.add_url_rule("/datos/", endpoint="supplemental",view_func=lambda: "")
        with app.test_request_context():
            row=dict(name="Example",team="Team",count=1,pts=0,reb=3,ast=4,minutes=15,
                     games=[dict(day="30/12/2026",opponent="Opponent",pts=0,reb=3,ast=4,minutes=15)])
            html=render_template("nba_catalog.html",model=True,recent=True,number=1,pages=1,
                                 cards=[c.decorate(row,True)])
            self.assertIn("0 pts · 3 reb · 4 ast",html)
            self.assertIn("Opponent",html)
            self.assertNotIn("Impacto neto proyectado",html)
            self.assertNotIn("avatar art",html)

    def test_components(self):
        row=dict(net=1,shooting=1.1,playmaking=-.1,ball_security=0,off_rebounding=0,
                 def_rebounding=0,defense_skill=0,lineups_o=0,lineups_d=0)
        c.validate_skills(row)
        for bad in (float("nan"),3):
            with self.assertRaises(ValueError):
                c.validate_skills(dict(row,shooting=bad))

    def test_manual_lines(self):
        from golden_data.manual_line import filters,observed
        cfg=filters(dict(line="1,5",metric="tpm",window="5"))
        games=[dict(tpm=i,tpa=4) for i in (0,1,2,3)]+[{},dict(tpm=4,tpa=5)]
        a=observed(games,cfg)
        self.assertEqual((a["hits"],a["n"],a["missing"],a["mean"]),(2,4,1,1.5))
        b=observed(games,dict(cfg,side="under",line=2))
        self.assertEqual((b["hits"],b["ties"]),(2,1))
        for v in ("nan","-2","inf","0.7"):
            self.assertTrue(filters(dict(line=v))["invalid"])
        self.assertEqual(observed([dict(pts=2,ast=1)],dict(cfg,metric="pra"))["n"],0)

    def test_manual_chart(self):
        from flask import Flask,render_template
        from golden_data.manual_line import filters,observed,METRICS
        app=Flask(__name__,template_folder=str(Path(__file__).resolve().parents[1]/"public"))
        app.add_url_rule("/datos/", endpoint="supplemental",view_func=lambda: "")
        app.add_url_rule("/archivo/jugadores/nba/",endpoint="nba_catalog",view_func=lambda: "")
        cfg=filters(dict(metric="ast",line="2.5",window="5"))
        games=[dict(pts=0,reb=0,ast=3,minutes=15)]
        with app.test_request_context():
            html=render_template("nba_catalog.html",source="recent",recent=True,model=True,number=1,pages=2,
                cfg=cfg,metrics=METRICS,cards=[dict(games=games,analysis=observed(games,cfg))])
            self.assertIn("1/1 (100.0 %)",html)
            self.assertIn("line=2.5",html)
            self.assertIn('class="hit"',html)

class RecentStatsTests(unittest.TestCase):
    def test_derived_metrics_and_missing_values(self):
        from golden_data.manual_line import filters, observed
        sample = dict(pts=15, reb=4, ast=6, fga=11, fgm=6, stl=1, blk=0)
        for metric, expected in dict(missed=5, stocks=1, pr=19, pa=21, ra=10, pra=25).items():
            cfg = filters(dict(metric=metric, venue="away"))
            result = observed([sample, {}, dict(fga=1,fgm=3)], cfg)
            self.assertEqual((result["mean"], result["n"], cfg["venue"]), (expected,1,"away"))
        self.assertEqual(filters({"venue":"unknown"})["venue"],"all")

    def test_hapm_does_not_show_forecasts(self):
        from flask import Flask, render_template
        for source in c.HAPM:
            with self.assertRaises(ValueError):
                c.decode_hapm("{}", source)
        app = Flask(__name__, template_folder=str(Path(__file__).resolve().parents[1]/"public"))
        app.add_url_rule("/datos/", endpoint="supplemental", view_func=lambda: "")
        with app.test_request_context():
            html = render_template("nba_catalog.html", model=True, hapm=True, source="hapm-2025-26",
                number=1, pages=1, cards=[dict(display_name="Example", pid="1", net=2,
                offense=3, defense=-1, team="GSW", poss=123)])
            self.assertIn("123</strong><small>Posesiones", html)
            self.assertNotIn("Impacto neto proyectado", html)
            self.assertIn('value="hapm-2025-26" selected', html)
