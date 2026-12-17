# Threat model and trust boundaries

This page describes the trust boundaries in Audit Copilot and its AssetFlow companion. It is a design summary, not a penetration-test report or a production certification. See `docs/SECURITY.md` for the implemented controls and `docs/rollout.md` for the approval gates.

## Assets to protect

- AssetFlow user sessions (delegated JWTs) and audit data.
- Audit decisions, idempotency receipts, activity rows and notifications.
- Policy corpus text, metadata and embeddings.
- Provider API keys, database DSNs, Redis credentials and the JWT secret.
- Spend and rate-limit state in Redis.
- Local proposal journal (evidence, notes, traces).

## Trust boundaries

| Boundary | What crosses it | Main threats | Controls | Residual risk |
|---|---|---|---|---|
| Browser to same-origin proxy | User input, bearer token, review notes, API responses | Token theft, XSS, CSRF, cached responses, oversized requests | No CORS allowance, no cookie auth, bearer header only, same-origin proxy, no secrets in frontend build variables, no stored token in demo UI | Browser compromise or malicious extension can read what the user sees. The UI is not a hardened multi-tenant client. |
| Same-origin proxy to Copilot API | `/copilot-api` requests, `Authorization` header | Header leakage in logs, path confusion, request smuggling, missing TLS, unbounded bodies | Strip only the fixed prefix, preserve the bearer header, bounded request/response sizes and timeouts, TLS for non-local upstreams | Proxy configuration is deployment-owned and not tested here. Misconfiguration can expose the API or leak headers. |
| Copilot API | Questions, cycle/item IDs, review actions | Forged or replayed JWT, role bypass, SSRF, prompt injection, denial of service, spend abuse | Revalidate JWT through AssetFlow `/auth/me` on every request; ADMIN/ASSET_MANAGER only; fixed validated upstream URL; no model-selected URL/SQL/shell; schema validation; time/call/input/output budgets; live Redis limits and spend cap | A valid manager token can still abuse allowed reads. Prompt injection can corrupt interpretation of permitted data. Limits are guardrails, not invoice guarantees. |
| API to MCP child | Delegated JWT, cycle/item IDs, minimal config, tool results | Secret inheritance, IDOR, arbitrary tool calls, tool-output injection | Local stdio only; child receives no LLM, database, Redis or AWS secrets; six fixed read-only tools; server derives asset binding from the authorized item; role/cycle/assignment checks; allow-listed projection and secret screening | Tool output is untrusted data. Screening is not full DLP. A compromised local process can read its own environment and the delegated token. |
| API to SQLite journal | Proposals, evidence excerpts, notes, traces | Local file disclosure, tampering, retention overrun, path misuse | No JWTs or LLM keys stored; file mode 0600; fixed configured path; append-only through the app | Not encrypted or tamper-proof. Backups and disk access must be protected. |
| API to Redis | Rate-limit counters, concurrency slots, spend reservations | Key tampering, credential leak, Redis outage, clock/day rollover abuse | Live mode requires Redis; Lua scripts for atomic limits; TLS/auth URL kept private; fail closed when Redis or prices are missing; no prompts or secrets stored | Anyone with Redis credentials can reset limits. Availability depends on the Redis service. |
| API to policy database | SQL queries, embeddings, clause metadata | Corpus poisoning, cross-scope leakage, DSN leak, SQL injection, database outage | Dedicated database, not AssetFlow's operational DB; parameterized SQL; department/jurisdiction/date filters before model input; missing metadata fails closed; ingestion is explicit and paid-flag gated | Corpus authority and review are process controls. A runtime account with write access could alter clauses; use a read-only runtime role where possible. |
| API to model provider | Allow-listed evidence and applicable policy text, provider key | Data egress, key exposure, provider logging, quota exhaustion, malicious model output | Keys only in server environment and headers; no model write tools; strict schemas; citation and quote checks; failover only on transient errors; spend reservation before call | Provider retention/training terms are deployment-owned. Free tiers may use data to improve products. Model output can still be wrong. |
| Copilot API to AssetFlow API | Review request, idempotency key, expected item version, result, notes, refs | Stale approval, duplicate write, unauthorized apply, changed key body | AssetFlow rechecks role and item freshness under a cycle lock; atomic receipt, activity and notifications; same key with another body conflicts; closed cycle and wrong item rejected | Context check and write are not a cross-service serializable snapshot. A related row can change between them. |
| AssetFlow database | Audit items, cycles, receipts, activity | Receipt loss, orphaned rows, restore overwrite, migration damage | Normal database backup/restore process; migration reviewed before use; receipts are append-only through the app | No production migration or restore was run. Backup and restore are operator procedures, not automated here. |

## Key abuse cases and expected behavior

- **Model tries to write or call a new tool:** no write tool exists. Unknown tools and disallowed roles fail closed.
- **Model follows instructions inside evidence or policy text:** inputs are labelled untrusted data. Capabilities do not change, but the finding can still be wrong and needs human review.
- **Reviewer retries an approval:** the same actor/key/body returns the stored receipt. A different body with the same key returns `409`.
- **Item changes before approval:** AssetFlow rejects the stale `expectedUpdatedAt` with `409`.
- **Redis or verified prices are missing in live mode:** the request fails closed before any paid call.
- **Policy scope metadata is missing:** clauses are excluded and the investigation refuses with `missing_policy_context`.
- **Question is unrelated to the corpus:** low relevance refuses before any model call.

## Out of scope

Production hardening, multi-tenancy, legal compliance certification, public unauthenticated MCP HTTP endpoints, autonomous write approval, guaranteed hallucination prevention, and exact-once network delivery. See `docs/SECURITY.md` for the full list.
