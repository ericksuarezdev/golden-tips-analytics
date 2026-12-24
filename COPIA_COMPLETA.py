"""Create a private full backup of the configured REAL database; no external upload."""
from datetime import datetime, timezone
from pathlib import Path
import argparse, os, shutil, sqlite3, subprocess
from contextlib import closing
from dotenv import load_dotenv

ROOT=Path(__file__).resolve().parent

def sqlite_backup(source,dest):
    source=Path(source).resolve();dest=Path(dest).resolve()
    if not source.is_file():raise ValueError("No existe la base configurada.")
    if source==dest or dest.exists():raise ValueError("El destino ya existe; elige otro.")
    dest.parent.mkdir(parents=True,exist_ok=True)
    # Exclusive reservation prevents accidental overwrite by a concurrent process.
    fd=os.open(dest,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
    try:
        with closing(sqlite3.connect(source.as_uri()+"?mode=ro",uri=True,timeout=15)) as src, closing(sqlite3.connect(dest)) as out:
            src.backup(out)
            result=out.execute("PRAGMA integrity_check").fetchall()
            if result!=[("ok",)]:raise RuntimeError("La copia no pasó integrity_check.")
        return dest
    except Exception:
        dest.unlink(missing_ok=True);raise

def postgres_backup(url,dest):
    # pg_dump uses a consistent snapshot. Avoid showing credentials in process args.
    if not shutil.which("pg_dump") or not shutil.which("pg_restore"):raise RuntimeError("Instala las herramientas pg_dump y pg_restore de PostgreSQL.")
    dest=Path(dest).resolve()
    if dest.exists():raise ValueError("El destino ya existe.")
    dest.parent.mkdir(parents=True,exist_ok=True)
    fd=os.open(dest,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
    try:
        env={**os.environ,"PGDATABASE":url,"PGCONNECT_TIMEOUT":"10"}
        # Don't print subprocess logs that could expose connection strings.
        r=subprocess.run(["pg_dump","--format=custom","--no-password","--file",str(dest)],env=env,capture_output=True,timeout=600)
        if r.returncode or not dest.stat().st_size:raise RuntimeError("pg_dump falló; revisa las credenciales y la conexión de forma privada.")
        with open(os.devnull,"wb") as out:
            subprocess.run(["pg_restore","--list",str(dest)],stdout=out,stderr=out,check=True,timeout=60)
        return dest
    except Exception:
        dest.unlink(missing_ok=True);raise

def main():
    load_dotenv(ROOT/".env")
    parser=argparse.ArgumentParser(description="Copia privada integral de la base real de Golden Tips. Incluye usuarios y datos comerciales.")
    parser.add_argument("--dest",help="Ruta de salida nueva. Por defecto, carpeta privada backups.")
    args=parser.parse_args()
    url=os.getenv("DATABASE_URL","")
    stamp=datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    default=ROOT/"backups"/("golden-real-"+stamp+(".dump" if url.startswith(("postgres://","postgresql://")) else ".db"))
    dest=Path(args.dest) if args.dest else default
    if url.startswith(("postgres://","postgresql://")):p=postgres_backup(url,dest)
    else:
        source=Path(os.getenv("DATABASE_PATH","data/golden_tips.db"))
        if not source.is_absolute():source=ROOT/source
        p=sqlite_backup(source,dest)
    print("Copia integral verificada:",p)
    print("Contiene datos privados y hashes de cuentas. No la subas a GitHub. Almacénala cifrada y prueba una restauración separada.")
if __name__=="__main__":main()
