# CopilotDecision receipt operations

This note covers safe backup, restore and read-only queries for AssetFlow `CopilotDecision` receipts. It is an operator note only. It does not authorize a production migration, restore or data change.

## What a receipt is

Each applied copilot review writes one row in the AssetFlow operational database table `"CopilotDecision"`:

- `id`: receipt ID.
- `actorId`: reviewer user ID.
- `idempotencyKey`: proposal UUID used for retries.
- `requestHash`: hash of the reviewed request body.
- `auditCycleId`, `auditItemId`: target audit cycle and item.
- `result`: `VERIFIED`, `MISSING` or `DAMAGED`.
- `notes`: human review note.
- `evidenceRefs`, `policyRefs`: JSON arrays of provenance references.
- `createdAt`: write timestamp.

The unique index on `("actorId", "idempotencyKey")` enforces one receipt per actor and key. The receipt is written in the same transaction as the audit item mark, activity row and notifications.

## Read-only queries

Use a read-only database role. Replace the placeholders with IDs from the incident or review ticket. Do not paste real notes or evidence into public tickets.

```sql
-- Receipts for one audit item, newest first.
SELECT "id", "actorId", "idempotencyKey", "requestHash", "result",
       "createdAt", "evidenceRefs", "policyRefs"
FROM "CopilotDecision"
WHERE "auditCycleId" = '<cycle-id>'
  AND "auditItemId" = '<item-id>'
ORDER BY "createdAt" DESC;

-- One receipt by idempotency key and actor.
SELECT *
FROM "CopilotDecision"
WHERE "actorId" = '<actor-id>'
  AND "idempotencyKey" = '<proposal-uuid>';

-- Counts per cycle for reconciliation.
SELECT "auditCycleId", "result", count(*) AS receipts
FROM "CopilotDecision"
GROUP BY "auditCycleId", "result"
ORDER BY "auditCycleId", "result";

-- Receipts whose cycle or item no longer exists (should be zero).
SELECT d."id", d."auditCycleId", d."auditItemId"
FROM "CopilotDecision" d
LEFT JOIN "AuditCycle" c ON c."id" = d."auditCycleId"
LEFT JOIN "AuditItem" i ON i."id" = d."auditItemId"
WHERE c."id" IS NULL OR i."id" IS NULL;
```

Do not run `UPDATE` or `DELETE` on receipts to fix a mismatch. Investigate the transaction, activity row and audit item first.

## Backup

1. Follow the normal AssetFlow database backup procedure. A consistent full database backup is preferred because receipts reference cycles, items and users.
2. If only the receipt table is needed for an export, use a read-only transaction and `COPY` (or the provider's export tool):

```sql
COPY (
  SELECT "id", "actorId", "idempotencyKey", "requestHash",
         "auditCycleId", "auditItemId", "result", "notes",
         "evidenceRefs", "policyRefs", "createdAt"
  FROM "CopilotDecision"
) TO STDOUT WITH (FORMAT csv, HEADER true);
```

3. Encrypt the backup, restrict access, and record the backup ID, timestamp, schema version and retention date in the change ticket. Do not store backups in Git or public logs.
4. Treat the export as sensitive: it contains reviewer notes and provenance references.

## Restore

1. Restore only into an isolated, disposable database first. Never test a restore against production or staging.
2. Restore the full consistent snapshot when possible. If restoring only receipts, restore the referenced `AuditCycle`, `AuditItem` and `User` rows first, or verify they already exist.
3. Load the CSV into the target table inside a transaction, then verify counts and orphan checks before commit. Example for a disposable target:

```sql
BEGIN;
CREATE TEMP TABLE receipt_import (LIKE "CopilotDecision" INCLUDING DEFAULTS);
COPY receipt_import FROM STDIN WITH (FORMAT csv, HEADER true);
-- Verify before insert:
SELECT count(*) FROM receipt_import;
INSERT INTO "CopilotDecision"
SELECT * FROM receipt_import
ON CONFLICT ("id") DO NOTHING;
COMMIT;
```

4. Run the read-only count and orphan queries above after restore. Compare totals with the backup record.
5. Do not overwrite existing receipts with different content. If a conflict appears, stop and escalate.
6. Record the restore operator, target, backup ID, row counts and verification result in the change ticket.

## Disposable verification

The read-only queries and a CSV export/import round trip in this note were exercised against a disposable in-memory PostgreSQL-WASM database (PGlite) with the `CopilotDecision` migration applied. With two seeded receipts, the read-only queries returned the expected rows, the orphan check returned 0, and the CSV export/import restored 2 rows with comma and quote characters preserved in notes. The `COPY ... TO STDOUT` syntax was accepted. No production or staging database was read, restored or changed. See `docs/VERIFICATION.md` for the command and result.
