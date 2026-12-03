# CLAUDE.md

Guidance for Claude Code when working in this repository.

## What this project is

**Foresight Engine** is a private research platform for a single operator. It ingests point-in-time
evidence, detects signals, produces calibrated and auditable binary forecasts, and scores those
forecasts against matched baselines. Later phases add causal hypotheses, scenarios and actor
simulation. The durable asset is the **auditable, point-in-time research record**, not fluent text.
It is a research tool only: no trading, transfers, outreach or other autonomous action.

**Current release target:** P0 Foundation + P1 Forecasting MVP.

## Source-of-truth documents

Read the relevant ones before you work.

| Doc | Use it for |
|---|---|
| [docs/strategic-foresight-system-spec.md](docs/strategic-foresight-system-spec.md) | Design, requirements, acceptance tests (§18). This is the authority on *what* to build, and it is kept in step with the code (Q-15). |
| [ENGINEERING-PRINCIPLES.md](ENGINEERING-PRINCIPLES.md) | *How* to build it. Mandatory (rule 1). |
| [docs/BUILD-PLAN.md](docs/BUILD-PLAN.md) | Step order, scope, acceptance criteria, Definition of Done, progress and completion log. |
| [docs/OPEN-QUESTIONS.md](docs/OPEN-QUESTIONS.md) | PO decisions: answered and still pending. Check it before starting any step. |
| [docs/adr/](docs/adr/README.md) | Architecture decisions and deviations from the spec. |
| [docs/GLOSSARY.md](docs/GLOSSARY.md) | Domain vocabulary. Code names must match it. |
| [docs/TESTING-STRATEGY.md](docs/TESTING-STRATEGY.md) | Test layers, determinism rules, A01–A24 traceability. |
| [docs/DATA-MODEL.md](docs/DATA-MODEL.md) | The schema as implemented, invariants and deviations. |

---

## Project rules (mandatory)

### Rule 1 — Follow the engineering principles

Apply [ENGINEERING-PRINCIPLES.md](ENGINEERING-PRINCIPLES.md) to every change. In this codebase that
means:

- **One responsibility per function or class.** Avoid names containing "Manager", "Helper" or "And".
- **Ports and dependency inversion:**
  - Domain code depends on `Protocol` ports.
  - Concrete implementations (DB, HTTP, LLM, clock, RNG, filesystem) are injected by the entrypoints.
  - No globals, no service locators, and no control-flag parameters that switch behaviour. Use separate
    functions or polymorphism instead.
- **Composition over inheritance.** Only use inheritance where a subclass is truly substitutable (LSP).
- **Cyclomatic complexity ≤ 10, and aim for ≤ 5.** Ruff enforces the limit of 10. Exceeding it is
  allowed only when the domain genuinely requires it, and then with a comment explaining why.
- **Tests first where practical.** Every behaviour change and every bug fix comes with a regression
  test. Don't refactor without tests.
- **Small, explicit interfaces.** Make dependencies explicit and expose as little as possible.
- **Watch for the code smells the principles list** (duplication, long methods, feature envy, data
  clumps, switch statements). Fix them in the step that introduces them.

### Rule 2 — Code review after every build step

When a [BUILD-PLAN](docs/BUILD-PLAN.md) step is built:

1. The step's changes are uncommitted changes in the working tree, because the PO commits (Q-03).
   Review them as the diff against `HEAD`. Untracked files are part of the step, so make sure they are
   included.
2. Run `/code-review` on those changes.
   - Use the default or `high` effort level.
   - Use `max` or `ultra` only if the PO explicitly asks for it.
3. If the step is marked **Security review: yes**, also run `/security-review`.
4. Check each finding before acting on it. For every valid finding:
   - Fix it.
   - Add a regression test.
   - Re-run `make check`.
5. If the fixes were substantial, review the fixes again.
6. Answer the Code Review Checklist in ENGINEERING-PRINCIPLES.md for the step.
7. Record the results in the BUILD-PLAN completion log: the number of findings, how many were fixed,
   and each dismissed finding with its reason.
8. A step is not `Done` until all of this is complete.

### Rule 3 — Docs in lockstep with the code

Update the documentation **in the same change** as the code it describes, never "later". Use the
[lockstep table](#documentation-lockstep) below. **The spec changes with the code** (Q-15). When the
implementation forces a change to something the spec describes, update the affected spec sections in
the same change. If the change is a significant architectural decision, also write an ADR and link it
from the spec. Changes to scope, non-goals or requirements are not "forced by the code": they need PO
approval first (rule 4). Before you mark a step done, `grep` the docs for names
you changed (endpoints, tables, settings, make targets) and fix any stale references. Prefer generated
docs, such as OpenAPI and the TypeScript client, over hand-written duplicates, and don't copy the spec
into other docs. Link to it instead.

### Rule 4 — The user is the Product Owner: ask, don't assume

- If a requirement is ambiguous, or a decision belongs to the PO, **stop and ask the PO**. Don't pick
  an answer and carry on.
- PO decisions include:
  - scope, priorities and non-goals;
  - choice of data source, license or provider;
  - spend;
  - authentication and deployment;
  - which questions to forecast;
  - resolution judgments;
  - deviations from the spec;
  - new heavyweight dependencies or infrastructure;
  - anything that is hard to reverse or faces the outside world.
- Check [OPEN-QUESTIONS.md](docs/OPEN-QUESTIONS.md) first. If a question is new, add it with a
  proposed default and then ask. Use the AskUserQuestion tool when it's available, and put a
  recommended option first.
- A proposed default is **not** an answer. Never build on it until the PO confirms.
- Record each answer, with its date, in OPEN-QUESTIONS.md, and propagate it to the affected docs and
  ADRs.
- You may keep working on parts of a step that don't depend on the unanswered question. Say clearly
  what is waiting for an answer.
- Engineering choices *inside* agreed scope that are easy to reverse (internal names, function
  structure, test layout) don't need to go to the PO. Make them and state them.

### Rule 5 — Diagrams are Mermaid

Every diagram in docs, ADRs, runbooks, model cards and PR descriptions is written as a fenced
` ```mermaid ` block. Don't use ASCII art, image files or other diagram formats. Directory trees in
` ```text ` blocks are fine because they aren't diagrams.

---

## Per-step workflow

```mermaid
flowchart TD
    A[Pick next step in BUILD-PLAN] --> B{Blocking Q in OPEN-QUESTIONS?}
    B -->|Yes| C[Ask PO, record answer] --> B
    B -->|No| D[Set status In progress]
    D --> E[Write failing tests: unit, integration, acceptance A-IDs]
    E --> F[Implement smallest change to pass]
    F --> G[make check green]
    G --> H[Update docs per lockstep table]
    H --> I["/code-review (+ /security-review if flagged)"]
    I --> J{Valid findings?}
    J -->|Yes| K[Fix + regression test] --> G
    J -->|No| L[Completion log, status Done]
    L --> M[Report to PO with suggested commit message]
    M --> N[PO commits, pushes, merges]
```

**Git policy ([Q-03](docs/OPEN-QUESTIONS.md#q-03--commit-and-branch-policy-for-claude)):**

- The PO commits, pushes and merges.
- Claude never runs `git commit`, `git push`, merges, rebases, or branch creation and switching.
  Read-only commands such as `status`, `diff` and `log` are fine.
- Leave the step's work uncommitted.
- Don't start the next step until the PO has committed the previous one. That keeps each step's
  review diff clean.

At the end of each step, give the PO a short report:

- what was built;
- the review findings and fixes;
- the docs updated;
- any open questions;
- a suggested commit message (conventional style, e.g. `feat(evidence): S05 ingestion framework`).

---

## Domain invariants (never violate)

These come from the spec. Breaking one of them is a defect, however convenient it might be.

1. **All timestamps are UTC** (`timestamptz`, `UtcDateTime` built with `as_utc()`). Naive
   datetimes and local times skipped by DST are rejected. Keep the original timestamp text and its
   precision.
2. **Point-in-time eligibility.** Live retrieval at T requires `available_at <= T AND ingested_at <= T`.
   A null `available_at` is ineligible. Never assign a publication time to an unknown availability. A
   series' observation period is not its release date. Date-only releases use the conservative end of
   that day.
3. **Append-only history.** These are never updated or deleted:
   - observation and evidence versions
   - approved question contracts
   - forecast revisions
   - dossiers
   - resolution events
   - audit events

   Corrections create new versions or events.
4. **Live and replay are separate code paths and cohorts.** Replay is tagged and never mixed into live
   metrics.
5. **Forecasts:**
   - Every forecast has a predeclared baseline.
   - Probabilities are in [0,1]. Exactly 0 and exactly 1 are reserved for outcomes that are logically
     certain.
   - Invalid model output never reaches aggregation.
   - Fall back to a *labelled* baseline-only forecast, or mark the forecast stale. Never fabricate a
     fresh forecast.
6. **LLMs are reasoning components, not sources of truth:**
   - Their output is schema-validated.
   - Citations must refer to eligible dossier items.
   - A model's self-rated confidence is not calibrated uncertainty.
   - Request a concise rationale, never hidden chain-of-thought.
7. **Remote content is untrusted data.** Keep it isolated from instructions. Model output never
   triggers tool calls, shell commands or network actions.
8. **Labelling:** Every displayed probability is labelled as a forecast, a baseline or a simulation
   frequency. Synthetic data is always marked as synthetic. Stale warnings are never hidden.
9. **Licensing:** Each source's retention, export and provider-transmission policy is enforced in code.
10. **Execution:** No autonomous execution: no trading, transfers, outreach or external publication.
11. **Secrets** never appear in source code, logs, prompts, fixtures or the frontend. Use `.env`, which
    is git-ignored, and `.env.example` with placeholders.
12. **Spend:** Every LLM call reserves budget atomically before it runs. The caps are hard limits.

## Architecture (see [ADR-0001](docs/adr/0001-modular-monolith.md), [ADR-0002](docs/adr/0002-repository-layout-and-toolchain.md))

- **Modular monolith.** Python code lives in `src/foresight_engine/` (ADR-0002, accepted). The web app
  is `apps/web` (Next.js). Domain packs live in `domain_packs/`.
- **Dependency direction**, enforced by `import-linter`:
  - `core` imports no other project module.
  - Domain modules (`evidence`, `signals`, `forecasting`, `evaluation`, `reporting`) depend only on
    `core` and the domain edges allowed in ADR-0001.
  - `persistence` and the `*.adapters` subpackages implement ports.
  - `entrypoints` wire everything together, and nothing imports them.
- **Cross-layer loops** go through persisted records and jobs, never recursive LLM calls.
- **Infrastructure:** Don't add Kafka, a graph DB, Kubernetes, a vector service or an agent framework
  without an ADR and PO approval.

## Commands

Keep this table in sync with the `Makefile`. Running `make` with no arguments lists the targets that
exist. Targets marked *planned* are added in the step shown. All Python tools run through
`uv run --locked`, so their versions always match `uv.lock`.

| Command | Purpose | Available from |
|---|---|---|
| `make help` | List the targets that exist (the default target) | S00 ✅ |
| `make setup` | `uv sync --locked`, `pnpm install --frozen-lockfile` for `apps/web`, then install the git pre-commit hooks | S00 ✅ (web from S02) |
| `make check` | Every gate: format check, lint, import contracts, strict mypy, all tests, then the web gates (`web-check`). CI runs exactly this. | S00 ✅ (web from S02) |
| `make fmt` | Apply ruff formatting and import sorting | S00 ✅ |
| `make fmt-check` | Fail if any file needs formatting | S00 ✅ |
| `make lint` | ruff (including complexity ≤ 10, determinism bans, UTC rule) and `lint-imports` (ADR-0001) | S00 ✅ |
| `make typecheck` | `mypy --strict` over `src`, `tests` and `tools` | S00 ✅ |
| `make test` | Whole pytest suite | S00 ✅ |
| `make test-unit` | `tests/unit` only. Passes when the folder is empty. | S00 ✅ |
| `make test-integration` | Tests marked `integration`: a throwaway PostgreSQL container via testcontainers, or the server in `TEST_DATABASE_URL` (ADR-0004). Needs Docker otherwise. | S00 ✅ (tests from S03) |
| `make web-check` | Web gates: `web-lint` (ESLint, no warnings), `web-typecheck` (strict TypeScript), `web-test` (Vitest). Each runs `web-deps` first. | S02 ✅ |
| `make web-deps` | `pnpm install --frozen-lockfile` for `apps/web`, including the Node 24 runtime pinned in its `package.json` | S02 ✅ |
| `make dev` | Generate `.env` if missing, start PostgreSQL (compose), apply migrations, then run the API, worker and web app locally. Ctrl-C stops them. | S02 ✅ (migrations from S03) |
| `make dev-down` | Stop the PostgreSQL container. Its data volume is kept. | S02 ✅ |
| `make migrate` | Apply Alembic migrations to the configured database (`foresight-migrate upgrade head`). `foresight-migrate` takes any Alembic command, e.g. `check` or `revision --autogenerate --rev-id NNNN -m "..."`. | S03 ✅ |
| `make ingest` | Sync configured sources | planned: S06 (synchronous), S09 (enqueued) |
| `make openapi` | Regenerate `docs/api/openapi.json` and the web client | planned: S07 |
| `make seed-demo` | Seed clearly marked synthetic fixtures | planned: S11 |
| `make evaluate` | Score eligible verified resolutions | planned: S19 |
| `make daily` | Run the daily pipeline | planned: S20 |
| `make smoke` | Opt-in live provider smoke tests (network, possibly paid) | planned: S06 / S15 |

**Quality-gate notes**

- **Banned calls:** ruff's `TID251` bans, by name, the APIs that read the clock or produce unseeded
  randomness. The full list with reasons is `[tool.ruff.lint.flake8-tidy-imports.banned-api]` in
  `pyproject.toml`. It covers:
  - the clock functions in `datetime` and `time`, including monotonic timers;
  - `random`, `secrets` and `os.urandom`/`getrandom`;
  - `uuid1`, `uuid4`, `uuid6`, `uuid7` and `uuid8`;
  - `numpy.random`;
  - `pandas.Timestamp.now`, `today` and `utcnow`.

  It also bans direct network, process and database modules: `urllib.request`, `http.client`,
  `socket`, `ssl`, `subprocess`, `sqlite3`, `ctypes` and similar. Those belong in adapters,
  persistence or entrypoints.

  Inject the core ports instead. The one module that implements a port gets a `per-file-ignores`
  entry for `TID251`. So do security code that genuinely needs `secrets`, the HTTP client's network
  edge (`evidence/adapters/http/resolver.py` and `transport.py`, ADR-0008), the loopback transport
  test (`tests/integration/evidence/test_pinned_transport.py`), and the integration harness's
  one-function token module (`tests/integration/_tokens.py`). Nothing else does, and inline
  `noqa: TID251` isn't used. `tests/tooling/test_lint_rules.py` pins the exact list.

  A ban by name can't catch everything, for example `pd.Timestamp("now")` or `.rvs()` without a
  `random_state`. Code review must catch those.
- **Exhaustive layers:** every subpackage of `foresight_engine` must be placed in the layers
  contract, or `make check` fails. A new module (e.g. `shared`, or P2's `foresight`) needs a
  deliberate place in the order, recorded in ADR-0001.
- **External packages:** import contracts allow-list them. The root package's `__init__` may import
  only the standard library.
  - `core` may import only the standard library, `pydantic` and `pydantic_settings`.
  - Domain modules may import only the standard library, `pydantic` and the analysis libraries
    (`numpy`, `pandas`, `scipy`, `statsmodels`).
  - Infrastructure libraries belong in `*.adapters` subpackages, persistence or entrypoints.
  - To let domain code use a new package, add it to the allow-list in `pyproject.toml`. That is a
    dependency decision: record it in the completion log, and get an ADR and PO approval if the
    package is heavyweight.
- **Running lint-imports:** the custom contracts are in `tools/import_contracts.py`. `lint-imports`
  must run from the repository root.
- **Ruff and Markdown:** ruff skips `*.md`. Code snippets in the docs are illustrative.
- **Integration tests** (`tests/integration/`, plus any test that uses the database fixtures, all
  auto-marked `integration`) run against real PostgreSQL. The fixtures are a plugin,
  `tests/integration/database_fixtures.py`, registered in `tests/conftest.py`, so acceptance tests
  in `tests/acceptance/` can use them. By default that's a testcontainers container from the image pinned in `compose.yaml`;
  set `TEST_DATABASE_URL` to use another server. They fail rather than skip without one. Each test
  runs in a rolled-back transaction (`connection` / `session` fixtures). Constraint tests write
  rows with plain SQL, so they prove the database itself refuses bad values. Services that open
  their own transactions (`SqlTransactions`) get sessions from `JoinedSessions`
  (`tests/integration/joined_sessions.py`), which join that rolled-back transaction. The one
  integration test without a database, `tests/integration/evidence/test_pinned_transport.py`,
  runs the HTTP transport against a loopback server.
- **Migrations:** author them with `uv run foresight-migrate revision --autogenerate --rev-id NNNN
  -m "..."`, then add check constraints and triggers by hand, because autogenerate can't see them.
  The drift tests in `tests/integration/persistence/test_migrations.py` compare the migrated schema
  with `persistence/schema.py`, including every constraint and index definition.
- **Tooling tests:** `tests/tooling/` proves each gate rejects what it should. When you add or change
  a gate, add a tooling test for it. `tests/tooling/test_compose.py` runs `docker compose config`,
  which needs Docker but no daemon or network. `tests/tooling/test_supervise.py` drives
  `tools/supervise.sh` through a pseudo-terminal, which needs util-linux `setsid`.
- **Web toolchain:** `apps/web/package.json` pins pnpm (`packageManager`) and the Node runtime
  (`devEngines.runtime`, which pnpm downloads), so the host's own Node version doesn't matter.
  TypeScript stays on 6.0 and ESLint on 9 until `typescript-eslint` and the plugins that
  `eslint-config-next` uses support newer majors ([ADR-0002](docs/adr/0002-repository-layout-and-toolchain.md)).

## Conventions

- **Python:**
  - Strict typing on every boundary. Use Pydantic models for external input and output, and frozen
    dataclasses or Pydantic models for domain values. Prefer value objects over primitives such as
    `Probability` and `UtcDateTime`.
  - Use `Protocol` for ports.
  - Docstrings state assumptions and limitations.
- **Database:**
  - Every schema change is an Alembic migration.
  - Invariants are enforced with constraints or triggers where possible, not only in application code.
  - Never use `create_all` outside throwaway scripts.
- **API:**
  - REST under `/api/v1`. The exceptions are the unversioned, unauthenticated health checks
    `/health/live` and `/health/ready`.
  - UTC ISO 8601 timestamps and cursor pagination.
  - Research endpoints take explicit `as_of` and `mode` parameters.
  - Errors use the codes from spec §11.
  - Expensive operations return `202` and a job id.
  - Mutations take an `Idempotency-Key`; reusing a key with a conflicting payload returns `409`.
- **Web:**
  - TypeScript strict.
  - Use the generated API client only, never hand-written fetch types.
- **Tests:** See [TESTING-STRATEGY.md](docs/TESTING-STRATEGY.md). Unit tests never touch the network,
  a paid API, the system clock or an unseeded RNG.
- **Dependencies:**
  - Pin them in the lockfiles.
  - Justify each new runtime dependency in the step's completion log.
  - Heavyweight additions need an ADR and PO approval.
- **Config:** Every setting lives in typed settings (`core/settings.py`, `FORESIGHT_` prefix,
  immutable). Each new environment variable goes into `.env.example`, with a comment, in the same
  change. Secrets are `SecretStr` or `SecretBytes` fields, at any nesting depth, so
  `Settings.secret_values()` can feed them to log redaction. Unknown `FORESIGHT_*` keys are
  rejected, and error messages never echo values.
- **Logging:** Use stdlib `logging.getLogger(__name__)`, and put structured data in
  `extra={...}` fields rather than in the message text. Entrypoints call
  `configure_logging(settings.log_level, settings.secret_values())` once. The redaction rules
  live in `core/redaction.py`, and logging never raises to the caller. Never log a secret
  deliberately: redaction is a safety net, not a licence.
- **Errors:** Expected domain failures raise a `core.errors.DomainError` subclass carrying a spec
  §11 code. Programming errors raise standard exceptions.

## Documentation lockstep

| When you change… | Also update, in the same change |
|---|---|
| DB schema or migration | [DATA-MODEL.md](docs/DATA-MODEL.md) (tables, invariants, ER diagram, deviations) |
| An API endpoint or its request/response | `make openapi` (regenerates `docs/api/openapi.json` and the web client); README if the change is user-facing |
| A setting or environment variable | `.env.example`; README configuration section |
| A make target or developer workflow | README; the Commands table above |
| A job type, pipeline stage, or operating procedure | The relevant runbook in `docs/runbooks/` |
| A source adapter or domain pack | The domain pack's README; `docs/runbooks/adding-a-source.md` |
| A baseline, aggregation policy, prompt, detector or metric version | The relevant model card in `docs/model-cards/` |
| Anything the spec describes (behaviour, schema, API, layout, jobs, config) | The affected sections of the [spec](docs/strategic-foresight-system-spec.md) itself (Q-15) |
| An architecture or technology choice | A new ADR and the ADR index; link the ADR from the affected spec section |
| A domain term (new or renamed) | [GLOSSARY.md](docs/GLOSSARY.md) |
| An acceptance test (added or passing) | The traceability table in [TESTING-STRATEGY.md](docs/TESTING-STRATEGY.md) |
| Step status | [BUILD-PLAN.md](docs/BUILD-PLAN.md): the progress table and completion log |
| A PO answer | [OPEN-QUESTIONS.md](docs/OPEN-QUESTIONS.md), plus every doc the answer affects |
| Project status or capabilities | README "Status" and "Features" sections |

## Don'ts

- Don't build the LLM layer before the evidence layer is temporally correct (spec §20).
- Don't claim forecasting skill, or call a model "validated", because the code runs or the tests pass.
- Don't automate a desktop UI to get around data-access limits, and don't retain content a source's
  policy forbids.
- Don't commit restricted data, real secrets, or `.env`.
- Don't add features outside the current step's scope. Raise them with the PO.
