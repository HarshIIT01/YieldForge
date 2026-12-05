# AI_DESIGN.md — LLM / statistical-model design (honest scope)

## 1. Position statement
The pricing path contains **no LLM and no learned model**. Bond pricing is deterministic mathematics; putting a model in that path would harm correctness (35% of the score) and defensibility. AI appears in exactly two places:

| Component | Type | Status |
|---|---|---|
| Demand elasticity estimation | Classical statistics (OLS on log-log demand curve, seeded bootstrap CIs) | **P0** — not an LLM |
| Term-sheet extractor (free text → structured `TermSheet`) | LLM with strict schema + validation + human confirmation | **P2 stretch**, disabled by default |
| AI *development* assistants (Antigravity etc.) | Used to write code | Declared and logged in `docs/AI_AUDIT_LOG.md` |

**RAG is not applicable** and must not be added: there is no knowledge corpus to retrieve from.

## 2. Elasticity model (P0)
Let bids be `(y_i, q_i)`; investor i buys any amount up to `q_i` at yield ≥ `y_i` (equivalently price ≤ `P_i = Price(y_i)`).
- Demand at price P: `D(P) = Σ q_i · 1[P_i ≥ P]` (non-increasing in P).
- Model: `ln D(P) = a − ε ln P`, so ε is the (constant) price elasticity of demand (reported as a positive magnitude; sign convention documented).
- Fit: OLS via `numpy.linalg.lstsq` over distinct price points with `D>0`.
- Uncertainty: nonparametric **bootstrap over bids** (resample investors with replacement), `n_bootstrap` default 1000, percentile CI, seeded `PCG64`. Also report analytic OLS SE for comparison.
- Diagnostics: R², n_points, residual pattern flag; `fit_warning` if R² < configured threshold (default 0.8) or n_points < 3 or price range < 1e-6 relative.
- Honest limitation (must appear in README/SUBMISSION): a constant-elasticity form is an assumption; staircase demand from a finite bid book violates OLS independence, so bootstrap CIs are *approximate*; report calibration (C-13).
- Output also includes arc elasticities between adjacent price grid points (model-free view).

## 3. Term-sheet extractor (P2, only if all P0/P1 gates passed)
**Purpose:** convenience front-end; never authoritative.
- Input: free-text term-sheet paragraph.
- Provider: selected by env `YF_LLM_PROVIDER` + `YF_LLM_API_KEY` (never committed). Default `none` ⇒ feature off, endpoint returns `FEATURE_DISABLED`.
- **Prompt contract** (system): "Extract only fields explicitly stated in the text into the JSON schema provided. If a field is not stated, output null. Never infer, guess, or calculate. Output JSON only."
- Output constrained to the `TermSheet` JSON Schema; parsed with strict pydantic; unknown fields rejected.
- **Post-processing:** every extracted field is returned with the *source span* quoted from the text; fields with null remain unfilled; the UI forces user confirmation/edit before the term sheet can be priced. The deterministic validators run afterwards.
- **Safety:** treat input text as untrusted (prompt-injection): the model has no tools, no network, no file access; output is data only, never executed. Max input length enforced.
- **Eval:** hand-label ≥ 30 synthetic term-sheet paragraphs; report field-level precision/recall and *hallucination rate* (field filled but not in text). Report real numbers only. If not built or not evaluated, SUBMISSION must say "not implemented".
- Tests use a **recorded-fixture fake provider only for unit-testing the plumbing**; fixtures are never presented as model-quality evidence.

## 4. Prompt/versioning rules
Prompts live in `src/yieldforge/ai/prompts/*.txt` (only if P2 built), versioned, hashed into the run manifest.

## 5. What must NOT happen
- No LLM-generated numbers in any result.
- No "AI explains the price" text presented as computed output.
- No claims of accuracy for AI features without a measured evaluation in `benchmarks/results/`.
