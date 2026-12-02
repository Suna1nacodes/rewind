import json
import sqlite3

DB_PATH = "rewind.db"

def get_db():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    return db

def init_db():
    db = get_db()
    db.executescript("""
    CREATE TABLE IF NOT EXISTS runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        task TEXT NOT NULL,
        parent_run_id INTEGER,
        forked_at_step INTEGER,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS steps (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id INTEGER NOT NULL,
        idx INTEGER NOT NULL,
        kind TEXT NOT NULL,
        name TEXT,
        input TEXT,
        output TEXT,
        snapshot TEXT,
        latency_ms INTEGER DEFAULT 0,
        tokens_in INTEGER DEFAULT 0,
        tokens_out INTEGER DEFAULT 0,
        replayed INTEGER DEFAULT 0,
        edited INTEGER DEFAULT 0
    );
    """)
    db.commit()
    db.close()
    def create_run(task, parent_run_id=None, forked_at_step=None):
    db = get_db()
    cur = db.execute(
        "INSERT INTO runs (task, parent_run_id, forked_at_step) VALUES (?, ?, ?)",
        (task, parent_run_id, forked_at_step),
    )
    db.commit()
    run_id = cur.lastrowid
    db.close()
    return run_id

def add_step(run_id, idx, kind, name, input, output, snapshot,
             latency_ms=0, tokens_in=0, tokens_out=0, replayed=0, edited=0):
    db = get_db()
    db.execute(
        """INSERT INTO steps (run_id, idx, kind, name, input, output, snapshot,
           latency_ms, tokens_in, tokens_out, replayed, edited)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (run_id, idx, kind, name, json.dumps(input), json.dumps(output),
         json.dumps(snapshot), latency_ms, tokens_in, tokens_out, replayed, edited),
    )
    db.commit()
    db.close()