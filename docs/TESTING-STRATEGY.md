# Testing Strategy

The goal is to prove the properties this system depends on: temporal correctness, immutability,
idempotency and honest evaluation. Code coverage is not the goal. The rules here follow from the
"Testing Mindset" in [ENGINEERING-PRINCIPLES.md](../ENGINEERING-PRINCIPLES.md) and from spec §16
and §18.

## Test layers

```mermaid
flowchart BT
    U["Unit (tests/unit)<br/>pure domain logic, fakes for every port<br/>no DB, no network, no clock"]
    I["Integration (tests/integration)<br/>repositories, migrations, job claiming<br/>real PostgreSQL (ADR-0004)"]
    A["Acceptance (tests/acceptance)<br/>A01–A24 from spec §18<br/>end-to-end through services, synthetic fixtures"]
    R["Replay (tests/replay)<br/>frozen evidence fixtures, point-in-time pipelines<br/>engineering cohort only"]
    W["Web (apps/web)<br/>Vitest component tests; Playwright smoke from S21"]
    S["Provider smoke (opt-in)<br/>real FRED / LLM calls; never in default CI"]
    U --> I --> A --> R
    A --- W
    R -.-> S
```

| Layer | Runs in | Network | Paid calls | Command |
|---|---|---|---|---|
| Unit | Every `make check` and CI | Never | Never | `make test-unit` |
| Integration | `make test` and CI | Container only | Never | `make test-integration` |
| Acceptance | `make test` and CI | Container only | Never | included in `make test`; those that use the database also in `make test-integration` |
| Replay | `make test` and CI | Never | Never | included in `make test` |
| Web unit | `make check` and CI | Never | Never | `make web-test` (Vitest; `make web-check` adds lint and typecheck) |
| Provider smoke | Manual, opt-in through an environment flag | Yes | Possibly | `make smoke` (added in S06/S15) |
| Tooling | `make test` and CI | Never | Never | included in `make test` |

**Tooling tests** (`tests/tooling/`, marker `tooling`) check that the quality gates themselves work.
Each test runs the real tool against synthetic input in a temporary directory, and asserts that a
violation is rejected and a valid control input is accepted. The tools covered are:

- `lint-imports`, for the ADR-0001 contracts, including the custom contracts in
  `tools/import_contracts.py`;
- `ruff`, for the complexity limit, the determinism bans and the UTC rule;
- `git check-ignore`, for secrets and runtime data. It runs isolated from the developer's global git
  config.
- `docker compose config`, for the properties of `compose.yaml` that matter for security: the
  database is published on loopback only, its image is pinned by digest, and it has no default
  password. It runs against an empty project directory with every `FORESIGHT_*` variable removed,
  so the developer's `.env` can't leak in. It needs Docker, but no daemon and no network. It also
  checks that the integration harness runs the same PostgreSQL image.
- `tools/supervise.sh`, the process supervisor behind `make dev`. It runs as a session leader on
  a real pseudo-terminal (util-linux `setsid --ctty`), so a Ctrl-C written to the terminal arrives
  exactly as a keypress would. The supervised commands are dummy shells, some of which ignore
  SIGTERM. The tests prove that nothing is left running after Ctrl-C, a second Ctrl-C, SIGTERM,
  SIGHUP or a command's own exit. Teardown kills any recorded child, so a failing test leaves no
  orphans.

When a gate is added or changed, add or update its tooling test in the same change. The secret scan
(gitleaks) needs a staged git change and a built hook, so it's verified by a manual drill recorded in
the build-plan completion log. In CI it scans the new commits on each push and PR, and the full
history on the weekly schedule and on manual dispatch.

## Determinism rules

1. Inject the `Clock`, `MonotonicClock`, `Sleeper`, `RandomSource`, `IdGenerator`, HTTP client,
   model gateway and repositories. Never call `datetime.now()`, `random` or `uuid4()` directly in
   domain code. Lint (ruff `TID251`) or review catches violations. Tests use `FixedClock`,
   `ManualMonotonicClock`, `ManualSleeper`, `SequentialIdGenerator` and `SeededRandomSource` from
   `core`.
2. Unit tests use a fixed clock, set to explicit UTC instants, and seeded RNGs.
3. HTTP is tested with recorded fixtures stored under `tests/fixtures/<source>/`. Unit and integration
   tests never touch the live network. The hardened client's rules (allowlist, SSRF, rebinding,
   redirects, limits) are unit-tested with a scripted resolver and transport. The pinned transport
   itself is tested against a loopback HTTP server in
   `tests/integration/evidence/test_pinned_transport.py`, the only test that opens a socket; it
   also measures real elapsed time to prove the hard time limit.
4. LLM behaviour is tested with the deterministic `FakeModelGateway`. Its scripted outputs include
   invalid, malicious and over-budget cases.
5. Hypothesis is **derandomized** (profile in `tests/conftest.py`): the same examples run on
   every run, with no example database. Use property-based tests for the math and for
   invariants:
   - scoring;
   - robust z-scores;
   - aggregation probabilities staying within [0,1];
   - point-in-time eligibility, so no generated cutoff can return a later version.

6. API tests drive the FastAPI app in process with `TestClient`, so no socket is opened. Readiness
   is tested with stub `DependencyCheck`s. The PostgreSQL probe is unit-tested with an injected
   `connect` function, and integration-tested against the real server
   (`tests/integration/persistence/test_postgres_connectivity.py`).
7. pytest (9.x) attaches its own log-capture handlers to *every* logger, including loggers with
   `propagate = False`. To test formatting of deliberately broken records, call
   `JsonLogFormatter.format()` on a `logging.LogRecord` directly instead of logging through a
   logger.

## Integration tests (ADR-0004)

The harness is `tests/integration/database_fixtures.py` and `tests/integration/_postgres.py`.
The fixtures are a pytest plugin registered by `tests/conftest.py`, so acceptance tests share the
same server and migrated database.

- **Server:** one throwaway PostgreSQL container per session, started by `testcontainers` from the
  same pinned image as `compose.yaml`. Set `TEST_DATABASE_URL` (for example
  `postgresql://user:password@host:5432/postgres`) to use an existing server instead. Its account
  needs `CREATEDB`, and its own database is never touched. Query parameters such as a socket
  `host` or `sslmode` are refused rather than silently dropped.
- **Databases:** every database the tests use is a scratch database, `foresight_test_<run id>_<n>` (random run id),
  created and dropped by the harness through `scratch_database(...)`. That drops the database
  even when setup, such as a migration, fails.
  - `migrated_engine` (session): one database migrated with the real Alembic migrations.
  - `connection` and `session` (per test): a transaction on that database that is always rolled
    back. Repositories write through savepoints, so a test can provoke a refused write and keep
    going.
  - `empty_database` / `empty_engine` (per test): a fresh, empty database, for migration and
    CLI tests.
- **Marker:** `tests/conftest.py` marks everything under `tests/integration` as `integration`, and
  also every test elsewhere that uses the `postgres_server` fixture, directly or through
  `session`, `connection` and the like. Acceptance tests that use the database are therefore
  selected by `make test-integration` too (`tests/acceptance/test_database_marker.py`).
- **Failure, not skip:** without Docker or `TEST_DATABASE_URL` the integration tests error. A
  missing database never passes for green.
- **Constraint tests** write rows with plain SQL (`tests/integration/persistence/_raw_rows.py`),
  then break one column per case. That proves the database itself refuses the value, whatever
  code wrote it. Each table also has a valid control row, and every domain enum value is inserted,
  so the migration's value lists can't drift from the code.
- **Drift:** `test_migrations.py` runs Alembic's `compare_metadata`, and compares PostgreSQL's own
  constraint and index definitions with a scratch database built from the models.

## Fixture rules

- All seeded and fixture data is **synthetic and clearly marked as synthetic**: `synthetic: true` in
  the metadata, and IDs prefixed `syn-`. Spec §14: "Never show unlabeled illustrative data as
  production evidence."
- Valid domain records for tests come from the builders in `tests/synthetic.py`. Tests change one
  field at a time with keyword arguments or `dataclasses.replace`.
- Point-in-time histories (S04) are built with `SyntheticHistory`, which numbers versions per
  period, and the provenance builders `release_at` (timed release), `release_on` (date-only
  release in a zone, conservative end of day) and `availability_unknown`.
- Generated histories for property tests come from `tests/histories.py`. They use a small grid
  of instants, so ties and cutoffs exactly on, or a microsecond before, a version's instants are
  common. `tests/integration/persistence/test_point_in_time_observations.py` runs them through
  PostgreSQL and compares the SQL with the reference rules (a differential test). Each
  Hypothesis example runs in its own rolled-back savepoint.
- Ingestion (S05) is tested with:
  - `tests/fake_adapter.py`: `ScriptedAdapter`, the only adapter S05 ships, which scripts what
    `fetch` and `normalize` return or raise, and records every call;
  - `tests/envelopes.py`: builders of synthetic envelopes (`a_document`, `a_withdrawal`,
    `a_report`, `a_period_withdrawal`, `released`);
  - `tests/in_memory.py`: `InMemoryTransactions` (the unit-of-work ports, with the database's
    identity rules, compare-and-set cursors, rollback unless committed, and `fail_commits` to
    break a commit) and `MemorySnapshotStore`;
  - `tests/integration/joined_sessions.py`: `JoinedSessions`, a session factory for
    `SqlTransactions` whose sessions join the test's rolled-back transaction, with
    `fail_next_commit` to make PostgreSQL see a refused commit;
  - `tests/synthetic.py` `SOURCES_TOML`: one synthetic source in the domain-pack format.
- Don't commit source data with restricted rights, or any real secret.
- Recorded HTTP fixtures may contain public-domain data only, and have credentials stripped.

## Naming and structure

- Test names describe behaviour, for example
  `test_live_query_excludes_revision_published_after_cutoff`.
- Acceptance tests live in `tests/acceptance/test_aNN_<slug>.py` and start with the spec's A-ID, so the
  matrix below can be checked with `grep`.
- Every bug fix, including fixes for code-review findings, comes with a regression test that fails
  without the fix.

## Acceptance traceability (spec §18)

Update this table in the same change that adds or completes a test (rule 3 in CLAUDE.md).

| ID | Test | Built in | Test location | Status |
|---|---|---|---|---|
| A01 | Duplicate ingest | S05 | `tests/acceptance/test_a01_duplicate_ingest.py` | Passing |
| A02 | Economic revision | S04 | `tests/acceptance/test_a02_economic_revision.py` | Passing |
| A03 | Future information | S04 (observations), S14 (dossier) | `tests/acceptance/test_a03_future_information.py` | Partial (S04): observation half passing |
| A04 | Historical replay | S04, S14 | `tests/acceptance/test_a04_historical_replay.py` | Partial (S04): observation half passing |
| A05 | Source lineage | S08 | `tests/acceptance/test_a05_source_lineage.py` | Not started |
| A06 | Question integrity | S13 | `tests/acceptance/test_a06_question_integrity.py` | Not started |
| A07 | Probability and citation validation | S16 | `tests/acceptance/test_a07_probability_citation_validation.py` | Not started |
| A08 | Model failure | S17 | `tests/acceptance/test_a08_model_failure.py` | Not started |
| A09 | Job idempotency | S09 (jobs), S17 (revisions), S19 (scores), S20 (brief) | `tests/acceptance/test_a09_job_idempotency.py` | Not started |
| A10 | Resolution | S18 | `tests/acceptance/test_a10_resolution.py` | Not started |
| A11 | Scoring math | S19 | `tests/acceptance/test_a11_scoring_math.py` | Not started |
| A12 | Evaluation cutoff | S19 | `tests/acceptance/test_a12_evaluation_cutoff.py` | Not started |
| A13 | Calibration | S19 | `tests/acceptance/test_a13_calibration.py` | Not started |
| A14 | Prompt injection | S15, S16 | `tests/acceptance/test_a14_prompt_injection.py` | Not started |
| A15 | Budget | S15 | `tests/acceptance/test_a15_budget.py` | Not started |
| A16 | Restricted source | S05 (retention), S15 (provider transmission), S21 (export) | `tests/acceptance/test_a16_restricted_source.py` | Partial (S05): retention half passing |
| A17 | Brief consistency | S20 | `tests/acceptance/test_a17_brief_consistency.py` | Not started |
| A18 | Restore | S22 | `tests/acceptance/test_a18_restore.py` plus runbook drill | Not started |
| A19 | Competing causal paths | P2 | — | Not planned |
| A20 | Simulation reproducibility | P3 | — | Not planned |
| A21 | Simulation constraints | P3 | — | Not planned |
| A22 | Scenario labelling | P2/P3 | — | Not planned |
| A23 | Thesis falsification | P2 | — | Not planned |
| A24 | Withdrawal and date precision | S04 | `tests/acceptance/test_a24_withdrawal_date_precision.py` | Passing |

A test that spans several steps is marked `Partial (Sxx)` until its last part is in place.
