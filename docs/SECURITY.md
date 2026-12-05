# SECURITY.md

Threat model: a small financial computation service evaluated in a container by third parties, possibly fed malicious or accidental bad input. No real customer data.

## 1. Secrets
- No secrets in the repo, image, or logs. `.env.example` lists variable *names* only (`YF_API_KEY`, `YF_LLM_PROVIDER`, `YF_LLM_API_KEY`, `YF_DB_PATH`). `.env` is git-ignored.
- Secret scanning: run `git grep -nE "(api[_-]?key|secret|token|password)\s*[:=]"` and a dedicated scanner if installable (e.g., `gitleaks`) before the freeze; record result.
- `make run` requires **no** secrets and no network.

## 2. Authentication / authorization
- Out of scope for the product (single-tenant demo). Optional: if `YF_API_KEY` is set, API requires `X-API-Key` header (constant-time compare). Default: off, bind to `127.0.0.1` outside Docker; in Docker bind `0.0.0.0` only for the mapped port.
- Document this explicitly as a limitation in README.

## 3. Input validation & resource limits
- Strict pydantic models (`extra="forbid"`), size caps (body, rows, bids, bootstrap iterations ≤ configured max, batch workers ≤ cores×2).
- Decimal parsing: reject `NaN`, `Infinity`, exponents beyond bounds, > 40 significant digits.
- Dates: reject out-of-range years (e.g., outside 1900–2200).
- Schedule explosion guard: max periods per bond (e.g., 12 × 100 years), max total periods per batch.
- Time limits: per-request timeout; solver iteration cap.
- Upload handling: stream to temp file with size cap, never trust filenames, no path joins with user strings, delete temp files.
- Output: CSV exports neutralize formula injection (prefix `'` for cells starting `= + - @ \t \r`).

## 4. Injection and unsafe constructs
- Parameterized SQL only (`?` placeholders). No string-built SQL.
- No `eval`, `exec`, `pickle`, `yaml.load` (unsafe), `subprocess(shell=True)`.
- JSON only for interchange; canonical serializer shared everywhere.

## 5. Dependencies & supply chain
- Exact pins + hashed lockfile; `pip-audit` (or equivalent) run and result recorded; unresolved advisories documented, never hidden.
- Prefer stdlib; every added dependency requires a DECISIONS_LOG entry.
- Docker: pinned base image tag + digest, multi-stage, non-root user, read-only root FS where practical, no `curl | sh`, no `latest`, `.dockerignore` excludes `.git`, `.env`, `out/`.

## 6. Web/UI
- Serve static files only from `ui/static`; escape all dynamic text (use `textContent`, never `innerHTML` with user data); CSP header `default-src 'self'`; no third-party scripts; CORS disabled by default.

## 7. LLM-specific (only if FR-44 built)
Untrusted-text handling per AI_DESIGN §3; no tools for the model; outputs validated; API key from env only; disabled by default; rate/length limits.

## 8. Logging & privacy
Log hashes, counts, durations, error codes — never full payloads. No PII in sample data.

## 9. Pre-freeze security checklist
`pip-audit` clean/documented · secret scan clean · Docker runs non-root · fuzz test for `INTERNAL_ERROR` passes · body-size limit test passes · injection-string tests pass · no debug mode in image.
