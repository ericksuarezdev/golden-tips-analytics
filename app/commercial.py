"""Commercial portal: first-party aggregate metrics, free accounts and licensed API."""
import csv
import hashlib
import hmac
import io
import os
import re
import secrets
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlsplit
from flask import (Blueprint, Response, abort, current_app, g, jsonify, redirect,
                   render_template, request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash
from app.db import db_session
from app.launch import public_sports, public_labels, sport_clause
from app.plans import PLANS, SCHEMA as PLAN_SCHEMA, entitlement, viewer_plan, plan_at_least, today_co
from app.analytics import event_to_dict, timestamp
from app.team_logos import enrich
from app.professional import (query_schedule, historical, present, local_day, STATUS_LABELS, coverage, favorite_key, state_of)

commercial = Blueprint("commercial", __name__)
SPORTS = {"all":"Todos","football":"Fútbol","nba":"NBA","tennis":"Tenis","nfl":"NFL","nhl":"NHL","mlb":"MLB"}
SCHEMA = [
    """CREATE TABLE IF NOT EXISTS commercial_users (
        username TEXT PRIMARY KEY, password_hash TEXT NOT NULL, created TEXT NOT NULL,
        session_key TEXT NOT NULL, favorite TEXT NOT NULL DEFAULT 'all')""",
    """CREATE TABLE IF NOT EXISTS commercial_favorites (username TEXT NOT NULL REFERENCES commercial_users(username) ON DELETE CASCADE, event_key TEXT NOT NULL, PRIMARY KEY(username,event_key))""",
    """CREATE TABLE IF NOT EXISTS commercial_metrics (
        day TEXT NOT NULL, metric TEXT NOT NULL, item TEXT NOT NULL, total INTEGER NOT NULL,
        PRIMARY KEY(day,metric,item))""",
    """CREATE TABLE IF NOT EXISTS commercial_sponsors (
        id TEXT PRIMARY KEY, brand TEXT NOT NULL, headline TEXT NOT NULL, description TEXT NOT NULL,
        destination TEXT NOT NULL, starts TEXT NOT NULL, ends TEXT NOT NULL, active INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS commercial_income (
        id TEXT PRIMARY KEY, day TEXT NOT NULL, category TEXT NOT NULL, detail TEXT NOT NULL,
        amount_cop BIGINT NOT NULL, created TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS commercial_clients (
        id TEXT PRIMARY KEY, name TEXT NOT NULL, token_hash TEXT NOT NULL UNIQUE,
        daily_limit INTEGER NOT NULL, active INTEGER NOT NULL, created TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS commercial_limits (
        bucket TEXT NOT NULL, period TEXT NOT NULL, total INTEGER NOT NULL, PRIMARY KEY(bucket,period))""",
]

def init_commercial(target):
    with db_session(target) as con:
        from app.account_v10 import SCHEMA as ACCOUNT_SCHEMA
        from app.beta import SCHEMA as BETA_SCHEMA
        for statement in [*SCHEMA, PLAN_SCHEMA, *ACCOUNT_SCHEMA, *BETA_SCHEMA]: con.execute(statement)

def database():
    return db_session(current_app.config["DATABASE_TARGET"])

def now_day():
    return date.today().isoformat() if current_app.config.get("TESTING") else (datetime.now(timezone.utc)-timedelta(hours=5)).date().isoformat()

def csrf():
    if not session.get("csrf"): session["csrf"]=secrets.token_urlsafe(32)
    return session["csrf"]

def verify_csrf():
    actual=request.form.get("_csrf") or request.headers.get("X-CSRF-Token") or ""
    expected=session.get("csrf","")
    if not expected or not hmac.compare_digest(actual.encode(),expected.encode()): abort(403)

def fingerprint(value):
    key=current_app.config["SECRET_KEY"]
    if isinstance(key,str): key=key.encode()
    return hmac.new(key,str(value).encode(),hashlib.sha256).hexdigest()

def reserve(bucket,period,maximum):
    with database() as con:
        con.execute("INSERT INTO commercial_limits VALUES(?,?,0) ON CONFLICT DO NOTHING",(bucket,period))
        changed=con.execute("UPDATE commercial_limits SET total=total+1 WHERE bucket=? AND period=? AND total<?",(bucket,period,maximum)).rowcount
        # All periods start with ISO date: bounded retention.
        con.execute("DELETE FROM commercial_limits WHERE period<?",((datetime.now(timezone.utc)-timedelta(days=3)).date().isoformat(),))
    return changed==1

def throttle(kind,maximum=10):
    # No raw IP stored. Remote address may represent a shared proxy: conservative fallback.
    period=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H")
    return reserve(kind+":"+fingerprint(request.remote_addr or "unknown"),period,maximum)

def metric(kind,item):
    with database() as con:
        con.execute("""INSERT INTO commercial_metrics VALUES(?,?,?,1)
          ON CONFLICT(day,metric,item) DO UPDATE SET total=commercial_metrics.total+1""",(now_day(),kind,item))

def public_real():
    return bool(current_app.config.get("PUBLIC_REAL_DATA"))

def public_target():
    return current_app.config["DATABASE_TARGET" if public_real() else "DEMO_TARGET"]

def api_real():
    return public_real() and current_app.config.get("COMMERCIAL_API_REAL")

def session_role():
    role=session.get("role")
    if role=="admin":
        password=os.getenv("APP_PASSWORD") or ""
        if password and hmac.compare_digest(session.get("session_key",""),fingerprint("admin:"+password)): return "admin"
    elif role=="public_viewer":
        with database() as con:
            user=con.execute("SELECT session_key FROM commercial_users WHERE username=?",(session.get("username",""),)).fetchone()
        if user and hmac.compare_digest(user["session_key"],session.get("session_key","")): return role
    return None

def signin(role,username,key):
    session.clear()
    session.permanent=True
    session.update(role=role,username=username,session_key=key)
    csrf()

def admin_only():
    if session_role()!="admin": abort(403)

def user_only():
    if session_role()!="public_viewer": abort(403)

def form_text(name,maxlen=150,required=True):
    v=request.form.get(name,"").strip()
    if (required and not v) or len(v)>maxlen: raise ValueError("Revisa el campo "+name+".")
    return v

def valid_date(value):
    return date.fromisoformat(value).isoformat()

def valid_url(value):
    u=urlsplit(value)
    if (u.scheme!="https" or not u.hostname or "." not in u.hostname or u.username or u.password
            or any(c.isspace() or ord(c)<32 for c in value) or "\\" in value):
        raise ValueError("Usa una dirección HTTPS pública válida, sin credenciales.")
    return value

def get_events(target,sport="all",limit=60):
    if sport not in public_labels(): raise ValueError("Deporte no válido.")
    clause,args=sport_clause(sport,public=True)
    where=" WHERE "+clause
    with db_session(target) as con:
        rows=con.execute("SELECT * FROM events"+where+" ORDER BY CASE WHEN start_time IS NULL THEN 1 ELSE 0 END,start_time DESC,id DESC LIMIT ?",(*args,limit)).fetchall()
        return enrich(con,[event_to_dict(r) for r in rows])

def current_campaigns():
    today=now_day()
    with database() as con:
        return [dict(r) for r in con.execute("SELECT * FROM commercial_sponsors WHERE active=1 AND starts<=? AND ends>=? ORDER BY starts DESC,id LIMIT 3",(today,today)).fetchall()]

def page(template,**kwargs):
    role=session_role()
    plan=viewer_plan() if role=="public_viewer" else ("premium" if role=="admin" else "free")
    from app.beta import beta_enabled
    beta=beta_enabled()
    return render_template(template,role=role,username=session.get("username"),token=csrf(),
        real=public_real(),sports=public_labels(),plan=plan,plans=PLANS,beta=beta,
        indexable=(not beta or current_app.config["BETA_INDEXABLE"]),base_url=current_app.config["PUBLIC_BASE_URL"],
        **kwargs)

def visible_campaigns():
    if current_app.config.get("BETA_MODE"): return []
    role=session_role()
    if role=="admin" or (role=="public_viewer" and viewer_plan()=="premium"): return []
    return current_campaigns()

def public_page(template,metric_id,**kwargs):
    campaigns=visible_campaigns()
    metric("page",metric_id)
    for campaign in campaigns: metric("impression",campaign["id"])
    return page(template,campaigns=campaigns,**kwargs)

@commercial.before_request
def enabled():
    if not current_app.config["COMMERCIAL_ENABLED"]: abort(404)
    if request.method=="POST": verify_csrf()

def favorite_keys():
    if session_role()=="public_viewer":
        with database() as con:
            return {r["event_key"] for r in con.execute("SELECT event_key FROM commercial_favorites WHERE username=?",(session["username"],)).fetchall()}
    return set(session.get("favorites",[]))

@commercial.post("/favorito/<int:event_id>")
def favorite(event_id):
    if event_id<1 or event_id>2**53-1: abort(404)
    with db_session(public_target()) as con:
        clause,args=sport_clause(public=True)
        if not con.execute("SELECT id FROM events WHERE id=? AND "+clause,(event_id,*args)).fetchone(): abort(404)
    key=favorite_key({"id":event_id},"real" if public_real() else "demo")
    if session_role()=="public_viewer":
        with database() as con:
            username=session["username"]
            if con.execute("DELETE FROM commercial_favorites WHERE username=? AND event_key=?",(username,key)).rowcount==0:
                if con.execute("SELECT COUNT(*) AS n FROM commercial_favorites WHERE username=?",(username,)).fetchone()["n"]>=300: abort(400)
                con.execute("INSERT INTO commercial_favorites VALUES(?,?) ON CONFLICT DO NOTHING",(username,key))
    else:
        keys=favorite_keys()
        if key in keys: keys.remove(key)
        elif len(keys)<40: keys.add(key)
        session["favorites"]=sorted(keys)
    # Return only to a known local path; never accept arbitrary URLs.
    return redirect(url_for("commercial.match",event_id=event_id) if request.form.get("context")=="match" else url_for("commercial.explore",sport=request.form.get("sport","all"),day=request.form.get("day",local_day().isoformat()),status=request.form.get("status","all"),q=request.form.get("q","")[:100],league=request.form.get("league","")[:150],favorites=request.form.get("favorites","0"),page=request.form.get("page","1")))

@commercial.get("/inicio")
def landing():
    if current_app.config.get("BETA_MODE"):
        from app.open_archive import archive
        return archive()
    mode="real" if public_real() else "demo"
    today=local_day()
    with db_session(public_target()) as con:
        clause,args=sport_clause(public=True)
        metrics=dict(con.execute("SELECT COUNT(*) AS total, COUNT(DISTINCT sport) AS sports, COUNT(DISTINCT source) AS sources FROM events WHERE "+clause,args).fetchone())
        metrics["logs"]=con.execute("SELECT COUNT(*) AS n FROM player_logs WHERE "+clause,args).fetchone()["n"]
    summary=query_schedule(public_target(),"all",today,favorites=(mode,favorite_keys()),allowed_sports=public_sports())
    latest=[e for group in summary["groups"] for e in group["events"]][:4]
    return public_page("public.html","inicio",title="Inteligencia deportiva",view="home",metrics=metrics,latest=latest,today=today.isoformat())

@commercial.get("/explorar")
def explore():
    if current_app.config.get("BETA_MODE"):
        from app.open_archive import archive
        return archive()
    sport=request.args.get("sport","all");status=request.args.get("status","all")
    if sport not in public_labels() or status not in STATUS_LABELS: abort(404)
    day_arg=request.args.get("day",local_day().isoformat())
    # Existing bookmarked sport-only URL shows available records; explicit date selector is default from portal.
    if "day" not in request.args: day_arg="all"
    try: selected=date.fromisoformat(day_arg) if day_arg!="all" else None
    except ValueError: abort(400)
    if selected and not (1900<=selected.year<=2100): abort(400)
    try: p=int(request.args.get("page","1"))
    except ValueError: abort(400)
    q=request.args.get("q","")[:100];league=request.args.get("league","")[:150]
    favorites=request.args.get("favorites","0")=="1"
    mode="real" if public_real() else "demo"
    today=local_day()
    schedule=query_schedule(public_target(),sport,selected,status,q,league,p,(mode,favorite_keys()),favorites,allowed_sports=public_sports())
    def link(**overrides):
        params=dict(sport=sport,day=day_arg,status=status,q=q,league=league,favorites="1" if favorites else "0",page=1)
        params.update(overrides)
        return url_for("commercial.explore",**params)
    return public_page("public.html","explorar",title="Calendario y resultados",view="explore",sport=sport,day=day_arg,today=today.isoformat(),
      prev=((selected or today)-timedelta(days=1)).isoformat(),next=((selected or today)+timedelta(days=1)).isoformat(),status=status,q=q,league=league,
      favorites=favorites,labels=STATUS_LABELS,schedule=schedule,link=link)

@commercial.get("/partido/<int:event_id>")
def match(event_id):
    if event_id<1 or event_id>2**53-1: abort(404)
    with db_session(public_target()) as con:
        clause,args=sport_clause(public=True)
        row=con.execute("SELECT * FROM events WHERE id=? AND "+clause,(event_id,*args)).fetchone()
        if not row: abort(404)
        event=enrich(con,[present(row)])[0]
    event["favorite"]=favorite_key(event,"real" if public_real() else "demo") in favorite_keys()
    window=request.args.get("window","10")
    if window not in {"5","10","20"}: abort(400)
    forms,h2h=historical(public_target(),event,int(window))
    return public_page("public.html","partido",title=event["home_team"]+" vs "+event["away_team"],view="match",event=event,forms=forms,h2h=h2h,window=window)

@commercial.get("/calidad")
def quality():
    admin_only()
    return page("quality.html",title="Calidad y cobertura",**coverage(current_app.config["DATABASE_TARGET"]))

@commercial.get("/planes")
def plans_page():
    return page("plans.html",title="Planes y acceso",
        standard_price=current_app.config["STANDARD_PRICE_COP"],premium_price=current_app.config["PREMIUM_PRICE_COP"],
        contact=current_app.config.get("PUBLIC_CONTACT",""))

@commercial.get("/desarrolladores")
def developers():
    return page("developers.html",title="Datos para integraciones",api_mode="real" if api_real() else "demo",contact=current_app.config.get("PUBLIC_CONTACT",""))

@commercial.get("/video")
def video_lab():
    if session_role() not in {"admin","public_viewer"}: return redirect(url_for("commercial.login"))
    if session_role()=="public_viewer" and not plan_at_least("premium"): return redirect(url_for("commercial.plans_page"))
    return page("video.html",title="Laboratorio de video")

@commercial.route("/acceso",methods=["GET","POST"])
def login():
    if request.method=="GET": return page("auth.html",title="Iniciar sesión",registration=False)
    if not throttle("login",30): return page("auth.html",title="Iniciar sesión",registration=False,error="Demasiados intentos. Intenta nuevamente en una hora."),429
    username=request.form.get("username","").strip().lower()
    password=request.form.get("password","")
    admin=os.getenv("APP_PASSWORD","")
    if username=="admin" and admin and hmac.compare_digest(password.encode(),admin.encode()):
        signin("admin","admin",fingerprint("admin:"+admin))
        return redirect(url_for("commercial.beta_admin" if current_app.config.get("BETA_MODE") else "commercial.manage"))
    with database() as con:
        row=con.execute("SELECT * FROM commercial_users WHERE username=?",(username,)).fetchone()
    if row and len(password)<=128 and check_password_hash(row["password_hash"],password):
        signin("public_viewer",username,row["session_key"])
        return redirect(url_for("commercial.profile"))
    return page("auth.html",title="Iniciar sesión",registration=False,error="Credenciales incorrectas."),401

@commercial.route("/registro",methods=["GET","POST"])
def register():
    if request.method=="GET": return page("auth.html",title="Crear una cuenta gratuita",registration=True)
    if not throttle("registration",20): return page("auth.html",title="Crear una cuenta gratuita",registration=True,error="Límite temporal de registros alcanzado."),429
    username=request.form.get("username","").strip().lower()
    password=request.form.get("password","")
    if not re.fullmatch(r"[a-z0-9_.-]{4,32}",username) or username=="admin" or not 12<=len(password)<=128 or request.form.get("consent")!="yes":
        return page("auth.html",title="Crear una cuenta gratuita",registration=True,error="Usuario de 4–32 caracteres, contraseña de 12–128 caracteres y aceptación obligatoria."),400
    key=secrets.token_urlsafe(32)
    with database() as con:
        result=con.execute("INSERT INTO commercial_users(username,password_hash,created,session_key) VALUES(?,?,?,?) ON CONFLICT DO NOTHING",(username,generate_password_hash(password),timestamp(),key))
        if result.rowcount!=1: return page("auth.html",title="Crear una cuenta gratuita",registration=True,error="Nombre de usuario no disponible."),409
    metric("registration","accounts")
    signin("public_viewer",username,key)
    return redirect(url_for("commercial.profile"))

@commercial.post("/salir")
def logout():
    session.clear()
    return redirect(url_for("commercial.landing"))

@commercial.route("/mi-cuenta",methods=["GET","POST"])
def profile():
    user_only()
    from app.beta import record_activity
    if request.method=="GET": record_activity(session.get("username"))
    if request.method=="POST":
        favorite=request.form.get("favorite","all")
        if favorite not in public_labels(): abort(400)
        with database() as con: con.execute("UPDATE commercial_users SET favorite=? WHERE username=?",(favorite,session["username"]))
        return redirect(url_for("commercial.profile"))
    with database() as con: user=dict(con.execute("SELECT username,created,favorite FROM commercial_users WHERE username=?",(session["username"],)).fetchone())
    if user["favorite"] not in public_labels(): user["favorite"]="all"
    _,expiry=entitlement(user["username"])
    with database() as con:
        requests=[dict(r) for r in con.execute("SELECT * FROM commercial_plan_requests WHERE username=? ORDER BY created DESC LIMIT 10",(user["username"],)).fetchall()]
        recovery=bool(con.execute("SELECT 1 FROM commercial_recovery WHERE username=?",(user["username"],)).fetchone())
    return page("profile.html",title="Mi cuenta",user=user,expiry=expiry,requests=requests,recovery=recovery)

@commercial.post("/mi-cuenta/eliminar")
def delete_account():
    user_only()
    if not throttle("delete-account",15): abort(429)
    with database() as con:
        user=con.execute("SELECT password_hash FROM commercial_users WHERE username=?",(session["username"],)).fetchone()
        if not user or not check_password_hash(user["password_hash"],request.form.get("password","")[:128]): abort(403)
        con.execute("DELETE FROM commercial_users WHERE username=?",(session["username"],))
    session.clear()
    return redirect(url_for("commercial.landing"))

@commercial.post("/mi-cuenta/contrasena")
def change_password():
    user_only()
    password=request.form.get("new_password","")
    if not 12<=len(password)<=128: abort(400)
    if not throttle("password-change",15): abort(429)
    username=session["username"]
    key=secrets.token_urlsafe(32)
    with database() as con:
        user=con.execute("SELECT password_hash FROM commercial_users WHERE username=?",(username,)).fetchone()
        if not user or not check_password_hash(user["password_hash"],request.form.get("password","")[:128]): abort(403)
        con.execute("UPDATE commercial_users SET password_hash=?,session_key=? WHERE username=?",(generate_password_hash(password),key,username))
        con.execute("DELETE FROM commercial_recovery WHERE username=?",(username,))
    signin("public_viewer",username,key)
    return redirect(url_for("commercial.profile"))

@commercial.post("/patrocinador/<campaign_id>")
def sponsor_click(campaign_id):
    campaign=next((c for c in visible_campaigns() if c["id"]==campaign_id),None)
    if not campaign: abort(404)
    if not throttle("sponsor-click",120): abort(429)
    metric("click",campaign_id)
    return redirect(valid_url(campaign["destination"]),303)

@commercial.get("/privacidad")
def privacy():
    return page("legal.html",title="Privacidad",kind="privacy",contact=current_app.config.get("PUBLIC_CONTACT"))

@commercial.get("/terminos")
def terms():
    return page("legal.html",title="Condiciones de uso",kind="terms",contact=current_app.config.get("PUBLIC_CONTACT"))

@commercial.get("/robots.txt")
def robots():
    if current_app.config.get("BETA_MODE") and not current_app.config.get("BETA_INDEXABLE"):
        return Response("User-agent: *\nDisallow: /\n",mimetype="text/plain")
    return Response("User-agent: *\nAllow: /inicio\nAllow: /explorar\nDisallow: /api/\nDisallow: /partido/\nDisallow: /comercial\nDisallow: /mi-cuenta\nDisallow: /acceso\nDisallow: /registro\nDisallow: /recuperar\nDisallow: /sugerencias\nDisallow: /video\nDisallow: /informe.csv\n"+("Sitemap: "+current_app.config["PUBLIC_BASE_URL"].rstrip("/")+"/sitemap.xml\n" if current_app.config.get("PUBLIC_BASE_URL") else ""),mimetype="text/plain")

@commercial.get("/sitemap.xml")
def sitemap():
    from xml.sax.saxutils import escape
    base=current_app.config.get("PUBLIC_BASE_URL","").rstrip("/")
    if not base or (current_app.config.get("BETA_MODE") and not current_app.config.get("BETA_INDEXABLE")): abort(404)
    paths=["/inicio","/cobertura","/privacidad","/terminos"] if current_app.config.get("BETA_MODE") else ["/inicio","/explorar","/planes","/desarrolladores","/privacidad","/terminos","/cobertura"]+["/explorar?sport="+s for s in public_sports()]
    return Response('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'+''.join("<url><loc>"+escape(base+p)+"</loc></url>" for p in paths)+"</urlset>",mimetype="application/xml")

def csv_response(filename, headers, rows):
    output=io.StringIO()
    writer=csv.writer(output)
    writer.writerow(headers)
    safe=lambda v:"'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")) else v
    writer.writerows([[safe(v) for v in r] for r in rows])
    return Response("\ufeff"+output.getvalue(),mimetype="text/csv",headers={"Content-Disposition":f'attachment; filename="{filename}"'})

@commercial.get("/informe.csv")
def report():
    user_only()
    if not plan_at_least("premium"): abort(403)
    if not throttle("report",60): abort(429)
    sport=request.args.get("sport","all")
    if sport not in public_labels(): abort(400)
    if current_app.config.get("BETA_MODE"):
        from app.open_archive import context
        data=context()
        return csv_response("openfootball-"+data["season"]+"-"+data["league"]+".csv",["fecha","local","visitante","goles_local","goles_visitante","fuente"],[list(r)+["OpenFootball CC0"] for r in data["results"]])
    export_real=public_real()
    events=get_events(public_target(),sport,200)
    headers=["modo","sport","league","home_team","away_team","start_time","status","home_score","away_score","source"]
    return csv_response("golden-informe.csv",headers,[["real" if export_real else "demo"]+[r.get(k) for k in headers[1:]] for r in events])

def dashboard_data():
    cutoff=(date.fromisoformat(now_day())-timedelta(days=29)).isoformat()
    with database() as con:
        stats=[dict(r) for r in con.execute("SELECT metric,item,SUM(total) AS total FROM commercial_metrics WHERE day>=? GROUP BY metric,item",(cutoff,)).fetchall()]
        counts={k:sum(r["total"] for r in stats if r["metric"]==k) for k in ("page","impression","click","registration")}
        sponsors=[dict(r) for r in con.execute("SELECT * FROM commercial_sponsors ORDER BY starts DESC,id").fetchall()]
        for sponsor in sponsors:
            for m in ("impression","click"):
                sponsor[m]=sum(r["total"] for r in stats if r["item"]==sponsor["id"] and r["metric"]==m)
        income=[dict(r) for r in con.execute("SELECT * FROM commercial_income ORDER BY day DESC,created DESC LIMIT 200").fetchall()]
        total=con.execute("SELECT COALESCE(SUM(amount_cop),0) AS total FROM commercial_income WHERE day>=? AND day<=?",(cutoff,now_day())).fetchone()["total"]
        users=con.execute("SELECT COUNT(*) AS n FROM commercial_users").fetchone()["n"]
        clients=[dict(r) for r in con.execute("SELECT id,name,daily_limit,active,created FROM commercial_clients ORDER BY created DESC").fetchall()]
        today=datetime.now(timezone.utc).date().isoformat()
        for client in clients:
            row=con.execute("SELECT total FROM commercial_limits WHERE bucket=? AND period=?",("api:"+client["id"],today)).fetchone()
            client["used"]=row["total"] if row else 0
        daily=[dict(r) for r in con.execute("SELECT day,SUM(total) AS total FROM commercial_metrics WHERE metric='page' AND day>=? GROUP BY day ORDER BY day",(cutoff,)).fetchall()]
    return dict(counts=counts,sponsors=sponsors,income=income,total=total,users=users,clients=clients,daily=daily,api_mode="real" if api_real() else "demo",today=now_day())

@commercial.route("/comercial",methods=["GET","POST"])
def manage():
    if session_role()!="admin":
        if request.method=="GET": return redirect(url_for("commercial.login"))
        abort(403)
    secret=None;error=None
    if request.method=="POST":
        action=request.form.get("action")
        try:
            with database() as con:
                if action=="sponsor":
                    brand=form_text("brand",70); headline=form_text("headline",100); description=form_text("description",200,False)
                    destination=valid_url(form_text("destination",500))
                    starts=valid_date(form_text("starts",10)); ends=valid_date(form_text("ends",10))
                    if ends<starts: raise ValueError("La fecha final debe ser posterior o igual a la inicial.")
                    con.execute("INSERT INTO commercial_sponsors VALUES(?,?,?,?,?,?,?,?)",(secrets.token_hex(12),brand,headline,description,destination,starts,ends,1))
                elif action=="sponsor-toggle":
                    con.execute("UPDATE commercial_sponsors SET active=CASE WHEN active=1 THEN 0 ELSE 1 END WHERE id=?",(request.form.get("id",""),))
                elif action=="income":
                    day=valid_date(form_text("day",10)); category=form_text("category",40);detail=form_text("detail",150)
                    amount=int(form_text("amount",15))
                    if category not in {"Publicidad","Patrocinio","Licencia API","Informe","Suscripción","Otro"} or not 1<=amount<=1_000_000_000_000 or day>now_day(): raise ValueError("Confirma fecha, categoría y monto entero en COP.")
                    con.execute("INSERT INTO commercial_income VALUES(?,?,?,?,?,?)",(secrets.token_hex(12),day,category,detail,amount,timestamp()))
                elif action=="income-remove":
                    con.execute("DELETE FROM commercial_income WHERE id=?",(request.form.get("id",""),))
                elif action=="client":
                    name=form_text("name",100);limit=int(form_text("limit",6))
                    if not 1<=limit<=10000: raise ValueError("Cuota diaria entre 1 y 10.000 solicitudes.")
                    secret="gta_"+secrets.token_urlsafe(32)
                    con.execute("INSERT INTO commercial_clients VALUES(?,?,?,?,?,?)",(secrets.token_hex(12),name,hashlib.sha256(secret.encode()).hexdigest(),limit,1,timestamp()))
                elif action=="client-revoke":
                    con.execute("UPDATE commercial_clients SET active=0 WHERE id=?",(request.form.get("id",""),))
                elif action=="user-plan":
                    if current_app.config.get("BETA_MODE"): raise ValueError("La beta gratuita no permite asignar nuevos planes de pago.")
                    username=form_text("username",32);plan=form_text("plan",12)
                    if plan not in PLANS or not con.execute("SELECT username FROM commercial_users WHERE username=?",(username,)).fetchone():
                        raise ValueError("Usuario o plan inválido.")
                    if plan=="free":
                        con.execute("DELETE FROM commercial_plan_grants WHERE username=?",(username,))
                    else:
                        expires=valid_date(form_text("expires",10))
                        if not today_co()<=expires<=(date.fromisoformat(today_co())+timedelta(days=730)).isoformat():
                            raise ValueError("El vencimiento debe estar entre hoy y los próximos 730 días.")
                        con.execute("INSERT INTO commercial_plan_grants VALUES(?,?,?,?) ON CONFLICT(username) DO UPDATE SET plan=excluded.plan,expires=excluded.expires,updated=excluded.updated",(username,plan,expires,timestamp()))
                elif action=="user-remove":
                    con.execute("DELETE FROM commercial_users WHERE username=?",(request.form.get("username",""),))
                else: raise ValueError("Acción inválida.")
            if not secret: return redirect(url_for("commercial.manage"))
        except (ValueError, OverflowError) as exc: error=str(exc);secret=None
    data=dashboard_data()
    with database() as con:
        accounts=[dict(r) for r in con.execute("SELECT u.username,u.created,u.favorite,p.plan,p.expires FROM commercial_users u LEFT JOIN commercial_plan_grants p ON u.username=p.username AND p.expires>=? ORDER BY u.created DESC LIMIT 200",(today_co(),)).fetchall()]
    return page("commercial_admin.html",title="Panel comercial",secret=secret,error=error,accounts=accounts,**data)

@commercial.get("/comercial/exportar.csv")
def export_metrics():
    admin_only()
    with database() as con:
        rows=con.execute("SELECT day,metric,item,total FROM commercial_metrics ORDER BY day DESC,metric,item").fetchall()
    return csv_response("golden-metricas.csv",["day","metric","item","total"],[[r[k] for k in ("day","metric","item","total")] for r in rows])

@commercial.get("/comercial/ingresos.csv")
def export_income():
    admin_only()
    with database() as con:
        rows=con.execute("SELECT day,category,detail,amount_cop FROM commercial_income ORDER BY day DESC").fetchall()
    return csv_response("golden-ingresos.csv",["day","category","detail","amount_cop"],[[r[k] for k in ("day","category","detail","amount_cop")] for r in rows])

@commercial.get("/api/partner/v1/events")
def partner_events():
    token=request.headers.get("Authorization","")
    if not token.startswith("Bearer gta_") or len(token)>150: return jsonify(error="Token de API requerido."),401
    with database() as con:
        client=con.execute("SELECT * FROM commercial_clients WHERE token_hash=? AND active=1",(hashlib.sha256(token[7:].encode()).hexdigest(),)).fetchone()
    if not client: return jsonify(error="Token inválido o revocado."),401
    if not reserve("api:"+client["id"],datetime.now(timezone.utc).date().isoformat(),client["daily_limit"]): return jsonify(error="Cuota diaria agotada."),429
    sport=request.args.get("sport","all")
    if sport not in public_labels(): return jsonify(error="Deporte no válido."),400
    try: limit=max(1,min(100,int(request.args.get("limit","30"))))
    except ValueError: return jsonify(error="Límite inválido."),400
    mode="real" if api_real() else "demo"
    events=get_events(current_app.config["DATABASE_TARGET" if mode=="real" else "DEMO_TARGET"],sport,limit)
    fields=("id","sport","league","home_team","away_team","start_time","status","home_score","away_score","source","updated_at")
    return jsonify(mode=mode,events=[{k:e.get(k) for k in fields} for e in events],limit=limit)

# Register account workflow routes before the application registers its blueprint.
from app import account_v10  # noqa: E402,F401

from app.beta import register_routes as register_beta_routes
register_beta_routes(commercial)
