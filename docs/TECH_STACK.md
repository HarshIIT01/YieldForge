# TECH_STACK.md — approved technology

## Rule on versions
**Do not write version numbers from memory.** In Phase 0 the agent installs the packages below into a fresh environment, confirms they work, and records the *exact installed versions* in `pyproject.toml` (`==` pins) and a fully resolved lockfile (`requirements.lock` with hashes, via `pip-compile --generate-hashes` or `uv pip compile`). Docker base image is pinned by exact tag **and** digest after verifying it pulls.

## Language & runtime
- Python 3.12 (a single minor version, pinned in Dockerfile and `pyproject.toml`).

## Runtime dependencies (keep this list SMALL)
| Purpose | Choice | Why |
|---|---|---|
| Exact arithmetic | stdlib `decimal` | Auditable reference; no float drift. |
| Fast path | `numpy` | Vectorized discounting across bonds; deterministic float64 ops. |
| API | `fastapi` + `uvicorn` | Typed contracts, auto OpenAPI docs. |
| Validation/serialization | `pydantic` v2 | Strict models; Decimals as strings. |
| Dates, CSV, hashing, sqlite, concurrency | stdlib (`datetime`, `csv`, `hashlib`, `sqlite3`, `concurrent.futures`) | Fewer deps = fewer reproducibility failures. |
| Solver | **own Brent implementation** (no SciPy) | Deterministic, small, defensible live. |
| Regression/bootstrap | `numpy` (`linalg.lstsq`, `random.Generator(PCG64(seed))`) | Seeded, reproducible. |

## Dev/test dependencies
`pytest`, `pytest-cov`, `hypothesis`, `ruff` (lint+format), `mypy`, `pip-audit` (or equivalent) for dependency vulnerability checks, `httpx` (API tests).
Optional oracle (dev only, may be skipped if it will not install cleanly): `QuantLib` for cross-checking schedules/prices. Oracle results are *supplementary evidence*; independent hand derivations remain the primary golden tests.

## Frontend
Vanilla HTML/CSS/JS served by FastAPI static files. **No CDN at runtime** (offline container). Charts: hand-rolled inline SVG. No Node build step.

## Explicitly NOT approved
pandas (not needed; slows import and adds weight), SciPy, SQLAlchemy/ORM, Celery/Redis/Kafka, any ML framework, LangChain, any cloud SDK, any unpinned or `latest` dependency, any dependency that needs network at runtime.

## Tooling
- `Makefile` targets: `run`, `serve`, `test`, `test-full`, `lint`, `typecheck`, `bench`, `lock`, `clean`.
- Docker: multi-stage build, non-root user, no secrets baked in, `HEALTHCHECK` for API mode.
- Git: conventional commits; tag `phase-N-complete`.

## Optional (stretch, FR-44 only)
An LLM provider for term-sheet extraction, chosen by env var, **disabled by default**, never imported by core packages. See AI_DESIGN.md.
