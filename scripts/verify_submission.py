"""Verify submission structure, exact pins, word count, and required 8 sections."""

from __future__ import annotations

from pathlib import Path
import re
import sys

REQUIRED_TOP_LEVEL = ("README.md", "SUBMISSION.md", "Dockerfile", "src", "tests")
REQUIRED_SECTIONS = (
    "1. Problem Definition",
    "2. Solution Approach",
    "3. User Interface Design",
    "4. System Architecture",
    "5. Invariants, Concurrency",
    "6. Empirical Benchmarks",
    "7. Trade-Off Analysis",
    "8. AI Assistance Audit Log",
)


def main() -> int:
    """Validate submission completeness and print diagnostics."""
    root = Path(__file__).resolve().parents[1]
    errors: list[str] = []

    for item in REQUIRED_TOP_LEVEL:
        if not (root / item).exists():
            errors.append(f"Missing required top-level entry: {item}")

    pyproject = (root / "pyproject.toml").read_text(encoding="utf-8")
    if ">=" in pyproject or "~=" in pyproject:
        errors.append("pyproject.toml contains non-exact (>= or ~=) dependency pin.")

    sub_text = (root / "SUBMISSION.md").read_text(encoding="utf-8")
    words = len(re.findall(r"\S+", sub_text))
    if words > 800:
        errors.append(f"SUBMISSION.md word count {words} exceeds 800-word limit.")

    for sec in REQUIRED_SECTIONS:
        if sec not in sub_text:
            errors.append(f"SUBMISSION.md missing section: {sec}")

    placeholders = re.findall(r"<<FILL BY CANDIDATE[^>]*>>", sub_text)

    print(f"SUBMISSION.md word count: {words} / 800")
    print(f"Candidate placeholders remaining: {len(placeholders)}")
    for ph in placeholders:
        print(f"  - {ph}")

    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1
    print("Submission verification PASSED.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
