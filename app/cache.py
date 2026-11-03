"""Tiny SQLite key/value cache with TTL, so repeated searches don't re-hit the sites."""

import json
import sqlite3
import threading
import time
from typing import Any

from app.config import CACHE_DIR

_lock = threading.Lock()
_conn: sqlite3.Connection | None = None


def _db() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        _conn = sqlite3.connect(str(CACHE_DIR / "cache.sqlite3"), check_same_thread=False)
        _conn.execute("CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT, exp REAL)")
    return _conn


def get(key: str) -> Any | None:
    with _lock:
        row = _db().execute("SELECT v, exp FROM kv WHERE k = ?", (key,)).fetchone()
    if row is None or row[1] < time.time():
        return None
    return json.loads(row[0])


def set(key: str, value: Any, ttl: int) -> None:
    with _lock:
        _db().execute(
            "INSERT OR REPLACE INTO kv (k, v, exp) VALUES (?, ?, ?)",
            (key, json.dumps(value), time.time() + ttl),
        )
        _db().commit()
