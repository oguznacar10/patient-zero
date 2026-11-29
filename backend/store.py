"""Tiny SQLite store for sessions, student profiles, agent plans and inbox."""
import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "patient_zero.db"
_lock = threading.RLock()


def _conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB_PATH, check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c


JSON_FIELDS = ("transcript", "feedback", "reflection")


def migrate(db: sqlite3.Connection):
    """Create the tables and add later columns; rows written before a column existed read back as NULL."""
    db.executescript("""
CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, student TEXT, case_id TEXT, mode TEXT,
  started REAL, ended REAL, transcript TEXT, feedback TEXT);
CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, student TEXT, ts REAL, kind TEXT, payload TEXT);
""")
    cols = [r[1] for r in db.execute("PRAGMA table_info(sessions)")]
    if "difficulty" not in cols:
        db.execute("ALTER TABLE sessions ADD COLUMN difficulty TEXT DEFAULT 'medium'")
    if "reflection" not in cols:
        db.execute("ALTER TABLE sessions ADD COLUMN reflection TEXT")
    db.commit()


_db = _conn()
migrate(_db)


def new_session(student: str, case_id: str, mode: str, difficulty: str = "medium") -> str:
    sid = uuid.uuid4().hex[:12]
    with _lock:
        _db.execute("INSERT INTO sessions (id, student, case_id, mode, started, ended, transcript, feedback, difficulty) VALUES (?,?,?,?,?,?,?,?,?)",
                    (sid, student, case_id, mode, time.time(), None, "[]", None, difficulty))
        _db.commit()
    return sid


def get_session(sid: str) -> dict | None:
    with _lock:
        r = _db.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["transcript"] = json.loads(d["transcript"] or "[]")
        d["feedback"] = json.loads(d["feedback"]) if d["feedback"] else None
        d["reflection"] = json.loads(d["reflection"]) if d.get("reflection") else None
        return d


def update_session(sid: str, **fields):
    sets, vals = [], []
    for k, v in fields.items():
        sets.append(f"{k}=?")
        vals.append(json.dumps(v) if k in JSON_FIELDS else v)
    with _lock:
        _db.execute(f"UPDATE sessions SET {', '.join(sets)} WHERE id=?", (*vals, sid))
        _db.commit()


def list_sessions(student: str, limit: int = 50) -> list[dict]:
    with _lock:
        rows = _db.execute("SELECT id FROM sessions WHERE student=? ORDER BY started DESC LIMIT ?", (student, limit)).fetchall()
        return [get_session(r["id"]) for r in rows]


def kv_get(key: str, default=None):
    with _lock:
        r = _db.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
        return json.loads(r["value"]) if r else default


def kv_set(key: str, value):
    with _lock:
        _db.execute("INSERT OR REPLACE INTO kv VALUES (?,?)", (key, json.dumps(value)))
        _db.commit()


def add_event(student: str, kind: str, payload: dict):
    with _lock:
        _db.execute("INSERT INTO events (student, ts, kind, payload) VALUES (?,?,?,?)", (student, time.time(), kind, json.dumps(payload)))
        _db.commit()


def list_events(student: str, limit: int = 50) -> list[dict]:
    with _lock:
        rows = _db.execute("SELECT * FROM events WHERE student=? ORDER BY id DESC LIMIT ?", (student, limit)).fetchall()
        return [dict(r) | {"payload": json.loads(r["payload"])} for r in rows]
