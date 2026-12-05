"""Lint test enforcing no float usage or Decimal(float) in reference paths."""

from __future__ import annotations

import ast
from pathlib import Path

REFERENCE_DIRS = ("dates", "pricing")


def test_no_float_in_reference_modules() -> None:
    """Ensure dates/ and pricing/ contain no float literals, float() calls, or Decimal(float)."""
    src_root = Path(__file__).resolve().parents[2] / "src" / "yieldforge"
    for pkg in REFERENCE_DIRS:
        pkg_dir = src_root / pkg
        for py_file in pkg_dir.glob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, float):
                    raise AssertionError(
                        f"Float literal {node.value!r} forbidden in {py_file}:{node.lineno}"
                    )
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id == "float"
                ):
                    raise AssertionError(f"float() call forbidden in {py_file}:{node.lineno}")
                if (
                    isinstance(node, ast.Name)
                    and node.id == "float"
                    and not isinstance(node.ctx, ast.Store)
                ):
                    raise AssertionError(f"float reference forbidden in {py_file}:{node.lineno}")
