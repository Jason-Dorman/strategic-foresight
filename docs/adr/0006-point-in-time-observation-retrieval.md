# ADR-0006 — Point-in-time observation retrieval

- **Status:** Accepted (2026-12-01). The replay rule is a PO decision (Q-18); the rest is an
  engineering decision inside the S04 scope, flagged to the PO in the S04 report.
- **Deciders:** PO (replay rule, ALFRED confidence), Claude
- **Spec references:** §5.3, §10.3, §18 A02, A03, A04, A24
- **Related questions:** [Q-18](../OPEN-QUESTIONS.md#q-18--replay-eligibility-of-versions-ingested-before-the-cutoff),
  [Q-19](../OPEN-QUESTIONS.md#q-19--confidence-label-for-archival-date-only-vintages-alfred)

## Context

Every forecast input will come through an as-of query, so a mistake here leaks the future into
every forecast built on it. Spec §10.3 gives an illustrative SQL query and asks for three things
it doesn't show:

- tombstones handled by choosing the latest eligible version *before* filtering on validity;
- historical replay as a separate code path;
- regression tests for revisions, withdrawals, time-zone boundaries and missing values.

Its example breaks ties on `id`, which is a random UUID in production and so carries no meaning.
It also left open whether replay requires verified availability for every version, or only for
versions ingested after the cutoff (Q-18).

## Decision

- **Reference rules in the domain.** `evidence/point_in_time.py` holds the eligibility rules
  (`is_live_eligible`, `is_replay_eligible`), the as-of order and the selection
  (`latest_eligible`) as pure functions. They are unit-tested, including derandomized property
  tests: no generated version that is ineligible at T can change the result at T.
- **SQL mirrors them.** `SqlPointInTimeObservations` runs one `DISTINCT ON` statement per query.
  A Hypothesis differential test runs generated histories through PostgreSQL and checks the
  result against the reference, for both modes and every cutoff on a dense grid. The test was
  shown to fail when the SQL was mutated: status filter before selection, reversed ingestion or
  version order, `NULLS FIRST`, or replay admitting any confidence.
- **Replay is a separate path.** The port `PointInTimeObservations` has one method per mode:
  `live` and `historical_replay`. Each has its own SQL eligibility clause. The only place a
  `mode` value picks a path is `evidence/as_of.py:observations_as_of`, which the API will call.
  This is a deliberate, single exception to CLAUDE.md's "no control-flag parameters" rule. Spec
  §11 makes `mode` an explicit request parameter, so external input has to be mapped to a code
  path somewhere. Doing it once, at the boundary, keeps every layer below it free of the flag.
  Code that knows its mode calls `live` or `historical_replay` directly. `eligibility_rule(mode)`
  is the same kind of lookup: it returns a rule (a strategy) and doesn't branch.
- **Replay rule (Q-18):** `available_at <= T` and (`ingested_at <= T` or
  `availability_confidence = 'verified'`). Replay at T sees everything live saw at T, plus
  verified archival versions ingested later.
- **The result proves eligibility.** `AsOfObservations` carries the series, cutoff and mode, and
  refuses to be built with a version its mode's rule doesn't admit at its cutoff. A live result
  can't hold a later-ingested version, and a replayed version can't be relabelled as live.
- **Tie-breaking** ends on `version` instead of `id`. `version` is unique per period and records
  storage order, so the choice is deterministic and meaningful.
- **Confidence means provenance, not precision (Q-19).** An archival date-only vintage is
  `verified`, with `time_precision = 'day'` and the conservative end-of-day `available_at`.

```mermaid
flowchart TD
    API["Caller with (series, T, mode)"] --> D["observations_as_of"]
    D -->|live| L["PointInTimeObservations.live"]
    D -->|historical_replay| R["PointInTimeObservations.historical_replay"]
    L --> SQL["SqlPointInTimeObservations<br/>(one DISTINCT ON statement)"]
    R --> SQL
    SQL --> AO["AsOfObservations<br/>checked against the mode's rule"]
    REF["evidence.point_in_time<br/>reference rules"] -. differential test .- SQL
```

## Consequences

- The rules live in one readable place, and the SQL can be optimised later without changing the
  semantics: the differential test guards it.
- The same predicates can check dossier items for temporal eligibility (S14).
- Two implementations must change together. The differential test fails if they diverge.
- An unknown series gives an empty result, the same as a series with nothing eligible yet. The
  API (S07) checks that the series exists, to return 404.
- A future or post-close live cutoff is not refused here. Only the caller knows what the cutoff
  is for (spec §11), so the API and the forecast job validate it.

## Alternatives considered

- **A `mode` parameter on the repository method:** a control flag that switches behaviour, which
  CLAUDE.md rule 1 forbids. It also makes replay one typo away from live.
- **Select in Python over the whole series:** a single implementation, but it reads every
  version of a series for every query. The SQL path keeps the work in the database, and the
  reference rules still exist for testing.
- **Mark rows as replay-only with a tag column:** the same version serves both modes, so the tag
  belongs on the query result, not on the row.
- **Strict replay, every version `verified` (Q-18):** rejected by the PO. Replay could then see
  less than live did at the same cutoff.

## Revisit when

- The as-of query needs to span many series at once (dossiers, S14), or a series' version count
  makes the per-series query slow. Then add an index on availability or a batch query, keeping
  the differential test.
- A source supplies withdrawals without dates in volume. Such withdrawals are never applied
  today.
