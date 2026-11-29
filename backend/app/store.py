"""SQLite storage for guest requests (swap for Postgres in production)."""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone

DB_PATH = os.getenv("INTELL_DB", os.path.join(os.path.dirname(__file__), "..", "intell.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS requests (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    room TEXT,
    guest_name TEXT,
    message TEXT NOT NULL,
    department TEXT NOT NULL,
    category TEXT,
    urgency TEXT,
    confidence REAL,
    summary TEXT,
    language TEXT,
    engine TEXT,
    needs_human INTEGER,
    reason TEXT,
    status TEXT NOT NULL DEFAULT 'open',
    external_ref TEXT,
    delivery TEXT
);
"""


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _conn() as c:
        c.executescript(SCHEMA)


def save_request(room, guest_name, message, decision: dict, external_ref, delivery: dict) -> dict:
    rid = "INT-" + uuid.uuid4().hex[:8].upper()
    row = {
        "id": rid,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "room": room, "guest_name": guest_name, "message": message,
        "department": decision["department"], "category": decision["category"],
        "urgency": decision["urgency"], "confidence": decision["confidence"],
        "summary": decision["summary"], "language": decision["language"],
        "engine": decision["engine"], "needs_human": int(decision["needs_human"]),
        "reason": decision["reason"], "status": "open",
        "external_ref": external_ref, "delivery": json.dumps(delivery),
    }
    with _conn() as c:
        c.execute(
            f"INSERT INTO requests ({','.join(row)}) VALUES ({','.join('?' * len(row))})",
            list(row.values()),
        )
    return get_request(rid)


def get_request(rid: str) -> dict | None:
    with _conn() as c:
        r = c.execute("SELECT * FROM requests WHERE id = ?", (rid,)).fetchone()
    return _row(r) if r else None


def list_requests(department: str | None = None, status: str | None = None) -> list[dict]:
    sql, args = "SELECT * FROM requests WHERE 1=1", []
    if department:
        sql += " AND department = ?"
        args.append(department)
    if status:
        sql += " AND status = ?"
        args.append(status)
    sql += " ORDER BY created_at DESC"
    with _conn() as c:
        return [_row(r) for r in c.execute(sql, args).fetchall()]


def update_status(rid: str, status: str) -> dict | None:
    with _conn() as c:
        c.execute("UPDATE requests SET status = ? WHERE id = ?", (status, rid))
    return get_request(rid)


def _row(r: sqlite3.Row) -> dict:
    d = dict(r)
    d["needs_human"] = bool(d["needs_human"])
    d["delivery"] = json.loads(d["delivery"] or "{}")
    return d
