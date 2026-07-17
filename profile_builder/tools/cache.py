"""
Local cache so repeated runs for the same person don't re-search / re-scrape.

Backed by SQLite (stdlib only, no extra dependency). Keys are a namespace
("search", "page", "profile") plus a hash of the input, so the same cache
file can hold results from every pipeline stage.
"""
from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
import time
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger("profile_builder.cache")

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "cache" / "profile_builder_cache.db"
DEFAULT_TTL_SECONDS = 7 * 24 * 3600  # 1 week


class Cache:
    def __init__(self, db_path: Path = DEFAULT_DB_PATH, ttl_seconds: int = DEFAULT_TTL_SECONDS):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.ttl_seconds = ttl_seconds
        self.conn = sqlite3.connect(str(db_path))
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS cache_entries (
                key TEXT PRIMARY KEY,
                namespace TEXT,
                value TEXT,
                created_at REAL
            )
            """
        )
        self.conn.commit()

    @staticmethod
    def _make_key(namespace: str, raw_key: str) -> str:
        digest = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
        return f"{namespace}:{digest}"

    def get(self, namespace: str, raw_key: str) -> Optional[Any]:
        key = self._make_key(namespace, raw_key)
        row = self.conn.execute(
            "SELECT value, created_at FROM cache_entries WHERE key = ?", (key,)
        ).fetchone()
        if row is None:
            return None
        value_json, created_at = row
        if time.time() - created_at > self.ttl_seconds:
            logger.debug("cache expired for %s", key)
            self.delete(namespace, raw_key)
            return None
        try:
            return json.loads(value_json)
        except json.JSONDecodeError:
            return None

    def set(self, namespace: str, raw_key: str, value: Any) -> None:
        key = self._make_key(namespace, raw_key)
        self.conn.execute(
            "INSERT OR REPLACE INTO cache_entries (key, namespace, value, created_at) "
            "VALUES (?, ?, ?, ?)",
            (key, namespace, json.dumps(value), time.time()),
        )
        self.conn.commit()

    def delete(self, namespace: str, raw_key: str) -> None:
        key = self._make_key(namespace, raw_key)
        self.conn.execute("DELETE FROM cache_entries WHERE key = ?", (key,))
        self.conn.commit()

    def clear_all(self) -> None:
        self.conn.execute("DELETE FROM cache_entries")
        self.conn.commit()
