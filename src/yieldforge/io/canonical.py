"""Canonical JSON serialization and deterministic SHA-256 hashing."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
import hashlib
import json
from typing import Any


def _canonical_default(obj: Any) -> Any:
    """Convert domain primitives to canonical JSON-serializable types."""
    if isinstance(obj, Decimal):
        return str(obj)
    if isinstance(obj, date):
        return obj.isoformat()
    raise TypeError(f"Object of type {type(obj).__name__} is not canonical-JSON serializable")


def canonical_dumps(obj: Any) -> str:
    """Serialize obj to deterministic compact canonical JSON (sorted keys, no whitespace).

    Args:
        obj: JSON-serializable object (supports Decimal and datetime.date).

    Returns:
        Canonical UTF-8 JSON string.
    """
    return json.dumps(
        obj,
        sort_keys=True,
        separators=(",", ":"),
        default=_canonical_default,
        ensure_ascii=True,
    )


def sha256_canonical(obj: Any) -> str:
    """Compute 'sha256:<hex>' digest of canonical JSON representation of obj.

    Args:
        obj: Object to hash.

    Returns:
        Prefixed SHA-256 hex digest string.
    """
    digest = hashlib.sha256(canonical_dumps(obj).encode("utf-8")).hexdigest()
    return f"sha256:{digest}"


class IncrementalHasher:
    """Incremental SHA-256 hasher over canonical JSON lines in index order (ADR-016)."""

    def __init__(self) -> None:
        """Initialize an empty SHA-256 hash state."""
        self._hasher = hashlib.sha256()

    def update_item(self, obj: Any) -> None:
        """Feed one canonical JSON line into the hash state."""
        line = canonical_dumps(obj) + "\n"
        self._hasher.update(line.encode("utf-8"))

    def hexdigest(self) -> str:
        """Return 'sha256:<hex>' of all fed items."""
        return f"sha256:{self._hasher.hexdigest()}"
