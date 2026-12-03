# Glossary — the project's shared vocabulary

Code, APIs, database columns and UI labels use these terms with these meanings. The spec insists on
keeping them distinct: "Distinguish an event, an observation, an inferred relationship, a forecast, a
scenario and a proposed action" (§1.1). If you add or rename a domain term, update this file in the
same change.

## Evidence

| Term | Meaning | Code name |
|---|---|---|
| Source | A registered origin of information, with a policy: trust tier, license and retention, cadence, rate limit. | `Source` / `sources` |
| Evidence | One version of a document-like item from a source, such as a press release, filing or note. | `Evidence` / `evidence` |
| Series | A configured time series from a source, for example `DFEDTARU`. | `Series` / `series` |
| Observation | One version of one series value for one period. A revision creates a new observation version and never overwrites the old one. | `Observation` / `observations` |
| Vintage | The release or revision of a time-series value (`vintage_at`). | `vintage_at` |
| Claim | A statement extracted from evidence. It has a kind (direct observation, reported claim, interpretation or opinion), a polarity and a subject. | `Claim` / `claims` |
| Event | Something that happened in the world (`event_time`). It is distinct from the evidence that reports it. | `event_time` |
| Source lineage | A cluster of items that derive from one underlying original, such as syndicated copies. A lineage counts once for corroboration. | `lineage_id` |
| Quarantine | Where ingestion records fetched items it refused, with a reason (fetch refused, unreadable, invalid envelope, invalid or ambiguous timestamp, unknown series, unit mismatch). Quarantined items are never used. The same refusal is recorded once. Not an evidence or observation status: a refused item may not satisfy their constraints. | `QuarantinedItem`, `QuarantineReason` / `quarantined_items` |
| Tombstone | A version marking a withdrawal or deletion. It suppresses earlier versions in as-of queries without rewriting history. | `status = 'withdrawn'` |
| Version | One stored state of an observation item (series and period) or an evidence item (source and upstream id). Numbered from 1 in storage order; a revision, correction or withdrawal is a new version. The (item, version) pair is unique. Not the publication order: as-of queries order by availability and vintage. | `version`; `ObservationVersion`, `EvidenceVersion` |
| Missing value | A period the source reported without a value. Stored as `status = 'missing'` with a null value, never as zero. | `ObservationStatus.MISSING` |
| Source policy | A source's license, retention level (`metadata_only`, `excerpts`, `full_content`), and whether export and transmission to a model provider are allowed. | `SourcePolicy` |
| Trust tier | How directly a source speaks for its information: `primary` (the producing authority), `secondary` (established outlet reporting it), `tertiary` (anything else). Describes the source, not the truth of an item. | `TrustTier` |
| Cadence | How often a source publishes, or how far apart a series' periods are: `intraday` … `annual`, or `irregular`. | `Cadence` |
| Allowed transforms | The transforms detectors may apply to a series beyond its level: `difference`, `percent_change`, `log_change`. | `Series.allowed_transforms` |
| Content hash | SHA-256 of an item's canonical content, stored as 64 lowercase hexadecimal characters. Stored with each evidence version but not unique. The canonical form (`canonical-text-v1`) is NFC text with normalised line endings and no trailing whitespace. | `content_hash`, `Sha256Digest`, `canonical_content_hash` |
| Snapshot | The raw, permitted copy of fetched content, content-addressed and immutable, named `snapshot://sha256/<digest>`. Kept only when the source's retention is `full_content`; a refusal is audited. | `snapshot_uri`, `SnapshotStore` |
| Source adapter | The code that knows one source's protocol: `discover`, `fetch`, `normalize`, `healthcheck`. Returns envelopes; never writes to the database. | `SourceAdapter` |
| Envelope | What an adapter's `normalize` returns for one item, exactly as the source reported it, with timestamps as text: an evidence document or withdrawal, or an observation report or withdrawal. | `EvidenceDocument`, `EvidenceWithdrawal`, `ObservationReport`, `ObservationWithdrawal` |
| Central ingestion | The one path from envelopes to stored versions: validates, parses times, deduplicates, versions, quarantines, and moves the cursor in one transaction. | `IngestionService` |
| Idempotent acknowledgement | Ingestion's answer to a fetched version identical to one already stored (the most recently stored version with the same as-of times, `available_at` and `vintage_at`, compared on what the source stated): nothing is written, and the stored version's identity is returned. | `OutcomeKind.DUPLICATE` |
| Stream / cursor | A stream is one sync position of a source; its cursor is opaque text only the adapter understands. It moves by compare-and-set, only when the sync's records commit. | `source_cursors`, `CursorAdvance` |
| Source definition | A source as configured in a domain pack's `sources.toml`: its registry fields, policy, adapter name and allowed hosts. Registration copies it into `sources`, audited. | `SourceDefinition`, `SourceRegistry`, `register_sources` |
| Fetch policy | What one source's HTTP client may do: allowed hosts, HTTPS on 443 only, public addresses only, size, time and redirect limits. | `FetchPolicy`, `HardenedHttpClient` |
| Pinned connection | A connection made to the exact address that passed the public-address check, with TLS still verified for the host name, so a changed DNS answer (rebinding) can't redirect it. | `PinnedRequest`, `PinnedHttpsTransport` |
| Domain pack | Topic-specific configuration: sources, series, taxonomies, question templates, baseline policies, resolution authorities. | `domain_packs/<name>` |

## Time

| Term | Meaning |
|---|---|
| `event_time` | When the described event occurred, if known. |
| `published_at` | When the source **claims** it published the item, if known. |
| `available_at` | The earliest **defensible** time this exact version was publicly available. It is null if unverified, and null means "not eligible for live forecasting". |
| `ingested_at` | When this system actually acquired the item. |
| `vintage_at` | When a time-series value was released or revised. |
| Time precision | The granularity of a timestamp: instant, minute, day, month and so on. A date-only release is treated as available at the conservative end of that day in the source's timezone. |
| Cutoff / `as_of` (T) | The instant a forecast or query is evaluated at. Live eligibility requires `available_at <= T` and `ingested_at <= T`; T itself is included. |
| Mode | `live` means prospective and contemporaneous. `historical_replay` means a reconstruction: it sees what live saw at T, plus archival versions ingested after T whose availability by T is `verified` (Q-18). Replay results are kept out of live metrics and labelled as possibly contaminated. Code type: `RetrievalMode`. |
| Eligible | Admitted by a mode's rule at a cutoff (`is_live_eligible`, `is_replay_eligible`). A null `available_at` is never eligible. |
| As-of order | How the latest eligible version of a period is chosen: `available_at`, then `vintage_at` (a version with one ranks above one without), then `ingested_at`, then `version`. Code: `as_of_order_key`. |
| As-of result | One series as it stood at T under one mode: per period, the latest eligible version, chosen before its status is looked at, with withdrawn periods left out. It refuses to hold a version its mode doesn't admit. Code type: `AsOfObservations`; port `PointInTimeObservations`; query `observations_as_of`. |
| Time provenance | The time facts stored with each observation and evidence version: `ingested_at`, `available_at` with its confidence, `published_at`, `vintage_at`, and the source's original timestamp text with its precision and zone. Code type: `TimeProvenance`. |
| Source timestamp | A timestamp as a source wrote it, parsed centrally: ISO 8601 or RFC 5322; the original text and precision are kept; a date means the conservative end of that local day; a local time repeated when clocks fall back is refused unless the text gives its offset. | `StatedTime`, `parse_source_timestamp`, `local_instant`, `AmbiguousLocalTimeError` |
| `UtcDateTime` | The code type for an instant: a timezone-aware `datetime` in UTC, built with `as_utc()`. Pydantic models use `UtcDateTimeField`. Naive datetimes are rejected (`NaiveDatetimeError`). So are local times skipped by a daylight-saving transition (`NonexistentLocalTimeError`), because they denote no instant. So are instants outside the representable range (`InstantOutOfRangeError`). All three are `InvalidInstantError`s. An ambiguous fall-back time is resolved by its explicit `fold`. |
| Conservative end of day | `available_at_for_release_date(date, zone)`: the last instant whose local date is the release date. Where clocks fall back at midnight, it is the later of the repeated instants. Where clocks spring forward over midnight, it is the instant just before the transition. A date the zone skipped entirely (e.g. Samoa, 2011-12-30) raises `NonexistentLocalTimeError`. |
| `TimePrecision` | The persisted granularity of a timestamp: `second`, `minute`, `hour`, `day`, `month`, `quarter` or `year`. |
| `AvailabilityConfidence` | Where an `available_at` came from; precision is recorded separately. The persisted values are: `verified` (from the publishing authority or an archival record, including a date-only archival vintage such as ALFRED's, Q-19); `publisher_stated` (the source's own claim, not independently checked); `conservative_estimate` (derived from data that is neither the authority's nor an archive's). Unknown availability is a null `available_at`, not a confidence level. |

## Signals

| Term | Meaning |
|---|---|
| Signal | A detector output, or an operator-curated output, with recorded inputs, parameters, threshold and state (`candidate`, `confirmed` or `dismissed`). |
| Anomaly | An unexpected observation relative to a baseline window. |
| Trend | A persistent pattern. |
| Structural-break candidate | A possible change in the process generating the data. An anomaly isn't called a break without sufficient evidence. |
| Weak signal | Early qualitative evidence of possible change. |
| Driver | A hypothesised mechanism behind change. |
| Detector version | The versioned algorithm plus parameters that produced a signal. |

## Forecasting

| Term | Meaning |
|---|---|
| Question | A forecastable topic with a canonical key. |
| Question version | An immutable, versioned **contract**: outcome, deadline, authority, resolution rule, baseline method. It is frozen when approved. A material change creates a successor version, and the old one is `Superseded`. |
| Dossier | The frozen set of eligible evidence and observation versions, together with the query, ranks, cutoff and hashes, used for one forecast revision. |
| Baseline | A predeclared outside-view probability computed from eligible information only, such as a reference class, persistence or a market price. "Uninformative 0.5" is an explicitly labelled fallback. |
| Candidate forecast | One method's or model's validated (or rejected) probability and rationale for one revision. |
| Aggregation policy | The versioned rule that combines candidates and the baseline. `forecast-policy-v1` is `0.5*baseline + 0.5*model`. |
| Forecast revision | The immutable, published aggregate forecast at an `as_of`, linked to its dossier, candidates, policy and previous revision. |
| Baseline-only forecast | A revision published from the baseline alone because the model output was invalid or unavailable. It is always labelled as such. |
| Stale | A forecast whose last valid revision is older than its due cadence because a newer attempt failed or was deferred. |
| Attempt | A recorded forecast or model call, including failures and unchanged results. Used for coverage reporting. |
| Meaningful move | A change of at least the configured threshold, 10 percentage points by default. It triggers an alert. |

## Resolution and evaluation

| Term | Meaning |
|---|---|
| Resolution authority | The source designated in the contract for deciding the outcome. |
| Resolution event | An append-only record proposing, confirming, voiding or correcting an outcome. The current resolution is a projection over these events. |
| Outcome | `YES`, `NO` or `VOID`. Void questions are excluded from binary scoring but stay visible in coverage. |
| Checkpoint | A predeclared evaluation point (opening, 30 days before close, 7 days before close). The latest eligible forecast at each checkpoint is scored. |
| Cohort | A grouping for evaluation: live versus replay, by horizon, domain or model version. |
| Question family | Closely related questions. They are grouped so they don't inflate the effective sample size. |
| Brier score / BSS / log loss | Proper scoring rules. See spec §13.1 and `docs/model-cards/evaluation-metrics.md` (from S19). |

## Operations

| Term | Meaning |
|---|---|
| Ports (core) | `Clock` (wall-clock UTC instants), `MonotonicClock` (elapsed time), `Sleeper` (waiting, from S05), `IdGenerator` (UUIDs) and `RandomSource` (seeded pseudo-randomness). Domain code receives these by injection. System implementations live in `core/system.py`. Deterministic ones (`FixedClock`, `ManualMonotonicClock`, `ManualSleeper`, `SequentialIdGenerator`, `SeededRandomSource`) serve tests and replay. |
| Unit of work | One database transaction with the repositories that write in it; rolled back unless committed. Each service sees only the repositories it needs. | `IngestionTransactions`, `RegistryTransactions` / `SqlTransactions` |
| Domain error | An expected, operator-meaningful failure that carries one spec §11 `ErrorCode`, e.g. `QuestionClosedError` → `QUESTION_CLOSED`. |
| Job run | A durable queued unit of work, with a lease, attempts and an idempotency key (ADR-0003). |
| Audit event | An append-only record of one action on one object: actor, action, object, before and after version ids, time. Appended through the `AuditLog` port. |
| Append-only table | A table whose rows are never updated or deleted. A database trigger refuses `UPDATE`, `DELETE` and `TRUNCATE` (ADR-0005). |
| Duplicate record | `DuplicateRecordError`: a write refused because a record with the same id or version identity is already stored. The caller's transaction stays usable. |
| Migration | An Alembic revision, the only way the schema changes. Applied with `make migrate` (`foresight-migrate`). |
| Dead letter | A job that ran out of retries. Replaying it is a manual, audited action. |
| Kill switch | A global configuration flag that stops all network and model jobs. |
| Liveness | The process is running and answering HTTP (`GET /health/live`). It depends on nothing else. |
| Readiness | Every dependency the process needs is available now (`GET /health/ready`, 503 when not). Computed by `assess_readiness` from `DependencyCheck` ports, e.g. `PostgresConnectivityCheck`. |
| Daily brief | The daily edition generated from committed records. The LLM may compress its prose but may never change numbers or add unsourced claims. |
| Spend reservation | An atomic hold against the LLM budget, taken before a call and reconciled afterwards. |

## Later phases (P2+), defined here so nobody uses these names for anything else

| Term | Meaning |
|---|---|
| Hypothesis graph | Versioned nodes and typed edges that represent hypotheses, **not** proven causation. |
| Scenario | A coherent conditional narrative or parameter set. It is **not** a forecast and has no probability by default. |
| Signpost | An observable leading indicator for a scenario or thesis. It should become a resolvable question. |
| Thesis | An opportunity or risk hypothesis with a mechanism, evidence, falsifiers and a next validation action. |
| Actor model | A versioned behavioural policy for an aggregate or institutional actor. |
