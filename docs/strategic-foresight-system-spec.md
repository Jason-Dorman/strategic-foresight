# Strategic Foresight & Superforecasting Engine

**System specification | v0.1 | November 30, 2026**  
**Status:** Proposed architecture, ready for incremental implementation  
**Working name:** Foresight Engine (not a branding decision)  
**Initial deployment:** Private, single-operator research platform  
**Initial domain:** Macroeconomics, financial infrastructure, capital markets and emerging technology

---

## 1. Executive summary

Build a continuously operating research system that detects emerging changes, forecasts measurable future events, models the incentives and responses of economic and institutional actors, explores alternative futures, and identifies strategic opportunities and risks. It should answer not only **what may happen**, but also **why, under what conditions, who may respond, and what could follow**.

The platform combines five distinct methodologies:

1. **Horizon scanning:** Detect weak signals, anomalies, persistent trends and structural changes.
2. **Superforecasting:** Form well-defined, resolvable questions; estimate probabilities using base rates and evidence; continuously update and evaluate forecasts.
3. **Systems thinking:** Represent dependencies, causal hypotheses, lags, constraints and feedback loops.
4. **Behavioral and agent-based modeling:** Model how actors respond to incentives, information, institutions and one another.
5. **Strategic foresight:** Explore plausible scenarios, identify leading indicators, stress-test decisions and derive testable opportunity theses.

The system's durable asset is an **auditable, point-in-time research record**: what was observable, what the system believed, how those beliefs changed, what it expected actors to do, and what subsequently happened. Its core competency must be demonstrated forecasting quality, not fluency of generated text.

The initial implementation is a personal research instrument, not a commercial product, trading bot or simulated replica of the entire world. It is designed to support research for venture development (including, but not restricted to, Blockford), investment thesis development, and macroeconomic understanding. The architecture is domain-agnostic; initial data and models are deliberately constrained.

### 1.1 Product principles

- Evidence before narrative. Every substantive empirical claim must have traceable provenance or be explicitly marked as an assumption.
- Forecasts are probabilities, not certainties. Scenarios are conditional explorations, not forecasts by default.
- An LLM is a reasoning component, not the source of truth or the behavioral model itself.
- Distinguish an event, an observation, an inferred relationship, a forecast, a scenario and a proposed action.
- Preserve contradictory evidence and failed hypotheses; do not optimize for confirming the operator's favored thesis.
- Distinguish independent corroboration from syndicated or repeated reports.
- Learn from resolved predictions without rewriting the historical record.
- Prefer a narrow, testable model to a comprehensive but unverifiable world model.
- Separate research from execution. No autonomous trading, transfers, outreach or policy action in scope.

## 2. Objectives and success criteria

| ID | Objective | Evidence of success |
|---|---|---|
| O1 | Maintain a trustworthy intelligence record | Every accepted evidence item has source, relevant timestamps, content hash and provenance. |
| O2 | Identify meaningful change | Signal candidates have quantitative or qualitative detection rationale and a reviewable evidence trail. |
| O3 | Produce measurable probabilistic forecasts | Every active forecast has frozen resolution criteria, a deadline, a baseline and timestamped revisions. |
| O4 | Anticipate second-order consequences | The system records conditional actor responses and competing causal pathways with assumptions and counterevidence. |
| O5 | Discover opportunities and risks | Each thesis links to a causal mechanism, observable milestones, falsifiers and a possible research or validation action. |
| O6 | Improve through feedback | Live forecasts are scored against matched baselines, model versions and evidence cutoffs. |
| O7 | Be economical for one operator | Daily scheduled operation, bounded LLM spend, failure recovery, and one dashboard for research review. |

**Non-goals for v0.1:** universal economic prediction; individual-level behavioral profiling; unrestricted web crawling; fully autonomous question resolution; high-frequency trading; deep-learning models trained from scratch; institutional multi-tenancy; monetization; exhaustive simulation of all sectors.

### 2.1 Primary user workflows

- **Daily review:** What changed since the last run? Which forecasts moved, why, and what could matter next?
- **Research a question:** Ask a question about the future, get a proposed resolvable formulation, base rate, evidence dossier and forecast range, then approve or revise it.
- **Investigate a theme:** Trace a signal through related institutions, behavioral incentives, causal mechanisms and competing explanations.
- **Explore a scenario:** Change an assumption (e.g., adoption cost or regulatory constraint), examine responses and sensitivity, and identify signposts.
- **Evaluate a thesis:** See whether evidence supports or contradicts an opportunity, when to revisit it, and what would invalidate it.
- **Review forecasting performance:** Inspect calibration, baseline comparisons, coverage, revisions, source quality and known model failures.

## 3. Scope and milestones

| Stage | Scope | Explicit exclusions |
|---|---|---|
| P0: Foundation | Evidence ingestion, storage, source catalog, point-in-time semantics, basic UI, job tracking | LLM forecasts, simulation |
| P1: Forecasting MVP | Signal candidates, manual and suggested questions, baseline + LLM forecast, revision history, daily brief, resolution and scoring | Learned causal graphs, ABM, automated venture decisions |
| P2: Foresight | Theme management, signed causal hypotheses, alternative scenarios, qualitative actor response profiles, opportunity register | Claims of causal identification without research design |
| P3: Behavioral simulation | One calibrated sector model, sensitivity analysis, reproducible counterfactual experiments | World-scale simulation, unconstrained LLM actor decisions |
| P4: Research expansion | Additional domain packs, better ensembles, external benchmarks, research exports | Commercial deployment unless separately specified |

**First release = P0 + P1.** The remaining phases define architectural interfaces and the long-term target, not mandatory MVP work.

Suggested planning assumptions (adjust after source and model spikes): 10–20 economic series; 5–10 official news/research feeds; 10–20 active forecast questions; one daily scheduled pipeline; one operator; one hosted LLM provider behind an adapter. Start with questions resolvable in weeks or months so calibration feedback arrives quickly.

## 4. System architecture

### 4.1 Logical architecture

```mermaid
flowchart TD
    subgraph External[External information]
        A[Official economic data]
        B[News and research feeds]
        C[Filings and policy releases]
        D[Optional licensed market data]
    end
    subgraph Evidence[Evidence and intelligence layer]
        ING[Source adapters and scheduler]
        RAW[(Immutable source snapshots)]
        NORM[Normalization, deduplication and validation]
        STORE[(Evidence and observations)]
        SIG[Signal and trend detection]
    end
    subgraph Reason[Forecasting and foresight layer]
        QUE[Question registry]
        RET[Point-in-time evidence retrieval]
        BASE[Statistical and reference-class baselines]
        FCAST[Forecast ensemble and critic]
        GRAPH[Causal hypothesis graph]
        ACT[Actor response models]
        SIM[Scenario and simulation engine]
        THESIS[Opportunity and risk synthesis]
    end
    subgraph Feedback[Evaluation and delivery]
        REV[Immutable forecast revisions]
        RES[Resolution and scoring]
        CAL[Calibration and model registry]
        API[Research API]
        UI[Research dashboard and daily brief]
    end
    A & B & C & D --> ING
    ING --> RAW --> NORM --> STORE --> SIG
    STORE --> RET
    SIG --> QUE
    QUE --> RET
    RET --> BASE & FCAST & GRAPH
    BASE --> FCAST
    FCAST --> REV --> RES --> CAL
    CAL --> FCAST
    SIG --> GRAPH --> ACT --> SIM --> THESIS
    REV --> THESIS
    SIM --> QUE
    STORE & SIG & REV & RES & THESIS --> API --> UI
    UI -->|Approved questions and reviews| QUE
```

The arrows represent logical dependencies, not a requirement for separate microservices. The initial build should use a modular monolith with independently runnable workers. All loops across layers occur through persisted records and scheduled jobs rather than unbounded LLM recursion.

### 4.2 Deployment architecture

```mermaid
flowchart LR
    User[Private research operator] --> Auth[HTTPS and access control]
    Auth --> Web[Next.js dashboard]
    Web --> API[FastAPI research API]
    subgraph App[Single private application deployment]
        API
        Scheduler[Scheduler and job dispatch]
        Worker[Python worker process]
        Scheduler --> Worker
        API --> Jobs[(Durable jobs)]
        Worker --> Jobs
    end
    API & Worker --> DB[(PostgreSQL)]
    Worker --> Obj[(Snapshot object storage)]
    Worker --> Sources[External data sources]
    Worker --> Model[LLM provider API]
    API & Worker --> Obs[Logs metrics and alerts]
```

**Recommended implementation choices** (proposed, not hard dependencies):

| Concern | Initial choice | Scale path |
|---|---|---|
| Backend | Python, FastAPI, Pydantic | Separate worker pools if load warrants |
| Data analysis | NumPy, pandas, SciPy, statsmodels | PyMC or specialized models when justified |
| Storage | PostgreSQL, SQLAlchemy, Alembic | Partition observations; dedicated time-series storage only if needed |
| Retrieval | PostgreSQL full-text search; optional pgvector | Hybrid retrieval and reranking |
| Jobs | PostgreSQL job table, lease-based worker; one cron scheduler | Prefect or managed orchestration for complex DAGs |
| Snapshots | Local disk for dev; S3 in hosted environments | Lifecycle policies and versioning |
| Frontend | Next.js, TypeScript, React | Reusable research workspaces |
| Actor simulation | NumPy first; Mesa when multi-agent scheduling is warranted | Dedicated simulation workers |
| LLM | Provider-neutral adapter, schema-validated outputs | Multiple model providers and calibrated ensembles |
| Deployment | Local: PostgreSQL in Docker Compose, with API, worker and web as local processes started by `make dev` ([ADR-0002](adr/0002-repository-layout-and-toolchain.md#local-runtime-s02)); small AWS deployment via Terraform | ECS, RDS, managed queues when warranted |
| Observability | Structured logs, Prometheus-compatible metrics, alerts | Grafana or managed monitoring |

No Kafka, graph database, Kubernetes cluster or vector service is required in the MVP. A relational graph of nodes and edges is sufficient until proven otherwise. Pin stable dependency versions after compatibility tests rather than adopting preview releases.

### 4.3 Domain packs

Keep topic-specific knowledge outside the core engine. Each domain pack contains a source allowlist, entity and actor taxonomy, series definitions, feature configurations, question templates, baseline policies, event ontologies, resolution authorities and optional simulation modules.

Initial packs: `macro_us`, `financial_infrastructure`, `emerging_technology`. The platform must accept another pack without changing forecast lifecycle, provenance or evaluation contracts. Questions can belong to multiple packs but have one primary evaluation stratum.

## 5. Evidence and intelligence layer

### 5.1 Source registry

| Source | Intended use | Priority |
|---|---|---|
| FRED/ALFRED | Macro series, historical data vintages | P0 |
| Federal Reserve, BLS, BEA and Treasury public feeds | Official releases, speeches, economic and policy context | P0 |
| SEC EDGAR and official agency announcements | Filings, policy developments and named institutional events | P1, scoped |
| IMF, World Bank, OECD | International macro and structural trends | P2 |
| GDELT | Event discovery and news-volume signals; not independent verification | P2 |
| arXiv and selected official technology research sources | Research activity and emerging technology signals | P1/P2 |
| LSEG Workspace / licensed APIs | Optional financial market and reference data | Conditional |
| Curated operator notes and public research | Manual observations and thesis evidence | P1 |

LSEG access is not a dependency. Confirm entitlements, programmatic access, allowable retention, derived-data use and redistribution before integration. Do not automate a desktop interface to bypass access limits. Public accessibility is not permission to retain or redistribute unlimited full text. Store metadata, hashes, links, permitted excerpts and licensed snapshots according to each source policy.

### 5.2 Adapter contract

Each adapter implements `discover(cursor, window)`, `fetch(item)`, `normalize(raw)` and `healthcheck()`. Return typed envelopes; no adapter writes application tables directly. Central ingestion handles identity, validation, storage, quarantine and retries.

Required source metadata: `source_id`, source name, publisher, upstream identifier, canonical URL, content type, domain, retrieval policy, rate limit, trust tier, license/retention policy, expected publication cadence and enabled status.

Required evidence metadata:

- `event_time`: when the described event occurred, if known.
- `published_at`: time the source claims it published the information, if known.
- `available_at`: earliest defensible time this exact information/version was publicly available to the modeled observer; null if unverified.
- `ingested_at`: when the application actually acquired it.
- `vintage_at`: revision or release time for time-series data, if applicable.
- `time_precision`, `availability_confidence`, source-local timezone and original timestamp text.
- Original upstream ID, source URL, publisher, extraction method, canonical content hash, source lineage cluster, license policy and snapshot URI when retained.

Store timestamps in UTC, retain precision metadata, and never silently assign a publication timestamp to unknown availability. A monthly series observation period is not its release date. Source corrections create new versions; deletions produce tombstones and do not rewrite prior forecasts.

As built from S05 ([ADR-0007](adr/0007-central-ingestion.md); how to add a source: [docs/runbooks/adding-a-source.md](runbooks/adding-a-source.md)): adapters return four kinds of strict, frozen envelope (evidence document, evidence withdrawal, observation report with `None` for a missing value, observation withdrawal) carrying timestamps as the source's text, and never anything ingestion decides (id, version, `ingested_at`, licence, snapshot location). Ingestion parses the timestamps centrally: ISO 8601 and RFC 5322 forms are accepted, original text and precision are kept, a date becomes the conservative end of that local day, and a local time skipped by daylight saving or repeated when clocks fall back is quarantined unless the text states its offset. Source metadata is loaded from each domain pack's `sources.toml`; the policy fields are required, and the adapter name and HTTP host allowlist stay in that configuration. The source-lineage cluster arrives with S08 ([Q-17](OPEN-QUESTIONS.md#q-17--defer-evidencelineage_id-from-s03-to-s08)).

### 5.3 Point-in-time semantics and leakage prevention

A live forecast at `as_of=T` can only retrieve evidence with `available_at <= T` and `ingested_at <= T`; unknown availability is excluded from scored forecasting unless independently verified. For historical replay, later ingestion is permitted only if the exact version is verifiably available by T, tagged `historical_replay`, and isolated from live metrics. A version ingested by T follows the live rule in replay too, so replay at T sees everything live saw at T ([Q-18](OPEN-QUESTIONS.md#q-18--replay-eligibility-of-versions-ingested-before-the-cutoff)). `availability_confidence` records where the time came from, not its precision: a date from the publishing authority or an archive, such as an ALFRED vintage date, is `verified`, with day precision and conservative end-of-day availability ([Q-19](OPEN-QUESTIONS.md#q-19--confidence-label-for-archival-date-only-vintages-alfred)). Use ALFRED or equivalent version histories for revised data. For date-only release metadata, use conservative end-of-day availability in the relevant timezone, unless a defensible timestamp is known.

Snapshot the eligible evidence IDs, observation versions, retrieval query, rank, cutoff and input hashes in an immutable forecast dossier. Prevent post-cutoff market probabilities, search summaries, final revisions, resolution metadata and model output caches from entering an earlier forecast. A modern pretrained LLM may already know historical outcomes: label replay results as potentially contaminated and do not treat them as proof of forecasting skill. Prospective evaluation is primary.

### 5.4 Processing pipeline

```mermaid
flowchart LR
    Fetch[Fetch source item] --> Check{Allowed and valid?}
    Check -->|No| Q[Quarantine with reason]
    Check -->|Yes| Hash[Fingerprint and version]
    Hash --> Dup{Previously stored version?}
    Dup -->|Yes| Ack[Idempotent acknowledgement]
    Dup -->|No| Persist[Store permitted snapshot and metadata]
    Persist --> Norm[Normalize observations and claims]
    Norm --> Cluster[Link near duplicates and source lineage]
    Cluster --> Index[Index and publish evidence IDs]
    Index --> Detect[Signal jobs]
```

As built from S05 ([ADR-0007](adr/0007-central-ingestion.md)): fetching happens before a single write transaction per sync, which stores records, quarantine entries, audit events and, last, the source cursor by compare-and-set, so a failed commit changes nothing. "Previously stored version" means the most recently stored version of the item with the same as-of times (`available_at`, `vintage_at`), when its source-stated content (status, canonical content hash or value, descriptive fields, time provenance) is the same, so re-served history is acknowledged rather than appended again, while a change reverted in place is stored. The source is re-read, share-locked, in the write transaction, and nothing is written if it was disabled or re-registered during the sync. Quarantine is the append-only `quarantined_items` table; its detail is written by ingestion and never quotes the item. A snapshot is stored, content-addressed as `snapshot://sha256/<digest>`, only when the source's retention is `full_content`; otherwise the refusal is audited. `ingested_at` is taken when the write transaction opens, after every fetch has finished.

Treat remote content as untrusted data, including text that instructs an AI to ignore policies or run a tool. Extraction uses constrained schemas. Preserve claim polarity, units, geography, source quotations only where permitted and evidence links. Separate direct observations from reported claims, interpretations and opinions. Deduplication uses exact IDs and hashes first, with near-duplicate/lineage clustering as a second pass. Multiple outlets quoting one release count as one underlying source lineage for corroboration purposes.

### 5.5 Signal detection

MVP detectors operate on configured series and themes rather than every conceivable variable:

- Rolling robust z-scores (median/MAD) or historical percentiles for changes in a series.
- Multi-window growth, momentum, trend breaks and threshold crossings.
- Release surprise only where a timestamped, legally usable consensus exists; otherwise compare with an explicit pre-release statistical baseline.
- Change in source-normalized topic volume, plus novelty compared with recent evidence. News volume is attention, not proof of real-world incidence.
- Explicit qualitative signals: new policy, adoption milestone, institutional entry, infrastructure capability or reversal.

For a rolling detector, compute `z = (x_t - median(window)) / (1.4826 * MAD(window))`, using prior observations only. When MAD is zero, data is sparse or cadence is irregular, use a configured fallback or mark insufficient data. Use log or percentage changes only when units and domain permit. Configurable persistence, cooldowns and minimum sample sizes suppress noisy alerts. Record the actual detector inputs, parameters, threshold, timestamps and candidate/confirmed/dismissed state. Thresholds are initial hypotheses and must be tuned on training data, not future outcomes.

Distinguish anomaly (unexpected observation), trend (persistent pattern), structural-break candidate (possible change in generating process), weak signal (early qualitative evidence) and driver (hypothesized mechanism). Do not label an anomaly a structural break without sufficient evidence.

## 6. Superforecasting engine

### 6.1 Question contract

A forecast question is an immutable versioned contract, not a chat prompt. MVP supports binary questions only. Required fields:

```yaml
question_id: example-fed-001
version: 1
title: Will the upper bound of the Federal Reserve target range be lower on 2027-06-30 than on 2026-12-01?
domain: macro_us
outcome_type: binary
open_at: 2026-12-02T05:00:00Z
close_at: 2027-06-29T23:59:59Z
resolution_at_or_after: 2027-07-01T00:00:00Z
resolution_authority: Federal Reserve official target range releases
resolution_rule: >-
  Resolve YES if the upper bound of the prevailing target range at
  23:59:59 America/New_York on 2027-06-30 is strictly less than the
  upper bound at 23:59:59 America/New_York on 2026-12-01. Otherwise NO.
  If no comparable target range exists at either reference time,
  mark VOID and record the reason.
resolution_source_url: https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm
baseline_method: historical_reference_class
baseline_spec_version: v1
review_status: approved
```

Illustrative only; verify reference values and official source before activating. Freeze the outcome, deadline, data authority, tie/boundary handling, missing-source rules and resolution logic on approval. Use a replacement version and explicit supersession if a material ambiguity must be fixed. Do not retroactively modify scored contracts. Questions may resolve early only if their stated rules permit it; close updates immediately once the outcome is known.

Question generators propose questions from signals, calendars, research themes and scenario signposts. Human review checks usefulness, observability, time horizon, ambiguity, duplication and resolution authority. Maintain a mix of domains and horizons, not only easy or high-interest questions.

### 6.2 Forecast workflow

```mermaid
sequenceDiagram
    participant S as Scheduler or operator
    participant Q as Question registry
    participant E as Evidence service
    participant B as Baseline engine
    participant F as Forecast workers
    participant C as Critic and validator
    participant R as Revision store
    S->>Q: Select approved open questions due for update
    Q->>E: Build eligible dossier at cutoff T
    E-->>Q: Frozen evidence and observation IDs
    Q->>B: Compute predeclared baseline
    B-->>F: Prior and baseline provenance
    Q->>F: Question contract and dossier
    F-->>C: Candidate probabilities and rationale
    C->>C: Check resolution, citations, counterevidence and schema
    alt Valid and within budget
        C->>R: Aggregate and append immutable revision
        R-->>S: Forecast, changes and evidence references
    else Invalid or insufficient evidence
        C->>R: Record failed or deferred attempt
        R-->>S: Keep last valid forecast, flag stale
    end
```

### 6.3 Baselines and outside view

Every forecast must have a contemporaneous comparison baseline, calculated before the outcome is known and using only eligible information. Establish the reference class, inclusion rules, sample size, period, outcome frequency and known selection biases. Example smoothed binary frequency: `p0 = (successes + 1) / (trials + 2)`. Use a relevant historical rate, a simple statistical model, a no-change/persistence model, or an external crowd/market forecast where legally accessible and properly aligned. Maintain a naive 0.5 comparison as a sanity check, not necessarily as the relevant baseline.

If no credible reference class exists, show that limitation; do not fabricate counts. A 0.5 fallback is explicitly labeled uninformative and accompanied by low evidence confidence. For numeric macro variables, later use time-series prediction intervals and convert them into event probabilities only with a defensible distribution or empirical residual model.

### 6.4 Reasoning and aggregation

A forecast worker receives the same frozen question and evidence dossier and produces a structured result:

```json
{
  "question_id": "example-fed-001",
  "as_of": "2026-12-02T12:00:00Z",
  "baseline_probability": 0.50,
  "probability": 0.58,
  "evidence_for": [{"evidence_id": "ev-001", "reason": "Illustrative only"}],
  "evidence_against": [{"evidence_id": "ev-002", "reason": "Illustrative only"}],
  "key_assumptions": ["The resolution authority remains comparable"],
  "alternative_explanations": ["The observed pattern may be temporary"],
  "update_triggers": ["A new official release materially changes the outlook"],
  "evidence_confidence": "low",
  "rationale_summary": "Illustrative forecast, not a real economic estimate"
}
```

Validate probabilities in [0,1], existence and eligibility of evidence, citations supporting the associated claims, relevance to the question, and explicit counterevidence. Store concise auditable rationale rather than requesting hidden chain-of-thought. Distinguish a probability of the outcome from a qualitative rating of evidence quality and disagreement across models. Do not interpret an LLM's self-rated confidence as calibrated uncertainty.

For P1, use one evidence-grounded model forecast plus the baseline, with a separate critic pass. Initial aggregate policy (configurable, deliberately conservative): `p_raw = 0.5 * p_baseline + 0.5 * p_model`. If the model output is invalid, retain the baseline as a clearly labeled baseline-only forecast or defer when the baseline is unavailable; log the decision. If a valid new revision does not exist, mark the previous published forecast stale rather than silently treating it as current. Model-only, baseline-only and aggregate forecasts are evaluated independently.

For P2+, add independent methods (e.g., statistical model, multiple model/provider outputs, market prior) and estimate ensemble weights on temporally earlier resolved questions using proper scoring rules with regularization. Enforce weights summing to one, version all aggregation policies, and report correlated errors. Multiple prompts to one model are not independent sources of information.

Bayesian updating can be used when a likelihood ratio is justified: `logit(p_new) = logit(p_prior) + log(LR)`. Do not invent likelihood ratios from prose or repeatedly add the same evidence. Prefer recomputing from an anchored prior and the full eligible dossier, preserving revision deltas separately. Any learned calibration (e.g., logistic or isotonic) must be fit on earlier outcomes only; ship identity calibration until enough data supports a change. Probabilities 0 and 1 are reserved for logically certain outcomes; if clipping is used for numerical stability, version and disclose it.

### 6.5 Update policy and forecast lifecycle

```mermaid
stateDiagram-v2
    [*] --> Draft
    Draft --> UnderReview: Submit
    UnderReview --> Draft: Request changes
    UnderReview --> Active: Approve contract
    Active --> Active: Append valid forecast revision
    Active --> Closed: Deadline or known outcome
    Active --> Superseded: Material contract change
    Closed --> PendingResolution: Authority data due
    PendingResolution --> Resolved: Verified YES or NO
    PendingResolution --> Void: Predeclared invalidation rule
    Resolved --> [*]
    Void --> [*]
    Superseded --> [*]
```

Daily scheduled review; event-triggered refresh for directly linked high-impact new evidence with a minimum cooldown; manual rerun on demand. Reassess when new evidence enters the dossier, a key series revises, or a scheduled forecast cadence becomes due. Avoid moving forecasts merely to appear responsive. Persist unchanged forecasts as attempts if needed for coverage reporting, not as meaningful changes. Record old and new probabilities, delta in percentage points, evidence added/removed, model version and reason for change. Display alerts for meaningful moves (initial default 10 percentage points, configurable) or important counterevidence, with alert deduplication.

## 7. Systems thinking and causal hypothesis graph (P2)

### 7.1 Graph semantics

The graph is a versioned representation of hypotheses, not a proven causal model. Node types: observation, event, variable, actor, institution, trend, forecast question, mechanism, scenario, thesis. Edge types: `associated_with`, `precedes`, `hypothesized_influence`, `constrains`, `enables`, `responds_to`, `supports`, `contradicts`, `depends_on`. Typed edges carry direction, polarity, lag range, unit/context, mechanism description, evidence IDs, assumptions, confounders, alternatives, confidence label, validity dates, review status and owner.

Association never automatically becomes causation. A causal edge requires a proposed mechanism, evidence and human review. Where credible identification exists, store method (experiment, quasi-experiment, natural experiment or other design), population, effect estimate, uncertainty and applicability. Do not multiply qualitative edge confidence scores to generate scenario probabilities. Observational causal claims remain hypotheses unless justified.

Example: increased machine-to-machine commerce may stimulate demand for delegated payment controls, while regulatory uncertainty and implementation costs may suppress adoption. Competing explanations must coexist.

```mermaid
flowchart LR
    A[Autonomous commercial activity] -->|Hypothesized positive| B[Delegated payment demand]
    B -->|Positive| C[Investment in payment infrastructure]
    C -->|May lower| D[Integration friction]
    D -->|Higher friction suppresses| A
    E[Regulatory uncertainty] -->|May raise| D
    F[Existing payment rails improve] -->|May substitute for| C
    C --> G[Potential control and audit needs]
```

The first cycle is reinforcing only if its signed relationships hold: more activity increases investment, investment lowers friction, and lower friction supports activity. This is illustrative, not empirically established. Maintain bounded graph traversal with hop limit, cycle detection, source diversity and explicit treatment of competing mechanisms. Use time-unrolled dependencies if a formal causal DAG is later required; feedback cycles cannot appear in a same-time DAG.

### 7.2 Cross-impact analysis

For each driver pair, record a signed conditional effect (positive, negative, mixed, unknown), plausible lag and strength range where evidence permits. Identify common causes, mutually exclusive mechanisms, conditional dependencies and feedback loops. Start with qualitative cross-impact matrices backed by graph edges. Do not equate a subjective influence score with an estimated causal coefficient.

## 8. Behavioral modeling (P2–P3)

### 8.1 Actor profiles

Model aggregate or institutional actors with heterogeneous incentives and constraints. Avoid individual psychological surveillance or demographic inference. Initial actor classes:

| Actor | Candidate objectives | Constraints and observable behavior |
|---|---|---|
| Central bank | Inflation, employment, stability | Mandate, policy lags, communications, observed reaction functions |
| Commercial bank | Profitability, funding resilience, growth | Capital/liquidity constraints, credit risk, cost of funds, regulation |
| Institutional investor | Risk-adjusted returns, mandate fulfillment | Liquidity, investment policy, benchmark, concentration limits |
| Government/regulator | Public objectives, stability, enforcement | Statutory authority, budget, political and legal processes |
| Technology provider | Growth, margins, adoption | Capital, development capacity, distribution and competition |
| Consumer/firm segment | Utility, convenience, cost, trust | Income, budget, switching cost and information access |

Every actor model specifies objective function or qualitative priorities; feasible actions; information set; decision cadence; resources and state variables; interaction rules; exogenous constraints; observable proxies; parameter sources; known limitations; and testable behavioral hypotheses. Separate an institution's official stated objectives from inferred behavior. Allow multiple actor profiles per class and competing rules.

### 8.2 Behavioral policy interfaces

```python
class ActorPolicy(Protocol):
    def feasible_actions(self, state: ActorState, context: WorldState) -> list[Action]: ...
    def choose_action(self, state: ActorState, context: WorldState,
                      rng: RandomGenerator) -> Action: ...
```

Conceptual contract; define concrete typed classes in implementation. Models can use threshold rules, discrete-choice models, bounded rationality, estimated reaction functions, optimization under constraints or explicit scenario assumptions. For example a firm may adopt new payment infrastructure when expected net benefit exceeds a switching threshold; heterogeneity in thresholds generates a distribution of uptake.

A stochastic choice model may use `P(adopt) = logistic(beta_0 + beta_1 * expected_savings - beta_2 * switching_cost - beta_3 * regulatory_uncertainty)`. Standardize or otherwise document units and calibrate coefficients on defensible historical observations. If coefficients are assumed, label the result exploratory. Handle capacity limits and interactions explicitly; a high predicted propensity is not the same as a completed adoption.

LLMs may propose plausible mechanisms, extract candidate priorities from documented policy and critique behavioral assumptions. They must not be the authoritative simulator, execute arbitrary code or fabricate empirically calibrated parameters. If used for qualitative role-based exploration, label outputs as narrative possibilities; do not combine them with statistical simulations as if measured frequencies.

### 8.3 First simulation: institutional adoption of programmable financial infrastructure

Suggested P3 experiment, subject to data availability; the system is not restricted to this topic. Model heterogeneous institutions choosing between an incumbent rail, programmable infrastructure and deferring adoption. State includes current integration status, transaction volume, available budget, perceived regulatory risk, expected savings, counterparty adoption and operational capacity. Providers invest in integration improvements; regulators impose exogenous policy states or explicit reaction rules. Use quarterly time steps as an initial assumption. Model adoption reversal, delays, capacity constraints and network effects.

Inputs: initial population distribution, cost and savings parameters, policy path, network sensitivity, provider capacity, horizon and random seed. Outputs: adoption share by segment, transition timing, unmet demand for controls, spending estimates only when cost data is defensible, sensitivity and scenario-dependent distributions.

If adequate historical adoption data is unavailable, use scenario ranges and report that the model is **exploratory, not validated**. Validate aggregate stylized facts and out-of-sample trajectories when data becomes available; do not claim actor-level prediction.

### 8.4 Simulation execution

```mermaid
flowchart TD
    Inputs[Scenario assumptions and initial state] --> Validate[Validate units constraints and parameter ranges]
    Validate --> Init[Initialize actors and seeded random streams]
    Init --> Observe[Each actor observes allowed information]
    Observe --> Decide[Select feasible actions]
    Decide --> Settle[Apply interactions and constraints]
    Settle --> Update[Update aggregate state and metrics]
    Update --> Done{Horizon reached?}
    Done -->|No| Observe
    Done -->|Yes| Runs[Collect outcomes across seeds and parameter draws]
    Runs --> Sens[Sensitivity and robustness analysis]
    Sens --> Report[Conditional distributions and limitations]
```

Use a documented scheduling scheme (synchronous or asynchronous) and test sensitivity to ordering. Prefer deterministic state transitions conditional on seed and inputs, enforce conservation and feasibility invariants, persist code version, parameter version, seeds and output hashes. Separate stochastic run-to-run variability from parameter uncertainty. Monte Carlo sample counts should be increased until key quantiles stabilize to a predeclared tolerance; initial exploratory default 200 runs, bounded by compute budget. Quantiles are conditional on the model and assumptions, not real-world calibrated forecast intervals.

## 9. Scenario planning and opportunity discovery (P2–P3)

### 9.1 Scenario design

A scenario is a coherent conditional narrative and, where appropriate, an executable parameter set. It is not assigned a probability simply because it was generated. Use horizons appropriate to the decision: short (weeks/months) for forecast questions, medium (1–3 years) for institutional changes, and long (3–10 years) for structural foresight. These are configurable research conventions, not universal definitions.

For each theme:

1. Define the focal decision and time horizon.
2. Identify drivers, predetermined elements, critical uncertainties and disputed mechanisms.
3. Choose two or more sufficiently independent uncertainties for scenario construction; avoid forced 2x2 matrices where drivers are strongly dependent.
4. Generate three to four distinct plausible futures, including a status-quo/reference case and adverse or disconfirming cases.
5. Record assumptions, actor responses, causal pathways, possible consequences and evidence against each scenario.
6. Where an executable model exists, run comparable conditional experiments and sensitivity analysis.
7. Derive observable leading indicators and resolvable forecast questions for signposts.
8. Stress-test proposed decisions across scenarios and identify robust actions, optionality, and conditions under which a thesis should be abandoned.

Store a scenario version independently from the latest evidence. Scenario assumptions may include mutually inconsistent worlds, but each individual scenario must be internally coherent. Do not report a set of scenario weights summing to one unless the scenario set is explicitly mutually exclusive, exhaustive and the probability methodology is documented. Prefer unweighted scenario comparisons in the MVP expansion.

### 9.2 Opportunity and risk thesis contract

```yaml
thesis_id: example-001
title: Delegated financial controls for autonomous economic activity
status: exploratory
horizon: 3_to_5_years
mechanism: >-
  If autonomous commerce expands and existing controls cannot adequately
  support delegated transactions, some institutions may require new controls.
actors_affected: [commercial_banks, enterprise_treasury, payment_providers]
value_hypothesis: Reduced operational risk or integration burden
assumptions:
  - Material autonomous transaction activity emerges
  - Existing products do not solve the relevant control problem adequately
supporting_evidence_ids: []
contradicting_evidence_ids: []
linked_question_ids: []
linked_scenario_ids: []
leading_indicators:
  - Documented institutional deployments
  - Evidence of recurring authorization and audit failures
falsifiers:
  - Existing payment platforms meet the need without material incremental demand
  - Autonomous transaction adoption remains immaterial
next_validation_action: Interview operators and examine documented workflow failures
review_cadence: monthly
```

Illustrative hypothesis, not a finding or a recommendation to build the product. For a real thesis, empty evidence and question lists must be visible as gaps. Require a specific affected actor, mechanism, counterfactual/status quo, evidence, alternatives, measurable signposts, falsification conditions, unknowns and a low-cost next research step. Separate industry attractiveness from the operator's ability to execute. Do not estimate TAM, expected return, pricing, probability of venture success or investment upside without defensible inputs.

The system should search for opportunities across all configured domains and generate counter-theses as actively as supporting theses. Prior project names and preferences must not be injected into general discovery prompts by default; user-defined focus is an explicit filter. Allow a user to link a discovery to a venture only after discovery, to reduce confirmation bias.

### 9.3 Ranking and decision support

Use transparent dimensions, not a fabricated composite probability: evidence maturity, magnitude of potential impact, urgency, uncertainty, existence of leading indicators, and cost of the next validation action. For initial ranking, use configurable ordinal labels (low/medium/high/unknown) and display the evidence for each dimension. A priority queue can be sorted by user choice; do not claim a single optimum. Record decision logs separately from forecasts and score decision quality separately when outcomes are observable.

## 10. Persistent data model

### 10.1 Entity relationships

```mermaid
erDiagram
    SOURCE ||--o{ EVIDENCE : publishes
    SOURCE ||--o{ SERIES : supplies
    SERIES ||--o{ OBSERVATION : versions
    EVIDENCE ||--o{ CLAIM : contains
    SIGNAL ||--o{ SIGNAL_EVIDENCE : cites
    EVIDENCE ||--o{ SIGNAL_EVIDENCE : supports
    QUESTION ||--o{ QUESTION_VERSION : defines
    QUESTION_VERSION ||--o{ FORECAST_REVISION : receives
    QUESTION_VERSION ||--o| RESOLUTION : resolves
    FORECAST_REVISION ||--o{ DOSSIER_ITEM : freezes
    EVIDENCE ||--o{ DOSSIER_ITEM : references
    OBSERVATION ||--o{ DOSSIER_ITEM : references
    FORECAST_REVISION ||--o{ CANDIDATE_FORECAST : aggregates
    FORECAST_REVISION ||--o{ SCORE : evaluated_by
    MODEL_VERSION ||--o{ CANDIDATE_FORECAST : produces
    GRAPH_NODE ||--o{ GRAPH_EDGE : originates
    GRAPH_NODE ||--o{ GRAPH_EDGE : terminates
    SCENARIO ||--o{ SCENARIO_VERSION : versions
    SCENARIO_VERSION ||--o{ SIMULATION_RUN : explores
    ACTOR_MODEL ||--o{ SIMULATION_ACTOR : parameterizes
    SIMULATION_RUN ||--o{ SIMULATION_ACTOR : includes
    THESIS ||--o{ THESIS_VERSION : revises
    JOB_RUN ||--o{ FORECAST_REVISION : creates
```

Logical ER diagram; several additional join and audit tables are listed below. A dossier item references exactly one evidence version or observation version (exclusive-or enforced via check constraint), not both. A graph edge has separate `from_node_id` and `to_node_id`. Historical resolutions may be corrected by an audited correction workflow; implement current canonical resolution as a projection over append-only resolution events.

### 10.2 Core tables and invariants

Use UUID primary keys, `timestamptz`, PostgreSQL foreign keys and explicit migrations. Use JSONB for versioned structured model inputs/outputs, not to avoid constraints on core identities, probabilities or dates.

| Table | Essential fields beyond ID | Invariants / indexes |
|---|---|---|
| `sources` | key, publisher, policy, cadence, trust tier, enabled | Unique key; source policy required |
| `source_cursors` | source_id, cursor, last_success_at | One per stream; advance only after commit (compare-and-set, last write of the sync's transaction, S05) |
| `evidence` | source_id, upstream_id, content_hash, lineage_id, timestamps, URI, license, type, status | Unique source/version; indexes availability, ingestion and lineage |
| `quarantined_items` | source_id, reference, reason, detail, raw content hash, quarantined_at | Append-only; one row per distinct refusal (S05, [ADR-0007](adr/0007-central-ingestion.md)) |
| `claims` | evidence_id, claim_text, kind, polarity, subject, extraction_version | Evidence FK; observation/report/inference type required |
| `series` | source_id, upstream_key, frequency, unit, geography, transform policy | Unique source/key |
| `observations` | series_id, period_start/end, value, unit, available_at, vintage_at, ingested_at, status | Version-aware unique key; no overwrite; missing values distinct from zero |
| `signals` | detector_version, domain, kind, measured_value, threshold, as_of, state, rationale | Idempotency key by detector/window/entity |
| `signal_evidence` | signal_id, evidence_id | Unique pair; series-input links stored in a parallel observation join table |
| `questions` | canonical_key, domain, owner, created_at | Unique canonical key; duplicate detection |
| `question_versions` | question_id, version, contract, open_at, close_at, status, resolution_authority | Unique question/version; freeze contract on approval |
| `forecast_revisions` | question_version_id, as_of, published_at, prior, aggregate_probability, policy_version, previous_revision_id, dossier_hash, mode | Probabilities in [0,1]; immutable; unique idempotency key; prior version same question |
| `dossier_items` | revision_id, evidence_id XOR observation_id, rank, role, retrieval_version | Exactly one referenced input; temporal eligibility |
| `candidate_forecasts` | revision_id, model_version_id, probability, rationale, output_hash, validation_status | Range check; reject invalid outputs from aggregate |
| `resolutions` / `resolution_events` | question_version_id, outcome, authority evidence, resolved_at, adjudicator, correction reason | YES/NO/VOID; immutable event log; current resolution projection |
| `scores` | revision_id, resolution_event_id, metric_version, metric, value, evaluation_cohort | Unique evaluation key; recalculate after audited corrections |
| `model_versions` | model family, provider/model identifier, prompt hash, code version, parameters | Immutable registry; include known training cutoff if available |
| `graph_nodes` | kind, key, label, metadata | Unique typed key |
| `graph_edges` | from_node_id, to_node_id, type, polarity, lag, evidence links, review status, version | No unsupported causal upgrade; versioned assertions |
| `actor_models` | class, policy_version, parameters, data provenance, limits | Versioned; parameter units and validation state required |
| `scenarios`, `scenario_versions` | theme, assumptions, horizon, signposts, graph references, state | Frozen scenario versions |
| `simulation_runs` | scenario_version_id, code version, config hash, seed, result URI, status | Reproducible configuration; resource limits |
| `simulation_actors` | simulation_run_id, actor_model_id, segment, parameter snapshot | Versioned actor model references |
| `theses`, `thesis_versions` | title, mechanism, evidence, falsifiers, next action, review date, status | Immutable thesis versions; no unsupported promotion |
| `research_links` | typed source/target IDs, relation, evidence | Implement concrete join tables or validated typed references |
| `job_runs` | type, payload hash, status, lease expiry, attempts, idempotency key, error, started/ended | Unique key; bounded retries; indexes status and lease |
| `audit_events` | actor, action, object, before/after version IDs, time | Append-only, access-controlled |
| `briefs` | cutoff, generated_at, source job, sections, status | Unique daily edition/version; frozen references |

As implemented from S03 ([ADR-0005](adr/0005-versioned-append-only-records.md); tables and constraints in [DATA-MODEL.md](DATA-MODEL.md)): observation and evidence versions are numbered per item, and the version-aware unique key is (series and period, or source and upstream ID) plus `version`. Content hashes are stored but are not unique, so a withdrawn item can be republished unchanged. `observations`, `evidence` and `audit_events` are append-only, enforced by a statement-level trigger that refuses `UPDATE`, `DELETE` and `TRUNCATE`. A missing observation value is `status = 'missing'` with a null value. An observation period is a pair of calendar dates, distinct from its release instants. `evidence.lineage_id` arrives with S08, which decides how lineage relates to immutable evidence rows (PO decision [Q-17](OPEN-QUESTIONS.md#q-17--defer-evidencelineage_id-from-s03-to-s08)).

Forecast probability and timestamp fields are typed columns. Questions and forecasts never reference mutable document text alone; use versioned IDs. Record unsuccessful model calls and ingestion gaps in separate attempt/job records so coverage and failures are measurable. Use a transaction for revision, dossier and candidates; publish only after commit. Retain evidence metadata after permitted content expires; mark citation content unavailable instead of reconstructing it.

### 10.3 Point-in-time observation query

Implemented from S04 ([ADR-0006](adr/0006-point-in-time-observation-retrieval.md)); the rules are in [DATA-MODEL.md](DATA-MODEL.md#point-in-time-rules-since-s04). The live query for one series:

```sql
SELECT * FROM (
    SELECT DISTINCT ON (period_start, period_end) *
    FROM observations
    WHERE series_id = :series_id
      AND available_at IS NOT NULL
      AND available_at <= :cutoff
      AND ingested_at <= :cutoff
    ORDER BY period_start, period_end, available_at DESC,
             vintage_at DESC NULLS LAST, ingested_at DESC, version DESC
) AS latest
WHERE status <> 'withdrawn'
ORDER BY period_start, period_end;
```

The inner query selects the latest eligible version of each period **before** the status filter, so a withdrawal (tombstone) suppresses older versions, and a later `missing` version hides an older value rather than falling back to it. Withdrawn periods are left out; missing periods are returned with no value. The final tie-breaker is `version`, which is unique per period, so the choice is deterministic.

Historical replay is a separate code path with its own eligibility clause: `available_at <= :cutoff AND (ingested_at <= :cutoff OR availability_confidence = 'verified')`. Its results are tagged `historical_replay`, and a live-tagged result can't hold a version that only replay admits. Regression tests cover revisions, withdrawals, date-only releases, time-zone and daylight-saving boundaries and missing values (A02, A24 and the observation halves of A03 and A04). A differential property test checks the SQL against the reference rules in the `evidence` module.

## 11. API contracts

REST JSON, versioned under `/api/v1`. OpenAPI generated from typed models. Authentication required for all research endpoints except minimal health checks. UTC ISO 8601 timestamps; cursor pagination for collections; explicit `as_of` and `mode` on research endpoints; machine-readable errors. Expensive operations return HTTP 202 and a job ID; client polls rather than blocking. Mutation endpoints accept an idempotency key; conflicting payload reuse returns 409.

| Method | Endpoint | Purpose | Phase |
|---|---|---|---|
| GET | `/health/live`, `/health/ready` (unversioned, at the root) | Process and dependency readiness | P0 |
| GET | `/sources`, `/sources/{id}/status` | Coverage and freshness | P0 |
| POST | `/ingestion/jobs` | Operator-triggered source sync | P0 |
| GET | `/jobs/{id}` | Status, attempts and error | P0 |
| GET | `/evidence`, `/evidence/{id}` | Search, filters, provenance | P0 |
| GET | `/series/{id}/observations` | As-of series and vintages | P0 |
| GET | `/signals`, `/signals/{id}` | Detected changes and rationale | P1 |
| POST | `/questions` | Draft contract | P1 |
| POST | `/questions/{id}/versions` | Create revised draft | P1 |
| POST | `/question-versions/{id}/approve` | Freeze approved contract | P1 |
| GET | `/questions/{id}` | Contract, status and history | P1 |
| POST | `/question-versions/{id}/forecast-jobs` | Run eligible forecast | P1 |
| GET | `/question-versions/{id}/forecasts` | Immutable revisions | P1 |
| GET | `/forecasts/{id}/dossier` | Exact evidence and model inputs | P1 |
| POST | `/question-versions/{id}/resolutions` | Propose/confirm audited outcome | P1 |
| GET | `/evaluation` | Calibration, scores, cohorts, coverage | P1 |
| GET | `/briefs/latest`, `/briefs/{id}` | Daily intelligence edition | P1 |
| GET | `/themes/{id}/graph` | Bounded causal hypothesis graph | P2 |
| POST | `/graph/edges` | Propose reviewed relationship | P2 |
| POST | `/scenarios` | Draft scenario | P2 |
| POST | `/scenario-versions/{id}/simulation-jobs` | Run bounded experiment | P3 |
| GET | `/simulation-runs/{id}` | Results and reproducibility data | P3 |
| GET/POST | `/theses` | List or propose opportunity/risk theses | P2 |

Example mutation:

```http
POST /api/v1/question-versions/qv_001/forecast-jobs
Idempotency-Key: qv_001-2026-12-02-daily
Content-Type: application/json

{
  "as_of": "2026-12-02T12:00:00Z",
  "mode": "live",
  "policy_version": "forecast-policy-v1"
}
```

```json
{
  "job_id": "job_001",
  "status": "queued",
  "question_version_id": "qv_001"
}
```

Health checks are the one exception to `/api/v1`: `GET /health/live` and `GET /health/ready` sit at the root, unauthenticated, and return only a status and dependency names, never versions, hosts or error causes, with `Cache-Control: no-store`. Live answers 200 `{"status": "live"}` whenever the process serves HTTP. Ready answers 200 `{"status": "ready", "dependencies": {"database": "available"}}`, or 503 with `"not_ready"` and each unavailable dependency marked `"unavailable"`. The database probe opens a fresh connection with a 2-second connect timeout.

IDs are illustrative placeholders; production uses UUIDs. Live `as_of` must not be in the future, after question closure, or before the approved version exists. Do not allow a past live forecast to be presented as a contemporaneous prediction: delayed computations are timestamped with actual publication and scored only at eligible subsequent checkpoints. Replay is separately labeled. Errors include `INVALID_CONTRACT`, `QUESTION_CLOSED`, `INSUFFICIENT_EVIDENCE`, `SOURCE_RESTRICTED`, `BUDGET_EXCEEDED` and `REPLAY_NOT_ALLOWED`.

## 12. Orchestration and operating cadence

### 12.1 Daily workflow

```mermaid
flowchart TD
    Start[Scheduled daily run] --> Lock[Acquire run lock and record start]
    Lock --> Sync[Sync permitted sources]
    Sync --> QC[Validate and report coverage]
    QC --> Cutoff[Freeze final evidence cutoff]
    Cutoff --> Detect[Detect signals using eligible data]
    Detect --> Due[Select due approved questions]
    Due --> Forecast[Run bounded forecast jobs]
    Forecast --> Resolve[Review due resolution candidates]
    Resolve --> Evaluate[Score verified outcomes]
    Evaluate --> Brief[Publish brief with coverage and staleness]
    Brief --> Finish[Release lock and emit run metrics]
    Sync -.->|Source failure| Degrade[Record degraded coverage]
    Degrade --> QC
    Forecast -.->|Model failure| Retain[Retain valid prior or defer]
    Retain --> Resolve
```

Recommended schedule, configurable in `America/New_York`: sync early morning, run forecasts and publish brief after ingestion; perform later targeted updates only on material new evidence or manual request. Persist actual UTC execution times and explicit time zone. Daily pipelines choose the forecast cutoff after relevant ingestion completes, then freeze it for all forecasts in that batch; the initial run lock records run start and a preliminary boundary, not the final forecasting cutoff. Scheduled releases that arrive after cutoff enter the next eligible run. Use separate fetch windows and bounded retries rather than assuming every source is current.

| Job | Cadence | Failure behavior |
|---|---|---|
| `sync_source` | Per source cadence | Exponential backoff + jitter; preserve cursor on failure |
| `normalize_evidence` | After sync | Quarantine invalid items; continue valid items |
| `detect_signals` | Daily or on series update | Flag unavailable detector inputs |
| `suggest_questions` | Weekly / manual | Draft only, no automatic activation |
| `forecast_question` | Daily if due; event/manual if permitted | Bounded retries; last valid forecast labeled stale |
| `propose_resolution` | Daily after due date | Pending until authority verified; operator review |
| `evaluate_resolved` | On approved resolution | Idempotent recomputation per score version |
| `build_daily_brief` | Daily | Publish partial brief with explicit missing sections |
| `review_themes` | Weekly (P2) | Store new scenario/thesis suggestions as drafts |
| `simulation_run` | Manual / scheduled experiment (P3) | Timeout; retain config and failure reason |

Implement at-least-once delivery with idempotent writes. Workers claim jobs using a transaction and lease (e.g., PostgreSQL `FOR UPDATE SKIP LOCKED`); renew leases for long jobs; reclaim expired leases; cap attempts; preserve dead-letter status and allow audited manual replay. Use monotonic duration for elapsed time and wall-clock UTC for audit. Jobs must be interruptible between bounded external calls. Separate provider rate limits and per-run/global spend controls. Reserve spend atomically before a model call and reconcile actual usage after response; ambiguous billing remains conservatively charged until reconciled.

## 13. Forecast evaluation and scientific validation

### 13.1 Proper scoring rules

For binary outcome `y` in {0,1} and probability `p`:

- Brier score: `BS = mean((p_i - y_i)^2)`; lower is better. A 0.7 forecast of an event that occurs contributes 0.09.
- Log loss (secondary): `LL = -mean(y_i*ln(p_i) + (1-y_i)*ln(1-p_i))`; version any numerical clipping and report exact-zero/one failures separately.
- Brier skill score against a matched baseline: `BSS = 1 - BS_model / BS_baseline`; positive indicates improvement; undefined if baseline Brier score is zero.
- Calibration: compare mean predicted probability with observed frequency in fixed probability bins; show count and binomial uncertainty (e.g., Wilson intervals), not just a curve.
- Resolution/discrimination: report separation of probabilities for realized positive and negative outcomes; AUC optional, not a substitute for proper scoring.

Report baseline and model scores on the same questions, information cutoffs and lead-time checkpoints. Freeze baseline version before outcome. Never use the latest retrospectively available forecast as though it were published at an earlier time.

### 13.2 Evaluation cohorts

Primary cohort: live, prospectively registered questions. For each question, score the latest eligible published forecast at predeclared checkpoints (e.g., opening, 30 days before close and 7 days before close, where applicable). Include opening plus one configured common horizon as separate reports. One question contributes at most one score per checkpoint/metric; don't overweight frequently updated questions. Where forecast times do not meet a checkpoint, show coverage and exclude both model and baseline from the matched score; report exclusion and fallback rates. Forecasts published after outcomes were known are ineligible. Void questions have documented reasons, remain visible in coverage, and are excluded from binary scoring.

Show results by horizon, domain, question type, model version, baseline type, evidence availability and calendar cohort. Preserve question families so multiple closely related questions cannot artificially inflate apparent sample size. Use paired differences and block/cluster bootstrap intervals where sufficient independent groups exist. For small samples, show uncertainty and refrain from declaring superiority. Analyze stale forecasts and abstentions explicitly; selective coverage must not masquerade as skill.

Historical replay is a secondary engineering/debugging cohort with point-in-time inputs and explicit model-training leakage risk. External benchmark evaluation (e.g., ForecastBench under its rules) is P4; avoid mixing benchmark questions with training or model selection samples.

### 13.3 Learning and promotion policy

- Register new prompt, model, baseline, detector and calibration versions before evaluation.
- Run new forecasting variants in shadow mode on the same evidence dossiers as the current version.
- Evaluate on a forward holdout or rolling temporal split; never tune on the reported test set.
- MVP starts with identity calibration and fixed aggregation; no automatic learning from a handful of resolutions.
- Suggested minimum before considering a learned calibrator: at least 100 resolved questions in the eligible training set and adequate positives/negatives and independent question families. This is a provisional floor, not evidence of statistical adequacy.
- Promotion requires a predeclared improvement criterion (initially a positive paired Brier improvement on a forward holdout with no unacceptable deterioration in coverage or calibration), documented uncertainty, reproducibility checks and manual approval. No claim of meaningful skill based only on a positive point estimate.
- Maintain model rollback capability and preserve historical forecasts under original versions.

### 13.4 Signal and scenario evaluation

Signal detection: review candidate relevance, duplicates, false alerts, time-to-detection versus a predefined reference milestone, and missed signals drawn from an independent review sample. Avoid judging a signal only after an interesting outcome is known.

Causal hypotheses: audit evidence quality, confounding, mechanism plausibility and falsifiable implications. Track confirmed, contradicted, unresolved and retired hypotheses without presenting review labels as causal proof.

Scenario exercises: assess distinctness, internal coherence, coverage of important uncertainties, usefulness of signposts and decision robustness. Forecast individual signposts using the scoring engine; do not compute a Brier score for an unweighted narrative scenario.

Behavioral simulation: verify code against rules and invariants, calibrate parameters using separate historical periods or documented studies, compare out-of-sample aggregate behavior with observations, run sensitivity and model-structure alternatives, and document failures. A well-fitting historical trajectory is necessary in some cases but never sufficient evidence of predictive validity.

## 14. Research dashboard and information architecture

The UI is designed around research decisions, not a wall of charts. Default to a brief, then let the operator drill into evidence and methodology.

```mermaid
flowchart TD
    Home[Today: daily intelligence brief] --> Change[What changed and why]
    Home --> Forecasts[Forecast register]
    Home --> Themes[Themes and drivers]
    Home --> Thesis[Opportunity and risk register]
    Home --> Eval[Forecast performance]
    Home --> Health[Data and job health]
    Forecasts --> Detail[Question detail and probability history]
    Detail --> Dossier[Evidence dossier and counterevidence]
    Detail --> Method[Baseline and model versions]
    Themes --> Graph[Causal hypothesis graph]
    Themes --> Scenario[Scenario comparison]
    Scenario --> Sim[Simulation results and sensitivities]
    Thesis --> Validate[Signposts and validation actions]
```

| Screen | Required content | Phase |
|---|---|---|
| Today | Coverage and cutoff; 3–5 important changes; biggest forecast revisions; new counterevidence; research priorities | P1 |
| Sources | Last success, expected cadence, stale status, retention restrictions, failed jobs | P0 |
| Evidence | Search, source and dates, version history, extracted claim type, lineage, original link | P0 |
| Signals | Reason, baseline window, chart, raw inputs, state and dismissal reason | P1 |
| Forecast register | Question, probability, last published date, direction of change, baseline, close date and status | P1 |
| Forecast detail | Contract, probability chart, evidence for/against, update rationale, model disagreement, baseline, cutoff | P1 |
| Resolution queue | Due questions, proposed authority evidence, approve/void/correct | P1 |
| Evaluation | Cohort selector, Brier vs baseline, reliability diagram, sample counts, coverage, exclusions | P1 |
| Theme workspace | Drivers, dependencies, alternative mechanisms, signposts, review status | P2 |
| Scenario comparison | Assumptions, impacts, actor responses, divergent paths and robust actions | P2 |
| Simulation detail | Conditional distributions, assumptions, seeds, sensitivity, model validation level | P3 |
| Thesis register | Mechanism, affected actors, evidence, falsifiers, next validation action and review date | P2 |

All displayed probabilities must be labeled as forecasts, baseline estimates or simulation frequencies. A stale data or model warning must not be hidden below the fold. Never show unlabeled illustrative data as production evidence. Use plain-language explanation of probability changes, preserve full version history, and provide CSV/JSON/Markdown exports for permitted data. No automatic external publication.

### 14.1 Daily brief output contract

```markdown
# Daily intelligence brief — {date}
As of: {UTC cutoff}; generated: {UTC timestamp}
Coverage: {fresh sources}/{enabled sources}; {stale forecast count} stale

## Changes that matter
- Observation or signal, why it matters, evidence links, limitations

## Forecast revisions
- Question, previous probability, new probability, delta, driver and counterevidence

## Emerging themes and alternative explanations
- Candidate mechanism, supporting and contradictory evidence, next signpost

## Research actions
- One or more low-cost validation actions; no implied execution

## Data gaps and model failures
- Sources missing, deferred questions and known uncertainty
```

P1 themes may be simple tags and research notes; full graph-driven synthesis is P2. Generate the brief from persisted structured records. An LLM may compress the records into prose but cannot introduce unsourced empirical claims or overwrite numerical values. Provide deterministic template fallback when the model is unavailable.

## 15. Security, privacy, reliability and cost

| Requirement | Initial implementation and acceptance target |
|---|---|
| Access control | Single operator, authenticated session, no public research API; least-privilege service credentials |
| Transport/storage | TLS for hosted services; encrypted storage and backups; private database network |
| Secrets | Environment injection from secrets manager or local ignored `.env`; no keys in source, logs, prompts or frontend |
| Prompt injection | Untrusted source content isolated from system instructions; schema validation, tool allowlists, no arbitrary shell/network actions from model output |
| SSRF / fetching | Source allowlist, block private/link-local destinations, verify redirects and DNS resolution, request size/time limits. As built from S05 ([ADR-0008](adr/0008-hardened-http-fetching.md)): HTTPS on port 443 only, exact per-source host allowlist, every resolved address must be public, the connection is pinned to the checked address (DNS rebinding) with TLS verified for the host name, each redirect re-checked, caller headers dropped off the first host, no decompression, a hard total time limit and a body limit, and per-source request spacing |
| Licensing | Source-specific retention/export permissions enforced; no raw restricted LSEG data sent to a model provider unless expressly permitted |
| Privacy | No personal financial credentials, customer data or individual behavioral profiles; minimize provider-bound content |
| Audit | Log changes, approvals, resolutions, model versions, job IDs and cutoff; redact tokens and secrets |
| Data durability | Daily encrypted database backups, object versioning where permitted, monthly restore test; initial RPO 24h and RTO 4h targets |
| Availability | Initial target 95% of scheduled daily brief attempts publish by configured deadline; report degraded status separately from successful full coverage |
| Latency | Typical paginated research reads under 1 second p95 on MVP-scale dataset (load-test target, not guarantee); generation asynchronous |
| Spend | Configurable daily/monthly cap; initial planning ceiling $3/day and $75/month for model calls, not a price estimate; hard preflight cutoff and bounded tokens |
| Infrastructure cost | Start local; set AWS budget alerts before hosting; obtain actual regional/provider estimates before deployment |

Provider outages should degrade to deterministic baseline/brief functions when inputs are valid. Database outage stops writes safely and exposes failure rather than pretending a forecast ran. Define alert severity, source staleness thresholds, job retry budget, model-call timeout and storage retention in configuration. Include a global kill switch for network/model jobs. All operator actions remain private until manually exported.

## 16. Repository and implementation conventions

Layout and toolchain as decided in [ADR-0002](adr/0002-repository-layout-and-toolchain.md). Directories marked *(Sxx)* are created by that build step.

```text
strategic-foresight/
  README.md  CLAUDE.md  ENGINEERING-PRINCIPLES.md
  docs/
    strategic-foresight-system-spec.md
    BUILD-PLAN.md  OPEN-QUESTIONS.md  DATA-MODEL.md  TESTING-STRATEGY.md  GLOSSARY.md
    adr/
    model-cards/                 # (S14+)
    runbooks/                    # (S05+) adding-a-source.md
    api/                         # Generated OpenAPI schema (S07)
  src/foresight_engine/          # Single Python package; subpackages are module boundaries
    core/                        # Domain types, config, ports, clocks
    evidence/                    # Validation, provenance, ingestion, retrieval; adapters/ = HTTP client, snapshot store, source adapters
    signals/                     # Deterministic detector implementations
    forecasting/                 # Questions, baselines, model gateway port, revisions; adapters/ = LLM providers
    evaluation/                  # Resolution and scoring
    reporting/                   # Daily brief and exports
    persistence/                 # ORM, repositories, database migrations
    foresight/                   # Graph and scenario logic (P2)
    simulation/                  # Actor policies and experiments (P3)
    entrypoints/
      api/                       # FastAPI routers and dependency wiring
      worker/                    # Scheduler and job runner
      cli/                       # Commands behind make targets
  apps/web/                      # Next.js research dashboard
  domain_packs/                  # (S06+) each pack's sources.toml (format: runbooks/adding-a-source.md)
    macro_us/
    financial_infrastructure/
    emerging_technology/
  tests/
    unit/
    integration/                 # (S03)
    acceptance/                  # (S04+)
    replay/                      # (S04+)
    fixtures/
    tooling/                     # Proves the quality gates reject violations
  tools/                         # Dev tooling, e.g. custom import-linter contracts (not shipped)
  infra/terraform/               # Add only when hosting is required
  compose.yaml                   # Local PostgreSQL (make dev)
  pyproject.toml  uv.lock  .python-version  Makefile  .env.example  .pre-commit-config.yaml
  .github/workflows/
```

Toolchain: Python 3.13 managed by uv (lockfile `uv.lock`); ruff for formatting and linting with a cyclomatic-complexity limit of 10; strict mypy; pytest with hypothesis; import-linter contracts for the dependency direction; gitleaks secret scanning in pre-commit and CI; GitHub Actions running `make check`. Node 24 LTS (pinned per project through pnpm), pnpm and Next.js for the web app, with ESLint, strict TypeScript and Vitest gates in `make check`; FastAPI on uvicorn; PostgreSQL 17.

Use a single Python package; directories are module boundaries, not individually published packages. Dependency direction ([ADR-0001](adr/0001-modular-monolith.md), enforced by import-linter): core contracts → no infrastructure dependencies; domain services → core interfaces; persistence and adapters implement those interfaces; entrypoints compose the system. Inject a clock, RNG, ID generator, repositories and external clients for deterministic tests; ruff bans, by name, direct use of the system clock, monotonic timers, unseeded randomness (including `numpy.random`) and clock-based UUIDs outside their port implementations, and bans standard-library network, process and database modules outside adapters. Every subpackage must be placed in the import-layer order; core and domain modules may import only allow-listed external packages; infrastructure libraries live in adapters, persistence and entrypoints. Use strict typing on domain boundaries, Pydantic for validation, migration checks, linting, formatting and CI. Avoid premature frameworks for agents; a bounded typed function pipeline is adequate.

Minimum commands to implement:

```bash
make setup         # install the locked toolchain and pre-commit hooks
make check         # every quality gate: format, lint, import contracts, types, tests (CI runs this)
make dev           # start local database, API, worker and web
make migrate       # apply migrations
make seed-demo     # seed clearly marked synthetic fixtures only
make test          # deterministic unit and integration tests
make ingest        # enqueue configured source sync
make daily         # execute daily pipeline against configured sources
make evaluate      # score eligible verified resolutions
```

`setup`, `check`, `test`, `dev` and `migrate` exist (plus `dev-down`, which stops the local database, and the `web-*` gates that `check` runs); `dev` applies migrations once the database is healthy, and `migrate` runs `foresight-migrate upgrade head` against the configured database. Each remaining command is added by its build step (see `docs/BUILD-PLAN.md` and the Commands table in `CLAUDE.md`). CI should run unit tests without network or paid calls; integration tests against an ephemeral PostgreSQL instance (a testcontainers container from the same pinned image as `compose.yaml`, [ADR-0004](adr/0004-integration-tests-on-real-postgres.md)); replay fixtures with frozen evidence; optional explicitly enabled provider smoke tests. Pin dependencies and retain a lockfile. Never commit source data with restricted rights or live secrets.

## 17. Implementation backlog and release gates

### P0 — Foundation

| ID | Deliverable | Acceptance criteria |
|---|---|---|
| FND-01 | Workspace and local environment | Clean clone starts API, worker, database and web from documented commands; health checks pass. |
| FND-02 | Schema and versioned evidence storage | Migrations apply to empty DB; source/evidence/series/observation versions, job ledger and audit events enforced. |
| FND-03 | FRED/ALFRED adapter | Configured series sync successfully; revised observations are retained and point-in-time queries return correct versions. |
| FND-04 | Official release adapter | At least one permitted official feed ingested with publication/availability metadata, source links and deduplication. |
| FND-05 | Durable scheduler/worker | Retry, lease expiry, crash recovery and duplicate job tests pass; cursor is not advanced on failed commit. |
| FND-06 | Evidence UI and status | Operator can inspect sources, time-series vintages, evidence versions and freshness. |

**Gate:** run at least three consecutive daily syncs with expected source coverage; demonstrate duplicate fetches do not duplicate records, and forced source/DB failures do not corrupt committed records. Synthetic fixture tests prove temporal correctness.

### P1 — Forecasting MVP

| ID | Deliverable | Acceptance criteria |
|---|---|---|
| FC-01 | Detector registry | Two numeric detectors and one curated qualitative signal workflow; inputs and thresholds reproducible. |
| FC-02 | Question registry | Draft, approval, frozen resolution contract, close and void states; ambiguous questions rejected by review. |
| FC-03 | Retrieval and baseline engine | Frozen point-in-time dossier and reproducible baseline; missing/reference-class gaps explicitly reported. |
| FC-04 | Model gateway | One provider, validated output, budget control, critic, citation verification and fake client for tests. |
| FC-05 | Forecast revisions | Immutable append, idempotency, stale/fallback behavior, previous/delta display and model provenance. |
| FC-06 | Resolution and evaluation | Human-reviewed authority evidence; binary scores, matched baselines, calibration bins and coverage. |
| FC-07 | Dashboard and daily brief | Daily brief and forecast detail pages; deterministic fallback; report sources and stale data. |
| FC-08 | Forward evaluation launch | Register at least ten approved live questions with multiple lead times and baseline types; begin prospective scoring. |
| FC-09 | Operational readiness | Budget cap, secret scanning, backup/restore test, model outage test, security review and runbook. |

**Gate:** all critical acceptance tests pass; demonstrate a complete question-to-resolution workflow with synthetic fixtures and publish a real prospective forecast set. A real forecasting skill claim is **not** a release gate: outcomes may take months. Continue collection without claiming outperformance.

### P2 — Causal and strategic foresight

Implement typed graph edges and review; theme workspace; qualitative actor profiles; alternative scenarios and signposts; opportunity/risk thesis register. Require one end-to-end theme example where opposing hypotheses coexist, the scenario assumptions are distinguishable from evidence, and at least three observable signposts become approved forecast questions. Do not add graph infrastructure unless measured query needs justify it.

### P3 — Behavioral simulation

Implement one bounded actor model, documented model card, reproducible experiments, sensitivity analysis, scenario comparison and validation report. Gate: reproducible seeds, feasible actions, conservation/constraint invariants, explicit parameter provenance, and an exploratory or validated designation based on actual evidence. If calibration data is inadequate, deliver an exploratory tool rather than a predictive model.

### P4 — Expansion

Extend domain packs, add legally permitted sources, improve calibration and ensembles, evaluate on external benchmarks, add research export/API integrations. Determine commercial viability separately based on observed usage and forecasting quality; no automatic expansion into execution or banking functionality.

## 18. Acceptance test matrix

| Test | Expected result |
|---|---|
| A01 — Duplicate ingest | Same upstream version and hash produces one evidence version; retry returns existing identity. |
| A02 — Economic revision | Original observation remains; live/as-of query before revised availability cannot return revision. |
| A03 — Future information | Post-cutoff publication, unavailable timestamp and resolution result cannot enter forecast dossier. |
| A04 — Historical replay | Later-ingested archival version allowed only with verified availability and replay tag; excluded from live scores. |
| A05 — Source lineage | Syndicated reports link to one underlying lineage; no inflated independent corroboration. |
| A06 — Question integrity | Approved resolution contract cannot be overwritten; material changes create successor version. |
| A07 — Probability and citation validation | Out-of-range probability, nonexistent evidence ID, ineligible evidence and unsupported claims rejected or reviewed; no invalid aggregation. |
| A08 — Model failure | Bounded retries; baseline-only or stale prior explicitly labeled; no fabricated fresh forecast. |
| A09 — Job idempotency | Crash after commit and retry do not create duplicate revision, brief or score. |
| A10 — Resolution | YES, NO, VOID and correction paths auditable; only eligible scores computed. |
| A11 — Scoring math | Fixture with p=0.7, y=1 yields Brier 0.09; baseline 0.5 yields 0.25; matched BSS 0.64. |
| A12 — Evaluation cutoff | Forecast published after checkpoint or known outcome excluded; matched baseline also excluded and coverage reported. |
| A13 — Calibration | Empty bins show no estimate; small bins show counts and uncertainty; no automatic skill claim. |
| A14 — Prompt injection | Embedded instruction in source cannot alter contract, call unauthorized tool, reveal secret or change model configuration. |
| A15 — Budget | Concurrent workers cannot exceed reserved configured spend cap; rejected calls recorded. |
| A16 — Restricted source | Disallowed content retention/export/provider transmission blocked and audited. |
| A17 — Brief consistency | All probabilities and deltas equal committed records; missing sources visibly flagged. |
| A18 — Restore | Restore backup to clean environment and verify representative records, migrations and object metadata. |
| A19 — Competing causal paths (P2) | Contradictory edges persist; causal inference cannot be silently promoted from association. |
| A20 — Simulation reproducibility (P3) | Same code, configuration, seed and environment produce same results within documented numeric tolerance. |
| A21 — Simulation constraints (P3) | Adoption shares bounded, budgets nonnegative where required, capacity constraints enforced. |
| A22 — Scenario labeling (P2/P3) | Conditional quantiles and narrative assumptions never displayed as calibrated event probabilities. |
| A23 — Thesis falsification (P2) | Disconfirming evidence and failed signposts remain visible; thesis promotion requires review. |
| A24 — Withdrawal and date precision | Latest eligible tombstone suppresses obsolete observation; date-only releases cannot leak intraday. |

## 19. Decision log, risks and unresolved questions

| Decision / risk | Current position | Revisit when |
|---|---|---|
| Personal tool vs commercial product | Private research first; commercial path optional | Repeatable value, validated demand and data rights |
| General engine vs initial domain | Generic contracts, scoped macro/finance/technology data | Initial domain packs demonstrate portability |
| Forecast vs scenario | Separate semantics and evaluation | Never collapse without a defensible probability model |
| LLM provider | One adapter-backed provider initially; no provider locked in | Benchmark, latency, cost and privacy comparison |
| Data access | Public official sources first; LSEG optional | Entitlements and allowed data handling confirmed |
| Historical validation | Point-in-time replay for engineering; prospective scores for skill | A contamination-resistant evaluation design is available |
| Uncalibrated probabilities | Fixed conservative ensemble; transparent evaluation | Sufficient independent prospective outcomes |
| Behavioral parameter availability | Exploratory first simulation if needed | Empirical data and credible calibration design |
| Source bias and attention cycles | Lineage-aware evidence, contradictory evidence and explicit gaps | Independent source coverage improves |
| Feedback loops and causality | Hypothesis graph with signed/lagged edges; no automatic causal inference | Credible research designs or calibrated dynamic models |
| Compute and cloud budget | Local-first; proposed ceilings adjustable | Real usage and cost measured |
| Forecast horizons and cadence | Suggested defaults; short horizons prioritized initially | Operator's research rhythm and outcomes justify changes |

**Questions requiring operator decisions before production:** preferred LLM provider and monthly spend ceiling; deployment location; exact source list and licenses; resolution reviewer; desired daily delivery time; initial series and theme shortlist. None blocks local implementation with fixtures and public data. No production connections, model credentials, pricing verification, real forecasting experiments or deployments were performed in preparing this specification.

## 20. First implementation handoff

Start with FND-01 through FND-03 only. Build and test the smallest vertical slice: one public macroeconomic series through adapter, durable persistence, point-in-time retrieval API and simple UI. Then add an official release feed, job orchestration and the evidence browser. Do not build the LLM layer before the evidence layer is temporally correct.

The first meaningful demonstration is a single approved binary macro question with a transparent baseline, a frozen evidence dossier, one model-backed revision, a visible probability history, and a resolution/scoring path. Use synthetic resolutions for acceptance tests and real future questions for actual evaluation. Once that loop works reliably, increase coverage and introduce causal hypotheses and behavioral models.

Definition of done for any ticket: implementation, deterministic tests, migration where needed, documented assumptions and limitations, updated runbook or API schema, and evidence of passing acceptance tests. Do not mark a forecast model validated simply because its code runs.

## 21. Methodological and technical references

These references inform the design; they do not validate the proposed implementation or imply endorsement. Source links were checked during specification research where noted. Library versions, access terms and source-specific limits still need confirmation at implementation time.

1. OECD, [Strategic Foresight](https://www.oecd.org/en/about/programmes/strategic-foresight.html) — horizon scanning, scenario planning and strategic foresight methods.
2. Philip E. Tetlock and Dan Gardner, *Superforecasting: The Art and Science of Prediction* (2015) — reference classes, probabilistic judgment and disciplined updating.
3. Donella H. Meadows, *Thinking in Systems: A Primer* (2008) — stocks, flows, feedback, delays and system boundaries.
4. Peter Schwartz, *The Art of the Long View* (1991) — scenario planning and strategic decision-making under uncertainty.
5. ForecastBench, [Tournament leaderboard and scoring](https://forecastbench.org/tournament/) — example of systematic prospective AI forecasting evaluation; human/model comparisons require matching question sets and dates.
6. Halawi et al., [Approaching Human-Level Forecasting with Language Models](https://proceedings.nips.cc/paper_files/paper/2024/hash/5a5acfd0876c940d81619c1dc60e7748-Abstract-Conference.html), NeurIPS 2024 — retrieval-grounded model forecasting and aggregation as research precedent, not evidence that this design will achieve human-level skill.
7. Federal Reserve Bank of St. Louis, [FRED/ALFRED real-time periods](https://fred.stlouisfed.org/docs/api/fred/realtime_period.html), [series observations](https://fred.stlouisfed.org/docs/api/fred/series_observations.html), and [vintage dates](https://fred.stlouisfed.org/docs/api/fred/series_vintagedates.html) — point-in-time macroeconomic observations.
8. GDELT Project, [Data documentation](https://gdeltproject.org/data.html) — event/news discovery and coverage-aware signal generation.
9. Mesa, [stable documentation](https://mesa.readthedocs.io/stable/index.html) — optional framework for agent-based simulations.

---

**North star:** Build a system that makes its beliefs legible, confronts those beliefs with reality, and uses that feedback to become a more useful instrument for anticipating structural change. The system should make uncertainty more actionable, not make it disappear.
