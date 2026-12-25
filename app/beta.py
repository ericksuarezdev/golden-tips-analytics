"""Free beta: activation, privacy-preserving activity, feedback and coverage.

No third-party analytics, payments or public provider credentials.
"""
from datetime import date,datetime,timedelta,timezone
import secrets
from urllib.parse import urlsplit
from flask import abort,current_app,redirect,request,session,url_for
from app.db import db_session
from app.plans import today_co
from app.analytics import timestamp

SCHEMA=[
 """CREATE TABLE IF NOT EXISTS beta_activity (
 username TEXT NOT NULL REFERENCES commercial_users(username) ON DELETE CASCADE,
 day TEXT NOT NULL, PRIMARY KEY(username,day))""",
 "CREATE INDEX IF NOT EXISTS idx_beta_activity_day ON beta_activity(day)",
 """CREATE TABLE IF NOT EXISTS beta_feedback (
 id TEXT PRIMARY KEY, username TEXT NOT NULL REFERENCES commercial_users(username) ON DELETE CASCADE,
 category TEXT NOT NULL CHECK(category IN ('data','interface','feature','bug','other')),
 rating INTEGER CHECK(rating BETWEEN 1 AND 5), message TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('new','reviewed','resolved')),
 created TEXT NOT NULL, reviewed TEXT)""",
 "CREATE INDEX IF NOT EXISTS idx_beta_feedback_created ON beta_feedback(created)",
]
CATEGORIES={"data":"Datos y estadísticas","interface":"Interfaz y navegación","feature":"Nueva función","bug":"Error técnico","other":"Otro"}
STATUSES={"new":"Nuevo","reviewed":"Revisado","resolved":"Resuelto"}

def beta_enabled():return bool(current_app.config.get("BETA_MODE"))

def safe_base(value):
    """Only a configured HTTPS origin; never trust the request Host for SEO."""
    v=str(value or "").strip().rstrip("/")
    try:
        u=urlsplit(v)
        if u.scheme=="https" and u.hostname and "." in u.hostname and u.port in (None,443) and not u.username and not u.password and not u.path and not u.query and not u.fragment and not any(c.isspace() for c in v) and "\\" not in v:
            return v
    except ValueError:pass
    return ""

def configure(app):
    if app.config.get("BETA_MODE"):
        app.config.update(PUBLIC_REAL_DATA=False, COMMERCIAL_API_REAL=False, LAUNCH_SPORTS="football")
    app.config["PUBLIC_BASE_URL"]=safe_base(app.config.get("PUBLIC_BASE_URL"))
    app.config["BETA_INDEXABLE"]=bool(app.config.get("BETA_MODE") and app.config.get("PUBLIC_INDEXING") and app.config["PUBLIC_BASE_URL"] and str(app.config.get("PUBLIC_CONTACT","")).strip())

def record_activity(username):
    if not beta_enabled() or not username:return
    today=today_co()
    with db_session(current_app.config["DATABASE_TARGET"]) as c:
        # One record per account/day, no visit-level trail or raw IP.
        n=c.execute("INSERT INTO beta_activity VALUES(?,?) ON CONFLICT DO NOTHING",(username,today)).rowcount
        if n:
            c.execute("DELETE FROM beta_activity WHERE day<?",((date.fromisoformat(today)-timedelta(days=59)).isoformat(),))
            c.execute("DELETE FROM beta_feedback WHERE created<?",((datetime.now(timezone.utc)-timedelta(days=90)).isoformat(),))

def growth():
    today=date.fromisoformat(today_co());start=(today-timedelta(days=29)).isoformat();week=(today-timedelta(days=6)).isoformat()
    with db_session(current_app.config["DATABASE_TARGET"]) as con:
        def count(sql,*params):return con.execute(sql,params).fetchone()["n"]
        active=count("SELECT COUNT(DISTINCT username) AS n FROM beta_activity WHERE day>=? AND day<=?",start,today.isoformat())
        week_active=count("SELECT COUNT(DISTINCT username) AS n FROM beta_activity WHERE day>=? AND day<=?",week,today.isoformat())
        repeat=count("SELECT COUNT(*) AS n FROM (SELECT username FROM beta_activity WHERE day>=? AND day<=? GROUP BY username HAVING COUNT(*)>=2) s",start,today.isoformat())
        regs=count("SELECT COUNT(*) AS n FROM commercial_users")
        rating=con.execute("SELECT COUNT(rating) AS n, AVG(rating) AS avg FROM beta_feedback WHERE created>=?",(start,)).fetchone()
        daily={r["day"]:r["n"] for r in con.execute("SELECT day,COUNT(*) AS n FROM beta_activity WHERE day>=? AND day<=? GROUP BY day",(week,today.isoformat())).fetchall()}
    days=[(today-timedelta(days=n)).isoformat() for n in reversed(range(7))]
    return dict(active=active,week_active=week_active,repeat=repeat,registered=regs,ratings=rating["n"],rating_avg=float(rating["avg"]) if rating["avg"] is not None else None,daily=[(d,daily.get(d,0)) for d in days])

def register_routes(commercial):
    # Late import prevents circular module dependencies.
    from app.commercial import database,page,user_only,admin_only,throttle,reserve,fingerprint

    @commercial.get("/cobertura")
    def coverage_page():
        from app.open_archive import coverage
        return coverage()

    @commercial.route("/sugerencias",methods=["GET","POST"])
    def feedback():
        if not beta_enabled():abort(404)
        user_only()
        username=session["username"]
        if request.method=="POST":
            if not throttle("beta-feedback",15) or not reserve("feedback-user:"+fingerprint(username),today_co(),5):abort(429)
            category=request.form.get("category","")
            message=request.form.get("message","").strip()
            rating=request.form.get("rating","")
            if category not in CATEGORIES or not 10<=len(message)<=1000 or rating not in {"","1","2","3","4","5"}:
                return page("feedback.html",title="Sugerencias",categories=CATEGORIES,rows=[],error="Escribe de 10 a 1.000 caracteres y selecciona una categoría."),400
            with database() as con:
                con.execute("INSERT INTO beta_feedback VALUES(?,?,?,?,?,'new',?,NULL)",(secrets.token_hex(16),username,category,int(rating) if rating else None,message,timestamp()))
            return redirect(url_for("commercial.feedback",sent="1"))
        with database() as con:
            rows=[dict(r) for r in con.execute("SELECT id,category,rating,message,status,created FROM beta_feedback WHERE username=? ORDER BY created DESC LIMIT 20",(username,)).fetchall()]
        return page("feedback.html",title="Sugerencias",categories=CATEGORIES,statuses=STATUSES,rows=rows,sent=request.args.get("sent")=="1")

    @commercial.get("/comercial/beta")
    def beta_admin():
        admin_only()
        status=request.args.get("status","new")
        if status not in (*STATUSES,"all"):abort(400)
        with database() as con:
            rows=[dict(r) for r in con.execute("SELECT id,category,rating,message,status,created FROM beta_feedback WHERE (?='all' OR status=?) ORDER BY created DESC LIMIT 150",(status,status)).fetchall()]
        return page("beta_admin.html",title="Seguimiento de la beta",stats=growth(),categories=CATEGORIES,statuses=STATUSES,rows=rows,selected=status,beta_active=beta_enabled())

    @commercial.post("/comercial/beta/<feedback_id>")
    def beta_review(feedback_id):
        admin_only()
        status=request.form.get("status")
        if status not in STATUSES or len(feedback_id)!=32:abort(400)
        with database() as con:
            changed=con.execute("UPDATE beta_feedback SET status=?,reviewed=? WHERE id=?",(status,timestamp(),feedback_id)).rowcount
            if changed!=1:abort(404)
        return redirect(url_for("commercial.beta_admin"))
