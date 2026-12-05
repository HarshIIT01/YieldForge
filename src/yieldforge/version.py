"""Package version and git commit SHA resolution."""

from __future__ import annotations

import os
from pathlib import Path

PACKAGE_VERSION = "0.1.0"


def get_version() -> dict[str, str]:
    """Return the package version and commit SHA if available.

    Reads YF_GIT_SHA from the environment first (injected at Docker build time),
    falling back to reading .git/HEAD if present, or 'unknown'.

    Returns:
        Dictionary with 'version' and 'commit' keys.
    """
    commit = os.environ.get("YF_GIT_SHA", "").strip()
    if not commit:
        commit = _read_git_head()
    return {"version": PACKAGE_VERSION, "commit": commit or "unknown"}


def _read_git_head() -> str:
    """Attempt to read the current git commit SHA from .git without invoking a shell."""
    git_dir = Path(__file__).resolve().parents[2] / ".git"
    head_file = git_dir / "HEAD"
    if not head_file.is_file():
        return ""
    head_content = head_file.read_text(encoding="utf-8").strip()
    if head_content.startswith("ref: "):
        ref_path = git_dir / head_content[5:]
        if ref_path.is_file():
            return ref_path.read_text(encoding="utf-8").strip()[:12]
        return ""
    return head_content[:12]
