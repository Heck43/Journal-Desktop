"""Local SQLite offline cache for non-secret educational snapshots."""

from __future__ import annotations

import json
import os
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1

DEFAULT_TTL_DAYS: dict[str, int] = {
    "schedule": 14,
    "progress": 30,
    "homework": 14,
}


def default_cache_db_path() -> Path:
    """Return the default per-user SQLite cache path under LOCALAPPDATA."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    base_dir = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    return base_dir / "JournalDesktop" / "journal.db"


@dataclass(frozen=True, slots=True)
class CachedSnapshot:
    """Deserialized cache payload with freshness timestamps."""

    payload: Any
    fetched_at: datetime
    expires_at: datetime

    @property
    def is_expired(self) -> bool:
        return datetime.now(UTC) > self.expires_at


class LocalCacheStore:
    """Thread-safe SQLite snapshot cache storing only non-secret API data."""

    def __init__(self, db_path: Path | str) -> None:
        self._path = Path(db_path)
        self._init_schema()

    @property
    def path(self) -> Path:
        return self._path

    def _connect(self) -> sqlite3.Connection:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self._path, timeout=5.0)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            current_version = conn.execute("PRAGMA user_version;").fetchone()[0]
            if current_version < SCHEMA_VERSION:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS cache_entries (
                        namespace TEXT NOT NULL,
                        cache_key TEXT NOT NULL,
                        payload_json TEXT NOT NULL,
                        fetched_at TEXT NOT NULL,
                        expires_at TEXT NOT NULL,
                        PRIMARY KEY (namespace, cache_key)
                    );
                    """
                )
                conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION};")

    def put(
        self,
        namespace: str,
        cache_key: str,
        payload: Any,
        *,
        fetched_at: datetime | None = None,
        ttl_days: int | None = None,
    ) -> datetime:
        """Persist a JSON-serializable snapshot and return its UTC fetched_at timestamp."""
        now = fetched_at.astimezone(UTC) if fetched_at is not None else datetime.now(UTC)
        days = ttl_days if ttl_days is not None else DEFAULT_TTL_DAYS.get(namespace, 14)
        expires = now + timedelta(days=max(1, days))
        serialized = json.dumps(payload, ensure_ascii=False)

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO cache_entries (namespace, cache_key, payload_json, fetched_at, expires_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(namespace, cache_key) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    fetched_at = excluded.fetched_at,
                    expires_at = excluded.expires_at;
                """,
                (namespace, cache_key, serialized, now.isoformat(), expires.isoformat()),
            )
        return now

    def get(
        self,
        namespace: str,
        cache_key: str,
        *,
        allow_expired: bool = False,
    ) -> CachedSnapshot | None:
        """Load a cached snapshot, returning None if absent or expired (unless allow_expired)."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT payload_json, fetched_at, expires_at
                FROM cache_entries
                WHERE namespace = ? AND cache_key = ?;
                """,
                (namespace, cache_key),
            ).fetchone()

        if row is None:
            return None

        payload_json, fetched_raw, expires_raw = row
        try:
            payload = json.loads(payload_json)
            fetched_at = datetime.fromisoformat(fetched_raw)
            expires_at = datetime.fromisoformat(expires_raw)
        except (ValueError, TypeError):
            self.delete(namespace, cache_key)
            return None

        snapshot = CachedSnapshot(payload=payload, fetched_at=fetched_at, expires_at=expires_at)
        if snapshot.is_expired and not allow_expired:
            return None
        return snapshot

    def delete(self, namespace: str, cache_key: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM cache_entries WHERE namespace = ? AND cache_key = ?;",
                (namespace, cache_key),
            )

    def prune_expired(self) -> int:
        """Delete expired rows and return the number of removed entries."""
        now_iso = datetime.now(UTC).isoformat()
        with self._connect() as conn:
            cursor = conn.execute(
                "DELETE FROM cache_entries WHERE expires_at < ?;",
                (now_iso,),
            )
            return cursor.rowcount

    def clear(self) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM cache_entries;")
