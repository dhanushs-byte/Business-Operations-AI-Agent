import sqlite3
from pathlib import Path
from contextlib import contextmanager
from app.config import DATABASE_URL

SCHEMA = """
CREATE TABLE IF NOT EXISTS sales (id INTEGER PRIMARY KEY, month TEXT NOT NULL, region TEXT NOT NULL, amount REAL NOT NULL);
CREATE TABLE IF NOT EXISTS crm_customers (id INTEGER PRIMARY KEY, name TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'new', notes TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, goal TEXT NOT NULL, status TEXT NOT NULL, state_json TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, total_tokens INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS pending_actions (id TEXT PRIMARY KEY, run_id TEXT NOT NULL, tool_name TEXT NOT NULL, arguments_json TEXT NOT NULL, state_json TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL, reviewer TEXT, reviewed_at TEXT, decision_reason TEXT);
CREATE TABLE IF NOT EXISTS agent_steps (id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, step_no INTEGER NOT NULL, timestamp TEXT NOT NULL, thought TEXT, action TEXT, input_json TEXT, observation TEXT, tokens INTEGER DEFAULT 0, status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS guard_events (id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, timestamp TEXT NOT NULL, guard_type TEXT NOT NULL, decision TEXT NOT NULL, reason TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS approvals (id INTEGER PRIMARY KEY AUTOINCREMENT, action_id TEXT NOT NULL, run_id TEXT NOT NULL, reviewer TEXT NOT NULL, decision TEXT NOT NULL, reason TEXT, timestamp TEXT NOT NULL);
"""

def _connect():
    if DATABASE_URL.startswith("postgresql://") or DATABASE_URL.startswith("postgres://"):
        try:
            import psycopg
            conn = psycopg.connect(DATABASE_URL)
            conn.autocommit = True
            return conn, "postgres"
        except ImportError as exc:
            raise RuntimeError("Install psycopg[binary] to use PostgreSQL") from exc
    path = DATABASE_URL.removeprefix("sqlite:///")
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn, "sqlite"

@contextmanager
def connection():
    conn, kind = _connect()
    try:
        yield conn, kind
    finally:
        conn.close()

def init_db():
    with connection() as (conn, kind):
        if kind == "sqlite":
            conn.executescript(SCHEMA)
            conn.executemany("INSERT OR IGNORE INTO sales(id,month,region,amount) VALUES(?,?,?,?)", [(1,'March','North',180000),(2,'March','South',142000),(3,'March','West',160000),(4,'April','North',195000),(5,'April','South',155000)])
            conn.execute("INSERT OR IGNORE INTO crm_customers(id,name,status,notes) VALUES(1,'Acme Retail','active','Demo customer')")
            conn.commit()
        else:
            # PostgreSQL-compatible schema; use %s placeholders in application queries.
            with conn.cursor() as cur:
                cur.execute("CREATE TABLE IF NOT EXISTS sales (id SERIAL PRIMARY KEY, month TEXT NOT NULL, region TEXT NOT NULL, amount DOUBLE PRECISION NOT NULL)")
                cur.execute("CREATE TABLE IF NOT EXISTS crm_customers (id SERIAL PRIMARY KEY, name TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'new', notes TEXT DEFAULT '')")
                cur.execute("CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, goal TEXT NOT NULL, status TEXT NOT NULL, state_json TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, total_tokens INTEGER DEFAULT 0)")
                cur.execute("CREATE TABLE IF NOT EXISTS pending_actions (id TEXT PRIMARY KEY, run_id TEXT NOT NULL, tool_name TEXT NOT NULL, arguments_json TEXT NOT NULL, state_json TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL, reviewer TEXT, reviewed_at TEXT, decision_reason TEXT)")
                cur.execute("CREATE TABLE IF NOT EXISTS agent_steps (id SERIAL PRIMARY KEY, run_id TEXT NOT NULL, step_no INTEGER NOT NULL, timestamp TEXT NOT NULL, thought TEXT, action TEXT, input_json TEXT, observation TEXT, tokens INTEGER DEFAULT 0, status TEXT NOT NULL)")
                cur.execute("CREATE TABLE IF NOT EXISTS guard_events (id SERIAL PRIMARY KEY, run_id TEXT NOT NULL, timestamp TEXT NOT NULL, guard_type TEXT NOT NULL, decision TEXT NOT NULL, reason TEXT NOT NULL)")
                cur.execute("CREATE TABLE IF NOT EXISTS approvals (id SERIAL PRIMARY KEY, action_id TEXT NOT NULL, run_id TEXT NOT NULL, reviewer TEXT NOT NULL, decision TEXT NOT NULL, reason TEXT, timestamp TEXT NOT NULL)")
                cur.execute("SELECT COUNT(*) FROM sales")
                if cur.fetchone()[0] == 0:
                    cur.executemany("INSERT INTO sales(month,region,amount) VALUES(%s,%s,%s)", [('March','North',180000),('March','South',142000),('March','West',160000),('April','North',195000),('April','South',155000)])
