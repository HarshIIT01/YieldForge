"""Run manifest dataclass and deterministic hash helpers."""

from __future__ import annotations

from dataclasses import dataclass

from yieldforge.version import get_version


@dataclass(frozen=True, slots=True)
class RunManifest:
    """Audit manifest attached to every pricing, batch, or demand run.

    Attributes:
        input_hash: SHA-256 of canonical input payload.
        output_hash: SHA-256 of canonical output results.
        engine: Engine used ('reference' or 'fast').
        workers: Worker count used for batch execution.
        fallback_count: Number of fast-path price->yield rows that fell back to reference Brent.
        code_version: Package version and git commit SHA.
    """

    input_hash: str
    output_hash: str
    engine: str
    workers: int
    fallback_count: int
    code_version: str

    @classmethod
    def build(
        cls,
        input_hash: str,
        output_hash: str,
        engine: str,
        workers: int = 1,
        fallback_count: int = 0,
    ) -> RunManifest:
        """Construct a RunManifest populated with current package/commit version."""
        ver = get_version()
        return cls(
            input_hash=input_hash,
            output_hash=output_hash,
            engine=engine,
            workers=workers,
            fallback_count=fallback_count,
            code_version=f"{ver['version']}+{ver['commit']}",
        )
