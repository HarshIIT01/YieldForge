"""SQLite run-manifest audit store (stdlib sqlite3)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
import os
from pathlib import Path
import sqlite3
import uuid

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS run_manifests (
    run_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    endpoint TEXT NOT NULL,
    engine TEXT NOT NULL,
    n_items INTEGER NOT NULL,
    n_errors INTEGER NOT NULL,
    input_hash TEXT NOT NULL,
    output_hash TEXT NOT NULL,
    code_version TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_run_manifests_created ON run_manifests(created_at DESC);
"""


@dataclass(frozen=True, slots=True)
class StoredRun:
    """Persisted run manifest record."""

    run_id: str
    created_at: str
    endpoint: str
    engine: str
    n_items: int
    n_errors: int
    input_hash: str
    output_hash: str
    code_version: str


def default_db_path() -> Path:
    """Resolve SQLite database path from YF_DB_PATH or default ./out/yieldforge_runs.sqlite3."""
    raw = os.environ.get("YF_DB_PATH", "").strip()
    if raw:
        return Path(raw)
    return Path("out/yieldforge_runs.sqlite3")


def _connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=5.0)
    conn.row_factory = sqlite3.Row
    conn.executescript(_SCHEMA_SQL)
    return conn


def record_run(
    *,
    endpoint: str,
    engine: str,
    n_items: int,
    n_errors: int,
    input_hash: str,
    output_hash: str,
    code_version: str,
    db_path: Path | None = None,
) -> StoredRun:
    """Persist a run manifest record to SQLite and return the stored row."""
    target = db_path or default_db_path()
    row = StoredRun(
        run_id=uuid.uuid4().hex,
        created_at=datetime.now(tz=UTC).isoformat(),
        endpoint=endpoint,
        engine=engine,
        n_items=n_items,
        n_errors=n_errors,
        input_hash=input_hash,
        output_hash=output_hash,
        code_version=code_version,
    )
    with _connect(target) as conn:
        conn.execute(
            """
            INSERT INTO run_manifests (
                run_id, created_at, endpoint, engine, n_items, n_errors,
                input_hash, output_hash, code_version
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                row.run_id,
                row.created_at,
                row.endpoint,
                row.engine,
                row.n_items,
                row.n_errors,
                row.input_hash,
                row.output_hash,
                row.code_version,
            ),
        )
    return row


def list_runs(limit: int = 20, db_path: Path | None = None) -> list[StoredRun]:
    """Return the most recent persisted run manifests."""
    capped = max(1, min(limit, 200))
    target = db_path or default_db_path()
    with _connect(target) as conn:
        rows = conn.execute(
            """
            SELECT run_id, created_at, endpoint, engine, n_items, n_errors,
                   input_hash, output_hash, code_version
            FROM run_manifests
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (capped,),
        ).fetchall()
    return [StoredRun(**dict(r)) for r in rows]


def get_run(run_id: str, db_path: Path | None = None) -> StoredRun | None:
    """Fetch a single persisted run manifest by run_id, or None if not found."""
    target = db_path or default_db_path()
    with _connect(target) as conn:
        row = conn.execute(
            """
            SELECT run_id, created_at, endpoint, engine, n_items, n_errors,
                   input_hash, output_hash, code_version
            FROM run_manifests
            WHERE run_id = ?
            """,
            (run_id,),
        ).fetchone()
    return StoredRun(**dict(row)) if row is not None else None
