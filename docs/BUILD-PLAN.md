# Build Plan — Foresight Engine

**Scope of this plan:** First release = **P0 Foundation + P1 Forecasting MVP**, as defined in
[the system spec §3 and §17](strategic-foresight-system-spec.md#3-scope-and-milestones).
P2–P4 are only outlined here. They get a detailed plan once the PO has passed the P1 gate.

**How to use this plan**

- Build the steps in order. Each step is a small vertical slice that can be reviewed on its own.
  Don't start a step until the steps it depends on are `Done`.
- Before starting a step, check [OPEN-QUESTIONS.md](OPEN-QUESTIONS.md) for any PO decision that blocks
  it. If one is still open, **ask the PO**. Don't assume an answer.
- Every step must meet the [Definition of Done](#definition-of-done-applies-to-every-step).
- When a step finishes, update the [progress table](#progress) and add an entry to the
  [completion log](#completion-log).
- If you need to change a step's scope, ask the PO first. Then record the change here.

Status values: `Not started` · `In progress` · `In review` (code review running or fixes pending) ·
`Done` · `Blocked (Q-xx)`.

---

## Progress

| Step | Title | Spec IDs | Status |
|---|---|---|---|
| S00 | Repository bootstrap and quality gates | FND-01 (part) | Done |
| S01 | Core contracts: time, clock, IDs, config, errors, logging | FND-01 (part) | Done |
| S02 | Local runtime skeleton (DB, API health, worker, web) | FND-01 | Done |
| S03 | Schema foundation and integration-test harness | FND-02 | Done |
| S04 | Point-in-time observation retrieval | FND-02, FND-03 (part) | Done |
| S05 | Ingestion framework (adapter contract, central ingestion, quarantine, snapshots) | FND-02, FND-03 (part) | Done |
| S06 | FRED/ALFRED adapter and `macro_us` series pack | FND-03 | Not started |
| S07 | Vertical slice: auth, series API, minimal series UI | FND-03, FND-06 (part) | Not started |
| S08 | Official release feed adapter and source lineage | FND-04 | Not started |
| S09 | Durable job system and scheduler | FND-05 | Not started |
| S10 | P0 research API and evidence/source UI | FND-06 | Not started |
| S11 | P0 gate: demo seed, failure drills, runbooks | P0 gate | Not started |
| S12 | Signal detection and curated qualitative signals | FC-01 | Not started |
| S13 | Question registry and lifecycle | FC-02 | Not started |
| S14 | Evidence retrieval, frozen dossiers, baseline engine | FC-03 | Not started |
| S15 | Model gateway, budget ledger, model registry | FC-04 (part) | Not started |
| S16 | Forecast worker, critic and citation validation | FC-04 | Not started |
| S17 | Forecast revisions, aggregation, forecast job | FC-05 | Not started |
| S18 | Resolution workflow | FC-06 (part) | Not started |
| S19 | Scoring, cohorts and calibration | FC-06 | Not started |
| S20 | Daily pipeline and daily brief | FC-07 (part) | Not started |
| S21 | P1 dashboard | FC-07 | Not started |
| S22 | Operational readiness | FC-09 | Not started |
| S23 | Forward evaluation launch and P1 gate | FC-08, P1 gate | Not started |

### Step dependencies

```mermaid
flowchart LR
    subgraph P0[P0 Foundation]
        S00[S00 Bootstrap] --> S01[S01 Core contracts] --> S02[S02 Runtime skeleton] --> S03[S03 Schema]
        S03 --> S04[S04 Point-in-time retrieval]
        S03 --> S05[S05 Ingestion framework]
        S04 & S05 --> S06[S06 FRED/ALFRED]
        S06 --> S07[S07 Vertical slice + auth]
        S05 --> S08[S08 Official feed + lineage]
        S05 --> S09[S09 Jobs + scheduler]
        S07 & S08 & S09 --> S10[S10 P0 API + evidence UI]
        S10 --> S11[S11 P0 gate]
    end
    subgraph P1[P1 Forecasting MVP]
        S12[S12 Signals]
        S13[S13 Question registry]
        S14[S14 Dossiers + baselines]
        S15[S15 Model gateway + budget]
        S16[S16 Forecast worker + critic]
        S17[S17 Revisions + aggregation]
        S18[S18 Resolution]
        S19[S19 Scoring + calibration]
        S20[S20 Daily pipeline + brief]
        S21[S21 Dashboard]
        S22[S22 Ops readiness]
        S23[S23 Forward evaluation + P1 gate]
    end
    S11 -.->|P0 sign-off| P1
    S09 & S10 --> S12
    S10 --> S13
    S04 & S13 --> S14
    S01 & S03 --> S15
    S14 & S15 --> S16
    S16 & S09 --> S17
    S13 --> S18
    S17 & S18 --> S19
    S12 & S17 & S19 --> S20
    S20 --> S21
    S20 --> S22
    S21 & S22 --> S23
```

P1 steps don't start until the PO has signed off P0 at S11. Within P1, S15 can be built in parallel
with S12–S14.

---

## Definition of Done (applies to every step)

This combines the spec's ticket definition of done (§20), [ENGINEERING-PRINCIPLES.md](../ENGINEERING-PRINCIPLES.md)
and the project rules in [CLAUDE.md](../CLAUDE.md).

1. **Scope:** Everything listed under *Scope* is built, and nothing listed under *Out of scope*.
   Scope changes need PO approval.
2. **Tests first where practical.** Unit tests are deterministic: no network, no paid calls, and the
   clock and RNG are injected. Persistence code has integration tests against real PostgreSQL. Every
   acceptance test listed for the step (A01–A24, see [TESTING-STRATEGY.md](TESTING-STRATEGY.md)) is
   automated and passing.
3. **Quality gates are green.** `make check` passes: format, lint (including complexity ≤ 10), strict
   type check, import-layer contracts and all tests. For web code it also passes typecheck, lint and
   unit tests.
4. **Migrations:** Migrations apply cleanly to an empty database, and the model and migration drift
   check is empty.
5. **Code review:** Run `/code-review` on the step's changes. Fix every valid finding and add a
   regression test for each bug fixed. Re-run the gates. Record any finding you dismiss, with the
   reason, in the completion log. Steps marked **Security review: yes** also run `/security-review`,
   and its valid findings are fixed the same way.
6. **Engineering-principles checklist:** Answer the Code Review Checklist in ENGINEERING-PRINCIPLES.md
   for the step's changes. Fix any violation or justify it.
7. **Docs in lockstep:** Update every doc listed under the step's *Docs*, plus anything the
   [lockstep table in CLAUDE.md](../CLAUDE.md#documentation-lockstep) requires. That includes:
   - the spec sections affected by the step (Q-15);
   - the progress table and completion log in this file.
8. **Assumptions and limitations** are written down in the module docstring, the ADR, the model card
   or the runbook, whichever fits.
9. **No silent assumptions.** Any decision that belongs to the PO was asked and is recorded in
   OPEN-QUESTIONS.md.
10. **Handoff:** The work is left uncommitted. The PO gets a step report with a suggested commit
    message. The PO commits, pushes and merges (Q-03).

---

## Phase P0 — Foundation

### S00 — Repository bootstrap and quality gates

- **Goal:** Set up a reproducible workspace with the quality gates in place before any domain code exists.
- **Depends on:** none. **PO inputs:** Q-01, Q-02, Q-03 and Q-15 are all answered. The repository
  already exists on GitHub.
- **Scope:**
  - Repository hygiene:
    - `.gitignore`, which must ignore `.env`, snapshot dirs, `node_modules` and caches
    - `.editorconfig`
  - Python workspace:
    - `pyproject.toml`, with a `uv` lockfile and `.python-version`
    - Layout per [ADR-0002](adr/0002-repository-layout-and-toolchain.md)
  - Python quality tools:
    - `ruff` for format and lint, with mccabe `max-complexity = 10`
    - `mypy --strict` (the pydantic plugin moved to S01, the step that adds pydantic)
    - `pytest`, with `hypothesis` available
    - `import-linter` contracts that encode the dependency direction in [ADR-0001](adr/0001-modular-monolith.md)
  - `Makefile` with these targets: `check`, `fmt`, `lint`, `typecheck`, `test`, `test-unit` and
    `test-integration`. The other spec targets are added in the steps that implement them.
  - Pre-commit hooks for ruff, mypy and `gitleaks` secret scanning.
  - `.env.example`, holding placeholders only.
  - GitHub Actions CI workflow running `make check`.
- **Out of scope:** Any domain code, Docker services and the web app.
- **Acceptance:**
  - `make check` passes on a clean clone.
  - A deliberately bad import (core → persistence) fails `import-linter`.
  - A function with complexity > 10 fails lint.
  - A fake secret fails the pre-commit scan.
- **Docs:** README (prerequisites and setup), CLAUDE.md (commands section), and the **spec §16**
  repository layout and toolchain, rewritten to match ADR-0002 (Q-15).
- **Security review:** no.

### S01 — Core contracts: time, clock, IDs, config, errors, logging

- **Goal:** Build the dependency-free domain foundation that every other module builds on (spec §16:
  "core contracts → no infrastructure dependencies").
- **Depends on:** S00.
- **Scope:** `core` module:
  - `Clock` port with system and fixed or fake implementations, plus a monotonic timer port. The
    system implementations are the only modules with a ruff `TID251` per-file-ignore.
  - `RandomSource` port, seeded.
  - UUID generation behind a port.
  - UTC-only datetime value type, which rejects naive datetimes.
  - `TimePrecision` and `AvailabilityConfidence` enums.
  - Conversion of date-only release times to conservative end-of-day in a named timezone (spec §5.3).
  - Typed settings via `pydantic-settings`, including the global kill switch (spec §15).
  - Domain error taxonomy that maps to spec §11 error codes.
  - Structured JSON logging that redacts secrets.
  - Add `pydantic` and `pydantic-settings` as runtime dependencies, and enable the mypy pydantic
    plugin. This was moved here from S00, because mypy can't load the plugin before pydantic is
    installed.
- **Out of scope:** Persistence and HTTP.
- **Acceptance:**
  - Unit tests cover timezone boundaries, including DST transitions in `America/New_York`.
  - Date-only → end-of-day conversion is tested.
  - Naive datetimes are rejected.
  - Settings validation is tested.
  - Secrets are redacted in log output.
- **Docs:** GLOSSARY (time terms if refined), `.env.example`, README config section.
- **Security review:** no.

### S02 — Local runtime skeleton

- **Goal:** One command starts the database, API, worker and web app with passing health checks (FND-01).
- **Depends on:** S01. **PO inputs:** none blocking.
- **Scope:**
  - `compose.yaml` with PostgreSQL, using the version from ADR-0002.
  - FastAPI app factory with dependency wiring.
  - `GET /health/live` and `GET /health/ready`. Ready checks the DB connection.
  - Worker entrypoint stub that starts, logs and shuts down gracefully.
  - Next.js plus TypeScript (strict) skeleton under `apps/web`, with a placeholder page that calls the
    health endpoint.
  - `make dev`.
- **Out of scope:** Auth, schema and the job system.
- **Acceptance:**
  - On a clean clone, `make dev` brings up all four processes.
  - Both health checks pass.
  - `/health/ready` reports not-ready when the DB is stopped.
  - Web lint, typecheck and test run in `make check`.
- **Docs:** README (getting started), CLAUDE.md commands.
- **Security review:** no.

### S03 — Schema foundation and integration-test harness

- **Goal:** Versioned, append-only storage with database-enforced invariants (FND-02).
- **Depends on:** S02.
- **Scope:**
  - SQLAlchemy 2.x models and Alembic migrations for `sources`, `source_cursors`, `series`,
    `observations`, `evidence`, `job_runs` and `audit_events` (spec §10.2).
  - UUID primary keys and `timestamptz` everywhere.
  - Check constraints, plus unique keys for version identity.
  - Separate nullable `available_at`, `published_at`, `event_time`, `vintage_at` and `ingested_at`,
    with precision and confidence columns.
  - Missing values stored distinct from zero.
  - Repository ports defined in the domain modules and implemented in `persistence`.
  - Integration-test harness running against ephemeral PostgreSQL (ADR-0004).
  - An integration test that the S02 readiness probe (`PostgresConnectivityCheck`) reports a real
    database available, and reports wrong credentials as unavailable. S02 unit-tests the probe with
    an injected `connect` function.
  - `make migrate`.
- **Out of scope:** Claims, signals and question tables, which arrive with their steps.
- **Acceptance:**
  - Migrations apply to an empty DB.
  - The drift check is empty.
  - Integration tests prove that observation versions can't be overwritten, and that duplicate
    source/version identity is rejected.
  - Audit events are append-only: an update or delete is refused by a trigger or by privileges.
- **Docs:** [DATA-MODEL.md](DATA-MODEL.md) (implemented tables and invariants), ADR-0004 → Accepted.
- **Security review:** no.

### S04 — Point-in-time observation retrieval

- **Goal:** Make temporal correctness provable before any adapter or model exists (spec §5.3, §10.3, §20).
- **Depends on:** S03.
- **Scope:**
  - An as-of observation query that takes `cutoff` and `mode` (live or replay).
  - Live mode requires `available_at <= T AND ingested_at <= T`. Rows with a null `available_at` are
    excluded.
  - The query picks the latest eligible version **before** validity filtering, so tombstones suppress
    older versions.
  - Replay mode is a separate code path, and its results are tagged `historical_replay`. A version
    ingested after the cutoff needs verified availability; one ingested by the cutoff follows the
    live rule (PO decision [Q-18](OPEN-QUESTIONS.md#q-18--replay-eligibility-of-versions-ingested-before-the-cutoff)).
  - Synthetic fixtures for revisions, withdrawals, date-only releases and timezone boundaries.
- **Out of scope:** Text evidence retrieval and dossiers (S14).
- **Acceptance:**
  - A02 (economic revision) passes.
  - A24 (withdrawal and date precision) passes.
  - The observation half of A03 (future information) passes.
  - The observation half of A04 (replay isolation) passes.
- **Docs:** DATA-MODEL (PIT rules), TESTING-STRATEGY traceability.
- **Security review:** no.

### S05 — Ingestion framework

- **Goal:** One central, idempotent path from adapter output to stored, versioned records (spec §5.2, §5.4).
- **Depends on:** S03.
- **Scope:**
  - Adapter protocol: `discover(cursor, window)`, `fetch(item)`, `normalize(raw)` and `healthcheck()`.
    Adapters return typed envelopes and never write to tables.
  - Central ingestion service that:
    - validates envelopes;
    - computes the canonical content hash;
    - deduplicates on upstream id plus hash, giving an idempotent acknowledgement;
    - quarantines bad items with a reason;
    - versions corrections;
    - writes tombstones;
    - advances the cursor only after commit.
  - Source timestamp parsing that keeps the original text and precision. Local times are
    converted with `core.timestamps.as_utc`, so a time skipped by DST is rejected. An ambiguous
    fall-back time is quarantined unless the source says which offset it means; it is never
    resolved by Python's default `fold=0` (S01 follow-up).
  - Snapshot store port, with a local-disk implementation and content-addressed paths.
  - Source registry loaded from domain-pack config, enforcing each source's retention/license policy.
  - Hardened HTTP client:
    - source allowlist;
    - blocks private and link-local destinations;
    - verifies redirects and DNS;
    - size and time limits;
    - per-source rate limit.
- **Out of scope:** Any concrete adapter except a fake test adapter.
- **Acceptance:**
  - A01 (duplicate ingest) passes.
  - Retention-policy enforcement passes (the retention half of A16).
  - SSRF tests are blocked: private IP, redirect to a private IP, and DNS rebinding.
  - The cursor is unchanged when a commit fails.
- **Docs:** ADR for snapshot storage if a decision is made. DATA-MODEL. How to write a new adapter
  (section in `docs/runbooks/adding-a-source.md`).
- **Security review:** **yes** (SSRF, untrusted content).

### S06 — FRED/ALFRED adapter and `macro_us` series pack

- **Goal:** Ingest real public macro series with their full vintage history (FND-03).
- **Depends on:** S04, S05. **PO inputs:** Q-08 (FRED API key), Q-09 (initial series shortlist).
- **Scope:**
  - FRED/ALFRED adapter that uses real-time periods and vintage dates.
  - `domain_packs/macro_us` with the source allowlist entry and series definitions.
  - Recorded HTTP fixtures, so tests make no network calls.
  - An opt-in live smoke test.
  - `make ingest` (synchronous CLI until S09).
- **Out of scope:** Scheduling (S09).
- **Acceptance:**
  - The configured series sync.
  - A revised observation keeps its original version.
  - As-of queries return the correct vintage, against recorded fixtures.
  - Re-running the sync creates no duplicates.
- **Docs:** Domain-pack README, runbook `adding-a-source.md` (FRED example), README.
- **Security review:** no.
- **S05 follow-ups (wiring inside this step's agreed scope):**
  - Typed settings, in `.env.example`, for the snapshot directory and the fetch limits, and the
    `make ingest` composition: read the packs, `register_sources`, build each source's
    `HardenedHttpClient` from its definition, and run `IngestionService.sync`.
  - Registering the pack's series definitions in `series` (S05 registers sources only;
    observations for an unregistered series are quarantined as `unknown_series`).
  - Source policy history (PO decision [Q-20](OPEN-QUESTIONS.md#q-20--history-of-source-policy-changes),
    2026-12-02): an append-only `source_policy_versions` table written by `register_sources`,
    with the `source.registered`/`source.updated` audit events referencing the before and after
    policy versions. Built before the first real source is registered. Updates spec §10.2,
    DATA-MODEL and ADR-0007.

### S07 — Vertical slice: auth, series API, minimal series UI

- **Goal:** Finish the smallest end-to-end slice in spec §20: one series, from adapter through API to UI.
- **Depends on:** S06. **PO inputs:** Q-06 (auth approach).
- **Scope:**
  - Single-operator authentication per Q-06, applied to all `/api/v1` research endpoints. Health
    stays public.
  - `GET /api/v1/sources` and `GET /api/v1/series/{id}/observations?as_of=&mode=`.
  - Cursor pagination.
  - Machine-readable error envelope.
  - OpenAPI generated from the Pydantic models, with a generated TypeScript client in `apps/web`.
    Switch the S02 placeholder's readiness call (`apps/web/lib/api-readiness.ts`, a bare `fetch`
    that reads only the HTTP status) to the generated client.
  - Minimal web page that shows a series' observations and vintages as of a chosen date.
- **Out of scope:** Evidence browser and job endpoints (S10).
- **Acceptance:**
  - Unauthenticated requests are rejected.
  - The as-of API matches the PIT repository results.
  - The OpenAPI spec is committed, and a CI check fails if it drifts from the code.
  - The UI renders vintages.
- **Docs:** `docs/api/openapi.json` (generated), README, ADR for auth.
- **Security review:** **yes** (auth).

### S08 — Official release feed adapter and source lineage

- **Goal:** Ingest text evidence from at least one permitted official feed, with honest timestamps and
  lineage (FND-04).
- **Depends on:** S05. **PO inputs:** Q-10 (which official feed(s)).
- **Scope:**
  - Feed adapter (e.g., Federal Reserve press releases) that captures publication and availability
    metadata, the original timestamp text and the source link.
  - Retention per source policy.
  - Exact dedupe, then a near-duplicate and lineage clustering pass, so syndicated copies share one
    `lineage_id`.
  - Remote content is stored as untrusted data and never interpreted.
- **Out of scope:** LLM claim extraction (see Q-12).
- **Acceptance:**
  - Feed items ingest with correct metadata.
  - Duplicates are idempotent.
  - A05 (source lineage) passes on a syndication fixture.
- **Docs:** Domain-pack README, `adding-a-source.md`, DATA-MODEL (lineage).
- **Security review:** no (covered by S05) unless the adapter adds new fetch paths.

### S09 — Durable job system and scheduler

- **Goal:** At-least-once job execution with idempotent writes (FND-05, spec §12).
- **Depends on:** S05.
- **Scope:**
  - `job_runs` ledger.
  - Workers claim jobs with a transaction plus `FOR UPDATE SKIP LOCKED`.
  - Leases, which are renewed and reclaimed when they expire.
  - Bounded retries, using exponential backoff with jitter.
  - Dead-letter status, plus audited manual replay.
  - Idempotency keys.
  - Elapsed time measured with a monotonic clock.
  - One cron scheduler using `America/New_York` per config.
  - `sync_source` and `normalize_evidence` jobs.
  - The kill switch stops network jobs.
- **Out of scope:** The daily pipeline orchestration (S20).
- **Acceptance:**
  - The job half of A09 passes: a crash after commit followed by a retry creates no duplicate.
  - Lease expiry and recovery work.
  - A duplicate enqueue is rejected or merged.
  - The cursor is not advanced after a failed commit.
  - Concurrent workers never double-process a job.
- **Docs:** `docs/runbooks/jobs.md` (states, replay, dead letters), DATA-MODEL, ADR-0003 → Accepted.
- **Security review:** no.

### S10 — P0 research API and evidence/source UI

- **Goal:** The operator can inspect sources, vintages, evidence versions and freshness (FND-06).
- **Depends on:** S07, S08, S09.
- **Scope:**
  - API endpoints:
    - `GET /sources/{id}/status`
    - `POST /ingestion/jobs`, returning 202 plus a job id and taking an `Idempotency-Key`; reusing a key
      with a conflicting payload returns 409
    - `GET /jobs/{id}`
    - `GET /evidence` (PostgreSQL full-text search and filters)
    - `GET /evidence/{id}` (provenance and version history)
  - Web screens: **Sources** (last success, cadence, stale, retention, failed jobs) and **Evidence**
    (search, versions, lineage, original link).
- **Acceptance:**
  - API contract tests pass.
  - Idempotency 409 behaviour is tested.
  - The stale-source flag is driven by cadence config.
  - UI component tests pass.
- **Docs:** OpenAPI regenerated, README feature list.
- **Security review:** no.

### S11 — P0 gate

- **Goal:** Meet the P0 release gate in spec §17.
- **Depends on:** S10.
- **Scope:**
  - `make seed-demo`, which seeds clearly marked synthetic fixtures only.
  - Failure drills: a source outage and a DB failure during ingestion must not corrupt committed records.
  - Runbooks: `local-dev.md`, `daily-sync.md` and `incident-source-failure.md`.
  - Three consecutive daily syncs with the expected coverage, recorded as evidence.
- **Acceptance:**
  - All P0 gate conditions are demonstrated and recorded in the completion log.
  - The PO signs off on P0.
- **Docs:** Runbooks, README status, this plan.
- **Security review:** no.

---

## Phase P1 — Forecasting MVP

### S12 — Signal detection and curated qualitative signals

- **Goal:** Reproducible detectors on configured series, and an operator workflow for qualitative
  signals (FC-01, spec §5.5).
- **Depends on:** S09, S10.
- **Scope:**
  - `signals`, `signal_evidence` and `signal_observations` tables. The `claims` table is added for
    curated notes.
  - Detector registry with versioned parameters.
  - Robust z-score detector using median/MAD over prior observations only, with sparse and zero-MAD
    fallbacks.
  - Threshold-crossing or multi-window growth detector.
  - Persistence, cooldown and minimum-sample settings.
  - Signal states: candidate, confirmed and dismissed (with a reason).
  - Curated operator-note source.
  - `detect_signals` job.
  - `GET /signals` and `GET /signals/{id}`.
  - **Signals** screen.
- **Acceptance:**
  - Detector math is covered by unit and property tests.
  - The detectors never read future observations.
  - Each signal records its exact inputs, parameters and threshold.
  - A signal is idempotent per detector, window and entity.
- **Docs:** DATA-MODEL, GLOSSARY (anomaly/trend/break/weak signal/driver), domain-pack detector
  config docs, OpenAPI.
- **Security review:** no.

### S13 — Question registry and lifecycle

- **Goal:** Treat forecast questions as immutable, versioned contracts (FC-02, spec §6.1, §6.5).
- **Depends on:** S10.
- **Scope:**
  - `questions` and `question_versions` tables.
  - Binary-only contract schema.
  - Lifecycle state machine: Draft → UnderReview → Active → Closed → PendingResolution →
    Resolved/Void, plus Superseded.
  - The contract is frozen on approval. Material changes create a successor version.
  - Duplicate detection by canonical key.
  - Audit events.
  - Endpoints: `POST /questions`, `POST /questions/{id}/versions`,
    `POST /question-versions/{id}/approve` and `GET /questions/{id}`.
  - Review checklist (usefulness, observability, horizon, ambiguity, duplication, authority) captured
    on approval.
- **Acceptance:**
  - A06 (question integrity) passes.
  - Illegal state transitions are rejected.
  - Approval without the required contract fields is rejected (`INVALID_CONTRACT`).
- **Docs:** DATA-MODEL, GLOSSARY, OpenAPI, `docs/runbooks/question-review.md`.
- **Security review:** no.

### S14 — Evidence retrieval, frozen dossiers, baseline engine

- **Goal:** A reproducible, leakage-free input set and an outside-view prior for every forecast
  (FC-03, spec §5.3, §6.3).
- **Depends on:** S04, S13.
- **Scope:**
  - Point-in-time evidence retrieval using PostgreSQL FTS, filtered by eligibility at the cutoff.
  - Dossier builder that freezes evidence IDs and observation versions, along with the query, rank,
    cutoff and input hashes.
  - `dossier_items` with an XOR check constraint.
  - Baseline methods, versioned:
    - smoothed reference-class frequency, `(s+1)/(n+2)`;
    - persistence / no-change;
    - an explicitly labelled uninformative 0.5.
  - Reference-class metadata: inclusion rules, period, sample size and known biases.
  - Missing reference classes are reported, never fabricated.
- **Acceptance:**
  - Full A03 passes: post-cutoff, unknown-availability and resolution data cannot enter a dossier.
  - Full A04 passes.
  - The same inputs produce an identical dossier hash.
  - The baseline is reproducible from stored inputs.
- **Docs:** DATA-MODEL, `docs/model-cards/baselines.md`.
- **Security review:** no.

### S15 — Model gateway, budget ledger, model registry

- **Goal:** Provider-neutral, budget-bounded and injection-resistant access to an LLM (FC-04 part,
  spec §6.4, §12, §15).
- **Depends on:** S01, S03. **PO inputs:** Q-04 (LLM provider and model), Q-05 (spend caps).
- **Scope:**
  - `ModelGateway` port with a deterministic fake client (used by all tests) and one real provider
    adapter.
  - Requests and responses are schema-validated.
  - Untrusted content is isolated from system instructions, and the model has no tools.
  - `model_versions` registry covering provider, model id, prompt hash, code version, parameters and
    training cutoff.
  - Atomic spend reservation before each call, reconciled afterwards. Ambiguous billing stays charged.
  - Daily and monthly caps.
  - Timeouts and the kill switch.
  - Failed calls are recorded as attempts.
  - Restricted-source content is blocked from provider transmission.
- **Acceptance:**
  - A14 (prompt injection) passes against the fake client, plus a contract-level test.
  - A15 (budget) passes with concurrent workers.
  - The transmission half of A16 passes.
  - The provider smoke test is opt-in only.
- **Docs:** ADR (provider choice), `.env.example`, `docs/model-cards/forecast-model.md` (initial),
  README config.
- **Security review:** **yes** (secrets, prompt injection, data egress).

### S16 — Forecast worker, critic and citation validation

- **Goal:** Get a structured, evidence-grounded model forecast and validate it before anything is
  aggregated (FC-04, spec §6.4).
- **Depends on:** S14, S15.
- **Scope:**
  - Forecast worker that takes a frozen question and dossier and returns the spec §6.4 JSON schema.
  - Validator checks:
    - probability is in [0,1];
    - cited evidence exists, is eligible and is in the dossier;
    - counterevidence is present;
    - the forecast is relevant to the question.
  - Separate critic pass.
  - Rationale is stored as a concise summary only, with no hidden chain-of-thought requested.
  - `candidate_forecasts` with a validation status.
- **Acceptance:**
  - A07 (probability and citation validation) passes.
  - Invalid outputs never reach aggregation.
- **Docs:** Model card (prompt and version, known limitations), DATA-MODEL.
- **Security review:** no (covered by S15) unless prompts change trust boundaries.

### S17 — Forecast revisions, aggregation, forecast job

- **Goal:** Immutable, idempotent forecast history with honest fallbacks (FC-05, spec §6.4–6.5).
- **Depends on:** S16, S09.
- **Scope:**
  - `forecast_revisions` table.
  - Aggregation policy `forecast-policy-v1`: `0.5*baseline + 0.5*model`, versioned, with identity
    calibration.
  - Baseline-only fallback, clearly labelled. Defer when no baseline exists.
  - Stale marking.
  - Revision, dossier and candidates are written in one transaction, then published after commit.
  - Delta in percentage points, evidence added and removed, and the reason for the change.
  - Meaningful-move alert at a configurable 10 pp, with deduplication.
  - `forecast_question` job with a cooldown.
  - Endpoints: `POST /question-versions/{id}/forecast-jobs`, `GET /question-versions/{id}/forecasts`
    and `GET /forecasts/{id}/dossier`.
  - `as_of` validation: not in the future, not after close, not before approval.
- **Acceptance:**
  - A08 (model failure) passes.
  - The forecast half of A09 passes.
  - `QUESTION_CLOSED` and `REPLAY_NOT_ALLOWED` errors are tested.
  - Model-only, baseline-only and aggregate forecasts are stored so they can be evaluated separately.
- **Docs:** DATA-MODEL, OpenAPI, model card (aggregation policy), runbook `jobs.md`.
- **Security review:** no.

### S18 — Resolution workflow

- **Goal:** Auditable YES/NO/VOID outcomes with a correction path (FC-06 part, spec §10.1).
- **Depends on:** S13.
- **Scope:**
  - Append-only `resolution_events` table, with the current resolution as a projection.
  - Operations: propose, confirm, void with a reason, and audited correction.
  - `propose_resolution` job, run after the due date. It stays pending until the authority is
    verified by the operator.
  - `POST /question-versions/{id}/resolutions`.
  - **Resolution queue** screen.
- **Acceptance:**
  - The YES, NO, VOID and correction paths of A10 pass.
  - No resolution happens without operator confirmation.
- **Docs:** DATA-MODEL, `docs/runbooks/resolution.md`, OpenAPI.
- **Security review:** no.

### S19 — Scoring, cohorts and calibration

- **Goal:** Honest prospective evaluation (FC-06, spec §13).
- **Depends on:** S17, S18.
- **Scope:**
  - `scores` table, with versioned metrics:
    - Brier;
    - log loss, with versioned clipping and exact-0/1 failures reported;
    - BSS against a matched baseline, undefined when the baseline Brier score is 0.
  - Checkpoints (opening, −30d, −7d), with at most one score per question per checkpoint and metric.
  - Matched exclusions, with coverage and fallback rates.
  - Calibration bins with counts and Wilson intervals. Empty bins show no estimate.
  - Question families.
  - Replay cohort kept separate from live.
  - `evaluate_resolved` job, idempotent per score version.
  - `GET /evaluation` and `make evaluate`.
  - **Evaluation** screen.
- **Acceptance:**
  - A11 (scoring math: 0.09 / 0.25 / 0.64) passes.
  - A12 (evaluation cutoff) passes.
  - A13 (calibration) passes.
  - Rescoring after a correction is idempotent.
- **Docs:** `docs/model-cards/evaluation-metrics.md`, DATA-MODEL, OpenAPI.
- **Security review:** no.

### S20 — Daily pipeline and daily brief

- **Goal:** Produce a scheduled daily run and a brief built only from committed records (FC-07 part,
  spec §12.1, §14.1).
- **Depends on:** S12, S17, S19. **PO inputs:** Q-11 (daily delivery time).
- **Scope:**
  - Daily pipeline: run lock → sync → QC and coverage → freeze cutoff → detect → forecast due
    questions → resolution review → evaluate → brief.
  - Degraded-coverage paths.
  - `briefs` table, with frozen references and a unique edition per day.
  - Deterministic template brief, plus optional LLM compression. The compression must not change any
    number or add an unsourced claim, and a consistency check enforces this.
  - `GET /briefs/latest` and `GET /briefs/{id}`.
  - `make daily`.
- **Acceptance:**
  - A17 (brief consistency) passes.
  - The brief part of A09 passes.
  - A partial brief lists its missing sections when a source or the model fails.
- **Docs:** `docs/runbooks/daily-sync.md` → `daily-pipeline.md`, OpenAPI, README.
- **Security review:** no.

### S21 — P1 dashboard

- **Goal:** Deliver the research screens in spec §14 for P1.
- **Depends on:** S20.
- **Scope:**
  - **Today** screen: coverage and cutoff, important changes, biggest revisions, counterevidence,
    research actions.
  - **Forecast register**.
  - **Forecast detail** screen: contract, probability history, evidence for and against, baseline,
    model disagreement, cutoff.
  - Polish of the Signals, Resolution and Evaluation screens.
  - Every probability is labelled as a forecast, a baseline or a simulation.
  - Stale warnings sit above the fold.
  - CSV, JSON and Markdown export for permitted data.
- **Acceptance:**
  - Component tests check probability labelling and stale-warning placement.
  - An end-to-end smoke test (Playwright) runs over the seeded synthetic data.
- **Docs:** README (screens), screenshots optional.
- **Security review:** no.

### S22 — Operational readiness

- **Goal:** Meet FC-09 and spec §15.
- **Depends on:** S20.
- **Scope:**
  - Encrypted backup procedure and a restore drill (A18).
  - Secret scanning in CI, already present since S00 and verified here.
  - Model outage test.
  - Prometheus-compatible metrics and alerts for staleness, failed jobs and spend.
  - Full `/security-review` of the codebase.
  - Runbooks: `backup-restore.md`, `incident-model-outage.md`, `budget.md`.
- **Acceptance:**
  - A18 (restore) passes.
  - The outage drill degrades to the deterministic baseline and brief.
  - The security review's findings are fixed or accepted by the PO.
- **Docs:** Runbooks, README ops section.
- **Security review:** **yes** (whole system).

### S23 — Forward evaluation launch and P1 gate

- **Goal:** Start real prospective scoring (FC-08) and pass the P1 gate.
- **Depends on:** S21, S22. **PO inputs:** Q-13 (initial question set), Q-14 (resolution reviewer).
- **Scope:**
  - At least 10 PO-approved live questions with mixed lead times and baseline types.
  - A synthetic full question-to-resolution demo.
  - Gate evidence recorded.
- **Acceptance:**
  - The P1 gate in spec §17 is met.
  - No claim of forecasting skill is made.
  - The PO signs off.
- **Docs:** README status, this plan, completion log.
- **Security review:** no.

---

## P2–P4 outline (not yet planned in detail)

- **P2:** Typed causal hypothesis graph with review, theme workspace, qualitative actor profiles,
  scenarios with signposts, and the thesis register (A19, A22, A23).
- **P3:** One bounded actor-based simulation with a model card, reproducibility and sensitivity
  analysis (A20, A21, A22).
- **P4:** More domain packs and sources, ensembles and calibration, external benchmarks and exports.

Plan these with the PO after the P1 gate. Spec §17 says not to add graph infrastructure unless measured
query needs justify it.

---

## Completion log

Add one entry per completed step, newest first.

```text
### Sxx — <title> — YYYY-MM-DD
- Suggested commit message: <message> (the PO commits; add the sha here afterwards if useful)
- Spec sections updated: <none | §x.y …>
- Acceptance tests: <ids passing>
- Code review: <n findings; n fixed; dismissed: <id — reason>>
- Security review: <n/a | summary>
- Docs updated: <list>
- Assumptions / limitations / follow-ups: <list, with OPEN-QUESTIONS ids if any>
```

### S05 — Ingestion framework — 2026-12-02

- **Suggested commit message:** `feat(evidence): S05 ingestion framework — adapter contract, central ingestion, quarantine, snapshots, hardened HTTP client`
- **Spec sections updated:** §5.2 (adapter contract and source registry as built), §5.4 (the
  pipeline as built: one write transaction, deduplication rule, quarantine, snapshots,
  `ingested_at`), §10.2 (`source_cursors` compare-and-set; new `quarantined_items` row), §15
  (SSRF / fetching as built), §16 (layout: runbooks, domain-pack format, evidence modules).
- **Acceptance:** all criteria met; `make check` passes with 1139 Python tests and the web gates.
  - A01 (duplicate ingest) passes on PostgreSQL: a second sync, the same version twice in one
    sync, a retry after a failed commit, and a series value fetched twice each store one version
    and return the stored identity (`tests/acceptance/test_a01_duplicate_ingest.py`).
  - Retention half of A16 passes: `metadata_only` and `excerpts` sources keep no snapshot and
    each refusal is audited (`snapshot.retention_refused`); `full_content` keeps a verified
    snapshot; an adapter can't claim another licence (`test_a16_restricted_source.py`).
  - SSRF tests: a private IP, a redirect to a private IP, and DNS rebinding (second lookup
    private; mixed public and private answers) are all refused, and every hop connects only to
    the address checked for it (`tests/unit/evidence/adapters/test_http_client.py`). Also: cloud
    metadata, CGNAT, IPv4-mapped, 6to4, NAT64, IP-literal, userinfo, downgrade and non-443
    redirects.
  - The cursor is unchanged when a commit fails: proven against a commit PostgreSQL refuses
    (`test_sql_ingestion.py`) and on the in-memory store.
- **Code review, round 1 (`/code-review high`):** 7 findings; 6 fixed, 1 raised with the PO.
  1. A control character in `canonical_url` passed the envelope and then crashed the sync,
     stalling the stream on every retry. URLs now follow the record's rule, and any record
     refusal is quarantined (`_record` backstop).
  2. An observation value outside PostgreSQL `numeric`'s range did the same. Values are now
     bounded (exponent and digits ≤ 1000).
  3. Deduplicating against *any* stored version acknowledged a revert (A, B, A) as the old A,
     leaving B in force. Now the latest version with the same as-of times is compared.
  4. The truncation check misread 204/304 responses and chunked bodies.
  5. *Raised as Q-20, not fixed:* a policy change is audited without before/after state.
     Versioning source policy is a schema and scope decision.
  6. A source disabled, or re-registered, during a sync was still written under the old policy.
     The source is now re-read in the write transaction.
  7. A control-flag parameter in `_transport_error`.
- **Security review:** `/security-review` could not run (it needs an `origin/HEAD` ref this
  clone doesn't have, and setting one changes the PO's git config). The same brief was given to
  an independent review agent with the code only. It found no SSRF bypass, TLS gap, path
  traversal, SQL injection or secret leak. 6 findings; 5 fixed, 1 partly:
  1. Lone surrogates or NUL in an item reference or a cursor made PostgreSQL refuse the write
     and stalled the stream (confirmed on PostgreSQL). References and cursors now refuse them,
     and `reference_from` escapes untrusted ids.
  2. An over-long zone name raised `OSError` past validation.
  3. A malformed redirect `Location` or a non-ASCII-digit `Content-Length` raised `ValueError`
     instead of a fetch error.
  4. Deprecated or reserved IPv6 forms (IPv4-compatible, SIIT, site-local, reserved) were
     treated as public. Not reachable on this host, now refused.
  5. Snapshot parent directories were not owner-only.
  6. *Partly:* bidi and separator characters in identifiers are now refused (titles and URLs in
     round 2), and the quarantine docstring was corrected. *Dismissed:* per-sync memory is
     bounded only by the window; recorded under ADR-0007 "Revisit when".
- **Code review, round 2 (fixes only):** 10 findings; 9 fixed, 1 partly.
  1. `Content-Length` was parsed differently from `http.client` (`+100`, `Transfer-Encoding:
     identity`), so a truncated body could pass. Completeness now uses `http.client`'s own
     framing state.
  2. A 5000-digit `Content-Length` raised `ValueError`. Fixed by the same change.
  3. The source re-check didn't lock the row; a registry update could commit in between. It
     is now `SELECT … FOR SHARE`.
  4. `published_at` separated versions, although the as-of order ignores it, so a revert could
     still be lost. Versions are matched on `available_at` and `vintage_at` only.
  5. Bidi overrides and line separators were accepted in URLs and titles.
  6. Host-dependent zone names (`localtime`, `Factory`, `posixrules`) were accepted. One
     shared `iana_zone` check now refuses them.
  7. *Partly:* the record backstop could hide a bug in a value ingestion computes itself. Kept,
     because one bad item must not stall a stream; it now logs at error level with the source
     and reference.
  8. Cursors refused characters PostgreSQL can store. Now only NUL and lone surrogates.
  9. `reference_from` was not one-to-one. It now escapes the backslash and uses 8-digit escapes.
  10. The snapshot-store docstring overstated directory privacy for ancestors of the root.
- **Code review, round 3 (fixes only):** 7 findings; 6 fixed, 1 accepted.
  1. An id that became blank only after the length cut still failed discovery.
  2. The blank fallback collided with the escape of NUL; it is now `\blank`.
  3. An invalid `Content-Length` made the body read to EOF; it is now a failure.
  4. *Pre-existing:* TLS treated a close without `close_notify` as a clean end
     (`suppress_ragged_eofs=False`).
  5. The zone list depended on the host's zoneinfo; it now comes from the pinned `tzdata`
     package.
  6. The error log lacked structured context.
  7. *Accepted, documented:* the zone-name set is cached for the process. It is static package
     data, cached like `zoneinfo`'s own cache, not injected state.

  No fourth round: the round-3 fixes are small and local, and each has a regression test.
- **Engineering-principles checklist:**
  - *Single responsibility:* envelopes (`envelopes.py`), timestamp parsing (`source_time.py`),
    adapter contract (`adapter.py`), fetch port and errors (`fetching.py`), content hash,
    quarantine, cursors, snapshots, registry; ingestion split into `service` (pipeline),
    `writer` (one envelope), `versioning` (dedup), `provenance` (times) and `outcomes`. The
    HTTP client is split into policy, ports, resolver, transport, rate limit and client.
  - *Placement and coupling:* ports in the domain (`evidence`), implementations in
    `persistence` and `evidence.adapters`; the import contracts hold. Unit-of-work ports are
    segregated (`RegistryTransactions`, `IngestionTransactions`), and one SQL class satisfies
    both. Only `resolver.py` and `transport.py` may use sockets (TID251, pinned by a tooling
    test).
  - *Testability:* clock, monotonic clock, sleeper, IDs, resolver, transport, snapshot store
    and transactions are injected; an in-memory unit of work and a scripted adapter drive the
    service; PostgreSQL proves the SQL paths; a loopback server proves the transport.
  - *Smells:* envelope dispatch is one `match` on a closed union (four kinds). Zone validation
    was duplicated in three places and is now `core.timestamps.iana_zone`. A control-flag
    parameter was removed (round 1).
  - *What could break:* migration 0002 adds `quarantined_items`. The `Sleeper` port is new in
    `core`. `make check` now runs a loopback HTTP server (no external network).
- **Docs updated:**
  - spec §5.2, §5.4, §10.2, §15, §16
  - new ADR-0007 (central ingestion) and ADR-0008 (hardened fetching), the ADR index, and
    ADR-0002 (`httpx` not used for fetching)
  - new runbook `docs/runbooks/adding-a-source.md`
  - DATA-MODEL (`quarantined_items`, deduplication, cursors, sources, evidence fields, ER
    diagram, limitations)
  - GLOSSARY (quarantine, snapshot, content hash, source adapter, envelope, central ingestion,
    idempotent acknowledgement, stream/cursor, source definition, fetch policy, pinned
    connection, source timestamp, `Sleeper`, unit of work)
  - TESTING-STRATEGY (A01 passing, A16 partial, ingestion fixtures, loopback transport test)
  - README (status, layout, documentation, safety)
  - CLAUDE.md (TID251 exemptions; integration-test note)
  - OPEN-QUESTIONS (Q-20, asked and answered: S06)
  - this plan (S06 follow-ups)
  - code docstrings that described S05 as future work
- **New dependencies:** none. Fetching uses the standard library's `http.client`, `ssl` and
  `socket` (ADR-0008); domain packs use `tomllib`; zone names come from the existing `tzdata`.
- **Decisions made inside agreed scope, flagged for the PO:**
  - Quarantine is its own append-only table, one row per distinct refusal (ADR-0007).
  - Deduplication matches the latest stored version with the same as-of times (ADR-0007).
  - One write transaction per sync; the cursor moves last, by compare-and-set.
  - `excerpts` retention keeps metadata only, because no excerpt store exists yet. Keeping
    less than permitted is always compliant; excerpts arrive with claim extraction.
  - Only documents are snapshotted; series values are fully kept as versions.
  - Domain-pack sources are TOML (`sources.toml`). The adapter name and host allowlist stay in
    configuration, not in `sources`.
  - Fetching is HTTPS on port 443 only, from public addresses only, with a generic
    User-Agent. Defaults: 20 MiB, 10 s connect, 30 s per read, 60 s total, 5 redirects.
  - The HTTP client is built on the standard library rather than `httpx` (ADR-0008).
  - Date-only times in any field (published, vintage, event) become the conservative end of
    their local day.
- **Limitations and follow-ups:**
  - S06 wires settings, `make ingest` and series registration (added to S06 above).
  - Q-20: history of source policy changes, answered: built in S06.
  - Nothing deletes snapshots yet; a failed commit can leave an unreferenced one (S11/S22).
  - A sync holds its fetched items in memory until it commits; no per-sync item cap yet.
  - DNS lookups have no timeout of their own; HTTP/1.1, one connection per request.
  - Bidi controls are refused in identifiers, titles and URLs; other display escaping is a UI
    concern (S10).

### S04 — Point-in-time observation retrieval — 2026-12-01

- **Suggested commit message:** `feat(evidence): S04 point-in-time observation retrieval with live and replay modes`
- **PO decisions:** Q-18 (replay follows spec §5.3: versions ingested by the cutoff use the live
  rule, later-ingested ones need `verified` availability) and Q-19 (archival date-only vintages
  such as ALFRED's are `verified` with day precision). Both answered 2026-12-01.
- **Spec sections updated:**
  - §5.3: the replay rule for versions ingested by the cutoff (Q-18), and confidence as
    provenance rather than precision (Q-19)
  - §10.3: the implemented query replaces the illustrative one, with tombstone handling, the
    `version` tie-breaker, the separate replay clause, and links to ADR-0006 and DATA-MODEL
- **Acceptance:** all criteria met; `make check` passes with 739 Python tests (219 of them
  integration, including 43 acceptance tests) and the web gates.
  - A02 (economic revision) passes: `tests/acceptance/test_a02_economic_revision.py`.
  - A24 (withdrawal and date precision) passes, including daylight-saving days and zones at
    UTC−10 and UTC+14: `tests/acceptance/test_a24_withdrawal_date_precision.py`.
  - The observation half of A03 passes: a post-cutoff publication, unknown availability and the
    resolving value can't come out of the query, in either mode, and `AsOfObservations` refuses
    to hold them.
  - The observation half of A04 passes: a later-ingested archival version comes out of the
    replay path only, with verified availability, tagged `historical_replay`, and can't be
    relabelled as live.
  - The as-of query takes `cutoff` and `mode` (`observations_as_of`); live and replay are
    separate methods with separate SQL clauses; the latest eligible version is chosen before the
    status filter.
  - Synthetic fixtures for revisions, withdrawals, date-only releases and time-zone boundaries:
    `SyntheticHistory`, `release_at`, `release_on`, `availability_unknown` (`tests/synthetic.py`)
    and generated histories (`tests/histories.py`).
  - A differential property test runs generated histories through PostgreSQL and compares them
    with the reference rules for both modes and every grid cutoff. It was shown to fail for
    each of these SQL mutations: status filter before selection, `ingested_at ASC`,
    `version ASC`, replay admitting any confidence, and `vintage_at NULLS FIRST`. The last one
    was first missed; an explicit tie-breaking test was added and the generator's grid made
    denser, after which it was caught.
- **Code review (`/code-review high`):** 5 findings (all nit); 4 fixed, 1 fixed by documentation.
  1. The "inclusive to the microsecond" test checked a cutoff ten days early. It now checks one
     microsecond before the release.
  2. The suite-wide database fixtures would let a unit test quietly get PostgreSQL. A unit test
     that uses the database now stops the run (`tests/database_marking.py`, unit-tested).
  3. `observations_as_of` takes `mode`, which looks like a forbidden control flag. *Kept and
     documented:* spec §11 makes `mode` a request parameter, so it has to be mapped to a path
     once at the boundary. ADR-0006 records this as the single exception; every layer below
     calls `live` or `historical_replay` explicitly.
  4. A naive cutoff wasn't checked. The SQL path already refused it, but wrapped in
     SQLAlchemy's `StatementError`. The repository now raises `NaiveDatetimeError` before
     querying, and `AsOfObservations` refuses a naive or non-UTC cutoff. Regression tests cover
     both, including an empty series.
  5. `a_provenance()` still labelled an authority's date-only release `conservative_estimate`.
     It is now `verified` (Q-19), and the fixture test is updated.

  No second round: the fixes are small and local, and each has a regression test.
- **Security review:** n/a for this step. Relevant choices: read-only queries with bound
  parameters only; no new settings or secrets; the replay path can't be reached by a live
  caller without naming it.
- **Engineering-principles checklist:**
  - *Single responsibility:* eligibility and selection rules (`evidence/point_in_time.py`); the
    port (`evidence/repositories.py`); the mode boundary (`evidence/as_of.py`); the SQL
    (`persistence/repositories/point_in_time.py`); row mapping stays in `observations.py`.
  - *Placement and coupling:* rules in the domain, SQL in persistence, port in the owning module;
    the import contracts are kept. The read port is separate from the append-only write port
    (interface segregation).
  - *No control flags:* one method per mode, with the single documented boundary exception.
  - *Testability:* pure rules with property tests; a differential test pins the SQL to them;
    deterministic ids, fixed instants and rolled-back savepoints per Hypothesis example.
  - *Smells:* the shared DB fixtures moved to one plugin rather than being copied for
    acceptance tests. The SQL and the reference are two implementations of one rule set, by
    design (ADR-0006); the differential test keeps them in step.
  - *What could break:* `tests/integration/conftest.py` became `database_fixtures.py`,
    registered in `tests/conftest.py`. Every pytest run now imports the database fixtures (not
    a database connection). `ObservationRepository`'s row mapper is now public
    (`observation_from_row`) for reuse.
- **Docs updated:**
  - spec §5.3 and §10.3
  - DATA-MODEL ("Point-in-time rules")
  - new ADR-0006 and the ADR index
  - OPEN-QUESTIONS (Q-18, Q-19)
  - TESTING-STRATEGY (traceability A02, A03, A04, A24; harness, marker and fixture rules;
    acceptance row)
  - GLOSSARY (cutoff, mode, eligible, as-of order, as-of result, `AvailabilityConfidence`)
  - README (status)
  - CLAUDE.md (integration-test note)
  - `AvailabilityConfidence` and `available_at_for_release_date` docstrings (Q-19)
  - this plan's S04 scope wording (Q-18)
- **New dependencies:** none. No migration: the query filters on `series_id`, which leads the
  existing unique index.
- **Decisions made inside agreed scope, flagged for the PO:**
  - The final tie-breaker is `version`, not the spec example's `id` (ADR-0006).
  - Withdrawn periods are left out of the result; `missing` periods are returned with no value.
  - A tombstone with unknown availability is never applied.
  - An unknown series gives an empty result; the API (S07) returns 404 for it.
  - A future or post-close live cutoff is not refused by the query; the API and forecast job
    validate it (spec §11).
- **Limitations and follow-ups:**
  - S06 applies Q-19 when labelling ALFRED vintages.
  - S07 exposes the query at `GET /series/{id}/observations` with `as_of` and `mode`, and
    validates the cutoff against the clock.
  - S14 does the dossier halves of A03 and A04, and can reuse the eligibility predicates to
    check dossier items.
  - The query covers one series per call. A multi-series query, and perhaps an availability
    index, can come with S14 if dossiers need them.

### S03 — Schema foundation and integration-test harness — 2026-12-01

- **Suggested commit message:** `feat(persistence): S03 versioned append-only schema, repositories and PostgreSQL integration harness`
- **Spec sections updated:**
  - §10.2: the versioning model as implemented, the append-only triggers, missing values, and
    the `lineage_id` deferral (Q-17)
  - §16: `make migrate` exists, `make dev` applies migrations, integration tests use
    testcontainers (ADR-0004)
- **Acceptance:** all criteria met; `make check` passes with 633 Python tests (166 of them
  integration) and the web gates.
  - Migrations apply to an empty database: `test_migrations_apply_to_an_empty_database`. A full
    downgrade and re-upgrade works too. Live check: `make migrate` against the local dev database
    applied `0001`, a second run was a no-op, and `foresight-migrate check` found no drift.
  - The drift check is empty. Alembic's `compare_metadata` finds no difference. PostgreSQL's own
    constraint and index definitions also match a database built from the models, so check
    constraints and partial indexes are compared, which autogenerate can't do. Both checks were
    shown to fail when the models were deliberately broken.
  - Observation versions can't be overwritten: `UPDATE`, `DELETE` and `TRUNCATE` are refused on
    `observations` (`test_append_only.py`).
  - A duplicate source/version identity is rejected, as `DuplicateRecordError`, and the
    transaction stays usable. This holds for observations, evidence, source keys and series keys.
  - Audit events are append-only: the trigger refuses `UPDATE`, `DELETE` and `TRUNCATE`.
  - S02 follow-up: `PostgresConnectivityCheck` against real PostgreSQL reports a valid database
    available, and wrong credentials, a missing database and a closed port unavailable.
  - Spec acceptance tests A01–A24: none belong to S03. The schema supports A01, A02 and A24
    (S04/S05).
- **Code review, round 1 (`/code-review high`):** 10 findings; 10 fixed, 2 of them in part.
  1. `timestamptz` accepted `±infinity`, and `'-infinity'` passes every cutoff. Fixed with
     `isfinite` checks on every instant column.
  2. The synthetic date-only release was available mid-day, not at the conservative end of day.
  3. Migration 0001's constraint names followed the live models' naming convention.
  4. Ports leaked SQLAlchemy errors, which the docstrings didn't say. Partly fixed: docstrings now
     state that only duplicates are translated, and other faults propagate. *Not changed:*
     translating constraint, FK and naive-datetime errors into domain errors. They are programming
     faults by design (CLAUDE.md "Errors").
  5. Zone names weren't validated as IANA names. Partly fixed: records now require a loadable
     IANA name. *Not changed:* a database-side IANA check. A check constraint can't consult the
     time zone database, and PostgreSQL's copy can differ from Python's `tzdata`. A bad name
     written by raw SQL fails loudly on read.
  6. The migrated-database fixture leaked a scratch database when a migration failed.
  7. `TEST_DATABASE_URL` query parameters were silently dropped. They are now refused.
  8. Deferring `lineage_id` is a spec deviation, so it needed the PO. Asked as Q-17 and answered
     (defer to S08).
  9. The password guard was duplicated in `connectivity.py` and `database.py`. It is now
     `configured_password()`.
  10. The TID251 exemption for the harness covered the whole file.
- **Code review, round 2 (fixes only):** 6 findings; 6 fixed.
  1. The migration's index names could still follow the live convention through
     `op.create_index`. Indexes now live on the frozen tables. The regression test now uses a
     convention that rewrites every name and also compares indexes, and it was shown to fail
     without the fix.
  2. Scratch database names could collide across CI containers sharing a PID. They now carry a
     random run id.
  3. The zone check accepted invented keys; the key must now load.
  4. The infinity test missed six columns. A guard test now proves every `UtcTimestamp` column is
     covered.
  5. The inline `noqa: TID251` conflicted with the per-file-ignores rule. Token generation is now
     a one-function module with its own entry, and CLAUDE.md is updated.
  6. The docstring now mentions validation errors raised on read.

  No third round: the round-2 fixes are small and local, and each has a regression test.
- **Security review:** n/a for this step. Choices that matter for security:
  - no secrets in migrations or fixtures;
  - the throwaway container gets a random password, hidden from `repr`;
  - `TEST_DATABASE_URL` errors never echo the URL;
  - the engine refuses to connect without a configured password, so libpq never falls back to
    `PGPASSWORD`;
  - URL columns only accept `http(s)`.
- **Engineering-principles checklist:**
  - *Single responsibility:*
    - domain records and their validation: `evidence/records.py`;
    - ports: `evidence/repositories.py` and `core/audit.py`;
    - schema: `persistence/schema.py`;
    - UTC column type: `persistence/types.py`;
    - engine and URL: `persistence/database.py`;
    - one repository per table, with shared insert and provenance mapping helpers;
    - CLI composition: `entrypoints/cli/migrate.py`.
  - *Placement and coupling:*
    - Ports live in the owning domain module (`evidence`) or in `core` (audit), and the
      implementations in `persistence`.
    - Rows never leave `persistence`.
    - The migration environment reads no settings: the caller injects the connection.
    - The import contracts are kept.
  - *Testability:* deterministic ids (`SequentialIdGenerator`), fixed instants, rolled-back
    transactions and raw-SQL constraint tests.
  - *Smells:* the shared time columns were a data clump, so they became the `TimeProvenance` value
    object and the `_TimeProvenanceColumns` declaration mixin (SQLAlchemy's column-reuse idiom; it
    has no behaviour). The duplicated password guard was removed. The repeated value lists in
    migration 0001 are deliberate: a revision is a snapshot. Integration tests keep it in step.
  - *What could break:*
    - `make check` now starts a PostgreSQL container and pulls testcontainers' Ryuk image, so it
      needs Docker and the images.
    - `make dev` now runs migrations before starting the processes.
- **Docs updated:**
  - DATA-MODEL (everything implemented)
  - ADR-0004 → Accepted
  - new ADR-0005 (versioned append-only records) and the ADR index
  - spec §10.2 and §16
  - OPEN-QUESTIONS (Q-17)
  - TESTING-STRATEGY (integration-harness section, fixture builders, rule 6)
  - GLOSSARY (version, missing value, source policy, trust tier, cadence, allowed transforms,
    content hash, time provenance, audit event, append-only table, duplicate record, migration;
    quarantine)
  - README (status, commands, `make dev`, schema and migrations, `TEST_DATABASE_URL`)
  - CLAUDE.md (commands, integration-test, migration and TID251 notes)
  - `.env.example` (`TEST_DATABASE_URL`)
  - Makefile and `tools/dev.sh`
- **New runtime dependencies:**
  - `sqlalchemy` 2.1.9 and `alembic` 1.20.1 (ADR-0002). Alembic brings `mako` and `markupsafe`.
- **New dev dependencies:**
  - `testcontainers` 4.15.0 (ADR-0002 and ADR-0004). It brings `docker`, `requests`, `urllib3`,
    `wrapt` and `python-dotenv`. At run time it starts the `testcontainers/ryuk` reaper container.
- **Decisions made inside agreed scope, flagged for the PO:**
  - Version identity is (item, `version`), not content, and append-only is enforced by
    statement-level triggers (ADR-0005).
  - Observation periods are calendar dates, inclusive.
  - Enumerations are text columns with checks, not PostgreSQL enum types.
  - Source policy is typed columns (`license`, `retention_policy`, `export_allowed`,
    `provider_transmission_allowed`).
  - Trust tiers are `primary`, `secondary` and `tertiary`.
  - Quarantine is not an evidence status; S05 decides where it lives.
  - `make dev` applies migrations.
  - `foresight-migrate` passes every Alembic command through.
- **Limitations and follow-ups:**
  - The application connects as the database owner, a superuser locally, which can disable
    triggers. Separate migration and application roles wait on the deployment decision (Q-07).
  - S05 must deduplicate re-fetched versions; the database guarantees identity, not content
    uniqueness.
  - S08 adds `lineage_id` (Q-17).
  - PostgreSQL has no negative zero, so `-0` reads back as `0` (an equal value).
  - testcontainers publishes the throwaway container on every interface, with a random password,
    for the duration of the test session.

### S02 — Local runtime skeleton — 2026-12-01

- **Suggested commit message:** `feat(runtime): S02 local runtime skeleton — compose PostgreSQL, API health, worker stub, Next.js web, make dev`
- **Spec sections updated:**
  - §4.2: the local deployment row now reflects that compose runs PostgreSQL only.
  - §11: the health endpoints are unversioned, with their bodies, `no-store` and the probe timeout.
  - §16: the `compose.yaml` and `apps/web` markers, the toolchain line and the commands that now
    exist.
- **Acceptance:** all four criteria met.
  - **Clean clone:** on a simulated clean clone (no `.env`, `.venv` or `node_modules`), `make dev`
    generated `.env`, installed both toolchains and brought up all four processes. `make check`
    also passes there.
  - **Health checks:** `/health/live` returns 200 `{"status":"live"}`. `/health/ready` returns
    200 with the database available.
  - **Database stopped:** `/health/ready` returns 503 `not_ready` within 20 ms, while live stays
    200 and the web page shows "Not ready". A frozen database (`docker compose pause`) is bounded
    by the 2 s connect timeout. Readiness recovers after restart and unpause. On a fresh volume,
    the first probe is already 200.
  - **Web gates:** ESLint, `tsc --noEmit` (strict) and Vitest run in `make check`. A probe file
    with a type error and an `any` was rejected by both typecheck and lint.
  - **Shutdown:** verified live. Stop signals and HUP stop all processes. A double stop kills at
    once. A crashed child stops the others. No process is left running.
  - **Spec acceptance tests A01–A24:** none apply to S02.
- **Code review, round 1 (`/code-review high`):** 8 findings; 7 fixed, 1 recorded as an
  exception.
  1. The healthcheck passed during initdb, because the image's temporary server listens on the
     Unix socket only. It now probes `--host 127.0.0.1`.
  2. With no password set, the probe could authenticate through `PGPASSWORD` or `~/.pgpass`.
  3. `wait -n` returned on stopped jobs, and nothing escalated to SIGKILL.
  4. Closing the terminal (SIGHUP) orphaned the processes.
  5. A password filled into an existing `.env` kept a world-readable mode.
  6. A `$` in a password parsed differently in compose and the API, and the comment claiming
     compose and settings "cannot drift" was untested. Now documented, and a test pins the compose
     defaults to the `Settings` defaults.
  7. README and ADR said the worker live-reloads. It doesn't.
  8. *Exception:* the web page uses a bare `fetch`. It reads only the HTTP status and declares no
     response types. Switching to the generated client is added to S07 scope.
- **Code review, round 2 (fixes only):** 9 findings; 8 fixed, 1 partly dismissed.
  1. `Event.set()` in a signal handler could self-deadlock on the Event's non-reentrant lock. The
     handler now only stores the signal, and the main loop polls and logs.
  2. A second signal during the grace period killed the script before it sent SIGKILL.
  3. There was no bash version guard.
  4. A test compared against `Settings()`, which reads the developer's environment.
  5. An empty `SecretStr` bypassed the password guard.
  6. A child forked before its PID was recorded could be missed.
  7. The `$` wording in `.env.example` was inaccurate.
  8. An inline `# comment` was read as a set password.
  9. *Partly dismissed:* the request to log a missing password only once. The probe stays
     stateless and runs once per request, so the warning repeats. A fix-it `hint` was added.
- **Code review, round 3 (fixes only):** 4 findings; 4 fixed.
  1. Under job control, a second Ctrl-C hit only the grace loop's foreground `sleep`. Process
     supervision moved to `tools/supervise.sh`, with job control on only while launching.
  2. A password starting with `#` would have been overwritten.
  3. `"" # todo` counted as set.
  4. The supervisor had no regression tests. It now has pseudo-terminal tests that send real
     Ctrl-C keystrokes. The double-Ctrl-C test fails on the round-2 script.
- **Code review, round 4 (fixes only):** 7 findings; 7 fixed.
  1. A process left in the group of a command whose own exit ended `wait -n` was never
     signalled. Groups are now recorded at launch, and the test for it fails on the round-3
     script.
  2. A non-integer `SUPERVISE_GRACE_SECONDS` broke shutdown and was evaluated as arithmetic.
  3. A stop arriving mid-launch left job control on.
  4. Test teardown could orphan children.
  5. The tests didn't cover the SIGTERM (143) and clean-exit (0) paths.
  6. `${VAR}` values are not expanded by `local_env`. Documented as a limitation.
  7. A unit test used unseeded randomness. `generate_password` now takes a byte source.

  No fifth round: the round-4 fixes are small and local, and each has a regression test shown to
  fail without it.
- **Found during live verification, fixed with tests:**
  - The worker logged "stop requested" twice. `uv run` forwards the process group's SIGTERM, and
    the second handler ran nested inside the first.
  - Next.js 16.4 writes an `AGENTS.md` into `apps/web` on every `next dev`. Disabled with
    `agentRules: false`. Next.js telemetry is also disabled (`NEXT_TELEMETRY_DISABLED=1`).
- **Security review:** n/a for this step. Choices that matter for security:
  - every process binds to loopback;
  - no committed database password (generated into a 0600 `.env`, and compose refuses to start
    without one);
  - the health endpoints return no error detail;
  - Swagger UI and ReDoc are off, because they load scripts from a third-party CDN;
  - `server_header=False`;
  - uvicorn logs go through the redacting JSON handler;
  - `API_BASE_URL` is server-only.
- **Engineering-principles checklist:**
  - *Single responsibility:* readiness port and aggregation (`core/health`); PostgreSQL probe
    (`persistence/connectivity`); HTTP mapping (`api/health`); composition (`api/main`,
    `worker/main`); signal capture (`StopRequest`); `.env` bootstrap, URL derivation and process
    supervision are each their own tool.
  - *Placement and coupling:* the port is in `core`, the implementation in `persistence`, and
    wiring only in `entrypoints`. The import contracts are kept, and nothing global is added.
  - *Testability:* `connect`, `sleep`, the byte source and the readiness checks are all
    injected. API tests run in process.
  - *Smells:* a control flag was avoided (the probe's password branch is split into
    `is_available` and `_probe`). Duplicated defaults between compose and settings are pinned by
    a test.
  - *What could break:* `make check` now needs pnpm and Docker (CI installs pnpm, and Docker is
    preinstalled on ubuntu-latest), plus util-linux `setsid` for the supervisor tests.
- **Docs updated:**
  - README (status, architecture, layout, prerequisites, `make dev`, health checks,
    configuration)
  - CLAUDE.md (commands; web toolchain, compose and supervisor test notes; health exception to
    `/api/v1`)
  - `.env.example`
  - spec §4.2, §11, §16
  - ADR-0002 (toolchain pins, local runtime section with a Mermaid diagram)
  - TESTING-STRATEGY (web command, compose and supervisor tooling tests, API test approach)
  - GLOSSARY (liveness, readiness)
  - this plan (S03 and S07 scope follow-ups)
- **New runtime dependencies:**
  - `fastapi` (ADR-0002). It brings `starlette` and `opentelemetry-api`; the API package is
    no-op without an SDK, and nothing is exported.
  - `uvicorn`: FastAPI's standard ASGI server, small, not named in ADR-0002 before; now recorded
    there.
  - `psycopg[binary]` (ADR-0002). The binary wheel bundles libpq, so no system package is needed.
  - Web: `next` 16.4, `react` and `react-dom` 19.3.
- **New dev dependencies:**
  - `httpx2`, for FastAPI's `TestClient`. Starlette 1.10 deprecated plain `httpx` for this.
  - Web: TypeScript 6.0 (`typescript-eslint` supports `<6.1`), ESLint 9 (`eslint-config-next`'s
    React, import and a11y plugins support only up to 9), `eslint-config-next`, Vitest 5, jsdom,
    Testing Library, and `@types/*`.
  - The Node 24.23 runtime, installed by pnpm from `devEngines.runtime`.
  - CI: `pnpm/action-setup` v6.1.1, pinned by SHA.
- **Decisions made inside agreed scope, flagged for the PO:**
  - Local process model: PostgreSQL in compose, with the API, worker and web as host processes.
  - Database host port 55432, because 5432 is already in use on this workstation.
  - The local DB password is generated on the first `make dev`.
  - Health endpoints are at the root, outside `/api/v1`.
  - The web page calls the API server-side, so the API needs no CORS.
  - The worker polls every 0.25 s for a stop request.
  - `make dev-down` was added.
- **Limitations and follow-ups:**
  - S03: an integration test of the readiness probe against real PostgreSQL (added to S03 scope).
  - S07: switch the web readiness call to the generated client (added to S07 scope).
  - `make dev` and the supervisor need Linux or WSL with bash ≥ 4.3. macOS's bash 3.2 is
    refused with a clear message.
  - Changing the DB password after the first run requires recreating the volume (README).
  - uvicorn adds a `color_message` field, containing ANSI codes, to some log lines. It's harmless
    and left for now.
  - CI hasn't run the web gates yet. They run on the first push of this step.

### S01 — Core contracts: time, clock, IDs, config, errors, logging — 2026-11-30

- **Suggested commit message:** `feat(core): S01 core contracts — UTC time, ports, settings, errors, redacting logs`
- **Spec sections updated:** none. The implementation refines §5.2–5.3 and §15 without
  contradicting them. The new value sets (`TimePrecision`, `AvailabilityConfidence`) are recorded
  in GLOSSARY.
- **Acceptance:** all criteria met; 257 tests pass on a simulated clean clone.
  - DST boundaries in `America/New_York` are tested. So is every day of 2015–2027 in nine zones
    with tricky transitions (Cairo, Nuuk, Beirut, Asunción, Santiago, Havana, São Paulo,
    Lord Howe, New York).
  - Date-only → conservative end-of-day is tested, including midnight fall-back, spring-forward
    over 23:59, wholly skipped dates (Samoa 2011) and a synthetic 24-hour jump.
  - Naive datetimes are rejected, as are DST-skipped local times and out-of-range instants.
  - Settings validation is tested.
  - Secrets are redacted in log output.
  - The A24 date-precision half is covered at unit level by the property test
    `test_no_instant_within_the_release_day_follows_availability`. The acceptance test itself
    comes with S04.
- **Code review, round 1:** 9 findings, all fixed with regression tests.
  1. Midnight fall-back zones were an hour early. This was a leakage risk.
  2. Nuuk crashed.
  3. `.env` rejected keys from other tools and echoed values in errors.
  4. camelCase, plural and pair key names leaked.
  5. Escaped forms of secrets, secrets used as keys, and numeric secrets leaked.
  6. `OverflowError` escaped pydantic.
  7. Nested secrets were missed.
  8. Unknown environment variables were silently ignored.
  9. Empty and lowercase values were rejected.
- **Code review, round 2:** 10 findings, all fixed.
  1. Acronym names were missed (`DBPassword`, `APIToken`, …).
  2. More escape variants leaked.
  3. Model and dataclass fields were not checked by name.
  4. Message arguments were not redacted by name.
  5. `SecretBytes` were registered in the wrong form.
  6. Treating any two-item list as a name/value pair caused false positives.
  7. Redacted keys could collide and overwrite each other.
  8. Empty unknown keys were handled differently by source.
  9. Wholly skipped dates silently returned the previous day.
  10. Overlapping secrets leaked a fragment.
- **Code review, round 3:** 10 findings; 9 fixed and 1 hypothetical. The logging module was split
  into `core/redaction.py` (data → redacted JSON-safe values) and `structured_logging.py`
  (formatting and output). Fixed:
  1. The format fallback leaked raw arguments. This was a regression from round 2.
  2. `handleError` printed the arguments.
  3. A cyclic object crashed the caller.
  4. A mapping logged as the message was not redacted by name.
  5. Byte-named header pairs were not recognised.
  6. Extras named like standard fields overwrote them.
  7. Pydantic extra and computed fields were dropped.
  8. Ordinary `%r` arguments were changed.
  9. NaN produced invalid JSON.

  The skipped-date check was also hardened against a hypothetical 24-hour jump that starts after
  midnight. It is tested with a synthetic TZif zone.
- **Code review, round 4 (fixes only):** 9 findings; 9 fixed.
  1. `handleError` could raise `BrokenPipeError` into the caller.
  2. A dict argument with a non-string key lost the record.
  3. A credential nested beyond the depth limit was treated as unchanged.
  4. One raising computed field lost the whole entry. It now renders as `<unrepresentable>`.
  5. A non-string message dropped its arguments.
  6. NamedTuple fields were not checked by name.
  7. `_`-prefixed extras were dropped.
  8. Replaced handlers were not flushed or closed.
  9. A control-flag parameter was split into two functions.

  No fifth round: the round-4 fixes were small and local, and each has a regression test.
- **Security review:** n/a for this step.
- **Docs updated:**
  - README (status, configuration)
  - `.env.example`
  - GLOSSARY (time types, `TimePrecision`/`AvailabilityConfidence` values, conservative end of
    day, ports, domain errors)
  - TESTING-STRATEGY (deterministic hypothesis profile, injected ports, pytest log-capture note)
  - CLAUDE.md (UTC invariant, config, logging and errors conventions)
  - ADR-0002 (`tzdata`, mypy pydantic plugin enabled)
  - this plan (S05 scope: parsing source timestamps)
- **New runtime dependencies:**
  - `pydantic` and `pydantic-settings`, approved in ADR-0002.
  - `tzdata`: the IANA timezone data for `zoneinfo` in slim containers and on Windows. It's pure
    data and maintained by the CPython core developers.
- **Decisions made inside agreed scope, flagged for the PO:**
  - `as_utc` rejects local times skipped by DST rather than guessing.
  - `AvailabilityConfidence` values are `verified`, `publisher_stated` and `conservative_estimate`.
  - Unknown availability stays a null `available_at`, per spec §5.3.
  - Settings use the `FORESIGHT_` prefix. Unknown prefixed keys are rejected, and empty means
    unset.
  - Logging redaction hides `token_count`-style names on purpose. `input_tokens` stays readable.
- **Limitations and follow-ups:**
  - Log redaction is a safety net. Unregistered secrets under innocuous names can't be
    recognised.
  - Parsing source timestamps, including ambiguous fall-back times, is added to S05 scope.

### S00 — Repository bootstrap and quality gates — 2026-11-30

- **Suggested commit message:** `build: S00 repository bootstrap and quality gates`. The PO commits.
- **Spec sections updated:** §16 (repository layout, toolchain, commands, dependency rules).
- **Acceptance:** all four criteria are met, plus a clean-clone run.
  - `make check` passes on a simulated clean clone: 75 tests, 5 import contracts.
  - Bad imports are rejected: `tests/tooling/test_import_contracts.py` has 13 violation cases and
    10 permitted-import controls.
  - Complexity > 10 fails lint, and complexity = 10 passes (`test_lint_rules.py`).
  - A fake secret fails the pre-commit gitleaks hook. This was a manual drill in a throwaway repo:
    pre-commit exited 1 with `Detect hardcoded secrets...Failed`, and a clean file passed. The test
    secret was generated in the sandbox and never written to the project.
  - Spec acceptance tests A01–A24: none apply to S00.
- **Code review, round 1 (`/code-review high`):** 10 findings; 10 fixed, each with a regression
  test where testable.
  1. A domain module importing its own module's adapters was not detected. Fixed with the custom
     `adapter_isolation` contract.
  2. An adapters package `__init__` that used infrastructure was wrongly flagged.
  3. The CI gitleaks job did not scan full history on push or PR. Added a weekly schedule and
     manual dispatch, and corrected the docs.
  4. The rule that core may use only the standard library and pydantic was not enforced. Fixed with
     the custom `external_allowlist` contract.
  5. The determinism bans could be bypassed (`time_ns`, `monotonic`, `uuid1`, `secrets`, …).
  6. Nested adapters packages were not detected.
  7. The mypy pydantic plugin is deferred to S01, because mypy can't load the plugin before pydantic
     is installed. Recorded in the S01 scope and in ADR-0002.
  8. A sentence in the README was duplicated.
  9. The `make help` row was missing from CLAUDE.md.
  10. CI could cancel runs on `main`.
- **Code review, round 2 (fixes only):** 8 findings; 8 fixed.
  1. More standard-library clock and random APIs were added to the bans (`gmtime`, `strftime`,
     `clock_gettime`, `os.getrandom`, `uuid6`, `uuid7`, `uuid8`, …).
  2. `numpy.random` and `pandas.Timestamp.now`, `today` and `utcnow` are now banned.
  3. An undeclared top-level module could bypass the contracts. The layers contract is now
     exhaustive, and a root-package allow-list was added.
  4. CI concurrency could drop *pending* main-branch or scheduled runs. Non-PR runs now get a
     unique group.
  5. The standard library's network, process and database modules are now banned outside adapters.
  6. Missing regression tests were added.
  7. A pre-commit comment was stale.
  8. The Makefile and CLAUDE.md typecheck descriptions were stale.

  Accepted limitation: a ban by name can't catch value-based calls such as `pd.Timestamp("now")`.
  CLAUDE.md now says code review must catch those. No third review round was needed: the round-2
  fixes were small configuration changes, all covered by tests.
- **Security review:** n/a. CI uses least-privilege `permissions`, actions are pinned by SHA, and
  checkout runs with `persist-credentials: false`.
- **Docs updated:**
  - README
  - CLAUDE.md (Commands, quality-gate notes)
  - spec §16
  - ADR-0001 (strict and exhaustive layers, allow-lists, adapter isolation)
  - ADR-0002 (`tools/`, pydantic plugin timing)
  - TESTING-STRATEGY (tooling layer, CI secret-scan scope)
  - this plan (S00 and S01 scope)
- **New dev dependencies:** ruff, mypy, pytest, hypothesis, import-linter and pre-commit, all approved
  in ADR-0002. No runtime dependencies.
- **Assumptions, limitations and follow-ups:**
  - `tools/import_contracts.py` holds the two custom contracts that import-linter's built-in types
    can't express. `lint-imports` must run from the repository root.
  - The pre-commit `trailing-whitespace` hook removed single spaces from 49 blank lines in
    ENGINEERING-PRINCIPLES.md. Nothing renders differently, and it can be reverted if the PO prefers.
  - The PO should run `make setup` once to install the git hooks.
  - CI hasn't run yet. It runs on the first push of this step.
