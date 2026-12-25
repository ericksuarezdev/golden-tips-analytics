"""Restore a downloaded JSON.gz backup into a NEW local SQLite file.
Usage: python RESTAURAR_COPIA.py golden-tips-backup.json.gz restored.db
Never overwrite an existing database. Credentials, quotas, account permissions not restored.
"""
import gzip,json,sys,os
from pathlib import Path
from app.db import init_db,db_session
from app.v4data import init_v4
from app.v8 import init_v8
from app.match_stats import init_match_stats
TABLES=("events","odds","predictions","team_logos","player_logs","player_profiles","prop_quotes","prop_history","availability","alerts","model_cache","event_links","match_stats")
if len(sys.argv)!=3:
    raise SystemExit("Uso: python RESTAURAR_COPIA.py copia.json.gz restaurada.db")
src,dest=Path(sys.argv[1]),Path(sys.argv[2])
if dest.exists(): raise SystemExit("Destino ya existe; elige otro nombre.")
with gzip.open(src,"rt",encoding="utf-8") as f: data=json.load(f)
if data.get("version")!=4 or not isinstance(data.get("tables"),dict): raise SystemExit("Formato de copia inválido.")
try:
    init_db(str(dest));init_v4(str(dest));init_v8(str(dest));init_match_stats(str(dest))
    with db_session(str(dest)) as con:
        for table in TABLES:
            fields={r["name"] for r in con.execute("PRAGMA table_info("+table+")").fetchall()}
            for row in data["tables"].get(table,[]):
                keys=[k for k in row if k in fields]
                if not keys: continue
                con.execute("INSERT INTO "+table+"("+",".join(keys)+") VALUES("+",".join("?" for k in keys)+")",[row[k] for k in keys])
except Exception:
    dest.unlink(missing_ok=True); raise
print("Copia recuperada en",dest,". Configura DATABASE_PATH para usarla con Golden Tips local.")
