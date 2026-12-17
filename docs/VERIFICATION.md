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

The standalone contents of `audit-copilot-service/` were imported at the repository root without replacing existing root files. No credentials, real environment files, databases, virtual environments, `node_modules`, build output, or evaluation artifacts were imported or staged.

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
