# ADR-0007 — Central ingestion: envelopes, deduplication, quarantine, cursors and snapshots

- **Status:** Accepted (2026-12-02). An engineering decision inside the S05 scope the PO
  agreed. It is flagged to the PO in the S05 report.
- **Deciders:** Claude (PO informed)
- **Spec references:** §4.2 (snapshot storage), §4.3 (domain packs), §5.1–§5.4, §10.2
  (`source_cursors`, quarantine), §17 FND-05 (cursor not advanced on failed commit), §18 A01, A16
- **Related:** ADR-0005 (version identity), ADR-0008 (fetching), Q-17 (`lineage_id` in S08)

## Context

Spec §5.2 asks for adapters that return typed envelopes and never write tables, and for one
central ingestion path that handles identity, validation, storage, quarantine and retries.
ADR-0005 left deduplication of re-fetched versions to S05. S03 left open where quarantine lives,
because a refused item may not satisfy the evidence or observation constraints. The spec also
says a cursor advances only after commit, and that snapshots are content-addressed and kept only
where the source's licence allows.

## Decision

```mermaid
flowchart TD
    A["Read source and cursor<br/>(refuse unknown or disabled)"] --> B["discover(cursor, window)"]
    B --> C["fetch + normalize each item<br/>(no transaction open)"]
    C -->|fetch refused / normalize failed| Q1[Quarantine entry]
    C -->|documents, policy = full_content| S[(Snapshot, content-addressed)]
    C --> T["One write transaction"]
    Q1 --> T
    T --> V[Validate envelope again]
    V -->|invalid| Q2[Quarantine]
    V --> P["Parse stated times<br/>(ambiguous → quarantine)"]
    P --> D{"Same as the latest stored version<br/>with the same stated times?"}
    D -->|yes| ACK[Idempotent acknowledgement]
    D -->|no| NEW[Store next version]
    NEW & ACK & Q2 --> CUR["Move cursor (compare-and-set), last"]
    CUR --> COMMIT[Commit]
```

1. **Envelopes.** Four strict, frozen, closed Pydantic models: `EvidenceDocument`,
   `EvidenceWithdrawal`, `ObservationReport` (a `None` value means "missing", never zero) and
   `ObservationWithdrawal`. They carry what the source said, including timestamps as **text**,
   and nothing ingestion decides (id, version, `ingested_at`, licence, snapshot location).
   Ingestion validates each one again, so an envelope built with `model_construct` can't skip
   the checks.
2. **Timestamps are parsed centrally** (`evidence/source_time.py`): ISO 8601 dates and times,
   and RFC 5322 dates with a stated zone. The original text and precision are kept. A local time
   is read in the envelope's zone or the source's, through `core.timestamps.local_instant`,
   which refuses both a DST-skipped time and an ambiguous fall-back time. A date becomes the
   conservative end of its local day. `available_at` comes only from a stated availability,
   never from the publication time.
3. **Deduplication by stated times.** Versions are compared on their *version content*:
   everything the source stated, without what ingestion decides (id, version, `ingested_at`,
   licence, extraction method, snapshot location). For evidence that includes the canonical
   content hash (`canonical-text-v1`: NFC, normalised line endings, trailing whitespace removed,
   SHA-256). A candidate is a duplicate when the most recently stored version with the same
   as-of times (`available_at`, `vintage_at`: the stated times the as-of order ranks by) has
   the same content. `published_at` is not one of them, so versions differing only in it are
   compared by content alone (round-2 review).
   - A source that re-serves its history (ALFRED) doesn't append it again: each vintage has its
     own times and matches its own version.
   - A change reverted in place without new times (A, B, A at the same times) is stored, so the
     latest version is what the source now says. (Round-1 code review: matching *any* stored
     version would have acknowledged the revert as the old A and left B in force.)
   - A repeat carrying the times of a version that a later-timed one superseded is
     acknowledged: the as-of order ranks the later-timed version first, so a copy would change
     nothing. A restoration after a withdrawal or correction must state its own, later time.

   A version-number race is retried up to three times (ADR-0005).
4. **Tombstones** repeat the withdrawn item's descriptive fields and content hash; a withdrawal
   of an item never stored is skipped.
5. **Quarantine is its own append-only table**, `quarantined_items`, with a reason code and a
   detail that ingestion writes itself. No source text reaches it: validation errors are
   reported as field paths and error codes, and unknown field names show as `?`. The same
   refusal (source, reference, reason, raw content hash, with `NULLS NOT DISTINCT`) is stored
   once, so a daily re-fetch of a broken item doesn't grow the table.
6. **One write transaction per sync, network outside it.** Fetching happens first, with no
   transaction open. Then records, quarantine entries, audit events and the cursor are written
   in one transaction. The cursor moves last, by compare-and-set on its previous value, so it
   moves exactly when the records commit, and two concurrent syncs of one stream can't both
   advance it.
7. **`ingested_at`** is read once, when the write transaction opens, after every fetch has
   finished. In the same transaction the source is read again, with a shared row lock so a
   registry update waits for the sync to finish: if it was disabled, or its
   registration (policy, zone, …) changed while the sync fetched, nothing is written and the next
   sync runs under the new registration. It is never earlier than the real acquisition, so no record looks available to a
   cutoff before the system had it.
8. **Snapshots** go to a `SnapshotStore` port under backend-neutral URIs,
   `snapshot://sha256/<digest>`. The local-disk store writes atomically (temporary file, fsync,
   rename), owner-only, verifies on read, and repairs a corrupted file on the next put. Only
   documents are snapshotted; series values are fully represented by their stored versions.
9. **Retention is enforced in code.** A snapshot is kept only when the source's retention is
   `full_content`. For `metadata_only` and `excerpts` the content is hashed and dropped, and each
   newly stored version records a `snapshot.retention_refused` audit event (A16). No excerpt
   store exists yet, so `excerpts` keeps metadata only, which is always compliant. The licence
   on each evidence version is copied from the source policy; an envelope has no field for it.
10. **The source registry is domain-pack TOML** (`domain_packs/<pack>/sources.toml`, read with
    the standard library's `tomllib`). Every policy field is required. Registration brings the
    `sources` table in line with the configuration in one audited transaction. The adapter name
    and the HTTP host allowlist stay in configuration, not in the table.

## Consequences

- A01 holds by construction, whether the duplicate comes from a second sync, twice in one sync,
  a concurrent writer, or a retry after a failed commit.
- An item that envelope validation lets through but a record refuses is quarantined
  (`invalid_envelope`), never allowed to abort the sync: one bad item must not stop its stream
  for good. Envelope bounds mirror the records and the database (URLs without control
  characters, observation values within `numeric`'s range, zone names of bounded length).
  Identifiers, discovered references and cursors refuse control (NUL included), surrogate,
  format (bidi) and separator characters, which PostgreSQL can't store or a screen can
  misrender; adapters build references from untrusted ids with `reference_from`, which escapes
  them, one-to-one (security review, review rounds 2 and 3). Zone names must be in the pinned
  `tzdata` package's own zone list, never host-dependent names such as `localtime`, so a time
  means the same instant on every host.
- Changing the canonical text form changes every hash. It needs a new form name and a plan for
  stored versions.
- A failed commit can leave a snapshot no record refers to. It is content-addressed, so the
  retry reuses it. Nothing deletes snapshots yet; expiry under a retention policy comes with the
  operational runbooks (S11/S22).
- The schema has one set of original-timestamp columns, so a record keeps the text of its
  availability time, else its publication time, else its vintage.
- Settings for the snapshot directory and fetch limits, and the `make ingest` wiring, come with
  the first real adapter (S06).

## Alternatives considered

- **Quarantine as an evidence status:** a refused item may have no valid time or series, so it
  can't satisfy the evidence or observation constraints (S03).
- **Deduplicate against the latest version only:** re-appends every older vintage a source
  re-serves.
- **Deduplicate against any stored version:** acknowledges a revert in place as the old
  version, leaving the reverted change in force.
- **Advance the cursor in a second transaction after commit:** correct too, but leaves a window
  where records are committed and the cursor isn't; one transaction is simpler and atomic.
- **Snapshot paths as `file://` URIs:** would change when the store moves to S3.
- **YAML for domain packs:** needs a new dependency; TOML is in the standard library.

## Revisit when

A source needs excerpts retained (claim extraction, S12/S16), lineage clustering arrives (S08),
or a sync's items no longer fit in memory between the network and write phases.
