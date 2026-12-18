# Audit Copilot local demo guide (5–7 minutes)

**Important scope note:** This walkthrough uses deterministic fixture components and authored synthetic data. Fixture tests and fixture evaluation numbers are engineering verification only. They are **not** live-model-quality evidence and must not be presented as model accuracy, real auditor validation, or production readiness.

## Prerequisites

- Python 3.11+ and Node 22.
- No API key, Redis, Docker, or vector database is needed for the zero-cost demo.
- Run commands from the `audit-copilot` repository root.
- Windows note: use `.venv\Scripts\python.exe` instead of `.venv/bin/python`, and use PowerShell/WSL syntax for activation. `scripts/serve_live.py` sets a psycopg-compatible event loop on Windows and loads `.env` when present.

## Exact setup and startup commands

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock
python -m pip install --no-deps -e .
npm ci --prefix ui
npm run build --prefix ui
python scripts/serve_live.py --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`.

Demo login values:
- Token: `demo`
- Cycle ID: `demo-cycle`
- Item ID: `demo-item`

## Exact checks

```bash
.venv/bin/python -m pytest tests -q -rs
.venv/bin/python -m ruff check audit_copilot tests tools scripts
.venv/bin/python -m audit_copilot.evaluate
npm ci --prefix ui && npm run build --prefix ui
```

Optional disposable integration check with the companion AssetFlow changes present:

```bash
npm ci --prefix integration
ASSETFLOW_ROOT=/absolute/path/to/assetflow \
COPILOT_PYTHON=/absolute/path/to/audit-copilot/.venv/bin/python \
npm test --prefix integration
```

The integration runner uses an in-memory PostgreSQL-WASM/pgvector database, the real Nest API, the official MCP subprocess, and fixture LLM/embedding components. It makes no paid model call and touches no production database.

Real-Redis tests need a disposable Redis service. With Docker Compose:

```bash
scripts/run_redis_integration.sh
```

Without Docker, point the tests at any disposable test Redis (never production):

```bash
COPILOT_TEST_REDIS_URL=redis://127.0.0.1:6379/0 \
.venv/bin/python -m pytest tests/integration/test_real_redis_limits.py -q
```

Read-only live readiness check (optional; loads private `.env` if present, makes no paid call, and prints no secrets):

```bash
.venv/bin/python scripts/check_live_readiness.py
```

It checks configuration and chat + embedding prices, pgvector version and `vector(1536)` column/row count, Redis ping, and free model-list listings for the configured chat and embedding models (`gemini-3.5-flash-lite` and `gemini-embedding-001` by default). It does not verify credits, quota, or live model output. A bounded synthetic live smoke is separate and explicit opt-in:

```bash
python scripts/run_live_smoke.py --allow-live-calls
```

It requires `--allow-live-calls`, live mode, Gemini chat and embedding providers, an empty fallback, single-agent mode, and a valid non-negative daily cap (0 disables the cap). It writes `artifacts/live-smoke.json` (ignored) and prints a safe summary without secrets or prompts. Do not run it against real evidence or prefill the database with non-synthetic policies.

## Synthetic demo data and expected outputs

- `audit_copilot/demo.py` supplies fixed synthetic records: cycle `demo-cycle`, item `demo-item`, asset `DEMO-001`, department `finance`, jurisdiction `IN-RJ`, audit date `2026-01-01`, and an approved transfer record.
- `corpus/policies.json` contains 65 authored synthetic clauses, including 5 inactive clauses, with explicit department, jurisdiction, and effective-date metadata.
- `FixtureLLM` returns a fixed reviewable proposal and refuses when grounded context is absent. It is a plumbing fixture, not a trained classifier.

Expected normal path:
1. Submit `demo` with cycle `demo-cycle`, item `demo-item`, and the synthetic question `approved transfer custody evidence effective dates physical presence` (the prefilled question can produce the low-relevance refusal instead).
2. The investigation returns `AWAITING_REVIEW`.
3. The UI shows allow-listed evidence records with SHA-256 hashes, applicable policy clauses, claim-level citations, and a clearly marked fixture-only result.
4. Enter a nonempty human review note and approve. The state becomes `APPLIED`.
5. Submit the identical approval again. The response returns the same receipt and does not create a second write.
6. Reject a fresh proposal instead of approving it. The state becomes `REJECTED`, and a later approve attempt returns `409`.

## Synthetic demo visuals

Genuine browser captures of the demo UI are stored in `docs/assets/`:

![Synthetic demo walkthrough](assets/demo.gif)

- `demo-01-start.png` — start screen in synthetic demo mode
- `demo-02-investigation.png` — fixed fixture proposal with evidence and policy citation
- `demo-03-review.png` — human review note before approval
- `demo-04-approved.png` — applied synthetic receipt

The demo GIF has four frames (2 seconds each, looping) made from those captures. They use the in-memory fixture LLM and synthetic records only; the `demo` token is masked, no API keys or secrets appear, and no live provider call was made for the screenshots.

## Refusal and failure examples

- Low-relevance question, for example `zyxwvutsrqponmlkjihg`, returns `REFUSED` before any model call with reason `low_relevance`.
- Missing audit context (department, jurisdiction, or audit date) returns `REFUSED` with `missing_policy_context`.
- Missing clause metadata, wrong department, wrong jurisdiction, future clauses, and expired clauses are excluded before model input and logged with stable reason codes.
- Empty evidence, conflicting evidence, invalid citations, unsupported claims, and exceeded budgets fail closed or produce a refusal.
- Missing or `EMPLOYEE`/`DEPARTMENT_HEAD` role returns `401`/`403`; a non-manager cannot use the manager-only MVP tools.
- An unknown item returns `409` from the API; changed evidence before approval returns `409` and asks for reinvestigation.
- A stale item at approval time returns `409` from AssetFlow; changed payload reuse of an idempotency key returns `409`.
- Live mode fails closed without Redis and verified `COPILOT_PRICES_JSON` token rates.

**Fixture-only caveat:** The 50-case fixture evaluation logs retrieval misses and poor fixture scores by design. Its results are engineering harness checks only, never live-model-quality evidence. The 30 citation-support pairs are labelled **synthetic, single labeller**.

## 5–7 minute narration outline

**0:00–0:45 — Problem and architecture.** “Audit Copilot helps a reviewer investigate an audit item using grounded evidence and policy, while keeping every write behind explicit human approval. It is a separate read-only service with an MCP boundary into AssetFlow.”

**0:45–1:45 — Run one investigation.** “I enter the existing manager token, then run an investigation for one audit cycle item. The server derives the asset from the authorized item; the model never chooses URLs, SQL, or write endpoints.”

**1:45–2:45 — Grounding, citations, and policy scope.** “Evidence comes only from six fixed read-only MCP tools, projected through allow-listed fields. Policy retrieval filters by department, jurisdiction, and audit date before any model sees a clause. Every claim citation is checked against the actual fetched source or retrieved clause. That proves provenance, not semantic entailment.”

**2:45–3:45 — Human approval and idempotency.** “The model can only propose. A reviewer must approve or reject with a note. Approval rechecks the evidence digest, uses an atomically stored idempotency key, and writes one mark, receipt, activity event, and notification. Retrying the same approval returns the same receipt.”

**3:45–4:45 — Authorization and boundaries.** “The delegated AssetFlow JWT is revalidated on every request. Manager roles are enforced, the MCP child gets no database or LLM secrets, and all model tools stay read-only. Refusals and permission failures fail closed.”

**4:45–5:45 — Cost and reliability guardrails.** “The orchestration enforces a wall-time budget, call count, input-character limit, and output-token bound. Live mode uses Redis Lua scripts for shared concurrency, per-user rate limits, and daily spend reservations with settlement. It fails closed without Redis or verified prices. This is a guardrail, not an invoice guarantee.”

**5:45–7:00 — Evaluation caveats and limitations.** “What I ran here is synthetic fixture engineering verification: 50 synthetic cases, 40 retrieval queries, and 30 single-labeller citation-support pairs. The fixture model is intentionally weak, so I do not claim model accuracy or semantic retrieval quality. No live model call, real auditor evaluation, production deployment, or production migration has occurred. Multi-agent mode remains opt-in and has no demonstrated advantage.”

## Likely interview questions and concise answers

**Why use MCP?** It gives one narrow, auditable read-only boundary with six fixed tools. Authorization and asset binding happen server-side from cycle/item IDs.

**How do you stop hallucinated citations?** Citations reference collected evidence IDs or retrieved clause IDs, and quoted text must match the source verbatim. Unfetched IDs or non-verbatim quotes are rejected. Verbatim matching does not prove the claim is logically supported; human review is still required.

**What does the retrieval score mean, and what is the recall@5 ceiling?** Each of the 40 synthetic fixture queries lists 6 relevant clauses, but retrieval returns top 5. Therefore recall@5 cannot exceed 5/6 (0.8333). The fixture retriever currently gets mean recall@5 0.8125, retrieves all 5 possible relevant clauses on most queries, and leaves 5 wrong-topic clauses across top-5 results. The miss log records at least one missing relevant ID per query; it does not mean zero relevant clauses were returned. These are fixture-only results, not live retrieval quality.

**How does policy scope work?** Every clause has department, jurisdiction, effective-from, and effective-to metadata. Missing context or metadata fails closed. Wrong scope, future, and expired clauses are excluded before model exposure and logged with reason codes. No reranker is used.

**How is authorization enforced?** The service revalidates the delegated AssetFlow JWT on each request through `/auth/me`. Only `ADMIN` and `ASSET_MANAGER` are allowed in this MVP. The MCP boundary checks cycle status, item membership, and item-to-asset binding on every read.

**What can the model write?** Nothing. Model-backed roles have no write tools. Only the explicit human review endpoint can apply a stored mark, and it keeps the existing role checks and freshness checks.

**What prevents duplicate writes on retry?** AssetFlow checks the idempotency receipt and request hash inside a transaction. The same key and body replay the stored receipt; a different body with the same key conflicts. Unknown responses stay retryable with the same stored key and body.

**What are the cost guardrails?** Per-investigation time, call, input, and output bounds, plus Redis-backed shared concurrency, per-user start limits, and a UTC-day spend cap covering both chat and embedding calls. Live calls reserve cost before the request and settle from recorded usage; unknown embedding usage or failed requests can consume the full reservation. 429 stops immediately without retry or failover; only transient 5xx/transport errors get bounded retries. Missing Redis or verified chat/embedding prices fails closed.

**Why keep single-agent as the default?** The 50-case fixture set shows no multi-agent advantage, and fixture accuracy is poor for both modes. Multi-agent remains an opt-in comparison until real evaluated labels show a clear benefit.

**What are the main limitations?** No live-provider output or real-auditor evaluation has run. Fixture results are engineering checks only. Evidence and policy citations prove provenance, not entailment. The SQLite journal is local and not encrypted. The service is not production-hardened or multi-tenant.

**What is not done?** No production deployment, no staging/production migration, no full live evaluation, and no independent second-labeller review. Real Redis integration tests (4/4) passed against a remote TLS service. A bounded synthetic live smoke passed on 2026-12-18 with 65 synthetic clauses ingested, one synthetic investigation, and three pre-model refusal checks; see `docs/VERIFICATION.md` for usage, latency, citations, and USD 0.316194 total conservative Redis cap accounting (free-tier billing is operator-confirmed, not invoice-verified). The remaining blockers are the unavailable second independent labeller (labels stay `synthetic, single labeller`), unapproved full live evaluation, and held pgvector iterative-scan benchmark and claim-support verifier. The AssetFlow branch `feature/audit-copilot-integration` remains local-only at `e852a1f`, and the exposed OpenAI key was revoked by the operator and never used.

## Cleanup

Stop the server with `Ctrl+C`. Then remove only disposable local demo state:

```bash
rm -f artifacts/copilot.db artifacts/copilot.db-shm artifacts/copilot.db-wal
rm -f artifacts/evaluation.json
rm -rf ui/dist
```

Optional dependency cleanup (all ignored by Git):

```bash
rm -rf .venv ui/node_modules integration/node_modules
```

Never commit `.env`, databases, environments, dependency folders, generated build output, or evaluation artifacts. Never run destructive database commands against shared or production data. The disposable integration runner closes its own in-memory database and processes.
