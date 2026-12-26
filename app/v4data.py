import json, gzip, base64, os
from datetime import datetime, timezone
from app.db import db_session
from app.analytics import timestamp
from app.professional import parse_time

SCHEMA=[
"""CREATE TABLE IF NOT EXISTS team_logos (sport TEXT NOT NULL,name_key TEXT NOT NULL,canonical TEXT NOT NULL,logo_url TEXT NOT NULL,source TEXT NOT NULL,updated_at TEXT NOT NULL,PRIMARY KEY(sport,name_key))""",
"""CREATE TABLE IF NOT EXISTS player_profiles (sport TEXT NOT NULL,player TEXT NOT NULL,source TEXT NOT NULL,headshot TEXT,team TEXT,updated TEXT NOT NULL,PRIMARY KEY(sport,player,source))""",
"""CREATE TABLE IF NOT EXISTS player_logs (sport TEXT NOT NULL, player TEXT NOT NULL, metric TEXT NOT NULL, game_id TEXT NOT NULL, played_at TEXT NOT NULL, opponent TEXT, team TEXT, minutes REAL, value REAL NOT NULL, source TEXT NOT NULL, PRIMARY KEY(sport,player,metric,game_id,source))""",
"""CREATE TABLE IF NOT EXISTS prop_quotes (sport TEXT NOT NULL, player TEXT NOT NULL, metric TEXT NOT NULL, event_key TEXT NOT NULL, start_time TEXT NOT NULL, opponent TEXT, bookmaker TEXT NOT NULL, region TEXT NOT NULL, side TEXT NOT NULL, line REAL NOT NULL, price REAL NOT NULL, updated TEXT NOT NULL, captured TEXT NOT NULL, source TEXT NOT NULL, PRIMARY KEY(event_key,player,metric,bookmaker,region,side,line))""",
"""CREATE TABLE IF NOT EXISTS job_state (name TEXT PRIMARY KEY, next_at REAL NOT NULL, status TEXT NOT NULL, detail TEXT NOT NULL, last_at TEXT)""",
"""CREATE TABLE IF NOT EXISTS quota_usage (period TEXT PRIMARY KEY, used INTEGER NOT NULL)""",
"""CREATE TABLE IF NOT EXISTS sync_processed (source TEXT NOT NULL,event_key TEXT NOT NULL, PRIMARY KEY(source,event_key))""",
"""CREATE TABLE IF NOT EXISTS availability (sport TEXT NOT NULL, player TEXT NOT NULL, team TEXT NOT NULL, state TEXT NOT NULL, detail TEXT NOT NULL, updated TEXT NOT NULL, source TEXT NOT NULL, PRIMARY KEY(sport,player,team,source))""",
"""CREATE TABLE IF NOT EXISTS accounts (username TEXT PRIMARY KEY, password_hash TEXT NOT NULL, role TEXT NOT NULL)""",
"""CREATE TABLE IF NOT EXISTS alerts (key TEXT PRIMARY KEY, type TEXT NOT NULL, message TEXT NOT NULL, created TEXT NOT NULL, read_at TEXT)""",
"""CREATE TABLE IF NOT EXISTS backups (created TEXT PRIMARY KEY, contents TEXT NOT NULL, bytes INTEGER NOT NULL)""",
"""CREATE TABLE IF NOT EXISTS model_cache (name TEXT PRIMARY KEY, updated TEXT NOT NULL, data TEXT NOT NULL)""",
"""CREATE TABLE IF NOT EXISTS prop_history (event_key TEXT NOT NULL, player TEXT NOT NULL, metric TEXT NOT NULL, bookmaker TEXT NOT NULL, region TEXT NOT NULL, side TEXT NOT NULL,line REAL NOT NULL,price REAL NOT NULL,captured TEXT NOT NULL,source TEXT NOT NULL, PRIMARY KEY(event_key,player,metric,bookmaker,region,side,line,captured))""",
"CREATE INDEX IF NOT EXISTS idx_player_logs_search ON player_logs(sport,player,metric,played_at)",
"CREATE INDEX IF NOT EXISTS idx_props_start ON prop_quotes(start_time)",
]

def init_v4(target):
    with db_session(target) as con:
        for sql in SCHEMA: con.execute(sql)

def put_log(con, sport,player,metric,game_id,played_at,opponent,team,minutes,value,source):
    con.execute("""INSERT INTO player_logs VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(sport,player,metric,game_id,source) DO UPDATE SET value=excluded.value,minutes=excluded.minutes,opponent=excluded.opponent,team=excluded.team,played_at=excluded.played_at""",(sport,player,metric,str(game_id),played_at,opponent,team,minutes,value,source))

def put_quote(con, row):
    old=con.execute("SELECT price,updated FROM prop_quotes WHERE event_key=? AND player=? AND metric=? AND bookmaker=? AND region=? AND side=? AND line=?", (row[3],row[1],row[2],row[6],row[7],row[8],row[9])).fetchone()
    # Keep latest provider update, even if delayed data is captured later.
    if old:
        previous, incoming = parse_time(old["updated"]), parse_time(row[11])
        if previous and (not incoming or incoming<previous):
            return False
    con.execute("""INSERT INTO prop_quotes VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(event_key,player,metric,bookmaker,region,side,line) DO UPDATE SET price=excluded.price,updated=excluded.updated,captured=excluded.captured,opponent=excluded.opponent,start_time=excluded.start_time""",row)
    if not old or old["price"]!=row[10]:
        con.execute("INSERT INTO prop_history VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING",(row[3],row[1],row[2],row[6],row[7],row[8],row[9],row[10],row[12],row[13]))
    if old and abs(old["price"]-row[10])>=.1:
        alert(con,"price:"+str(row[3])+":"+row[1]+":"+row[2]+":"+row[6]+":"+row[12],"price",f'{row[1]} · {row[2]} {row[8]} {row[9]} · {row[6]}: {old["price"]:.2f} → {row[10]:.2f}')

def alert(con,key,kind,message):
    con.execute("INSERT INTO alerts(key,type,message,created) VALUES(?,?,?,?) ON CONFLICT(key) DO NOTHING",(key,kind,message,timestamp()))

def quota(target, periods, cost):
    # Atomic reservation: all periods must have room or nothing is charged.
    with db_session(target) as con:
        for period,max_used in periods:
            con.execute("INSERT INTO quota_usage VALUES(?,0) ON CONFLICT(period) DO NOTHING",(period,))
            cur=con.execute("UPDATE quota_usage SET used=used+? WHERE period=? AND used+?<=?",(cost,period,cost,max_used))
            if cur.rowcount!=1: raise ValueError("Presupuesto local de consultas agotado; espera al próximo periodo.")

def snapshot(target):
    # No secrets or account credentials. Compressed snapshot stored in same DB.
    tables=["events","odds","predictions","team_logos","player_logs","player_profiles","prop_quotes","prop_history","availability","alerts","model_cache","event_links"]
    with db_session(target) as con:
        # Keep all tables at the same point in time, including concurrent imports.
        from app.db import is_postgres
        con.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ" if is_postgres(target) else "BEGIN IMMEDIATE")
        total=sum(con.execute("SELECT COUNT(*) AS n FROM "+name).fetchone()["n"] for name in tables)
        if total>70000: raise ValueError("Copia superior a 70.000 filas; exporta datos por separado para proteger la memoria.")
        data={}
        for name in tables:
            data[name]=[dict(r) for r in con.execute("SELECT * FROM "+name).fetchall()]
        raw=gzip.compress(json.dumps({"version":4,"created":timestamp(),"tables":data},default=str,ensure_ascii=False).encode())
        if len(raw)>2_000_000: raise ValueError("Copia superior a 2 MB comprimidos; exporta los datos por separado.")
        ts=timestamp()
        con.execute("INSERT INTO backups VALUES(?,?,?)",(ts,base64.b64encode(raw).decode(),len(raw)))
        con.execute("DELETE FROM backups WHERE created NOT IN (SELECT created FROM backups ORDER BY created DESC LIMIT 3)")
    return {"created":ts,"bytes":len(raw)}

def seed_props(target):
    from datetime import timedelta
    import random
    rng=random.Random(41)
    now=datetime.now(timezone.utc)
    with db_session(target) as con:
        if con.execute("SELECT COUNT(*) AS n FROM prop_quotes WHERE source='demo' AND start_time>?",(now.isoformat(),)).fetchone()["n"]: return
        con.execute("DELETE FROM prop_quotes WHERE source='demo'")
        con.execute("DELETE FROM player_logs WHERE source='demo'")
        for i,(name,team,metric,line,base) in enumerate([("Mateo Ríos","Titanes","points",22.5,24),("Daniel Vega","Halcones","rebounds",7.5,8),("Andrés Sol","Titanes","assists",5.5,6),("Lucas Mora","Halcones","threes",2.5,3),("Nicolás Cruz","Titanes","pra",31.5,33),("Santiago León","Halcones","points",18.5,18)]):
            for j in range(20):
                put_log(con,"nba",name,metric,f"demo-{i}-{j}",(now-timedelta(days=2*j+1)).isoformat(),["Lobos","Cóndores","Toros","Leones"][j%4],team,22+rng.randint(0,15),max(0,round(rng.gauss(base,max(1,base*.18)))),"demo")
            for book,price in [("Casa Demo A",1.86),("Casa Demo B",1.93)]:
                put_quote(con,("nba",name,metric,f"demo-{i}",(now+timedelta(days=1)).isoformat(),"Halcones" if team=="Titanes" else "Titanes",book,"demo","over",line,price,now.isoformat(),now.isoformat(),"demo"))
