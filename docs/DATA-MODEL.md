# Data Model — as implemented

The **target** data model is spec §10. This file describes **what actually exists in the database**,
so it must change in the same change as every migration (rule 3 in [CLAUDE.md](../CLAUDE.md)). The
Alembic migrations in `src/foresight_engine/persistence/migrations/` are the source of truth. If this
file and the migrations disagree, fix this file.

## Conventions (apply to every table)

- **Keys:** UUID primary keys. The application supplies them through the injected `IdGenerator`.
  There are no database defaults, so tests and replays are deterministic.
- **Timestamps:** every instant is `timestamptz`, mapped through `UtcTimestamp`
  (`persistence/types.py`). A naive datetime is refused before it reaches the database, and values
  read back are UTC whatever the session's `TimeZone`. Connections also set `TimeZone=UTC`.
  Every instant column has an `isfinite(...)` check (`ck_<table>_<column>_finite`).
  `timestamptz` would otherwise accept `'-infinity'`, which passes every `available_at <= cutoff`
  test and can't be loaded into Python.
- **Calendar periods:** an observation's period is a pair of `date`s, inclusive at both ends. A
  period such as "March 2026" has no time zone, and it is not a release date.
- **Typed columns:** probabilities, timestamps and identities are typed columns with check
  constraints. JSONB is used only for versioned structured inputs and outputs (from S03: the job
  payload).
- **Enumerations** are `text` columns with a check constraint listing the values. The values come
  from the domain enums (`TimePrecision`, `ObservationStatus`, `Cadence`, …). Integration tests
  insert every enum value, so the migration and the code can't drift apart.
- **Required text** can't be empty or whitespace (`column ~ '\S'`). Links shown to the operator
  must be `http(s)://` URLs.
- **Missing values:** a missing value is stored distinct from zero. For observations that means
  `status = 'missing'` with a NULL `value`.
- **Constraint names** follow one convention: `pk_<table>`, `fk_<table>_<column>_<referred table>`,
  `uq_<table>_<columns>`, `ix_<table>_<columns>`, `ck_<table>_<rule>`. Each migration keeps its
  own frozen copy of the convention, so a later change to `schema.py` can't rename what an old
  revision creates.

### Append-only tables

These tables are never updated in place. Corrections create new rows.

| Table | Since | How it's enforced |
|---|---|---|
| `observations` | S03 | Trigger `observations_append_only` |
| `evidence` | S03 | Trigger `evidence_append_only` |
| `audit_events` | S03 | Trigger `audit_events_append_only` |
| `quarantined_items` | S05 | Trigger `quarantined_items_append_only` (migration 0002) |
| question versions after approval | S13 | — |
| forecast revisions | S17 | — |
| resolution events | S18 | — |
| scores (recomputed per metric version) | S19 | — |

Each trigger runs `refuse_append_only_change()` `BEFORE UPDATE OR DELETE OR TRUNCATE … FOR EACH
STATEMENT`. Because it fires per statement, it refuses even an `UPDATE` or `DELETE` that matches no
row, and it refuses `TRUNCATE`, which row-level triggers never see. The error is SQLSTATE `23001`
(`restrict_violation`), with a hint to record a correction as a new version or event.

## Versioning of observations and evidence

```mermaid
flowchart LR
    V1["version 1<br/>status valid"] --> V2["version 2<br/>status valid<br/>(revision)"] --> V3["version 3<br/>status withdrawn<br/>(tombstone)"]
```

- An observation item is one (series, period). An evidence item is one (source, upstream id).
- Each change to an item, whether a revision, a correction or a withdrawal, is a new row with the
  next `version` number. The unique key on (item, `version`) makes a version identity impossible to
  store twice. A second writer racing for the same version gets `DuplicateRecordError` and can
  re-read the item.
- `version` is the order in which the system stored versions. Point-in-time queries (S04) order by
  availability and vintage, not by `version`.
- **Content is not part of the identity.** The same content may legitimately come back: published,
  withdrawn, then republished unchanged. A unique key on (item, content hash) would refuse that.
- **Deduplication is central ingestion's job (since S05).** Before storing, ingestion finds the
  most recently stored version of the item with the same as-of times (`available_at` and
  `vintage_at`, the stated times the as-of order ranks by). If it has the same version content (what the source stated:
  status, content hash or value, descriptive fields and time provenance, but not the id,
  version, `ingested_at`, licence, extraction method or snapshot location), the fetch is
  acknowledged with that version's identity and nothing is written (A01). A source that
  re-serves its history therefore doesn't append old vintages again, while a change reverted
  in place without new times is stored and becomes the latest version. A restoration after a
  withdrawal needs its own, later time to outrank the tombstone.

See [ADR-0005](adr/0005-versioned-append-only-records.md) and
[ADR-0007](adr/0007-central-ingestion.md).

### Time provenance

`observations` and `evidence` share these columns, the `TimeProvenance` value in code (spec §5.2):

| Column | Null? | Meaning |
|---|---|---|
| `ingested_at` | no | When this system acquired the row. |
| `available_at` | yes | Earliest defensible public availability. NULL means unknown, and then the row is ineligible for live forecasting. Never derived from `published_at` or `ingested_at`. |
| `availability_confidence` | yes | `verified`, `publisher_stated` or `conservative_estimate`. Check: present exactly when `available_at` is. |
| `published_at` | yes | When the source claims it published. |
| `vintage_at` | yes | Release or revision instant of a time-series value. |
| `original_timestamp_text` | yes | The source's timestamp exactly as written. |
| `time_precision` | yes | `second` … `year`. Check: present exactly when `original_timestamp_text` is. |
| `source_timezone` | yes | IANA zone used to interpret a local timestamp. |

`evidence` also has `event_time`: when the described event happened.

## Implemented tables

### sources (since S03, migration 0001)

- **Purpose:** the source registry (spec §5.2 source metadata).
- **Key columns:** `key`, `name`, `publisher`, `domain`, `content_kind` (`time_series` |
  `document`), `retrieval_method` (`api` | `feed` | `manual`), `canonical_url`, `trust_tier`
  (`primary` | `secondary` | `tertiary`), `cadence`, `rate_limit_per_minute`, `timezone`,
  `enabled`. The policy is `license`, `retention_policy` (`metadata_only` | `excerpts` |
  `full_content`), `export_allowed` and `provider_transmission_allowed`.
- **Constraints:** `uq_sources_key`. The key is a lowercase slug and the domain matches a domain-pack
  name. Every policy column is `NOT NULL`, so the source policy is required. Rate limit ≥ 1.
- **Mutability:** mutable, e.g. disabling a source. Since S05 the registry is loaded from
  `domain_packs/<pack>/sources.toml` and registration audits every change: `source.registered`
  and `source.updated` audit events. A key never changes.
- **Deviations from spec §10.2:** none. The policy is typed columns, not a document. The
  adapter name and the HTTP host allowlist stay in the pack configuration, not in this table.

### source_cursors (since S03, migration 0001)

- **Purpose:** one sync position per source stream.
- **Key columns:** `source_id` → `sources`, `stream`, `cursor` (opaque text), `last_success_at`,
  `updated_at`.
- **Constraints:** `uq_source_cursors_source_id_stream`.
- **Mutability:** mutable. Since S05, ingestion moves a cursor as the last write of the
  transaction that stores the items it covers, by compare-and-set on its previous value
  (`UPDATE … WHERE cursor = <the position the sync started from>`; a new stream inserts). A failed
  commit leaves it unchanged, and a concurrent sync that committed first makes the later one roll
  back. `last_success_at` and `updated_at` are the sync's `ingested_at`.
- **Deviations from spec §10.2:** none.

### series (since S03, migration 0001)

- **Purpose:** configured time series.
- **Key columns:** `source_id` → `sources`, `upstream_key`, `title`, `frequency` (a cadence),
  `unit`, `geography`, `allowed_transforms` (`text[]`, a subset of `difference`,
  `percent_change` and `log_change`; empty means levels only).
- **Constraints:** `uq_series_source_id_upstream_key`, plus the transform subset check.
- **Mutability:** mutable configuration.
- **Deviations from spec §10.2:** the spec's "transform policy" is the set of transforms detectors
  may apply.

### observations (since S03, migration 0001)

- **Purpose:** versions of one series value for one period.
- **Key columns:** `series_id` → `series`, `period_start`, `period_end` (dates, inclusive),
  `version`, `status` (`valid` | `missing` | `withdrawn`), `value` (`numeric`), `unit`, and the time
  provenance columns.
- **Constraints:**
  - `uq_observations_series_id_period_start_period_end_version`
  - `period_start <= period_end`
  - `version >= 1`
  - `value_iff_valid`: there is a value exactly when the status is `valid`, so a missing value is
    never zero
  - `value_finite`: no `NaN` or `±Infinity`
- **Mutability:** append-only (trigger).
- **Deviations from spec §10.2:** none. The version-aware unique key is (series, period, version).
  See [Versioning](#versioning-of-observations-and-evidence).

### evidence (since S03, migration 0001)

- **Purpose:** versions of document-like items.
- **Key columns:** `source_id` → `sources`, `upstream_id`, `version`, `status` (`valid` |
  `withdrawn`), `content_hash` (SHA-256, 64 lowercase hex characters), `document_type`, `publisher`,
  `license` (as at ingestion), `extraction_method`, `title`, `canonical_url`, `snapshot_uri`,
  `event_time`, and the time provenance columns.
- **Constraints and indexes:** `uq_evidence_source_id_upstream_id_version`, the hash format check,
  `ix_evidence_available_at` and `ix_evidence_ingested_at`.
- **Mutability:** append-only (trigger).
- **Written by ingestion (since S05):** `content_hash` is the canonical content hash
  (`canonical-text-v1`: NFC, normalised line endings, trailing whitespace removed, SHA-256).
  `license` is copied from the source policy at ingestion. `snapshot_uri` is
  `snapshot://sha256/<digest>`, set only when the source's retention is `full_content`. A
  tombstone repeats the withdrawn version's descriptive fields and content hash.
- **Deviations from spec §10.2:** `lineage_id` and its index are **not stored yet**. Evidence rows
  are immutable, so a lineage found by a later clustering pass can't be written into them. S08
  decides between assigning the lineage at insert time and keeping a separate assignment table.
  Quarantine is not an evidence status, because a quarantined item may not satisfy the evidence
  constraints at all; it has its own table, [quarantined_items](#quarantined_items-since-s05-migration-0002).

### quarantined_items (since S05, migration 0002)

- **Purpose:** items central ingestion refused, with a reason (spec §5.4,
  [ADR-0007](adr/0007-central-ingestion.md)). A quarantined item is never used as evidence.
- **Key columns:** `source_id` → `sources`, `reference` (the upstream id, the series and period,
  or the discovered reference), `reason`, `detail`, `raw_content_hash` (SHA-256 of the fetched
  bytes, when there were any), `quarantined_at`.
- **Reasons:** `fetch_refused`, `normalization_failed`, `invalid_envelope`, `invalid_timestamp`,
  `ambiguous_timestamp`, `unknown_series`, `unit_mismatch`.
- **Constraints and indexes:**
  - `uq_quarantined_items_refusal`: (`source_id`, `reference`, `reason`, `raw_content_hash`)
    `UNIQUE NULLS NOT DISTINCT`, so the same refusal is stored once, with or without a hash
  - the reason list, the hash format, `detail` non-blank and at most 2000 characters
  - `ix_quarantined_items_source_id_quarantined_at`
- **Mutability:** append-only (trigger). Nothing is released from quarantine; a fixed adapter
  re-fetches the item.
- **Content:** `detail` is written by ingestion, never copied from the item: validation errors
  appear as field paths and error codes, and unknown field names as `?`. The raw bytes are not
  kept.
- **Deviations from spec §10.2:** the spec names quarantine in §5.4 but lists no table for it;
  this is that table.

### job_runs (since S03, migration 0001)

- **Purpose:** the durable job queue and ledger ([ADR-0003](adr/0003-postgres-job-queue.md)). The
  claiming, lease and retry logic comes in S09.
- **Key columns:** `job_type`, `idempotency_key`, `payload` (JSONB object), `payload_hash`,
  `status` (`queued` | `running` | `succeeded` | `dead_letter`), `priority`, `attempts`,
  `max_attempts`, `run_after`, `lease_expires_at`, `enqueued_at`, `started_at`, `finished_at`,
  `last_error`.
- **Constraints and indexes:**
  - `uq_job_runs_idempotency_key`
  - `0 <= attempts <= max_attempts`, and `max_attempts >= 1`
  - a lease exactly while `running`
  - `started_at` set once claimed
  - `finished_at` set exactly in a terminal status, and not before `started_at`
  - partial indexes `ix_job_runs_claimable` (`WHERE status = 'queued'`) and
    `ix_job_runs_lease_expires_at` (`WHERE status = 'running'`)
- **Mutability:** mutable as jobs progress.
- **Deviations from spec §10.2:** none.

### audit_events (since S03, migration 0001)

- **Purpose:** who changed what, and when.
- **Key columns:** `occurred_at`, `actor`, `action`, `object_type`, `object_id`,
  `before_version_id` and `after_version_id`. The version ids aren't foreign keys, because they can
  refer to any versioned table.
- **Indexes:** `ix_audit_events_object_type_object_id_occurred_at`.
- **Mutability:** append-only (trigger). Events carry identifiers only, never record content.
- **Deviations from spec §10.2:** "access-controlled" is enforced by the trigger. Separate database
  roles are a follow-up; see the limitations below.

## Entity relationships (implemented subset)

The full target diagram is in spec §10.1.

```mermaid
erDiagram
    SOURCES ||--o{ SOURCE_CURSORS : "tracks streams of"
    SOURCES ||--o{ SERIES : supplies
    SOURCES ||--o{ EVIDENCE : publishes
    SOURCES ||--o{ QUARANTINED_ITEMS : "refused items of"
    SERIES ||--o{ OBSERVATIONS : versions
    SOURCES {
        uuid id PK
        text key UK
        text retention_policy
        bool enabled
    }
    SOURCE_CURSORS {
        uuid id PK
        uuid source_id FK
        text stream
        text cursor
    }
    SERIES {
        uuid id PK
        uuid source_id FK
        text upstream_key
        text frequency
    }
    OBSERVATIONS {
        uuid id PK
        uuid series_id FK
        date period_start
        date period_end
        int version
        text status
        numeric value
        timestamptz available_at
        timestamptz ingested_at
    }
    EVIDENCE {
        uuid id PK
        uuid source_id FK
        text upstream_id
        int version
        text content_hash
        timestamptz available_at
        timestamptz ingested_at
    }
    QUARANTINED_ITEMS {
        uuid id PK
        uuid source_id FK
        text reference
        text reason
        text raw_content_hash
        timestamptz quarantined_at
    }
    JOB_RUNS {
        uuid id PK
        text idempotency_key UK
        text status
        timestamptz lease_expires_at
    }
    AUDIT_EVENTS {
        uuid id PK
        timestamptz occurred_at
        text object_type
        uuid object_id
    }
```

`job_runs` and `audit_events` have no foreign keys yet. Jobs reference their records through
payloads and idempotency keys, and audit events reference any versioned record by id.

## Migrations and the drift check

- `make migrate` runs `foresight-migrate upgrade head` against the configured database. `make dev`
  runs it as well, after PostgreSQL is healthy.
- To author a migration, run `uv run foresight-migrate revision --autogenerate --rev-id NNNN -m
  "..."`. Autogenerate can't see check constraints, triggers or partial-index predicates, so review
  the file and write those by hand.
- `tests/integration/persistence/test_migrations.py` checks the migrations:
  - upgrade on an empty database, then a full downgrade and upgrade again;
  - Alembic's `compare_metadata` finds no difference;
  - every constraint and index definition, as PostgreSQL reports it, is identical to a database
    built from the models;
  - the append-only triggers guard exactly the append-only tables;
  - migrations 0001 and 0002 create the same constraint names even when the models' naming
    convention has been changed.

## Point-in-time rules (since S04)

The as-of query answers "what did this series look like at cutoff T?" for one series. The reference
rules are in `evidence/point_in_time.py`, the SQL is in `persistence/repositories/point_in_time.py`,
and a differential property test checks that the two agree ([ADR-0006](adr/0006-point-in-time-observation-retrieval.md);
spec §5.3 and §10.3). No schema change was needed: the query filters on `series_id`, which leads
the version-aware unique index.

**Eligibility at T** (T itself is included):

| Mode | A version is eligible when |
|---|---|
| `live` | `available_at <= T` and `ingested_at <= T` |
| `historical_replay` | `available_at <= T`, and either `ingested_at <= T` or `availability_confidence = 'verified'` ([Q-18](OPEN-QUESTIONS.md#q-18--replay-eligibility-of-versions-ingested-before-the-cutoff)) |

A null `available_at` is never eligible, in either mode.

**Selection, in this order:**

```mermaid
flowchart LR
    A["All versions of the series"] --> B["Keep eligible versions<br/>(mode's rule at T)"]
    B --> C["Per period, keep the latest:<br/>available_at, vintage_at (NULLS LAST),<br/>ingested_at, version"]
    C --> D["Drop periods whose latest<br/>version is withdrawn"]
    D --> E["As-of result, tagged with the mode"]
```

- The latest version is chosen **before** the status is looked at. A tombstone therefore suppresses
  every older version, and a later `missing` version hides an older value instead of falling back
  to it.
- A withdrawn period is left out of the result. A missing period is returned with
  `status = 'missing'` and no value, so a gap never becomes zero or an older figure.
- A tombstone that is not eligible at T suppresses nothing. A withdrawal the system can't date is
  never applied.
- `version` is the last tie-breaker. It is unique per period, so the choice is deterministic. The
  spec's earlier example used `id`, which carries no meaning.

**Date-only releases.** A release known only by its local date is available at the last
microsecond of that date in the source's time zone (`available_at_for_release_date`), recorded
with `time_precision = 'day'`. Daylight-saving changes are handled exactly: where clocks fall
back at midnight, the later 23:59:59.999999 is used, and where they spring forward over it, the
day ends just before the jump. The value is therefore never eligible during its own release
day, whichever UTC date that day overlaps. The confidence records where the date came from: an
authority's or archive's date (an ALFRED vintage date, say) is `verified`
([Q-19](OPEN-QUESTIONS.md#q-19--confidence-label-for-archival-date-only-vintages-alfred)).

**The result type.** `AsOfObservations` carries the series, the cutoff and the mode. Building one
checks every version against the mode's rule, so a `live` result can't hold a version ingested
after its cutoff, and a replayed version can't be relabelled as live.

## Deviations from spec §10

- `evidence.lineage_id` is deferred to S08, approved by the PO in
  [Q-17](OPEN-QUESTIONS.md#q-17--defer-evidencelineage_id-from-s03-to-s08). See
  [evidence](#evidence-since-s03-migration-0001).

## Known limitations

- **Privileges:** the application connects as the database owner, which is a superuser in the
  local Docker image. An owner can disable a trigger (`ALTER TABLE … DISABLE TRIGGER`) or bypass it
  (`session_replication_role = replica`). The triggers stop mistakes and application bugs, not a
  hostile administrator. Separate migration and application roles, with no `UPDATE` or `DELETE` on
  append-only tables, would close the gap. That needs a deployment decision (Q-07).
- **Negative zero:** PostgreSQL `numeric` has no signed zero, so `-0` reads back as `0`. The
  values are equal.
- **Dedup guarantees:** the database guarantees unique version identities, not unique content.
  Re-fetch deduplication is done by central ingestion (since S05), which every writer of
  observations and evidence goes through. A writer that bypassed it could store a duplicate
  version.
- **Snapshots:** a snapshot is written before the transaction that refers to it commits, so a
  failed commit can leave an unreferenced (content-addressed, harmless) snapshot. Nothing deletes
  snapshots yet.
