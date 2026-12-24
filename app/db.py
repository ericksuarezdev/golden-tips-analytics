import os
import re
import sqlite3
from datetime import datetime, timezone
from contextlib import contextmanager

SQLITE_SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS events (
 id INTEGER PRIMARY KEY AUTOINCREMENT, sport TEXT NOT NULL, league TEXT NOT NULL,
 home_team TEXT NOT NULL, away_team TEXT NOT NULL, start_time TEXT,
 status TEXT NOT NULL DEFAULT 'scheduled', source TEXT NOT NULL DEFAULT 'manual',
 external_id TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS odds (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
 bookmaker TEXT NOT NULL DEFAULT 'manual', market TEXT NOT NULL,
 selection TEXT NOT NULL, decimal_odds REAL NOT NULL CHECK(decimal_odds > 1.0),
 captured_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_events_sport ON events(sport);
CREATE INDEX IF NOT EXISTS idx_odds_event ON odds(event_id);
"""

POSTGRES_SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
 id BIGSERIAL PRIMARY KEY, sport TEXT NOT NULL, league TEXT NOT NULL,
 home_team TEXT NOT NULL, away_team TEXT NOT NULL, start_time TEXT,
 status TEXT NOT NULL DEFAULT 'scheduled', source TEXT NOT NULL DEFAULT 'manual',
 external_id TEXT, created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS odds (
 id BIGSERIAL PRIMARY KEY, event_id BIGINT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
 bookmaker TEXT NOT NULL DEFAULT 'manual', market TEXT NOT NULL, selection TEXT NOT NULL,
 decimal_odds DOUBLE PRECISION NOT NULL CHECK(decimal_odds > 1.0),
 captured_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_events_sport ON events(sport);
CREATE INDEX IF NOT EXISTS idx_odds_event ON odds(event_id);

"""

def is_postgres(target):
    return str(target or '').startswith(('postgres://', 'postgresql://'))

class PostgresConnection:
    def __init__(self, connection):
        self.connection = connection
    def execute(self, sql, params=()):
        # Existing application SQL uses SQLite-style placeholders.
        return self.connection.execute(sql.replace('?', '%s'), params)
    def commit(self):
        self.connection.commit()
    def rollback(self):
        self.connection.rollback()
    def close(self):
        self.connection.close()

def connect(target):
    if is_postgres(target):
        try:
            import psycopg
            from psycopg.rows import dict_row
        except ImportError as exc:
            raise RuntimeError("Instala psycopg[binary] para usar PostgreSQL.") from exc
        conn = psycopg.connect(target, row_factory=dict_row, connect_timeout=10)
        return PostgresConnection(conn)
    con = sqlite3.connect(target, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA busy_timeout = 15000")
    return con

def init_db(target):
    if is_postgres(target):
        con = connect(target)
        try:
            # Older SQLite-shaped PostgreSQL deployments may lack source/external_id.
            for statement in POSTGRES_SCHEMA.split(";"):
                if statement.strip():
                    con.connection.execute(statement)
            con.execute("ALTER TABLE events ADD COLUMN IF NOT EXISTS source TEXT NOT NULL DEFAULT 'manual'")
            con.execute("ALTER TABLE events ADD COLUMN IF NOT EXISTS external_id TEXT")
            con.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_events_source_external_id ON events(source,external_id) WHERE external_id IS NOT NULL AND external_id <> ''")
            for table, columns in EXTRA_COLUMNS.items():
                for name, kind in columns.items():
                    con.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {name} {kind}")
            con.execute(PREDICTIONS_SCHEMA.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY").replace("event_id INTEGER", "event_id BIGINT"))
            migrate_v6(con)
            con.commit()
        finally:
            con.close()
        return
    os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
    with connect(target) as con:
        con.execute("PRAGMA journal_mode = WAL")
        con.executescript(SQLITE_SCHEMA)
        columns = {row["name"] for row in con.execute("PRAGMA table_info(events)").fetchall()}
        if "source" not in columns:
            con.execute("ALTER TABLE events ADD COLUMN source TEXT NOT NULL DEFAULT 'manual'")
        if "external_id" not in columns:
            con.execute("ALTER TABLE events ADD COLUMN external_id TEXT")
        con.execute("""CREATE UNIQUE INDEX IF NOT EXISTS idx_events_source_external_id
          ON events(source, external_id)
          WHERE external_id IS NOT NULL AND external_id <> ''""")
        for table, cols in EXTRA_COLUMNS.items():
            existing = {row["name"] for row in con.execute(f"PRAGMA table_info({table})").fetchall()}
            for name, kind in cols.items():
                if name not in existing:
                    con.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
        con.execute(PREDICTIONS_SCHEMA)
        migrate_v6(con)
        con.execute("UPDATE odds SET captured_at=replace(captured_at, ' ', 'T') || '+00:00' WHERE captured_at LIKE '____-__-__ __:__:__'")

@contextmanager
def db_session(target):
    con = connect(target)
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()

EXTRA_COLUMNS = {
    "events": {"home_score": "REAL", "away_score": "REAL", "updated_at": "TEXT", "result_observed_at": "TEXT", "home_logo": "TEXT", "away_logo": "TEXT"},
    "odds": {"point": "REAL", "provider_updated_at": "TEXT", "region": "TEXT"},
}
PREDICTIONS_SCHEMA = """
CREATE TABLE IF NOT EXISTS predictions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id INTEGER REFERENCES events(id) ON DELETE SET NULL,
    label TEXT NOT NULL, model TEXT NOT NULL, probability REAL NOT NULL CHECK(probability >= 0 AND probability <= 1),
    outcome INTEGER CHECK(outcome IN (0,1)), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resolved_at TEXT
)
"""

def migrate_v6(con):
    con.execute("CREATE INDEX IF NOT EXISTS idx_events_sport_start ON events(sport,start_time)")
    con.execute("CREATE INDEX IF NOT EXISTS idx_events_start ON events(start_time)")
    con.execute("CREATE INDEX IF NOT EXISTS idx_odds_event_capture ON odds(event_id,captured_at)")
    con.execute("CREATE TABLE IF NOT EXISTS app_migrations (name TEXT PRIMARY KEY)")
    if con.execute("SELECT name FROM app_migrations WHERE name='utc_events_v6'").fetchone(): return
    # Preserve invalid input for review; do not delete or rewrite scores/IDs.
    for r in con.execute("SELECT id,start_time FROM events WHERE start_time IS NOT NULL").fetchall():
        try:
            value=datetime.fromisoformat(str(r["start_time"]).replace("Z","+00:00"))
            if value.tzinfo is None: value=value.replace(tzinfo=timezone.utc)
            utc=value.astimezone(timezone.utc).isoformat()
            if utc!=r["start_time"]: con.execute("UPDATE events SET start_time=? WHERE id=?",(utc,r["id"]))
        except (ValueError,TypeError,OverflowError): pass
    con.execute("INSERT INTO app_migrations VALUES('utc_events_v6') ON CONFLICT DO NOTHING")
