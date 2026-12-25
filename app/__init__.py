import os
import hmac
from pathlib import Path
from datetime import timedelta
from flask import Flask, redirect, request, jsonify, Response, g, session
from werkzeug.security import check_password_hash
from app.db import db_session
from app.v4 import v4
from app.v8 import v8, init_v8
from app.v10 import v10
from app.match_stats import init_match_stats
from app.demo_v10 import seed_v10
from app.v4data import init_v4, seed_props
from dotenv import load_dotenv
from app.db import init_db
from app.routes import api
from app.analytics import analytics
from app.demo import seed_demo
from app.commercial import commercial, init_commercial, session_role, verify_csrf, throttle
from app.plans import api_requirement, plan_at_least
from app.launch import configured_sports, public_sports
from app.beta import configure as configure_beta

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

def create_app(test_config=None):
    if os.getenv("RENDER")=="true" and not os.getenv("APP_PASSWORD") and not test_config:
        raise RuntimeError("Configura APP_PASSWORD para proteger el servicio de Render.")
    app = Flask(__name__, static_folder="static",static_url_path="/static")
    app.config.update(SECRET_KEY=os.getenv("SECRET_KEY") or os.urandom(32),MAX_CONTENT_LENGTH=2*1024*1024)
    url=os.getenv("DATABASE_URL")
    path=Path(os.getenv("DATABASE_PATH","data/golden_tips.db"))
    if not path.is_absolute(): path=BASE_DIR/path
    demo=Path(os.getenv("DEMO_DATABASE_PATH","data/golden_demo.db"))
    if not demo.is_absolute(): demo=BASE_DIR/demo
    app.config.update(DATABASE_TARGET=url or str(path),DEMO_TARGET=str(demo))
    app.config.update(COMMERCIAL_ENABLED=os.getenv("COMMERCIAL_ENABLED","0")=="1",
        PUBLIC_REAL_DATA=os.getenv("PUBLIC_REAL_DATA","0")=="1", COMMERCIAL_API_REAL=os.getenv("COMMERCIAL_API_REAL","0")=="1",
        PUBLIC_BASE_URL=os.getenv("PUBLIC_BASE_URL",""), PUBLIC_CONTACT=os.getenv("PUBLIC_CONTACT",""),
        BETA_MODE=os.getenv("BETA_MODE","0")=="1",
        PUBLIC_INDEXING=os.getenv("PUBLIC_INDEXING","0")=="1",
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.getenv("RENDER")=="true" or os.getenv("SECURE_COOKIES")=="1",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8))
    if test_config: app.config.update(test_config)
    configure_beta(app)
    configured_sports(app)
    for key,default in (("STANDARD_PRICE_COP",9900),("PREMIUM_PRICE_COP",19900)):
        value=int(app.config.get(key,os.getenv(key,str(default))))
        if not 0<value<=10000000: raise ValueError("Precio del plan inválido.")
        app.config[key]=value
    if app.config["STANDARD_PRICE_COP"]>=app.config["PREMIUM_PRICE_COP"]: raise ValueError("El plan Premium debe superar el precio Estándar.")
    if app.config["BETA_MODE"] and not app.config["COMMERCIAL_ENABLED"]:
        raise RuntimeError("Activa el portal con ACTIVAR_BETA.bat o COMMERCIAL_ENABLED=1.")
    if app.config["COMMERCIAL_ENABLED"]:
        if len(os.getenv("APP_PASSWORD",""))<12 or (not app.config.get("TESTING") and len(os.getenv("SECRET_KEY",""))<32):
            raise RuntimeError("Modo comercial: configura APP_PASSWORD (12+) y SECRET_KEY (32+ caracteres).")
    if str(app.config["DATABASE_TARGET"]).startswith("postgres://"):
        app.config["DATABASE_TARGET"]=app.config["DATABASE_TARGET"].replace("postgres://","postgresql://",1)
    if str(app.config["DATABASE_TARGET"])==str(app.config["DEMO_TARGET"]) or (not str(app.config["DATABASE_TARGET"]).startswith("postgres") and Path(app.config["DATABASE_TARGET"]).resolve()==Path(app.config["DEMO_TARGET"]).resolve()):
        raise RuntimeError("La base real y demo deben ser distintas.")
    if not app.config["BETA_MODE"]:
        init_db(app.config["DATABASE_TARGET"])
        init_db(app.config["DEMO_TARGET"])
        seed_demo(app.config["DEMO_TARGET"])
        init_v4(app.config["DATABASE_TARGET"])
        init_v4(app.config["DEMO_TARGET"])
        seed_props(app.config["DEMO_TARGET"])
        init_v8(app.config["DATABASE_TARGET"])
        init_v8(app.config["DEMO_TARGET"])
        init_match_stats(app.config["DATABASE_TARGET"])
        init_match_stats(app.config["DEMO_TARGET"])
        seed_v10(app.config["DEMO_TARGET"])
    if app.config["COMMERCIAL_ENABLED"]:
        if app.config["BETA_MODE"] and not str(app.config["DATABASE_TARGET"]).startswith("postgresql://"):
            Path(app.config["DATABASE_TARGET"]).parent.mkdir(parents=True,exist_ok=True)
        init_commercial(app.config["DATABASE_TARGET"])
        app.register_blueprint(commercial)
    if not app.config["BETA_MODE"]:
        app.register_blueprint(v4,url_prefix="/api/v4")
        app.register_blueprint(v8,url_prefix="/api/v8")
        app.register_blueprint(v10,url_prefix="/api/v10")
        app.register_blueprint(api,url_prefix="/api")
        app.register_blueprint(analytics,url_prefix="/api/analytics")

    else:
        @app.get("/api/health")
        def beta_health():
            return jsonify(status="ok",app="Golden Tips Analytics",release="11.0.0",mode="openfootball")
        @app.get("/api/")
        def beta_panel():
            return redirect("/inicio")

    @app.before_request
    def guard():
        if app.config["BETA_MODE"]:
            if request.path.startswith("/static/") and request.path not in {"/static/assets/golden-logo.png","/static/assets/stadium.png","/static/commercial.css","/static/professional.css","/static/portal.js","/static/elite-portal.css","/static/archive.css"}:return "",404
            if request.blueprint=="commercial" and request.endpoint.split(".")[-1] not in {
                "landing","explore","coverage_page","login","register","logout","profile","delete_account","change_password",
                "privacy","terms","robots","sitemap","feedback","beta_admin","beta_review","recovery_create","recovery_reset","report"
            }:return "",404
            if request.path.startswith("/api/") and request.path not in ("/api/","/api/health"):return "",404
            if request.path=="/api/":return redirect("/inicio")
        password=os.getenv("APP_PASSWORD")
        g.role="admin"
        # Apply provider-mode guard before any role-specific early return.
        if request.method in {"POST","PUT","DELETE","PATCH"} and request.headers.get("Sec-Fetch-Site")=="cross-site":
            return jsonify(error="Origen no autorizado."),403
        if app.config["COMMERCIAL_ENABLED"]:
            if request.blueprint=="commercial" or request.path=="/" or request.path=="/api/health" or request.path.startswith("/static/"):
                return
            role=session_role()
            if role=="public_viewer":
                g.role=role
                if not throttle("viewer:"+session.get("username","unknown"),1000): return jsonify(error="Límite temporal de consultas."),429
                if request.path in {"/api/","/api/analytics/connections"}:
                    if request.path.endswith("connections"): return jsonify(database="Datos almacenados",providers=[],access_protected=True)
                    return
                if request.headers.get("X-Data-Mode")!="demo" and not app.config["PUBLIC_REAL_DATA"]:
                    return jsonify(error="Datos reales no habilitados para usuarios públicos."),403
                import re
                sport=request.args.get("sport","all")
                if sport!="all" and sport not in public_sports():
                    return jsonify(error="Este deporte no está habilitado para el lanzamiento."),400
                required=api_requirement(request.path)
                if not plan_at_least(required):
                    return jsonify(error="Consulta los planes para acceder a esta función.",required_plan=required),403
                allowed_get={"/api/sports","/api/events","/api/analytics/overview","/api/v4/props","/api/v4/players","/api/v4/intelligence","/api/v4/availability","/api/v8/standings/options","/api/v8/standings","/api/v8/walkforward","/api/v8/player-stats","/api/v8/team-catalog"}
                allowed_post={"/api/analytics/model/poisson","/api/analytics/model/elo","/api/analytics/model/margin","/api/analytics/market","/api/analytics/margin","/api/analytics/calibration","/api/v4/simulation"}
                if request.method in {"GET","HEAD"} and (request.path in allowed_get or re.fullmatch(r"/api/analytics/event/\d+",request.path) or re.fullmatch(r"/api/v10/match/\d+",request.path) or request.path=="/api/v10/player"): return
                if request.method=="POST" and request.path in allowed_post:
                    verify_csrf()
                    return
                return jsonify(error="Acceso reservado al administrador."),403
            if role=="admin":
                if request.headers.get("X-Data-Mode")=="demo" and request.path.startswith("/api/providers/"):
                    return jsonify(error="Cambia a Datos reales para consultar proveedores."),400
                if request.method in {"POST","PUT","PATCH","DELETE"}: verify_csrf()
                return
            if request.path=="/api/" and not request.authorization: return redirect("/acceso")
            if not request.authorization: return jsonify(error="Inicia sesión."),401
        if password and request.path!="/api/health":
            auth=request.authorization
            if not auth:
                return Response("Introduce tus credenciales de Golden Tips.",401,{"WWW-Authenticate":'Basic realm="Golden Tips"'})
            if auth.type!="basic" or len(auth.password or "")>256 or len(auth.username or "")>150:
                return Response("Credenciales incorrectas.",401,{"WWW-Authenticate":'Basic realm="Golden Tips"'})
            if app.config["COMMERCIAL_ENABLED"] and not throttle("basic",300):
                return jsonify(error="Límite temporal de acceso."),429
            if not hmac.compare_digest((auth.password or "").encode(),password.encode()):
                with db_session(app.config["DATABASE_TARGET"]) as con:
                    user=con.execute("SELECT * FROM accounts WHERE username=?",(auth.username or "",)).fetchone()
                if not user or not check_password_hash(user["password_hash"],auth.password or ""):
                    return Response("Credenciales incorrectas.",401,{"WWW-Authenticate":'Basic realm="Golden Tips"'})
                g.role=user["role"]
        if g.role!="admin" and request.path.startswith(("/api/v4/accounts","/api/v4/backup","/api/v8/quality","/api/v8/reconciliation","/api/v8/operations")):
            return jsonify(error="Se requiere acceso de administrador."),403
        if g.role=="viewer" and (request.method not in {"GET","HEAD","OPTIONS"} or request.path.startswith("/api/providers/")):
            return jsonify(error="Tu rol permite solo lectura."),403
        if request.method in {"POST","PUT","DELETE","PATCH"}:
            origin=request.headers.get("Origin")
            if origin and origin.rstrip("/") != request.host_url.rstrip("/") and request.headers.get("Sec-Fetch-Site")!="same-origin":
                return jsonify(error="Origen no autorizado."),403
        if request.headers.get("X-Data-Mode")=="demo" and request.path.startswith("/api/providers/"):
            return jsonify(error="Cambia a Datos reales para consultar proveedores."),400

    @app.after_request
    def headers(response):
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["Referrer-Policy"]="same-origin"
        if request.path.startswith("/api/") or (app.config["COMMERCIAL_ENABLED"] and not request.path.startswith("/static/")): response.headers["Cache-Control"]="no-store"
        response.headers["X-Frame-Options"]="DENY"
        response.headers["Permissions-Policy"]="camera=(), microphone=(), geolocation=()"
        if (app.config["COMMERCIAL_ENABLED"] and request.blueprint=="commercial") or request.path in {"/api/","/static/index.html"}:
            response.headers["Content-Security-Policy"]="default-src 'self'; media-src 'self' blob:; img-src 'self' https:; style-src 'self' 'unsafe-inline'; form-action 'self' https:; frame-ancestors 'none'; base-uri 'none'"
            response.headers["Referrer-Policy"]="no-referrer"
        return response

    @app.errorhandler(413)
    def too_large(_): return jsonify(error="La solicitud supera 2 MB."),413
    @app.errorhandler(500)
    def server_error(_): return jsonify(error="Error interno; revisa el registro del servidor."),500
    @app.route("/")
    def home(): return redirect("/inicio" if app.config["COMMERCIAL_ENABLED"] else "/api/")
    if not app.config["BETA_MODE"] and not app.config.get("TESTING") and os.getenv("AUTO_SYNC","1")=="1":
        from app.automation import start_scheduler
        start_scheduler(app)
    return app
