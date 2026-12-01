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
| Quarantine | Where invalid or disallowed fetched items are held, with a reason. Quarantined items are never used. | `status = 'quarantined'` |
| Tombstone | A version marking a withdrawal or deletion. It suppresses earlier versions in as-of queries without rewriting history. | `status = 'withdrawn'` |
| Snapshot | The raw, permitted copy of fetched content, content-addressed and immutable. | `snapshot_uri` |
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
| Cutoff / `as_of` (T) | The instant a forecast or query is evaluated at. Live eligibility requires `available_at <= T` and `ingested_at <= T`. |
| Mode | `live` means prospective and contemporaneous. `historical_replay` means a reconstruction using archived versions whose availability has been verified. Replay results are kept out of live metrics and labelled as possibly contaminated. |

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
| Job run | A durable queued unit of work, with a lease, attempts and an idempotency key (ADR-0003). |
| Dead letter | A job that ran out of retries. Replaying it is a manual, audited action. |
| Kill switch | A global configuration flag that stops all network and model jobs. |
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
