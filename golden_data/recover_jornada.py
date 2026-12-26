"""Recover only the public Jornada service into a new PostgreSQL database.

Use GOLDEN_RESTORE_URL for the empty destination, never DATABASE_URL.
Run python -m golden_data.recover_jornada path/to/snapshot.json.gz
Without --apply the transaction is always rolled back.
"""
import argparse
import gzip
import json
import os
from datetime import datetime

from psycopg import connect


def extract(document):
    if document.get("version") != 4:
        raise ValueError("Expected sports backup v4")
    tables = document["tables"]
    counts = [(r["period"], r["used"]) for r in tables["quota_usage"]]
    if not counts or not all(isinstance(k, str) and k and type(n) is int and n >= 0 for k,n in counts):
        raise ValueError("Invalid quota history")
    cache = []
    for row in tables["model_cache"]:
        key = row["name"]
        if not key.startswith("golden-day-v1-"):
            continue
        if not isinstance(json.loads(row["data"]),dict) or not datetime.fromisoformat(row["updated"]).tzinfo:
            raise ValueError("Invalid cache")
        cache.append((key,row["updated"],row["data"]))
    if not cache:
        raise ValueError("The backup predates Jornada")
    return sorted(counts), sorted(cache)


def restore(conn, document):
    counts,cache = extract(document)
    # No IF NOT EXISTS, no deletes and no upserts. Any conflict cancels the restore.
    conn.execute("CREATE TABLE quota_usage(period TEXT PRIMARY KEY, used INTEGER NOT NULL)")
    conn.execute("CREATE TABLE model_cache(name TEXT PRIMARY KEY, updated TEXT NOT NULL, data TEXT NOT NULL)")
    with conn.cursor() as cur:
        cur.executemany("INSERT INTO quota_usage VALUES (%s,%s)", counts)
        cur.executemany("INSERT INTO model_cache VALUES (%s,%s,%s)", cache)
    if sorted(conn.execute("SELECT period,used FROM quota_usage").fetchall()) != counts:
        raise ValueError("Quota mismatch")
    if sorted(conn.execute("SELECT name,updated,data FROM model_cache").fetchall()) != cache:
        raise ValueError("Cache mismatch")
    return len(counts),len(cache)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup")
    parser.add_argument("--apply",action="store_true")
    args=parser.parse_args()
    dsn=os.environ["GOLDEN_RESTORE_URL"]
    if not dsn or dsn==os.getenv("DATABASE_URL"):
        raise ValueError("Use an independent destination")
    with gzip.open(args.backup) as stream:
        data=json.load(stream)
    with connect(dsn,connect_timeout=8) as conn:
        conn.execute("SET LOCAL search_path TO public")
        if conn.execute("SELECT count(*) FROM pg_tables WHERE schemaname='public'").fetchone()[0]:
            raise ValueError("Destination must be empty")
        report=restore(conn,data)
        if not args.apply:
            conn.rollback()
    print("Committed" if args.apply else "Dry run rolled back",report)


if __name__=="__main__":
    main()
