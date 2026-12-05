"""Import-direction enforcement test per SYSTEM_ARCHITECTURE.md & SPEC_AMENDMENTS_v1."""

from __future__ import annotations

import ast
from pathlib import Path

ALLOWED_IMPORTS: dict[str, set[str]] = {
    "domain": {"domain", "errors", "config", "money"},
    "dates": {"dates", "domain", "errors", "config", "money"},
    "pricing": {"pricing", "dates", "domain", "errors", "config", "money"},
    "curves": {"curves", "pricing", "dates", "domain", "errors", "config", "money"},
    "demand": {"demand", "pricing", "dates", "domain", "errors", "config", "money"},
    "fast": {"fast", "dates", "domain", "errors", "config", "money", "pricing.cashflows"},
}


def test_import_matrix_enforced() -> None:
    """Verify core packages obey the downward/inward import matrix."""
    src_root = Path(__file__).resolve().parents[2] / "src" / "yieldforge"
    for pkg, allowed in ALLOWED_IMPORTS.items():
        pkg_dir = src_root / pkg
        if not pkg_dir.is_dir():
            continue
        for py_file in pkg_dir.glob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.ImportFrom)
                    and node.module
                    and node.module.startswith("yieldforge.")
                ):
                    parts = node.module.split(".")
                    sub = parts[1]
                    two_part = ".".join(parts[1:3])
                    if sub not in allowed and two_part not in allowed:
                        raise AssertionError(
                            f"Forbidden import '{node.module}' in {py_file}:{node.lineno}"
                        )
