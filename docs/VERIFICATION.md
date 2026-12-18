# Executed verification and remaining acceptance

## Scope

Local source implementation on AssetFlow branch `arena/595baf83-assetflow`, checkout base `e3b214055c58d14f7daec678dbcfa1393bef397e`. The current checkout had pre-existing infrastructure modifications; those were not reset or included in the copilot integration package. The separately named Audit Copilot GitHub repository was empty when inspected. **No code was pushed there or to the AssetFlow remote by this implementation turn.**

“Phases 2–5” are the copilot retrieval, orchestration, human review and evaluation phases—not the earlier capacity-test stages. All four have code and fixture/integration coverage. This is **not** a claim that live LLM quality or a production rollout has passed.

## Results actually executed

> **Fixture-only caveat:** All results in this historical table are local engineering checks with synthetic fixtures, not live-model-quality evidence.

| Check | Result | What it proves |
|---|---|---|
| Python safety/HTTP/MCP/provider-contract/evaluation tests | **29 passed** | Auth, scope, source provenance, refusal schema, budgets, failure paths, human review/retry and fixture runner |
| AssetFlow frontend suite | **112 passed, 18 files** | Existing frontend regression suite plus 3 new copilot-panel tests |
| AssetFlow backend unit suite | **123 passed, 18 suites** | Existing backend unit regressions |
| AssetFlow backend E2E suite, final run | **203 passed, 7 skipped, 22 suites passed** | Real Nest API, PostgreSQL-WASM migrations, existing workflows and new human decision contract |
| New copilot decision E2E coverage | **7 cases** (included above) | Atomic mark/receipt/activity/notification; retry; rollback; stale/closed/denied/wrong-item rejection |
| Cross-service acceptance | **PASS** | Real AssetFlow HTTP + official MCP subprocess + real PostgreSQL FTS and pgvector + stored proposal + human apply + repeat receipt |
| Actual six MCP tools against real API | **PASS** | Fixed route mappings, delegated bearer, cycle/item binding; wrong item denied |
| Backend build | **PASS** | Nest/TypeScript build |
| AssetFlow frontend build | **PASS** | TypeScript + Vite integration build |
| Standalone review UI build | **PASS** | React/Vite production bundle |
| Python Ruff checks / compile | **PASS** | Static checks, import/syntax validation |
| Fixture evaluation run | **30 cases × 3 variants, 40 queries, 10 refusal questions** | Evaluation plumbing; not model-quality evidence |
| Live preview HTTP smoke | **PASS** | Index 200, demo health, investigation 201, AWAITING_REVIEW |
| Whitespace diff check | **PASS** | No Git whitespace errors |

Seven existing E2E tests were skipped because the optional live S3 bucket and Redis queue test services were not configured. They are not copilot feature passes. Existing pg-driver deprecation and React Router future-flag warnings remain. The rollback test deliberately emits a synthetic server-error log and then proves no mutation/receipt survived.

### Reproduction commands

From AssetFlow root with local Python environment installed:

```bash
.venv/bin/python -m pytest audit-copilot/tests -q
npm test -- --run
npm run test:unit --prefix backend -- --runInBand --silent
npm run test:e2e --prefix backend -- --runInBand --silent
npm run build --prefix backend
npm run build
npm run build --prefix audit-copilot/ui
npm test --prefix audit-copilot/integration
cd audit-copilot && ../.venv/bin/python -m audit_copilot.evaluate
```

The initial Prisma generation command could not download native engines from `binaries.prisma.sh` under this sandbox's network restrictions. For **client generation only**, the Rust-free `engineType=client` schema was generated with unused native-engine paths explicitly set to `/bin/false`; it completed successfully. No native migration command is claimed to have run. All SQL migrations were actually replayed by the disposable PostgreSQL-WASM test database, through the real Prisma PG adapter. On a normal allowed development machine use ordinary `npm run prisma:generate`.

## What is NOT verified

- Live OpenAI/Gemini generation, paid semantic embeddings, provider availability or invoice-level costs. External provider API hosts are outside this sandbox's network allowlist; no user keys were requested or read.
- Model finding precision/recall/F1, calibrated refusal performance, real semantic retrieval recall, or multi-agent advantage.
- Real organizational policy authority or independently reviewed evaluation labels. The 60 clauses and cases are authored synthetic data.
- Docker image/Compose execution: Docker is not installed in this workspace. Definitions are supplied, not called proven.
- Remote GitHub Actions success for the new workflow. CI files were written but no push/run was performed.
- Browser automation in a real browser engine. Review panel interactions were tested in jsdom; preview HTTP and production builds were tested.
- Production deployment, production DB migration, actual user pilot, distributed concurrency/load, hard dollar spend caps or multi-tenancy.
- Telegram approvals, automatic cycle-open execution, PDF/OCR ingestion, or learned cross-encoder reranking. These are explicitly outside this version.

## Fixture evaluation interpretation

The demo model intentionally returns a fixed reviewable transfer-investigation proposal, or refuses when no policy context exists. It is a UI/integration fixture, not a trained classifier. Consequently, fixture evaluation does **not** demonstrate useful accuracy or refusal quality. Poor fixture scores are retained, not hidden. Its first full run classified only 4/30 cases correctly in the single/multi variants and refused none of the 10 unknown questions. **Do not put these on a resume as model performance.** The no-retrieval variant refuses because the same citation safety remains enforced.

Use the runner with explicitly approved live APIs and reviewed labels to obtain actual model results. Publish the actual comparison even if single-agent performs better. Citation existence precision must not be relabelled as factual correctness.

## Resume claims supported now

You may describe the implemented architecture and executed test counts, carefully scoped to this local implementation. Do not claim live LLM quality, production deployment, guaranteed hallucination prevention, a semantic retrieval score or a measured multi-agent improvement.

## Next acceptance gates

1. Transfer the standalone service into the requested repository in a session attached to that repository; review/apply the companion AssetFlow patch against its actual current checkout, without resetting unrelated changes.
2. Review real policies and labels; configure a dedicated non-production pgvector database and private provider credentials outside chat.
3. Explicitly approve a small paid embedding/generation smoke (`--limit 1` limits each evaluation set), inspect traces, then run the full labelled evaluation within a chosen budget.
4. Validate live review against staging AssetFlow, and separately review proxy, retention/encryption and deployment controls before production.

## Repository transfer session (2026-11-15)

The standalone contents of a nested `audit-copilot-service/` snapshot were imported at the repository root without replacing existing root files. That redundant nested snapshot was later removed during repository cleanup; see the 2026-12-18 cleanup section. No credentials, real environment files, databases, virtual environments, `node_modules`, build output, or evaluation artifacts were imported or staged.

Checks run from the imported root:

- OpenAI host reachability probe (unauthenticated `HEAD`): HTTP 401, confirming the host responded only; this does **not** verify credentials, generation, embeddings, or provider account access.
- Python suite: **29 passed** (locked dependencies installed in an ignored local virtual environment).
- Standalone review UI production build: **passed**.
- Fixture evaluator: **30 cases × 3 variants, 40 retrieval queries, 10 refusal questions**. Mean synthetic fixture retrieval recall@5 **0.7625**. Single / multi / no-retrieval accuracy: **0.1333 / 0.1333 / 0.0**; macro precision: **0.0190 / 0.0190 / 0.0**, macro recall: **0.1429 / 0.1429 / 0.0**, and macro-F1: **0.0336 / 0.0336 / 0.0**. Single / multi citation-existence precision: **1.0 / 1.0**; labelled-citation relevance precision: **0.80 / 0.8333**. Refused **0/10** unknown questions. These results are engineering-fixture output only, not live model-quality evidence; poor results are retained.
- Live provider usage: **none**. `OPENAI_API_KEY` and `GEMINI_API_KEY` were not present in the private process environment. No generation or embedding request was made. OpenAI live generation/embedding verification is **BLOCKED**; Gemini live verification is **BLOCKED**. No API usage or API cost was incurred/recorded; the cost of a future full paid evaluation remains **unknown** pending provider usage and complete verified pricing.
- At the time of this first transfer check, the companion AssetFlow patch was **not yet applied** because no checkout was available. A later follow-up below records the actual checkout review and isolated integration run. No production migration, deployment, or production change occurred.

The full paid evaluation remains pending execution; no live provider call was made because credentials were absent. A maximum full-evaluation spend of **USD 1** was subsequently approved, but the run remains blocked until private provider/database configuration is available. The only branch present in the Audit Copilot remote at initial inspection was `main`; no merge or deployment was performed.


## AssetFlow companion follow-up (2026-11-15)

Reviewed `https://github.com/BhaveshSab/assetflow`, branch `arena/595baf83-assetflow`, actual checked-out head `705db9a2e4d58f4775b09af1661146d53d667a6a`. The checkout was clean before review. Declared patch base `e3b214055c58d14f7daec678dbcfa1393bef397e` was present in history; the branch had substantial subsequent infrastructure work, but `git apply --check` succeeded and no pre-existing local edits were overwritten. The companion patch is now applied only on a separate local branch, `feature/audit-copilot-integration`; the original branch remains untouched.

Two current-tree integration issues were corrected before acceptance:

1. The companion migration was dated `20261022000000`, earlier than existing current migrations through `20261110090000`. It was moved forward to `20261115120000_copilot_decisions` so a fresh deployment applies it in sequence.
2. The proposed AssetFlow workflow assumed the standalone service existed inside the AssetFlow checkout, but it is published separately. It now checks out the service repository at tested commit `f4d7f0d155321b2eb9ccb77bf155a5811c124d27` into a separate workspace path and uses paths consistent with both checkouts. This CI has not run remotely; the source commit and AssetFlow branch still need authenticated pushes.

Executed against this actual AssetFlow checkout with local disposable test state only:

- AssetFlow backend TypeScript build: **passed**.
- AssetFlow frontend production build: **passed**.
- Copilot panel tests: **3 passed**.
- Copilot decision API E2E: **7 passed** (the synthetic activity-failure error in test output is an intentional rollback case).
- Cross-service integration via real Nest API + in-memory PostgreSQL-WASM/pgvector + official MCP stdio: **passed** for scoped reads, grounded proposal, human approval, and idempotent retry. The LLM remains a fixture; this is not live-provider evidence.
- Audit Copilot Python tests: **29 passed**; Ruff: **passed**; review UI build: **passed**; fixture evaluation rerun: engineering-only, same poor results described above.

No production migration, deployment, remote CI run, provider API call, or paid live evaluation occurred. The full evaluation cap approved later is USD 1, but OpenAI credentials and a dedicated non-production embedding database are still absent from the private environment, so even the bounded live smoke remains blocked. No API usage was recorded; live-evaluation costs are unknown.

## Follow-up: refusal, citation, Redis guardrail, and UI changes (2026-11-15)

The repository has additional changes beyond the earlier verification section above, including local backend commits and UI changes. Latest executed checks after the current backend edits:

- Audit Copilot Python: `.venv/bin/python -m pytest tests -q` — **49 passed**.
- Ruff: `.venv/bin/python -m ruff check audit_copilot tests` — **passed**.
- AssetFlow frontend: `npm test -- --run` — **113 passed across 18 files**, including 4 copilot panel tests; after the stale-warning disable change, the focused panel suite was rerun (**4 passed**) and `npm run build` — **passed**.
- Standalone review UI: `npm run build` — **passed**. Its package defines no test script; `npm test` therefore failed with “Missing script”, not a test failure.
- `git diff --check` — **passed** for both repositories.
- AssetFlow `npm ci --ignore-scripts` reported **27 dependency audit findings (16 moderate, 6 high, 5 critical)**. No audit fix was run; this is not asserted to be caused by the copilot UI changes.

The 50-case synthetic fixture report is retained at `artifacts/evaluation.json` (**fixture harness only; not model-quality evidence**): 10/10 unknown questions refused with no errors; mean retrieval recall@5 **0.7625** (bootstrap 95% CI **0.7042–0.8083**, 40 query misses logged). Single and multi each had accuracy **0.38** (95% CI **0.24–0.52**), macro precision **0.1393** (95% CI **0.1287–0.1688**), macro recall **0.25** (95% CI **0.25–0.2857**), and macro-F1 **0.1506** (95% CI **0.1321–0.1857**). Multi without retrieval had accuracy **0.30** (95% CI **0.18–0.44**), macro precision **0.0375** (95% CI **0.0225–0.0575**), macro recall **0.125** (95% CI **0.125–0.1429**), and macro-F1 **0.0577** (95% CI **0.0381–0.0811**). **These are synthetic fixture results only, not live-model quality.** There is no multi-agent advantage in these fixtures; single-agent remains the default.

The separate 30-pair synthetic claim-support label set (manually labelled for this engineering check, not independently reviewed by auditors/policy owners) recorded citation-existence precision **28/30 (0.9333)**, and literal quote-verification versus human semantic support precision **0.5357**, recall **1.0**, F1 **0.6977** (bootstrap F1 CI **0.5128–0.8333**). This reinforces that verbatim citation is not semantic entailment.

Redis Lua code is wired into live app concurrency/rate limits and token-usage spend reservations. Two independent app instances were tested against a shared atomic test double, including shared per-user start limit and shared spend reservation/settlement. **No real Redis server, provider pricing, or live model was tested.** Live mode fails closed without Redis and verified prices. This remains a locally implemented control, not a production-validated or invoice-guaranteed cap.

No production migration, deployment, or remote push occurred. Scoped local commits are `52f1fdf` (backend safety/limits), `985ecb1` (evaluation), `ce7f3ea` (standalone review UI) on Audit Copilot `main`, and `f5ad2d2` (AssetFlow UI only) on `feature/audit-copilot-integration`. Documentation is committed locally as `af174ab`. The pre-existing modified AssetFlow infra files remain untouched and unstaged.

## Current workspace verification (2026-12-17)

This session re-inspected a fresh Windows workspace. The assigned `/home/user/...` paths did not exist, so both repositories were cloned into the workspace from GitHub. Audit Copilot `main` matched `16879d4`; AssetFlow `main` was `60565e0`. The existing Audit Copilot companion patch was applied to a **local, uncommitted** AssetFlow branch `feature/audit-copilot-integration`, with local optional cycle-jurisdiction schema/DTO/migration additions and a Windows test-harness listen adjustment. No AssetFlow change was committed or pushed, and no migration was applied to staging or production.

### Executed engineering checks

All results below are deterministic/synthetic engineering checks only. **No result is live-model-quality evidence.**

- Audit Copilot Python suite: `.venv/Scripts/python.exe -m pytest tests -q -rs` -> **67 passed, 3 skipped**. The 3 skipped tests are the real-Redis integration tests; Docker Compose and Redis are not installed in this workspace.
- Audit Copilot lint: `.venv/Scripts/python.exe -m ruff check audit_copilot tests tools` -> **passed**.
- Audit Copilot review UI: `npm ci --prefix ui && npm run build --prefix ui` -> **passed**.
- Fixture evaluation: `.venv/Scripts/python.exe -m audit_copilot.evaluate` -> **50 synthetic cases, 40 retrieval queries, 10 refusal questions, 40 retrieval misses logged, refusal rate 1.0**. Mean fixture retrieval recall@5 **0.7625** (bootstrap 95% CI 0.7042–0.8083); single and multi fixture accuracy **0.38** (95% CI 0.24–0.52), macro-F1 **0.1506** (95% CI 0.1321–0.1857); multi/no-retrieval accuracy **0.30**, macro-F1 **0.0577**. The report keeps the label **ENGINEERING FIXTURE HARNESS ONLY; NOT MODEL QUALITY**.
- Citation-support provenance: 30 pairs, all marked `synthetic, single labeller`; citation-existence precision **28/30 (0.9333)**. The relabel template/agreement unit test passed with a generated test CSV; no independent relabelling was run because no second independent labeller exists.
- Policy applicability/role tests: 16 focused tests passed covering department, jurisdiction, effective dates, missing context/metadata, future/expired/wrong-scope exclusion logging, bounded role contracts, and single-agent default. No reranker was added.
- Disposable integration probe after fixes: **PASS** — `PASS: investigation, grounded citations, refusal, human application and retry against real API/database` and `PASS: real AssetFlow API + official MCP stdio + PostgreSQL FTS/pgvector + review/idempotent retry. LLM output is FIXTURE, not live.` The probe now asserts delegated identity/role, open cycle, auditor assignment, IDs, API response shape, and department/jurisdiction/audit-date projection.
- AssetFlow: `npm run prisma:generate --prefix backend` -> **passed**; `npm run build --prefix backend` -> **passed**; targeted `copilot.e2e-spec.ts` -> **7 passed**; `audits.e2e-spec.ts` -> **8 passed**; frontend `npm test -- --run` -> **112 passed, 18 files**; focused `AuditCopilotPanel.spec.tsx` -> **3 passed**; `npm run build` -> **passed**.
- `git diff --check` -> **passed** for both repositories.
- Real Redis: **not run**. Docker/Compose and `redis-server` are unavailable here, so shared-instance concurrency/rate limits, spend reserve/settle against a real Redis, restart survival, and Redis-down fail-closed remain covered only by the unit/atomic test-double checks and the skipped integration suite.
- Live model smoke: **not run**. No private `.env`, provider credential environment variables, non-production pgvector database, or Redis service were configured. No live generation/embedding request was made and no provider cost was incurred.

### Integration probe fixes

1. The live MCP child called full `Settings.env()`, which required `COPILOT_REDIS_URL` even though the child deliberately receives no Redis/database/provider secrets. Every read therefore became `ScopeError`. MCP read configuration now uses `Settings.env(require_runtime_controls=False)` while still validating mode and URL; a regression test covers it.
2. On Windows, psycopg async requires a selector event loop; the disposable probe sets `WindowsSelectorEventLoopPolicy` there.
3. SQLite connections in `Store.connect()` are now closed deterministically, fixing Windows temporary-file cleanup.
4. The probe uses a query grounded in the synthetic corpus for the positive path, keeps the threshold unchanged, and adds a low-relevance refusal path. Diagnostics remain minimal and do not print tokens or full responses.
5. The disposable runner overrides the ambient `PORT=0` with a valid config port before booting AssetFlow.

See `docs/DEMO.md` for the local 5–7 minute walkthrough.

## Live-environment checks (2026-12-17, later same day)

Private values were added to the local workspace. Real credentials were moved out of the tracked `.env.example` into the git-ignored `.env`, and `.env.example` was restored to safe placeholders; no secret was committed.

- **Real Redis integration: passed.** `tests/integration/test_real_redis_limits.py` ran against the configured TLS Redis service: **3 passed**. This covers shared concurrency/rate limits across two app instances, spend reservation/settlement across a client restart, and fail-closed behavior without verified prices. The test's slow fixture delay was raised from 0.3 s to 2.0 s because remote round-trip latency let the first request finish before the second acquire; the assertions were not changed.
- **Dedicated policy database: schema ready, corpus empty.** The configured Neon PostgreSQL database has pgvector enabled. `schema.sql` created the `copilot_clause` table (0 rows). No AssetFlow migration was run, and no AssetFlow database was touched.
- **Live provider smoke: blocked by provider quota.** The OpenAI key passed the free `GET /v1/models` auth check. Both a one-item embedding request and a minimal chat request returned HTTP 429 with `insufficient_quota` / `credit_balance_exhausted`. No embedding ingest ran, so the policy table stays empty. No live generation or embedding completed, and no provider cost was incurred.
- **Readiness check:** `scripts/check_live_readiness.py` reports settings, prices, Redis, and provider auth as OK, and fails on the empty corpus. This matches the blocked live smoke.
- **Primary suite after changes:** `pytest tests -q -rs` -> **67 passed, 3 skipped** (the 3 real-Redis tests skip unless `COPILOT_TEST_REDIS_URL` is set); Ruff -> **passed**.
- **CI update:** added a `redis-integration` job with a Redis service container so the real-Redis tests run without external credentials. The workflow has not run remotely.
- **AssetFlow patch sync:** `assetflow-integration.patch` was regenerated from AssetFlow commit `60565e0..e852a1f` (16 files, includes jurisdiction, DTO, tests, and harness fix). A reverse apply check against the AssetFlow branch passed.

Still not done: live embedding ingest, live model call, bounded live evaluation, funded provider cost check, and independent second-labeller review.

## Re-verification pass (2026-12-17, final check)

**Fixture-only caveat:** All fixture and synthetic results below are engineering checks. They are **not** live-model-quality evidence.

### Repository state verified

- Audit Copilot branch `main` at `91b25aa`; `git ls-remote origin refs/heads/main` returned `91b25aa4813b46c293738c07b61348a1f0bafde6`, so local and remote matched before the new commit. Worktree had no unrelated changes. `.env` is ignored by `.gitignore`; `.env.example` has placeholders only.
- Secret scan: no live key values in tracked files, the companion patch, or reachable history. The only credential-like matches are synthetic PGlite test DSNs in `integration/real-stack.mjs` used only inside the disposable test database. Older `.env.example` revisions contain empty key fields. The exposed OpenAI key was not used. Revocation of that exposed key was not tested because testing it would require using it.
- AssetFlow branch `feature/audit-copilot-integration` at `e852a1f`; worktree clean; not pushed. Remote `main` is `60565e0`. `git apply --reverse --check ../audit-copilot/assetflow-integration.patch` passed. Unrelated `infra/capacity-run`, `infra/scripts`, and `infra/tests` files remain present. The two new migrations exist locally and were not applied to staging or production.

### Commands and outcomes

| Check | Command | Result |
|---|---|---|
| Audit Copilot unit/safety suite | `.venv/Scripts/python.exe -m pytest tests -q -rs` | **67 passed, 3 skipped** |
| Audit Copilot lint | `.venv/Scripts/python.exe -m ruff check audit_copilot tests tools scripts` | **passed** |
| Audit Copilot UI build | `node node_modules/vite/bin/vite.js build` in `ui/` | **passed** (Vite 6.4.6) |
| Fixture evaluation | `.venv/Scripts/python.exe -m audit_copilot.evaluate` | **50 cases, 40 queries, 10 refusal questions, refusal rate 1.0**, recall@5 **0.8125** (95% CI 0.7958–0.8292), 40 misses logged |
| Real Redis integration | `COPILOT_TEST_REDIS_URL=<configured TLS Redis> .venv/Scripts/python.exe -m pytest tests/integration/test_real_redis_limits.py -q` | **3 passed** against a real remote TLS Redis service |
| Disposable integration probe | `node integration/real-stack.mjs` with `ASSETFLOW_ROOT=../assetflow` and `COPILOT_PYTHON=.venv/Scripts/python.exe` | **PASS**: real AssetFlow API + official MCP stdio + PGlite PostgreSQL/pgvector + fixture LLM + review/idempotent retry |
| Readiness check | `.venv/Scripts/python.exe scripts/check_live_readiness.py` | **exit 1**: settings, Redis ping and provider auth OK; FAIL prices and database |
| Gemini free auth check | `GET https://generativelanguage.googleapis.com/v1beta/models` with configured key | **HTTP 200**; no paid call |
| Policy DB read-only check | `check_database()` with local `hostaddr` override | **reachable**: `copilot_clause` exists, pgvector present, **0 rows**; DNS fails without `hostaddr` |
| AssetFlow Prisma client | `node node_modules/prisma/build/index.js generate` in `backend/` | **passed** |
| AssetFlow backend build | `node node_modules/@nestjs/cli/bin/nest.js build` in `backend/` | **passed** |
| AssetFlow full backend E2E | `PORT=3000 node node_modules/jest/bin/jest.js --config ./test/jest-e2e.json --runInBand --silent` | **22 suites passed, 2 skipped; 206 passed, 7 skipped** |
| AssetFlow focused E2E | same jest command with `copilot.e2e-spec.ts audits.e2e-spec.ts` | **2 suites, 15 passed** (copilot 7 + audits 8) |
| AssetFlow frontend tests | `node node_modules/vitest/vitest.mjs run` | **18 files, 112 passed** |
| AssetFlow focused panel test | `node node_modules/vitest/vitest.mjs run src/components/dashboard/AuditCopilotPanel.spec.tsx` | **3 passed** |
| AssetFlow frontend build | `node node_modules/vite/bin/vite.js build` | **passed** |
| Receipt note disposable check | temporary Node script with PGlite + CopilotDecision migration + seed rows | **passed**: 4 read-only queries, orphan count 0, CSV export/import restored 2 rows with notes intact; temp script removed |

The 3 skipped Python tests are the real-Redis integration tests that skip unless `COPILOT_TEST_REDIS_URL` is set. The 2 skipped E2E suites are the existing optional live S3/Redis queue tests.

### Retrieval miss analysis and deterministic change

All 40 retrieval queries have 6 relevant clauses, but the evaluation returns top-5, so recall@5 has a ceiling of 5/6 (0.8333). The old ranking also tied many clauses on plain token coverage and broke ties by clause ID, which let wrong-topic clauses enter the top 5.

The fixture retriever (`DemoRetrieval`) now removes common English stop words for ranking, applies inverse document frequency weights, includes clause titles in the hash-vector cosine, and breaks ties by IDF score instead of ID. Reported `relevance` stays plain token coverage, so the 0.45 threshold and low-relevance refusal behavior are unchanged.

- Fixture recall@5: **0.7625 -> 0.8125** (95% CI 0.7958–0.8292), with non-relevant clauses in top 5 reduced from 17 to 5.
- Refusal rate stays **1.0**; no threshold, filtering, citation or refusal rule was weakened.
- All 67 unit tests still pass; fixture single/multi accuracy and macro-F1 are unchanged (0.38 / 0.1506).
- **This is a synthetic fixture ranking improvement only, not real-world or live-model quality.**

### Live smoke decision: blocked, no paid call

No live embedding ingest, live generation or live evaluation ran; provider spend was **USD $0**. Exact blockers:

1. `LLM_PROVIDER=openai`, but `COPILOT_PRICES_JSON` only has a `gemini-3.8-flash` entry. The readiness check fails `prices` for the configured provider.
2. Chat generation supports OpenAI and Gemini adapters, but live semantic embeddings are implemented only for OpenAI (`OpenAIEmbedder`). The configured Gemini key cannot fill the embedding role without a code change.
3. The local OpenAI key passed the free `/v1/models` auth check, but it is not funded and the exposed key must not be reused. No paid provider call was made.
4. The Neon policy database has 0 clause rows and needs the local `hostaddr` DNS override. Its non-production status and authorization for ingest were not independently confirmed, so no ingest ran.
5. No full live evaluation was attempted because the bounded smoke prerequisites are missing.

### Improvements added in this pass

- `docs/THREAT_MODEL.md`: trust boundaries for browser, same-origin proxy, API, MCP child, SQLite journal, Redis, policy database, model provider, AssetFlow API and database.
- `docs/RECEIPTS.md`: safe backup/restore and read-only query note for `CopilotDecision` receipts, checked against a disposable PGlite database.
- `.github/workflows/ci.yml`: added `integration-probe` Linux job that checks out AssetFlow at `60565e0`, applies `assetflow-integration.patch`, builds the backend, and runs the PGlite/fixture probe. Existing `redis-integration` job uses a disposable `redis:7.4-alpine` service with no external secrets. Neither remote job has been executed on GitHub yet.
- `docs/DEMO.md`: corrected Redis test instructions and the live-provider blocker wording.

Still not done: live embedding ingest, live model call, bounded live evaluation, funded provider spend check, remote GitHub Actions runs, and independent second-labeller review.

## Gemini embedding adapter and readiness re-check (2026-12-18)

Added `GeminiEmbedder` in `audit_copilot/retrieval.py`. It calls Gemini `batchEmbedContents` with `embedContentConfig.outputDimensionality` (1536), maps `document`/`query` roles to `RETRIEVAL_DOCUMENT`/`RETRIEVAL_QUERY` for `gemini-embedding-001`, omits `taskType` for `gemini-embedding-2`, and normalizes returned vectors below 3072 dimensions. `make_embedder()` selects OpenAI or Gemini from `COPILOT_EMBEDDING_PROVIDER` (defaults to `LLM_PROVIDER`), `COPILOT_EMBEDDING_MODEL`, and `COPILOT_EMBEDDING_DIM`. `app.py`, `ingest.py`, and `evaluate.py` now use this factory, and `PgRetrieval` sends `task_type="document"` for ingest and `task_type="query"` for search. The readiness check now also constructs the configured embedder and runs a free auth check for the embedding provider. No reranker or model-facing write tool was added.

Private `.env` changes (ignored, not committed): set `COPILOT_EMBEDDING_PROVIDER=gemini` and `COPILOT_EMBEDDING_MODEL=gemini-embedding-001`; corrected `COPILOT_PRICES_JSON` to `gemini` rates of USD 0.30 input / 2.50 output per million (published Google AI Studio standard rates for Gemini 2.5 Flash; the free tier may cost zero); added a local DNS `hostaddr` override to the private Neon URL. The override remains only in the ignored `.env` and is not committed or logged. `.env.example` documents the optional embedding variables without secrets.

Executed checks (no live generation or embedding request was made; provider spend was **USD $0**):

- `pytest tests -q` -> **73 passed, 3 skipped** (the 3 real-Redis tests skip without `COPILOT_TEST_REDIS_URL`). New tests cover the Gemini batch request contract, task-type mapping, `gemini-embedding-2` `taskType` omission, vector normalization, invalid responses, and config/factory selection.
- `ruff check audit_copilot tests tools scripts` -> **passed**.
- Disposable integration probe (`integration/real-stack.mjs`, fixture embedder) -> **PASS**: real AssetFlow API + official MCP stdio + PGlite PostgreSQL/pgvector + review/idempotent retry.
- `scripts/check_live_readiness.py` -> **exit 1**: env file, settings (`mode=live provider=gemini`), prices, mode, Redis ping, provider auth, embeddings (`provider=gemini model=gemini-embedding-001 dim=1536`), and embedding_provider auth all **OK**; **database FAIL: `copilot_clause` is empty**.

The free Gemini auth check passed, but quota and model output were not checked. No live embedding ingest ran, so the policy table stays at 0 rows and live retrieval/evaluation remain blocked. The adapter is covered by mocked HTTP contract tests only; no live semantic embedding or retrieval-quality claim exists. Running `python -m audit_copilot.ingest --allow-paid-embeddings` with the configured free Gemini key remains the next explicit step after ingest authorization is confirmed.

## Remaining-work verification, CI fix, and cleanup (2026-12-18)

**Fixture-only caveat:** All fixture and synthetic results below are engineering checks. They are **not** live-model-quality evidence.

### Repository state verified

- Audit Copilot `main` was at `925a82e` locally and `git ls-remote origin refs/heads/main` returned `925a82e8b5c9593a8c45701966ddd1e8394d27d8`. Uncommitted work from the previous turn (Gemini adapter and related changes) was present and was reviewed and committed in this pass.
- AssetFlow branch `feature/audit-copilot-integration` was clean at `e852a1f`; remote `main` remained `60565e0`. `assetflow-integration.patch` matched `git diff --binary 60565e0..e852a1f` byte-for-byte (1008 lines), reverse apply on `e852a1f` passed, and forward `git apply --check` on a temporary worktree at `60565e0` passed. Unrelated `infra/capacity-run`, `infra/scripts`, and `infra/tests` files remain present. No AssetFlow commit, push, or migration was made.
- Private `.env` key presence was checked without reading values into logs: `GEMINI_API_KEY`, `COPILOT_REDIS_URL`, and `COPILOT_DATABASE_URL` are present; `LLM_PROVIDER=gemini`, `GEMINI_MODEL=gemini-2.5-flash`, `COPILOT_EMBEDDING_PROVIDER=gemini`, and `COPILOT_EMBEDDING_MODEL=gemini-embedding-001`. `COPILOT_EMBEDDING_DIM` is unset and defaults to 1536. The exposed OpenAI key was not used.

### Gemini adapter verification and refinement

- Official Gemini API documentation (checked 2026-12-18) confirms `models/{model}:batchEmbedContents`, per-request `model` format `models/{id}`, `embedContentConfig` with `taskType` and `outputDimensionality`, `RETRIEVAL_DOCUMENT`/`RETRIEVAL_QUERY` task types for `gemini-embedding-001`, and response `embeddings[].values`. It also lists a 2,048-token input limit and 128–3072 flexible dimensions for `gemini-embedding-001` (recommended 768, 1536, 3072). The configured 1536 dimension matches `schema.sql` `vector(1536)`; `Settings.env()` now rejects other dimensions early instead of failing later in SQL.
- Free model-list checks verified both configured models independently: `gemini-2.5-flash` is listed with `generateContent`; `gemini-embedding-001` is listed with `embedContent` and `asyncBatchEmbedContent`. The readiness script now checks these model listings and methods, not just key authentication. This is a free model-list request only; it does not prove quota or live generation/embedding capability.
- Official Google pricing (checked 2026-12-18) lists Gemini 2.5 Flash at free tier USD 0 with paid input USD 0.30 / output USD 2.50 per million tokens, and `gemini-embedding-001` at free tier USD 0 with paid input USD 0.15 per million tokens. The pricing page also states free-tier data is used to improve Google products. The private `COPILOT_PRICES_JSON` entry uses the published chat rates for the configured provider; free-tier data terms and quota still need operator/privacy approval before any live call.
- `GeminiEmbedder` now retries one transient 429/5xx or timeout/connect failure, fails closed on other HTTP errors, and raises `EmbeddingProviderError` without response bodies, URLs, or keys. It validates response JSON, count, list shape, finite numeric values, dimensions, and non-zero norms before normalizing vectors. No silent input truncation is set; inputs over the model limit fail as provider HTTP errors. New mock tests cover valid batches, normalization, task types, `gemini-embedding-2` `taskType` omission, malformed/truncated responses, wrong dimensions, zero vectors, 400/401/403 non-retry, 429 retry then safe failure, and timeout safe failure.
- No live embedding or generation request was made. Provider/model usage was none; provider spend was USD $0.

### Live smoke decision: blocked

No live embedding ingest, generation, retrieval evaluation, or live model call ran. Exact blockers:

1. The Neon `copilot_clause` table has 0 rows. Its non-production status and authorization for ingest were not independently confirmed, so no corpus ingest was run.
2. The Redis UTC-day USD 1 spend cap covers generation requests only. Embedding calls in `ingest.py` and `PgRetrieval` are not reserved or settled by the Redis limiter, so the smoke cannot currently be hard-capped at USD 1 including embeddings.
3. The free Gemini model-list check passed, but quota and live behavior are unverified. Free-tier data may be used to improve Google products.
4. The exposed OpenAI key is treated as compromised and was not used as a fallback. Revocation remains unconfirmed.

### CI verification and fix

- `.github/workflows/ci.yml` parses with `js-yaml` and defines `offline`, `redis-integration`, and `integration-probe` jobs. The workflow keeps `permissions: contents: read`, uses a disposable `redis:7.4-alpine` service with no external secrets, pins AssetFlow base `60565e0`, and runs the fixture integration probe with no provider secrets.
- **Remote CI did run:** push run `50117923225` for commit `925a82e` completed with conclusion `failure` and **zero jobs**. The workflow name fell back to `.github/workflows/ci.yml`. Root cause: `ASSETFLOW_ROOT: ${{ runner.temp }}/assetflow` in job-level `env`, where GitHub Actions does not allow the `runner` context. Fixed to the literal `/tmp/audit-copilot-assetflow`.
- Earlier remote run `50067399751` at `91b25aa` succeeded for both then-existing jobs: `offline` and `redis-integration`.
- AssetFlow and Audit Copilot repositories are public, so the CI job can clone the pinned AssetFlow base without a token. The companion patch applies cleanly to the pinned base.
- Follow-up remote run `50259745868` at `400fe7f` executed all three jobs after the workflow fix: `redis-integration` and `integration-probe` passed; `offline` failed only because float equality assertions (`0.833333333333333` vs `5/6`, then `0.8124999999999997` vs `0.8125`) differed by platform/Python 3.11 summation. Those assertions were changed to approximate comparisons in `d58424b` and `6dd6c33`.
- Final remote run `50260548830` at `6dd6c33` completed **success**: `offline`, `redis-integration`, and `integration-probe` all passed. GitHub emitted only Node.js 20 action deprecation warnings.

### Repository cleanup

- Confirmed the root `audit_copilot/`, `tests/`, `docs/`, `ui/`, and CI were canonical and newer than the nested snapshot: root has `limits.py`, additional docs, tests, and CI jobs that the snapshot lacks; all snapshot source files differed.
- Removed the redundant `audit-copilot-service/` snapshot and stale `HANDOFF.txt` in a normal commit. Kept `assetflow-integration.patch` because the CI `integration-probe` job depends on it; documented its base commit and role in `README.md`. No Git history was rewritten.
- No screenshots or demo GIF were created because no genuine browser capture was performed; no visuals were fabricated. The README architecture diagram remains text-based.

### Retrieval reporting refinement

- All 40 synthetic retrieval queries have 6 relevant clauses. With top-k = 5, recall@5 has a ceiling of 5/6 = 0.8333, and all-relevant-items-retrieved must be 0 for every query under this fixture design.
- `evaluate.py` now reports and labels: `top_k`, `relevant_items_per_query_mean`, `top_k_ceiling_mean_recall_at_5`, `queries_with_recall_ceiling_below_1`, `all_relevant_items_retrieved_rate`, `all_relevant_items_retrieved_count`, `avoidable_wrong_topic_top5_total`, `avoidable_wrong_topic_top5_queries`, per-query fields, and a miss-logging note. A miss means at least one relevant clause is outside top-k, not that no relevant clause was returned.
- **Fixture-only current metrics:** mean recall@5 **0.8125** (95% CI 0.7958–0.8292), mean ceiling **0.8333**, all-relevant retrieval rate **0.0**, 40 miss entries, **5** avoidable wrong-topic top-5 hits across **5** queries. Department/jurisdiction/date filtering, fail-closed metadata handling, relevance threshold 0.45, refusal behavior, and ranking logic were not weakened or changed. No reranker was added.

### Local checks executed

| Check | Command | Result |
|---|---|---|
| Python suite | `.venv/Scripts/python.exe -m pytest tests -q -rs` | **76 passed, 3 skipped** (real-Redis tests skip without env) |
| Lint | `.venv/Scripts/python.exe -m ruff check audit_copilot tests tools scripts` | **passed** |
| UI build | `node node_modules/vite/bin/vite.js build` in `ui/` | **passed** |
| Fixture evaluation | `.venv/Scripts/python.exe -m audit_copilot.evaluate` | **50 cases, 40 queries, refusal rate 1.0**, fixture-only metrics above |
| Real Redis integration | private `.env` Redis URL passed to `pytest tests/integration/test_real_redis_limits.py -q` | **3 passed** against configured TLS Redis |
| Disposable integration probe | `ASSETFLOW_ROOT=../assetflow COPILOT_PYTHON=.venv/Scripts/python.exe node integration/real-stack.mjs` | **PASS** (fixture LLM; no paid call) |
| Readiness check | `.venv/Scripts/python.exe scripts/check_live_readiness.py` | **exit 1**: only `database` failed (`copilot_clause` empty); prices, Redis, Gemini chat model listing, embedding config, and Gemini embedding model listing passed |
| Workflow parse | `node` + `js-yaml` parse of `.github/workflows/ci.yml` | **OK**, jobs `offline, redis-integration, integration-probe`; integration env literal `/tmp/audit-copilot-assetflow` |
| Diff whitespace | `git diff --check` | **passed** |

### Label review and optional candidates

- Label provenance remains **synthetic, single labeller** for all 30 citation-support pairs. No independent second labeller is available; no self-labelling or LLM substitute was used. This work remains blocked.
- Optional candidates were reviewed and deliberately not implemented without separate approval or evidence: strict provider structured outputs (current JSON mode plus Pydantic validation retained), prompt/context caching (no sensitive evidence caching; free-tier data terms reviewed), pgvector iterative scans (no disposable filtered-plan benchmark yet; no migration), BM25/other extensions (not added; PostgreSQL `ts_rank_cd` retained), learned claim entailment (verbatim quote checks retained; no verifier added), threshold changes (0.45 unchanged; no paraphrase/adversarial calibration evidence), MCP Streamable HTTP (stdio retained; no profiling limitation), multi-replica state/caching (single-instance SQLite unchanged), SSE/progress (synchronous API unchanged), retention/export implementation (receipt operations note only; no purge), OpenTelemetry spans (not added; internal traces only), CI benchmark table (no benchmark published; fixture artifact only), and one-command demo stack (existing local demo Compose reviewed; no new paid or shared stack added).

## Bounded synthetic smoke, schema hardening, embedding cap, and demo visuals (2026-12-18)

**Claim scope:** Everything in this section is synthetic engineering verification, not real-auditor validation, production readiness, or full live-model quality evidence. Only synthetic policy clauses and synthetic records were sent to Gemini. No real evidence, user records, cloned AssetFlow app tables, or real company policies were sent to Gemini. The exposed OpenAI key was revoked by the operator on 2026-12-18 and was never used; no OpenAI fallback was configured.

### Verified data and provider facts

- Read-only SQL/readiness verification against the configured Neon database (`neondb`, operator-confirmed non-production branch `copilot-test`) showed pgvector `0.8.7`, `public.copilot_clause` with `embedding vector(1536)` and `search tsvector`, and **0 rows** before ingest. After approval, only `public.copilot_clause` was written: **65 clauses (60 active)** were ingested. Other AssetFlow tables in that branch were not read, modified, or sent to Gemini. The private `hostaddr` DNS override remains only in the ignored `.env`.
- Official Gemini documentation checked on 2026-12-18 confirms `gemini-2.5-flash` is deprecated and now auto-routes to `gemini-3.5-flash-lite`; the default chat model was updated to `gemini-3.5-flash-lite`. The model metadata check returned input limit `1,048,576` and output limit `65,536` tokens. Gemini 3.5 Flash-Lite supports `thinkingLevel: minimal` (its default) and `maxOutputTokens` includes thought tokens; the configured cap is `8192`. Published standard paid rates used for conservative cap accounting are USD 0.30 input / USD 2.50 output per million tokens; free-tier billing is USD 0 with free-tier content potentially used to improve Google products (operator-approved for synthetic data only). `gemini-embedding-001` supports flexible 128-3072 dimensions, requires manual L2 normalization below 3072, has a 2,048-token input limit, and published rates of USD 0.15 input per million (free tier USD 0). Public docs do not guarantee fixed free-tier RPM/TPM/RPD limits; HTTP 429 stops immediately.
- Live synthetic probes showed `batchEmbedContents` honored top-level `taskType` and `outputDimensionality` and ignored `embedContentConfig` for output dimensionality (returning 3072 dims). The adapter was changed to the verified top-level form, returning 1536 dims normalized client-side.
- Strict structured output with `responseMimeType: application/json` and `responseJsonSchema` initially returned HTTP 400 because nested array/length/numeric constraints exceeded Gemini's schema-state limit. The wire schema now keeps only structural constraints (all properties required, `additionalProperties: false`, types, enums, refs, and nullability), while Pydantic still validates all length, count, and range limits after parsing. The simplified schema was accepted live with HTTP 200 and `finishReason: STOP`.

### Implementation changes in this pass

- `audit_copilot/providers.py`: new default `gemini-3.5-flash-lite`, strict wire schema normalization, Gemini `responseJsonSchema` + `thinkingLevel: minimal` with `maxOutputTokens: 8192`, bounded 3-attempt retry for transient 5xx/transport errors, immediate stop for 429 with no failover, redacted safe provider error detail, and embedding/chat price accounting helpers.
- `audit_copilot/retrieval.py`: Gemini top-level embedding request fields, manual normalization, embedding spend reservation before HTTP, conservative character-based estimate, full-reservation settlement when usage is absent or response/HTTP is invalid, 429 immediate stop, and safe errors.
- `audit_copilot/limits.py`/`app.py`/`ingest.py`: Redis daily cap now covers embeddings as well as chat; ingest requires Redis, creates the limiter, loads `.env` by default, uses a selector event loop on Windows for psycopg, and reports conservative embedding cap cost.
- `audit_copilot/agents.py`: explicit single-agent grounded-finding rules (non-refused findings require non-null result, evidence, policy and claims; refusals require `refused: true`, `insufficient_evidence`, null result and a reason).
- `scripts/check_live_readiness.py`: validates chat + embedding prices, pgvector version and `vector(1536)`, row/active count, and both model listings. `scripts/run_live_smoke.py`: explicit opt-in bounded synthetic smoke with cap/provider/mode/price/DB checks, shared Redis limiter, one retrieval, one investigation, three pre-model refusal checks, ignored JSON artifact and safe summary.
- Tests: provider and spend tests updated/added (strict schema, 429 stop, 503 retry, simplified schema, embedding reservation/settlement/fail-closed, real-Redis embedding reservation test); config default test updated.

### Live smoke execution

Commands executed with the private `.env` loaded (values not printed):

```bash
.venv/Scripts/python.exe -m audit_copilot.ingest --allow-paid-embeddings
.venv/Scripts/python.exe scripts/check_live_readiness.py
.venv/Scripts/python.exe scripts/run_live_smoke.py --allow-live-calls
```

- **Ingest:** successful run reported `Ingested 65 clauses. Authored demo policies are not real organizational rules. Embedding API calls: 1; conservative cap-charged estimate: $0.002910.` Two earlier ingest attempts also reached the embedding endpoint (one returned 3072 dims before the request-field fix and failed validation; one failed on the Windows Proactor event loop before DB write and was fixed with the selector policy); their conservative Redis reservations are included in total spend below. Two tiny direct embedding diagnostics were also accounted conservatively (`$0.000022`) in Redis. No secret or prompt was printed.
- **Readiness (`exit 0`):** env/settings/prices/mode OK; database `pgvector 0.8.7 ok, embedding vector(1536), 65 clauses (60 active)`; Redis ping OK; Gemini chat model `gemini-3.5-flash-lite` listed (`generateContent`); embedding provider `gemini` model `gemini-embedding-001` listed (`asyncBatchEmbedContent, embedContent`). It explicitly notes credits/quota/live output are not checked.
- **Bounded live smoke (`exit 0`, `artifacts/live-smoke.json`):** status `success` in **16.641 s**; provider `gemini`, chat model `gemini-3.5-flash-lite`, embedding model `gemini-embedding-001`, single-agent mode, relevance threshold 0.45. Retrieval returned 5 applicable clauses. Investigation states `CREATED → COLLECTING → ADJUDICATING → AWAITING_REVIEW`, category `transferred`, proposed result `MISSING`, confidence `0.95` (self-reported), 5 evidence items (`E1`–`E5`), 5 clause IDs (`AF-01.3`, `AF-01.2`, `AF-01.1`, `AF-01.5`, `AF-01.4`), 1 policy ref (`AF-01.2`, exact quote from corpus), and 3 claims all with `citation_verified` status and exact evidence/policy quotes. Claim-support status was computed by the existing verbatim provenance check; it does not prove semantic entailment.
- **Refusal checks:** `low_relevance` (`zyxwvutsrqponmlkjihg`), `missing_policy_context`, and `empty_evidence` all returned `REFUSED` with the expected structured reason and **0 model calls** each; the two missing-context/empty-evidence checks ran in ~0.156 s without provider calls.
- **Provider attempts/usage:** the successful smoke made 3 embedding calls (seconds `0.859`, `0.750`, `0.828`; API returned no embedding token counts, so each was charged at its conservative reservation) and generation attempts included two HTTP 503 high-demand responses (`2.547 s`, `1.532 s`) followed by one HTTP 200 response (`2.797 s`; tokens: prompt `2316`, candidates `664`, total `2980`; paid-rate estimate `$0.0023548`; reserved `$0.023062`; `maxOutputTokens: 8192`). HTTP 429 was never received. Earlier schema/retry probes also produced synthetic live calls; all live attempts were synthetic-only and accounted through the Redis limiter (except the two tiny initial direct embedding diagnostics accounted separately above).
- **Redis daily spend cap:** before smoke `$0.267662`, after smoke `$0.316194`, smoke delta `$0.048532`; total UTC-day conservative cap spend **USD 0.316194** against the **USD 1.00** cap. Charge includes failed-request full reservations and successful paid-rate estimates; operator-confirmed free tier means actual Google billing is expected to be USD 0, but **no invoice or credit check was performed** and no automatic paid credit check exists. The artifact records provider/model, usage, latency, citations, refusal checks, traces and spend without printing secrets or full prompts.

### Final local checks executed

| Check | Command | Result |
|---|---|---|
| Python suite | `.venv/Scripts/python.exe -m pytest tests -q -rs` | **81 passed, 4 skipped** (real-Redis tests skip unless `COPILOT_TEST_REDIS_URL` is set) |
| Lint | `.venv/Scripts/python.exe -m ruff check audit_copilot tests tools scripts` | **passed** |
| UI production build | `node node_modules/vite/bin/vite.js build` in `ui/` | **passed** (Vite 6.4.6) |
| Fixture evaluation | `.venv/Scripts/python.exe -m audit_copilot.evaluate --mode fixture` | **exit 0**; 50 cases, 40 queries, 10 refusal questions, refusal rate 1.0; report retains `ENGINEERING FIXTURE HARNESS ONLY; NOT MODEL QUALITY` |
| Real Redis integration | private `.env` Redis URL passed as `COPILOT_TEST_REDIS_URL` to `.venv/Scripts/python.exe -m pytest tests/integration/test_real_redis_limits.py -q` | **4 passed in 8.27 s** against configured TLS Redis |
| Disposable integration probe | `ASSETFLOW_ROOT=../assetflow COPILOT_PYTHON=.venv/Scripts/python.exe <bundled node> integration/real-stack.mjs` | **PASS**: investigation, grounded citations, refusal, human application and retry against real API/database; fixture LLM only |
| Readiness check | `.venv/Scripts/python.exe scripts/check_live_readiness.py` | **exit 0**, `READY` (all checks above) |
| Bounded live smoke | `.venv/Scripts/python.exe scripts/run_live_smoke.py --allow-live-calls` | **exit 0**, `success`; details above |
| Diff whitespace | `git diff --check` | **passed** |

### Demo visuals

Genuine browser captures were taken from the standalone review UI running in `COPILOT_MODE=demo` with its in-memory `FixtureLLM` and synthetic records; no provider call or secret was involved. The masked token field displays dots. Files are committed under `docs/assets/`: `demo-01-start.png`, `demo-02-investigation.png`, `demo-03-review.png`, `demo-04-approved.png` (each 1800×1250 PNG) and `demo.gif` (1296×900, 4 frames, 2.0 s per frame, looping; built from those four captures). The positive demo path used the synthetic question `approved transfer custody evidence effective dates physical presence`; the prefilled UI question can instead show the `low_relevance` refusal.

### Remaining blockers and boundaries

- **Label review remains blocked:** no independent second human labeller is available; provenance stays `synthetic, single labeller`; no self-labelling or LLM substitute was used.
- **Full live evaluation not approved/run:** only the bounded synthetic smoke above ran; no live-model-quality or semantic-entailment claim is made.
- **Held optional work:** pgvector iterative-scan benchmark (no disposable local DB benchmark approved/run) and claim-support verifier (no learned entailment added; verbatim citation checks retained).
- **AssetFlow local-only:** `feature/audit-copilot-integration` remains at `e852a1f`; not pushed, merged, migrated, or deployed; unrelated `infra/capacity-run/`, `infra/scripts/`, and `infra/tests/` files preserved. No staging/production migration or deployment occurred.
- **Exposed OpenAI key:** revoked by operator on 2026-12-18; never used in this work, including no fallback or check. No reranker was added; MCP/model tools remain read-only; existing approval role checks and single-agent default remain unchanged.
- **Free-tier terms/billing:** operator confirmed the Gemini key free tier; free-tier data may improve Google products and was used only with synthetic text/data. Google billing/quota dashboards were not queried; the Redis cap is conservative and not an invoice guarantee. Transient 503 high-demand responses were observed; 429 stops immediately.
