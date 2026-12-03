# Foresight Engine

A private research platform for a single operator. It detects emerging change, produces **auditable
probabilistic forecasts** on resolvable questions, scores them honestly against baselines, and in
later phases explores causal hypotheses, scenarios and actor responses.

> **Status: foundation in progress.** Build steps **S00** (repository bootstrap and quality gates),
> **S01** (core contracts), **S02** (local runtime skeleton), **S03** (schema foundation),
> **S04** (point-in-time observation retrieval) and **S05** (ingestion framework) are done. In
> place:
>
> - quality gates for Python and the web app, and CI;
> - UTC-only time types with DST-safe conservative availability;
> - clock/ID/randomness ports, typed settings, a domain error taxonomy and redacting JSON logging;
> - a runnable skeleton: `make dev` migrates and starts PostgreSQL, the API (health checks only),
>   a worker stub and a placeholder web page;
> - the versioned schema for sources, series, observations, evidence, the job ledger and the
>   audit trail. Observation and evidence versions and audit events are append-only, enforced by
>   the database. There are repositories for them, and an integration-test harness on real
>   PostgreSQL;
> - the as-of observation query, in `live` and `historical_replay` modes. It returns what a series
>   looked like at a cutoff: revisions only once they were available and ingested, withdrawals
>   honoured, date-only releases held back to the end of their local day. Acceptance tests A02 and
>   A24 pass, as do the observation halves of A03 and A04;
> - the ingestion framework: the source adapter contract, central ingestion (re-fetches
>   acknowledged rather than stored twice, corrections and withdrawals versioned, bad items
>   quarantined with a reason, the cursor moved only when the records commit), source timestamps
>   parsed without guessing, a domain-pack source registry with required licence policy,
>   content-addressed snapshots kept only where the policy allows, and a hardened HTTP client
>   (HTTPS allowlist, public addresses only, DNS-rebinding-safe pinned connections, size, time
>   and rate limits). Acceptance test A01 and the retention half of A16 pass.
>
> There is no research data or real source adapter yet, and no API. Next step: **S06** (FRED/ALFRED
> adapter and the `macro_us` pack). See [docs/BUILD-PLAN.md](docs/BUILD-PLAN.md) and
> [docs/OPEN-QUESTIONS.md](docs/OPEN-QUESTIONS.md).

## What it does

The platform combines five methods (spec §1):

1. **Horizon scanning:** Detects anomalies, trends and weak signals in configured series and feeds.
2. **Superforecasting:** Turns questions into resolvable binary contracts, with base rates,
   evidence-grounded forecasts, revisions and proper scoring.
3. **Systems thinking (P2):** A signed and lagged causal *hypothesis* graph.
4. **Behavioural modelling (P2–P3):** Response profiles and simulations for institutional actors.
5. **Strategic foresight (P2–P3):** Scenarios, signposts, and an opportunity and risk thesis register.

The core product is the **point-in-time research record**. It shows what was observable, what the
system believed at the time, how those beliefs changed, and what actually happened.

### What it is not

It isn't a trading bot, an execution system or a commercial product. It doesn't predict the economy
universally, profile individuals, or crawl the web without limits. It takes no autonomous action of
any kind. See spec §2 for the full list of non-goals.

## Architecture at a glance

```mermaid
flowchart LR
    subgraph Ingest[Evidence layer]
        SRC[Sources: FRED/ALFRED, official feeds] --> ADP[Adapters] --> ING[Central ingestion<br/>dedupe, versioning, quarantine]
        ING --> DB[(PostgreSQL<br/>versioned evidence and observations)]
        ING --> SNAP[(Snapshots)]
    end
    subgraph Reason[Forecasting layer]
        DB --> SIG[Signal detectors]
        DB --> DOS[Point-in-time dossier]
        Q[Question registry] --> DOS --> BASE[Baseline] & LLM[Model gateway + critic]
        BASE & LLM --> REV[Immutable forecast revisions]
    end
    subgraph Feedback[Evaluation and delivery]
        REV --> RES[Resolution] --> SCORE[Scoring and calibration]
        REV & SIG & SCORE --> BRIEF[Daily brief]
        BRIEF & REV --> UI[Next.js dashboard]
    end
```

The system is a modular monolith: a FastAPI API, a Python worker with a PostgreSQL-backed job queue,
PostgreSQL, and a Next.js dashboard. Locally, PostgreSQL runs in Docker Compose and the other three
run as local processes, all started by `make dev`. See the
[spec §4](docs/strategic-foresight-system-spec.md#4-system-architecture) and [ADR-0001](docs/adr/0001-modular-monolith.md).

## Repository layout ([ADR-0002](docs/adr/0002-repository-layout-and-toolchain.md))

```text
docs/                 spec, build plan, ADRs, runbooks, model cards, generated OpenAPI schema
src/foresight_engine/ Python modules: core, evidence, signals, forecasting, evaluation, reporting,
                      persistence, entrypoints/{api,worker,cli}
tests/                unit, integration, tooling (exist); acceptance (A01–A24), replay, fixtures
tools/                dev tooling: import-linter contracts, make dev scripts (not shipped)
apps/web/             Next.js research dashboard (placeholder page from S02)
compose.yaml          local PostgreSQL for make dev
domain_packs/         topic configuration, one sources.toml per pack (format: docs/runbooks/adding-a-source.md): macro_us (S06), …
```

## Prerequisites

- git
- [uv](https://docs.astral.sh/uv/), which installs the pinned Python version (3.13)
- Docker with Compose (PostgreSQL 17 runs in a container)
- pnpm 11 (for example through `corepack enable`). pnpm downloads the Node 24 runtime that
  `apps/web` pins, so the Node already on your machine only needs to be able to run pnpm.
- GNU Make, and bash 4.3 or later (`make dev` checks)

## Getting started

Available now:

```bash
make setup              # install the locked Python and web toolchains and the pre-commit hooks
make check              # all quality gates: Python format, lint, import contracts, strict types,
                        # tests; then web lint, strict TypeScript and Vitest
make dev                # start PostgreSQL, apply migrations, then the API, worker and web app
                        # (Ctrl-C stops them)
make dev-down           # stop the PostgreSQL container (its data is kept)
make migrate            # apply database migrations to the configured database
make test-integration   # integration tests only (throwaway PostgreSQL container; needs Docker)
make help               # list available targets
```

### Running locally with `make dev`

On a clean clone, `make dev`:

1. creates `.env` from `.env.example` if you don't have one, and fills in a randomly generated
   `FORESIGHT_DATABASE_PASSWORD` if it is missing or empty. It never overwrites a password that is
   already set, and never prints it;
2. starts PostgreSQL 17 in Docker Compose on `127.0.0.1:55432` and waits until it is healthy;
3. applies the database migrations (`make migrate`);
4. runs three local processes, each logging to the same terminal:
   - the API on <http://127.0.0.1:8000>, reloading when `src/` changes;
   - the worker, a stub that logs start and stop until the job system arrives in S09. It does
     **not** reload: restart `make dev` after changing worker code;
   - the web app on <http://127.0.0.1:3000>, reloading on changes. Its placeholder page shows
     whether the API is ready.

Ctrl-C (or closing the terminal) stops all three: each gets SIGTERM, then SIGKILL after 10 seconds.
A second Ctrl-C kills them at once. If one of them exits, the others are stopped too
(`tools/supervise.sh`). PostgreSQL keeps running until `make dev-down`.

Health checks, unauthenticated and outside `/api/v1` (spec §11):

```bash
curl http://127.0.0.1:8000/health/live   # 200 {"status":"live"} while the API process is up
curl http://127.0.0.1:8000/health/ready  # 200 when the database is reachable, otherwise 503
```

PostgreSQL keeps the password it was first initialised with. If you change
`FORESIGHT_DATABASE_PASSWORD` afterwards, readiness stays 503 and the API logs
`password authentication failed`. To start over, run `make dev-down`, then
`docker volume rm foresight-engine_pgdata` (this **deletes the local database**), then `make dev`.

`make setup` installs git hooks that run on every commit:

- ruff;
- strict mypy;
- the import-layer contracts;
- a gitleaks scan for secrets;
- whitespace and end-of-file fixes.

CI on GitHub Actions runs `make check` and a gitleaks scan on every push to `main` and on every PR.
That scan covers only the new commits. A weekly scheduled run, which can also be triggered by hand,
scans the full git history.

Planned. Each target arrives with its build step:

```bash
make ingest             # S06: sync configured sources
make seed-demo          # S11: load clearly marked synthetic data
make evaluate           # S19: score verified resolutions
make daily              # S20: run the daily pipeline
```

## Configuration

Settings are typed and validated in `src/foresight_engine/core/settings.py`. They're read in this
order, and the first one found wins:

1. `FORESIGHT_*` environment variables
2. a local `.env` file
3. the defaults

`.env.example` lists every setting with an explanation.

- An unknown `FORESIGHT_*` key, in the environment or in `.env`, is rejected, so a typo fails loudly.
- Keys without the prefix are ignored, so `.env` can also configure other tools.
- Empty values mean "unset".
- Errors name the setting but never print its value.

| Variable | Default | Purpose |
|---|---|---|
| `FORESIGHT_LOG_LEVEL` | `INFO` | Minimum level of the structured JSON log on stderr. Case-insensitive. |
| `FORESIGHT_KILL_SWITCH` | `false` | Global stop for every network or model-provider job. The job runner enforces it from S09, and the model gateway from S15. |
| `FORESIGHT_API_HOST` | `127.0.0.1` | Interface the API binds to. Keep it on loopback: there's no authentication until S07. |
| `FORESIGHT_API_PORT` | `8000` | API port. `make dev` also points the web app at it. |
| `FORESIGHT_DATABASE_HOST` | `127.0.0.1` | PostgreSQL host. |
| `FORESIGHT_DATABASE_PORT` | `55432` | PostgreSQL port. Compose publishes the container here, on loopback only. |
| `FORESIGHT_DATABASE_NAME` | `foresight` | Database name, used by the API and by compose. |
| `FORESIGHT_DATABASE_USER` | `foresight` | Database role, used by the API and by compose. |
| `FORESIGHT_DATABASE_PASSWORD` | none (secret) | Generated into `.env` by the first `make dev`. Compose refuses to start without it. |

The web app's server reads one variable of its own, `API_BASE_URL` (default
`http://127.0.0.1:8000`). `make dev` derives it from `FORESIGHT_API_HOST` and `FORESIGHT_API_PORT`.
It has no `NEXT_PUBLIC_` prefix, so it never reaches the browser.

The integration tests read `TEST_DATABASE_URL` from the environment (not from `.env`). When it's
unset, they start a throwaway PostgreSQL container, which needs Docker. Set it to use an existing
server instead. Its account needs `CREATEDB`: the tests create and drop their own
`foresight_test_*` databases and never touch the database named in the URL.

### Database schema and migrations

The schema is created and changed only by Alembic migrations
(`src/foresight_engine/persistence/migrations/`). `make dev` applies them automatically, and
`make migrate` applies them to whatever database the settings point at. `foresight-migrate`
accepts every Alembic command:

```bash
uv run foresight-migrate current      # revision the database is at
uv run foresight-migrate check        # fail if the models and the database differ
uv run foresight-migrate revision --autogenerate --rev-id 0002 -m "short description"
```

What exists, which tables are append-only, and the point-in-time rules the as-of query applies
are described in [docs/DATA-MODEL.md](docs/DATA-MODEL.md).

Logs are one JSON object per line, with UTC timestamps. These are redacted before anything is
written:

- values under sensitive names (`password`, `DBPassword`, `accessToken`, `api_keys`, `Authorization`
  headers, …), in `extra` fields, message arguments, pydantic models and dataclasses;
- every secret setting's value, including escaped forms;
- `SecretStr` and `SecretBytes` values.

## Documentation

| Doc | Purpose |
|---|---|
| [System spec](docs/strategic-foresight-system-spec.md) | Target design and requirements |
| [Build plan](docs/BUILD-PLAN.md) | Ordered build steps, Definition of Done, progress |
| [Open questions](docs/OPEN-QUESTIONS.md) | Product Owner decision register |
| [ADRs](docs/adr/README.md) | Architecture decisions |
| [Data model](docs/DATA-MODEL.md) | Schema as implemented |
| [Testing strategy](docs/TESTING-STRATEGY.md) | Test layers and acceptance traceability |
| [Glossary](docs/GLOSSARY.md) | Domain vocabulary |
| [Engineering principles](ENGINEERING-PRINCIPLES.md) | Design and code-quality rules |
| [CLAUDE.md](CLAUDE.md) | Working rules for Claude Code in this repo |

Runbooks are in `docs/runbooks/`, starting with
[adding a source](docs/runbooks/adding-a-source.md) (S05). Model cards (`docs/model-cards/`) and the
generated API schema (`docs/api/`) are created by the build steps that need them.

## Safety and data handling

- Research only. Nothing in the system executes trades, transfers money, contacts anyone or publishes
  externally.
- Each source's license and retention policy is enforced, and restricted content is never sent to a
  model provider. Since S05, a snapshot of fetched content is kept only for sources whose policy
  allows full content, and every refusal is audited.
- Fetched content is untrusted. Sources are fetched only over HTTPS from allowlisted hosts at
  public addresses, with size, time and rate limits; items that fail validation are quarantined
  and never used.
- Secrets are supplied through the environment only.
- Forecasts are probabilities, not certainties. Scenarios are conditional explorations, not forecasts.
