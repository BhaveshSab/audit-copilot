# Audit Copilot for AssetFlow

Evidence-grounded audit investigations with **official MCP**, **PostgreSQL full-text + pgvector retrieval**, capability-separated agents, and **explicit human review**. Includes a React review workspace and an opt-in panel inside AssetFlow's audit-item screen.

## Delivery and verification status

- **Implemented locally:** refusal gate, claim-level verbatim citation verification, 50 synthetic evaluation cases, digest-based stale-evidence checks, Redis-backed concurrency/rate limits and daily spend reservations (chat + embeddings), strict provider JSON schema output with Pydantic validation retained, input-field allow-listing, and review UI support.
- **Tested with fixtures:** see `docs/VERIFICATION.md` and the current run notes below. Fixture evaluations are engineering-only, not model-quality evidence.
- **Redis integration tested:** the 4 real-Redis tests passed against a remote TLS Redis service, including embedding spend reservation/settlement. CI has a Redis service job and a disposable integration-probe job.
- **Bounded live smoke passed (2026-12-18):** 65 synthetic policy clauses were embedded into `public.copilot_clause` on the operator-confirmed non-production Neon branch `copilot-test` (`vector(1536)`, 60 active clauses). A bounded synthetic smoke with `gemini-3.5-flash-lite` and `gemini-embedding-001` passed retrieval, one synthetic investigation (grounded claims and policy citation), and three pre-model refusal checks. Two transient Gemini 503 responses were retried; no 429 occurred. Redis cap spend for the UTC day was **USD 0.316194 total** including all live attempts, probes and conservative failed-request reservations; the successful smoke added **USD 0.048532**, including a successful generation paid-rate estimate of **USD 0.0023548**. Operator-confirmed free-tier billing is expected to be USD 0, but no invoice check was made. No real evidence or AssetFlow table data was sent to Gemini.
- **Not deployed / full live evaluation not run:** no production deployment and no staging/production migration occurred. The AssetFlow companion change remains local-only on `feature/audit-copilot-integration` (`e852a1f`), not pushed, merged, migrated, or deployed. Full live evaluation, pgvector iterative-scan benchmark, and claim-support verifier remain held; no live-model-quality claim exists.

Interpret “phases 2–5” as: **2 retrieval/corpus; 3 evidence/policy agents + orchestration; 4 adjudication + human review; 5 evaluation/ablation**. The phase-1 MCP boundary and delivery/CI essentials are included too. These are not the earlier EC2 capacity-test stages.

**Fixture-only caveat:** Every verification result in the table below is a local engineering check using synthetic fixtures. It is **not** live-model-quality evidence.

| Capability | Implemented | Verification |
|---|---|---|
| Six read tools, official MCP SDK stdio | Yes | Real client/server subprocess round trip; real AssetFlow integration |
| Delegated JWT / scope / read-only agent tools | Yes, ADMIN/ASSET_MANAGER MVP | Denial, binding, unknown-tool and role tests |
| 65 policy clauses (5 inactive) | Authored **demo** corpus with explicit department, jurisdiction, and effective-date metadata | Schema/ID/applicability tests; not real organizational policy |
| Hybrid PostgreSQL FTS + pgvector | Yes, reciprocal-rank fusion | Executed on PostgreSQL-WASM with actual pgvector extension and deterministic fixture embeddings |
| Semantic embeddings | OpenAI and Gemini adapters; Gemini normalized below 3072 dims | Mocked HTTP contract tests + live free-tier ingest of 65 synthetic clauses into non-production Neon `public.copilot_clause` (`vector(1536)`, 60 active); no semantic-quality claim |
| Separate evidence / policy / adjudicator capabilities | Yes | Source/quote validation, reference-denial, budget and timeout tests |
| OpenAI + Gemini, transient retry/failover | Yes; strict JSON schema output with Pydantic validation retained | Mock HTTP contract tests; bounded live Gemini single-agent smoke passed; OpenAI key revoked and not used; no fallback configured in smoke |
| Human approval / reject / stale protection | Yes | Real API + DB test, UI tests, idempotent retry and ambiguous-response tests |
| 50 cases (30 baseline + 20 stress), 40 retrieval queries, 10 unknown questions | Synthetic evaluation data + runner | Fixture harness executed; **not LLM accuracy evidence** |
| Single / multi / no-retrieval ablation | Yes | Fixture execution proven; live model comparison pending |
| Tokens / latency / cost | Usage trace + explicit-price calculation; Redis UTC-day reservation/settlement cap in live mode covers chat and embedding calls | Real Redis: 4/4 integration tests passed (shared concurrency/rate, chat/embedding spend reserve/settle, fail-closed without prices). Bounded live smoke completed with the spend cap disabled; see accounting caveat below |
| Docker / CI | Definitions included; CI has offline, real-Redis and disposable integration-probe jobs | All three jobs passed remotely at `6dd6c33` (run `50260548830`); later push status is recorded in `docs/VERIFICATION.md` and delivery notes |

**No claim that multiple agents improve accuracy. No claim that citation existence proves entailment.**

## Quick start: zero-cost synthetic demo

From this directory (Python 3.11+, Node 22):

```bash
python -m venv .venv
# Linux/macOS:
. .venv/bin/activate
# Windows PowerShell instead: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.lock
python -m pip install --no-deps -e .
npm ci --prefix ui
npm run build --prefix ui
python scripts/serve_live.py --host 127.0.0.1 --port 8000
```

Open the service URL. In demo mode enter token **`demo`**, leave cycle **`demo-cycle`** and item **`demo-item`**, then investigate. Use the synthetic question **`approved transfer custody evidence effective dates physical presence`** for the positive `AWAITING_REVIEW` path; the prefilled question can produce the low-relevance refusal instead. Inspect the evidence and clauses, write a review note, then approve or reject. All changes affect only synthetic state, never AssetFlow. The fixture model deliberately makes a fixed demonstration proposal; **its outputs are not intelligent findings**.

The browser uses relative URLs. The demo contains no external fonts/CDNs, no API key input and no stored bearer token.

### Synthetic demo visuals

These images were captured from the real review UI in demo mode (in-memory fixture LLM, synthetic records, masked `demo` token, no provider calls and no secrets). The GIF is assembled from the four genuine browser captures.

![Synthetic demo walkthrough](docs/assets/demo.gif)

- [Start screen](docs/assets/demo-01-start.png)
- [Synthetic investigation proposal](docs/assets/demo-02-investigation.png)
- [Review note and human decision](docs/assets/demo-03-review.png)
- [Applied synthetic receipt](docs/assets/demo-04-approved.png)

## Connect to a local/staging AssetFlow

1. Review the companion changes in `backend/src/audits/`, Prisma schema/migration, and `src/components/dashboard/AuditCopilotPanel.tsx`. Back up/configure the target according to AssetFlow's normal deployment process. Apply the migration only to an explicitly approved development/staging DB. This implementation does not authorize production changes.
2. Use an existing **ADMIN or ASSET_MANAGER** account. Signup still creates EMPLOYEE; promotion is a separate authorized step. No copilot service admin account is created.
3. Provision a **dedicated local** PostgreSQL+pgvector database for policy chunks (not AssetFlow's production database). Apply `schema.sql` there. The Compose file can create local services with `COPILOT_DB_PASSWORD` supplied privately; do not run `down -v` on existing data.
4. Configure `COPILOT_MODE=live`, the fixed `ASSETFLOW_URL` ending `/api`, `COPILOT_DATABASE_URL`, and provider keys privately from `.env.example`. `scripts/serve_live.py` loads `.env` automatically and selects a psycopg-compatible event loop on Windows; the library itself does not load `.env` automatically. Never put keys in Vite variables or send them in chat. Remote AssetFlow URLs require HTTPS; localhost and the explicit local Docker bridge are development exceptions.
5. Replace the authored demo corpus with reviewed organizational clauses, retaining stable IDs/source/version. Ingest only when API costs and data egress are approved:
   ```bash
   python -m audit_copilot.ingest --allow-paid-embeddings
   ```
6. Start the service. The standalone UI accepts the user's existing AssetFlow JWT in memory; the integrated panel reuses AssetFlow's session without manual copying.
7. To use the integrated panel, set **`VITE_COPILOT_ENABLED=true`** for an explicitly approved frontend build. Vite already proxies `/copilot-api` to local port 8000. For a deployed frontend add an equivalent **same-origin** proxy to the private copilot service, preserving Authorization, stripping only `/copilot-api`, and allowing a bounded ~100s upstream timeout. No deployment/proxy changes are applied automatically. Default feature flag is off.
8. Open an **open** audit cycle's items. The opt-in panel is shown only for managers. Clicking investigate may incur model charges; nothing runs automatically when an audit opens. Read all sources, then explicitly approve/reject with a note.

A production rollout additionally needs reviewed policies, live-provider acceptance, access/proxy configuration, retention/encryption, monitored Redis durability/availability, operator-verified current token pricing, and operational review. The implemented spend guard reserves estimated usage before calls and settles from recorded token usage; unknown usage consumes the full reservation. It fails closed if prices or Redis are unavailable. This is not an invoice-level guarantee: pricing changes, provider-side billing details, and unrecorded out-of-band use remain operator responsibilities. Do not expose this MVP as a public multi-tenant SaaS.

## Skills / agent roles

“Skills” are capability-separated Python orchestration roles, not installable or autonomous plugins. Every model-facing role emits a strict Pydantic JSON schema; no role has a write tool. `strict_json_schema()` makes every object require all properties and forbid additional properties, while omitting length/count/range constraints that exceed Gemini's schema-state limit; Pydantic still validates those limits after parsing.

| Skill / role | Code location | Allowed tools / inputs | Output schema |
|---|---|---|---|
| Evidence collection and summary | `audit_copilot/agents.py` (`EvidenceAgent`) | Six allow-listed read-only MCP calls: `get_audit_item`, `get_asset`, `get_allocation_history`, `get_transfers`, `get_maintenance_history`, `get_activity`; bounded branches based on asset state. | `EvidenceReport`: `facts[{evidence_id, quote}]`, `summary`; each source record is separately projected and SHA-256 hashed as `Evidence`. |
| Policy retrieval and summary | `audit_copilot/agents.py` (`PolicyAgent`); search in `audit_copilot/retrieval.py` | Read-only PostgreSQL FTS/vector retrieval; no AssetFlow/MCP access; incomplete, wrong-scope, future/expired, inactive, and below-threshold clauses excluded before model input. | `PolicyReport`: `refs[{clause_id, quote}]`, `summary`; source quotes are verified against retrieved clauses. |
| Finding adjudication | `audit_copilot/agents.py` (`Adjudicator`) | Structured evidence and policy reports only; no tools and no retrieval. | `Finding`: category/result/cause, evidence and policy references, claim list with per-claim citations and support status, confidence/action, structured refusal fields. |
| Single-agent baseline | `audit_copilot/agents.py` (`investigate_single`) | Same deterministic preflight and read-only evidence/retrieval inputs; used by default (`COPILOT_AGENT_MODE=single`). | Same validated `Finding`/investigation response contract. |
| MCP tool boundary | `audit_copilot/mcp_server.py` and `audit_copilot/assetflow.py` | The six scoped reads above only. The boundary derives bound asset context from authorized cycle/item IDs; never accepts model URLs/SQL or exposes writes. | Typed MCP tool result dictionaries projected to allow-listed fields; internal response types in `audit_copilot/models.py`. |
| Human review / apply | `audit_copilot/app.py` | Not a model skill. A signed-in manager/reviewer explicitly approves or rejects with a note; existing approval role checks are unchanged. | `Review` request and persisted state/receipt; freshness mismatch blocks application and directs reinvestigation. |

`COPILOT_AGENT_MODE=multi` selects the multi-role pipeline for controlled comparison. There is no claim it improves model quality; single is the default. The complete public finding/API schemas live in `audit_copilot/models.py` and `docs/API.md`.

### Operational limit configuration

Live mode requires `COPILOT_REDIS_URL`. The global concurrency, per-user start window, and daily spend amount are atomically enforced with Redis Lua scripts in `audit_copilot/limits.py`; demo mode uses a clearly single-process in-memory limiter. Configure `COPILOT_DAILY_SPEND_CAP_USD` (default 0 = disabled; spend is still recorded; set a positive amount to enforce a cap) and `COPILOT_PRICES_JSON` with verified per-million input/output chat rates **and** an `embedding_input_per_million` rate for each enabled provider. The default Gemini chat model is `gemini-3.5-flash-lite` and the default Gemini embedding model is `gemini-embedding-001` at 1536 dimensions. Example shape only (fill with current verified numeric rates privately; placeholders are not rates):

```json
{"gemini":{"input_per_million":"VERIFIED_CHAT_INPUT_RATE","output_per_million":"VERIFIED_CHAT_OUTPUT_RATE","embedding_input_per_million":"VERIFIED_EMBEDDING_INPUT_RATE"}}
```

Replace all placeholders with numeric rates verified against the provider/model contracts before starting live mode. Missing chat or embedding prices fail closed before any request. Chat reservations include the configured output headroom (`maxOutputTokens` 8192 for Gemini, including thinking tokens with `thinkingLevel: minimal`); embedding reservations use a conservative character-based estimate and charge the full reservation when the API returns no embedding token count. HTTP 429 stops immediately with no retry or failover; only transient 5xx/transport errors receive bounded retries, with no automatic paid credit check.

The limit is shared across service instances using the same Redis key prefix and UTC-day spend bucket. Keep Redis private, durable enough for the intended risk, and monitored. The app will not make live model requests if Redis or verified prices are missing. With the cap disabled (`0`), Redis still tracks estimated spend but does not reject requests. Usage and reservation fields are included in internal traces; prompts/secrets are not written into Redis. Free-tier billing is operator-confirmed and not invoice-verified; the conservative Redis cap may charge failed requests at their full reservation.

Before a live run, run the read-only readiness check. It loads `.env` if present, prints no secrets, and makes no paid calls:

```bash
python scripts/check_live_readiness.py
```

It checks config, chat + embedding price parsing, PostgreSQL pgvector version and `vector(1536)` column/row count, Redis ping, generation provider key auth/model listing, and embedding provider key auth/model listing. It does not verify provider credits, quotas or output quality.

After offline checks pass, the bounded synthetic live smoke is explicit opt-in:

```bash
python scripts/run_live_smoke.py --allow-live-calls
```

It requires live mode, Gemini chat and embedding providers, an empty fallback, single-agent mode, a valid non-negative cap (0 disables the cap), and valid prices/DB/model checks. It runs one retrieval, one synthetic investigation and the pre-model refusal checks, writes the ignored artifact `artifacts/live-smoke.json`, and prints a safe summary without secrets or prompts. On 2026-12-18 this completed with one investigation (`transferred` / proposed `MISSING`, 5 evidence items, 1 policy ref, 3 verified-provenance claims) and refusals `low_relevance`, `missing_policy_context`, and `empty_evidence` (0 model calls each). See `docs/VERIFICATION.md` for exact usage, latency and spend accounting.

## Testing

```bash
python -m pytest -q
python -m audit_copilot.evaluate --mode fixture
```

`artifacts/evaluation.json` includes per-class precision/recall/F1, confusion matrices, citation existence/relevance metrics, retrieval recall@5, refusal outcomes, per-variant latency and traces. It is visibly labelled **ENGINEERING FIXTURE HARNESS ONLY; NOT MODEL QUALITY**. The fixed demo model performs poorly on the gold set by design; the runner does not turn that into a positive model claim. Do not quote those scores as RAG/LLM quality. The 30 synthetic claim/citation pairs in `evals/citation_support.json` are labelled **synthetic, single labeller**. `tools/citation_support_relabel.py` and `evals/citation_support_relabel_template.csv` support independent review and agreement reporting; no independent relabel run has been completed. These fixture labels are not auditor- or policy-owner-validated.

### Full integration: actual AssetFlow + actual pgvector + official MCP

With the companion AssetFlow changes present:

```bash
# AssetFlow checkout:
npm ci --prefix backend
npm run prisma:generate --prefix backend
npm run build --prefix backend
# Copilot checkout:
npm ci --prefix integration
ASSETFLOW_ROOT=/absolute/path/to/assetflow COPILOT_PYTHON="$(command -v python)" npm test --prefix integration
```

The runner starts an ephemeral **in-memory PostgreSQL-WASM** instance, loads the actual AssetFlow SQL migrations and the pgvector extension, boots the real Nest API, signs up then promotes a synthetic user only inside that disposable DB, and runs the Python service through official MCP. It verifies investigation → source validation → human write → retry → exactly one receipt and activity event. Finally closes all local test processes/connections. No existing database URL or production credential is used.

Fixtures replace only the external LLM/embedding APIs in this integration test, not AssetFlow, MCP, SQL retrieval or approval persistence. This does not prove native production PostgreSQL performance or distributed concurrency.

### Full live model evaluation (not executed)

The bounded synthetic smoke above is not a full evaluation. To run the full evaluation, configure the dedicated policy DB, ingest with live embeddings, review the synthetic labels, and explicitly authorize costs before:

```bash
python -m audit_copilot.evaluate --mode live --allow-paid-llm --limit 1
# Remove --limit only after validating one case and your budget.
```

The evaluation uses synthetic tool records and the configured live LLM/retriever. It does NOT write to AssetFlow. Live app integration with real evidence remains a separate acceptance check. Raw prompts/outputs may contain private data; evaluation fixtures here are synthetic, but your replacements need access/retention controls.

The companion AssetFlow changes are captured in `assetflow-integration.patch` (base commit `60565e0ab62be6fd5f9dbdf3d8b3749a97c36535`, matching local branch `feature/audit-copilot-integration` at `e852a1f`). The CI integration-probe job applies this patch to the pinned base commit in a disposable temporary directory. Do not remove the patch while that job or a downstream AssetFlow review depends on it.

## Architecture

```
User JWT → AssetFlow /auth/me → scoped MCP read tools → Evidence agent
Authored/reviewed policies → PostgreSQL FTS + pgvector → Policy agent
                         structured reports ↓
                    Adjudicator (no tools/retrieval)
                               ↓
                 provenance validation + proposal journal
                               ↓ explicit human note
                    stale-context check + receipt key
                               ↓
        AssetFlow atomic mark + provenance receipt + activity event
```

- Evidence agent has six allowlisted reads and no retriever. Its bounded plan branches on asset state.
- Policy agent has retrieval but no AssetFlow/MCP access.
- Adjudicator receives reports only; there are no write tools exposed to any model.
- Separation is by interfaces/capabilities, **not OS/container sandboxing between agents**.
- Every cited quote must occur in fetched evidence/retrieved clauses. This prevents fabricated source IDs/quotes, not unsupported interpretations of real text.
- Existing observations are not automatically converted to VERIFIED because a transfer exists.

See [skill contracts](docs/skills.md), [rollout checklist (not approved or executed)](docs/rollout.md), [security and limitations](docs/SECURITY.md), [threat model](docs/THREAT_MODEL.md), [receipt operations](docs/RECEIPTS.md), [API contract](docs/API.md), [executed verification](docs/VERIFICATION.md), and [local demo guide](docs/DEMO.md).
