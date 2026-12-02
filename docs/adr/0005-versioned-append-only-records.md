# ADR-0005 — Versioned, append-only observations, evidence and audit events

- **Status:** Accepted (2026-12-01). An engineering decision inside the S03 scope the PO agreed.
  It is flagged to the PO in the S03 report.
- **Deciders:** Claude (PO informed)
- **Spec references:** §5.2 ("Source corrections create new versions; deletions produce
  tombstones"), §10.2 (version-aware unique key, no overwrite, append-only audit events), §18 A01,
  A02, A24
- **Related questions:** Q-07 (deployment, for database roles), Q-17 (`lineage_id` deferred to
  S08, answered 2026-12-01)

## Context

The spec needs three things from the store:

- observation and evidence *versions* that are never overwritten;
- a version identity that can't be stored twice;
- audit events that are append-only.

It leaves open what identifies a version and how "never overwritten" is enforced. S04
(point-in-time queries) and S05 (central ingestion) both build on the answer.

There are two candidate identities for a version:

1. **Content:** (item, content hash), or for observations (series, period, vintage, value).
2. **Sequence:** (item, version number), where the number is assigned when the version is stored.

Content identity breaks on a real sequence: an item is published, withdrawn, then republished
unchanged. The third version repeats the first one's content, so a content key would refuse it,
and an as-of query would then show the item as still withdrawn. Content identity also refuses a
second copy of a vintage that differs only in provenance, for example when a version first seen
with `publisher_stated` availability is later archived with `verified` availability (A04).

## Decision

- **Identity:** observations are unique on (series, period start, period end, `version`), and
  evidence on (source, upstream id, `version`). `version` starts at 1 and records storage order.
  The content hash is stored but isn't unique.
- **Deduplication** of a re-fetched version is central ingestion's job (S05). It compares the item's
  stored versions with the new one. Two writers racing for the same next version collide on the
  unique key. The loser gets `DuplicateRecordError` inside a savepoint, so its transaction stays
  usable and it can re-read.
- **Append-only enforcement** is a statement-level `BEFORE UPDATE OR DELETE OR TRUNCATE` trigger on
  `observations`, `evidence` and `audit_events`, which raises `restrict_violation`. It works for
  every writer, including raw SQL, and covers `TRUNCATE`.
- **Mutable tables** are `sources`, `series`, `source_cursors` and `job_runs`. They hold
  configuration and operational state, not research history. Changes to sources are audited.
- **Repository ports** have no update or delete for append-only records.

```mermaid
sequenceDiagram
    participant A as Ingestion A
    participant B as Ingestion B
    participant DB as observations
    A->>DB: read versions of (series, period): max = 1
    B->>DB: read versions of (series, period): max = 1
    A->>DB: INSERT version 2 (savepoint)
    B->>DB: INSERT version 2 (savepoint)
    DB-->>B: unique violation → DuplicateRecordError
    B->>DB: re-read: version 2 has the same content → idempotent acknowledgement
```

## Consequences

- History can't be rewritten by application code or by a stray SQL statement.
- Ordering for point-in-time queries comes from availability and vintage (spec §10.3), not from
  `version`. `version` remains a deterministic final tie-breaker.
- A later clustering pass can't fill in a column on an immutable row. So `lineage_id` (S08) has to
  be assigned at insert time or kept in a separate table.
- The application role owns the tables, so it can still disable a trigger deliberately. Separate
  migration and application roles would close that gap. They are a deployment decision (Q-07).

## Alternatives considered

- **Content-based unique keys:** refuse legitimate republications and provenance upgrades, as above.
- **Row-level triggers:** don't see `TRUNCATE`, and fire only for rows that match.
- **Privileges only, revoking `UPDATE` and `DELETE`:** needs separate database roles and deployment
  changes, and doesn't protect against the owner role. Triggers work now. Roles can be added on top.

## Revisit when

- A source needs versions that the sequence model can't express.
- Hosting is decided (Q-07), so database roles can be separated.
