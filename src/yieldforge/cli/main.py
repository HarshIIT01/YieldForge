"""CLI main entrypoint for YieldForge."""

from __future__ import annotations

import sys

from yieldforge.cli.demo import run_demo


def main() -> int:
    """Execute the YieldForge CLI demo command.

    Returns:
        Exit code (0 on success).
    """
    status = run_demo()
    print(status)
    return 0


if __name__ == "__main__":
    sys.exit(main())
