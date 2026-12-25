"""Manual subscription requests and one-use offline account recovery.

No payment provider, payment data or automated charging is involved.
"""
import hashlib
import secrets
from datetime import date,timedelta
from flask import abort,current_app,redirect,request,session,url_for
from werkzeug.security import check_password_hash,generate_password_hash
from app.commercial import commercial,database,page,user_only,admin_only,throttle,signin
from app.plans import PLANS,entitlement,today_co
from app.analytics import timestamp

SCHEMA=[
  """CREATE TABLE IF NOT EXISTS commercial_recovery (
     username TEXT PRIMARY KEY REFERENCES commercial_users(username) ON DELETE CASCADE,
     code_hash TEXT NOT NULL UNIQUE, created TEXT NOT NULL)""",
  """CREATE TABLE IF NOT EXISTS commercial_plan_requests (
     id TEXT PRIMARY KEY, username TEXT NOT NULL REFERENCES commercial_users(username) ON DELETE CASCADE,
     plan TEXT NOT NULL CHECK(plan IN ('standard','premium')), amount_cop BIGINT NOT NULL CHECK(amount_cop>0),
     status TEXT NOT NULL CHECK(status IN ('pending','approved','rejected','cancelled')),
     created TEXT NOT NULL, reviewed TEXT)""",
  """CREATE UNIQUE INDEX IF NOT EXISTS plan_request_pending ON commercial_plan_requests(username) WHERE status='pending'""",
]
def digest(code):return hashlib.sha256(code.encode()).hexdigest()

@commercial.post("/mi-cuenta/recuperacion")
def recovery_create():
    user_only()
    if not throttle("recovery-create",10):abort(429)
    username=session["username"]
    code=secrets.token_urlsafe(24)
    with database() as con:
        r=con.execute("SELECT password_hash FROM commercial_users WHERE username=?",(username,)).fetchone()
        password=request.form.get("password","")
        if not r or len(password)>128 or not check_password_hash(r["password_hash"],password):abort(403)
        con.execute("INSERT INTO commercial_recovery VALUES(?,?,?) ON CONFLICT(username) DO UPDATE SET code_hash=excluded.code_hash,created=excluded.created",(username,digest(code),timestamp()))
    return page("recovery.html",title="Código de recuperación",code=code)

@commercial.route("/recuperar",methods=["GET","POST"])
def recovery_reset():
    if request.method=="GET":return page("recovery.html",title="Recuperar cuenta")
    if not throttle("recovery-reset",10):abort(429)
    username=request.form.get("username","").strip().lower()
    code=request.form.get("code","").strip()
    password=request.form.get("new_password","")
    error="No se pudo recuperar la cuenta. Comprueba usuario, código y contraseña."
    if len(username)>32 or len(code)!=32 or not 12<=len(password)<=128:return page("recovery.html",title="Recuperar cuenta",error=error),400
    key=secrets.token_urlsafe(32)
    with database() as con:
        n=con.execute("DELETE FROM commercial_recovery WHERE username=? AND code_hash=?",(username,digest(code))).rowcount
        if n!=1:return page("recovery.html",title="Recuperar cuenta",error=error),400
        con.execute("UPDATE commercial_users SET password_hash=?,session_key=? WHERE username=?",(generate_password_hash(password),key,username))
    signin("public_viewer",username,key)
    return redirect(url_for("commercial.profile"))

@commercial.post("/solicitar-plan/<plan>")
def plan_request(plan):
    user_only()
    if current_app.config.get("BETA_MODE"):abort(409)
    if plan not in {"standard","premium"}:abort(400)
    if not throttle("plan-request",15):abort(429)
    price=int(current_app.config["STANDARD_PRICE_COP" if plan=="standard" else "PREMIUM_PRICE_COP"])
    if price<=0:abort(400)
    username=session["username"]
    existing,_=entitlement(username)
    if PLANS[existing]["rank"]>PLANS[plan]["rank"]:abort(400)
    with database() as con:
        con.execute("INSERT INTO commercial_plan_requests VALUES(?,?,?,?,'pending',?,NULL) ON CONFLICT DO NOTHING",(secrets.token_hex(16),username,plan,price,timestamp()))
    return redirect(url_for("commercial.profile"))

@commercial.post("/mi-cuenta/solicitud/<request_id>/cancelar")
def plan_cancel(request_id):
    user_only()
    with database() as con:
        con.execute("UPDATE commercial_plan_requests SET status='cancelled',reviewed=? WHERE id=? AND username=? AND status='pending'",(timestamp(),request_id,session["username"]))
    return redirect(url_for("commercial.profile"))

@commercial.get("/comercial/solicitudes")
def plan_requests():
    admin_only()
    with database() as con:
        rows=[dict(r) for r in con.execute("SELECT * FROM commercial_plan_requests ORDER BY CASE WHEN status='pending' THEN 0 ELSE 1 END,created DESC LIMIT 200").fetchall()]
    return page("requests.html",title="Solicitudes de suscripción",rows=rows)

@commercial.post("/comercial/solicitudes/<request_id>")
def review_request(request_id):
    admin_only()
    action=request.form.get("action")
    if action=="approved" and current_app.config.get("BETA_MODE"):abort(409)
    if action not in {"approved","rejected"} or (action=="approved" and request.form.get("payment_confirmed")!="yes"):abort(400)
    with database() as con:
        r=con.execute("SELECT * FROM commercial_plan_requests WHERE id=? AND status='pending'",(request_id,)).fetchone()
        if not r:abort(409)
        n=con.execute("UPDATE commercial_plan_requests SET status=?,reviewed=? WHERE id=? AND status='pending'",(action,timestamp(),request_id)).rowcount
        if n!=1:abort(409)
        if action=="approved":
            today=date.fromisoformat(today_co())
            grant=con.execute("SELECT plan,expires FROM commercial_plan_grants WHERE username=?",(r["username"],)).fetchone()
            start=today
            if grant and grant["expires"]>=today.isoformat():
                if PLANS[grant["plan"]]["rank"]>PLANS[r["plan"]]["rank"]:abort(409)
                if grant["plan"]==r["plan"]:start=date.fromisoformat(grant["expires"])+timedelta(days=1)
                else:abort(409) # resolve existing paid balance manually before upgrading
            expires=(start+timedelta(days=29)).isoformat()
            con.execute("INSERT INTO commercial_plan_grants VALUES(?,?,?,?) ON CONFLICT(username) DO UPDATE SET plan=excluded.plan,expires=excluded.expires,updated=excluded.updated",(r["username"],r["plan"],expires,timestamp()))
            con.execute("INSERT INTO commercial_income VALUES(?,?,?,?,?,?)",("request-"+request_id,today_co(),"Suscripción","Pago externo confirmado · "+r["plan"],r["amount_cop"],timestamp()))
    return redirect(url_for("commercial.plan_requests"))
