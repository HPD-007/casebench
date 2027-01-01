import json
import sqlite3
from contextlib import contextmanager, closing
from engine import SUITES


@contextmanager
def connect(target):
    pg = target.startswith(("postgres://", "postgresql://"))
    if pg:
        import psycopg
        db = psycopg.connect(target, connect_timeout=5)
    else:
        db = sqlite3.connect(target, timeout=10)
    key = "BIGSERIAL PRIMARY KEY" if pg else "INTEGER PRIMARY KEY"
    with closing(db), db:
        def query(sql, args=()):
            return db.execute(sql.replace("?", "%s") if pg else sql, args)
        query(f"CREATE TABLE IF NOT EXISTS runs(id {key}, report TEXT)")
        query(f"CREATE TABLE IF NOT EXISTS problems(id {key}, builtin INTEGER UNIQUE, payload TEXT)")
        query("CREATE TABLE IF NOT EXISTS reviews(run_id BIGINT PRIMARY KEY, payload TEXT)")
        if query("SELECT COUNT(*) FROM problems WHERE builtin IS NOT NULL").fetchone()[0] < len(SUITES):
            for i, item in enumerate(SUITES):
                query("INSERT INTO problems(builtin,payload) VALUES (?,?) ON CONFLICT(builtin) DO NOTHING",
                      (i, json.dumps(item)))
        yield query
