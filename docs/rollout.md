# Audit Copilot rollout checklist (documentation only)

**Status: not approved or executed.** This checklist authorizes no staging/production migration, deployment, provider call, or new infrastructure. Complete each gate with the named approver and evidence before proceeding. Do not store credentials or real audit evidence in this repository.

## 1. Target, ownership, and prerequisites

- [ ] Identify the exact staging AssetFlow commit/environment, owner, data classification, and rollback authority.
- [ ] Confirm the AssetFlow copilot API migration is present in the reviewed candidate commit; separately review the dedicated copilot policy-database schema. Do not point policy retrieval at AssetFlow's operational database.
- [ ] Obtain data-owner/privacy approval for sending the allow-listed fields to the selected provider; confirm data residency, retention, training, and deletion terms.
- [ ] Configure keys and DSNs only in the approved secret manager/private runtime environment. Verify no credential is present in browser bundles, logs, CI artifacts, or this repository.
- [ ] Verify the required audit item context is actually available: department, jurisdiction, and audit date. Missing context deliberately causes policy retrieval to exclude clauses and refuse. Do not substitute a location or guessed jurisdiction.
- [ ] Configure private, durable Redis for the live service and operator-verified model token rates. Review the cap as a usage-based guardrail, not a provider invoice guarantee.

## 2. Backup and recovery review (before any migration)

- [ ] Take an encrypted, access-controlled backup of the staging AssetFlow database and verify restore into an isolated disposable target.
- [ ] Record backup ID, timestamp, schema version, retention/expiry, restore operator, and recovery objective in the change ticket—not in public logs.
- [ ] Back up the dedicated copilot policy database separately, including corpus metadata/versions and ingestion model identifiers.
- [ ] Verify restore procedure and record counts/constraints in a non-production recovery rehearsal.
- [ ] Confirm the SQLite proposal journal (if used) has protected storage, retention, and a recoverable copy; it contains evidence and reviewer notes.
- [ ] Do not proceed if a restore has not been tested or the backup is incomplete.

## 3. Proxy, authorization, privacy, and retention review

- [ ] Configure only a same-origin private reverse proxy; preserve the delegated Authorization header, strip only `/copilot-api`, and enforce bounded request/response sizes and timeouts.
- [ ] Confirm TLS, host/origin restrictions, no public unauthenticated MCP endpoint, and no browser exposure of model/Redis/database secrets.
- [ ] Verify reviewer authorization against AssetFlow roles and item/cycle scope. Confirm the existing approval endpoint role checks are unchanged.
- [ ] Inspect model-input allow-lists with representative sanitized records; verify email/token/secret tests and prompt-injection tests pass.
- [ ] Set retention and deletion periods for source excerpts, proposals, traces, Redis rate/spend keys, and provider-side request logs. Avoid storing prompts or secrets in Redis.
- [ ] Confirm access logging does not record Authorization, provider keys, raw source text, or request bodies; test alerts/redaction before pilot.

## 4. Migration approval and deployment gate

- [ ] Review SQL/Prisma diffs, migration ordering, lock/runtime impact, indexes, nullability, and compatibility with existing records. This checklist does not apply migrations.
- [ ] Obtain explicit staging change approval from the AssetFlow service owner, database owner, security/privacy reviewer, and audit/business owner.
- [ ] Confirm staging backup/recovery evidence and rollback steps are attached to the change ticket.
- [ ] Apply only to an explicitly approved staging target using the normal migration system; verify migration status and preserve logs.
- [ ] Deploy the copilot service with single-agent mode, conservative spend cap, shared Redis, verified rates, and feature flag off initially.
- [ ] Run the bounded synthetic/live acceptance approved for that environment; inspect refusals, policy scope filters, citations, actual token usage, traces, latency, Redis limits, and stale-approval blocking. Keep the total live-model budget at or below the separately approved USD 1 cap. Do not run the full evaluation without separate go-ahead.
- [ ] Enable the UI for a restricted staging cohort only after sign-off; collect human feedback without automatic actions.

## 5. Rollback plan

- [ ] Disable the copilot feature flag and stop new investigations first; leave the normal AssetFlow audit workflow available.
- [ ] Stop/scale down the copilot service without deleting Redis keys or volumes until the incident/change owner confirms retention needs.
- [ ] If application code is faulty, roll back to the last approved service/frontend build. Never automatically reverse an applied human audit decision.
- [ ] If a migration rollback is required, use a reviewed backward-compatible migration or restore only under database-owner direction. Do not run destructive reset/down-volume commands against shared data.
- [ ] Preserve proposal state, idempotency receipts, audit activity, and incident evidence. Reconcile any APPLYING/ambiguous write using the same idempotency key and AssetFlow receipt before retrying.
- [ ] Verify role/scope checks, normal audit-item screens, and approved audit state after rollback. Record outcome and remaining inconsistencies.

## 6. Required sign-offs

Record names, roles, decision, timestamp, and ticket/evidence reference for each:

- [ ] **AssetFlow service owner:** API compatibility, unchanged authorization, and release window.
- [ ] **Database owner:** backup/restore, migration review, and recovery readiness.
- [ ] **Security/privacy owner:** model egress, prompt/data minimization, proxy, secrets, logging, and retention.
- [ ] **Audit/business policy owner:** corpus authority, applicability metadata, review UX, refusal behavior, and human accountability.
- [ ] **Provider/budget owner:** current price source, private credentials, token accounting, Redis cap configuration, and USD budget.
- [ ] **Staging test owner:** live smoke evidence and final go/no-go. Production requires a separate approval; this document is not that approval.
