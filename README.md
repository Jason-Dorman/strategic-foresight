# Foresight Engine

A private research platform for a single operator. It detects emerging change, produces **auditable
probabilistic forecasts** on resolvable questions, scores them honestly against baselines, and in
later phases explores causal hypotheses, scenarios and actor responses.

> **Status: foundation in progress.** Build steps **S00** (repository bootstrap and quality gates)
> and **S01** (core contracts) are done. In place: quality gates, CI, UTC-only time types with
> DST-safe conservative availability, clock/ID/randomness ports, typed settings, a domain error
> taxonomy and redacting JSON logging. There is no runnable application yet. Next step: **S02**
> (local runtime skeleton). See
> [docs/BUILD-PLAN.md](docs/BUILD-PLAN.md) and [docs/OPEN-QUESTIONS.md](docs/OPEN-QUESTIONS.md).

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
PostgreSQL, and a Next.js dashboard, all run locally with Docker Compose. See the
[spec §4](docs/strategic-foresight-system-spec.md#4-system-architecture) and [ADR-0001](docs/adr/0001-modular-monolith.md).

## Repository layout ([ADR-0002](docs/adr/0002-repository-layout-and-toolchain.md))

```text
docs/                 spec, build plan, ADRs, runbooks, model cards, generated OpenAPI schema
src/foresight_engine/ Python modules: core, evidence, signals, forecasting, evaluation, reporting,
                      persistence, entrypoints/{api,worker,cli}   (skeleton exists; code from S01)
tests/                tooling (exists); unit, integration, acceptance (A01–A24), replay, fixtures
tools/                dev tooling, e.g. custom import-linter contracts (not shipped)
apps/web/             Next.js research dashboard (S02)
domain_packs/         topic configuration: macro_us, financial_infrastructure, emerging_technology (S06)
```

## Prerequisites

- git
- [uv](https://docs.astral.sh/uv/), which installs the pinned Python version (3.13)
- Docker with Compose (PostgreSQL 17 runs in a container)
- Node.js 24 LTS and pnpm
- GNU Make

## Getting started

Available now:

```bash
make setup              # install the locked Python toolchain (uv) and the pre-commit hooks
make check              # all quality gates: format, lint, import contracts, strict types, tests
make help               # list available targets
```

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
cp .env.example .env    # fill in local values; never commit .env (settings arrive in S01)
make dev                # S02: start database, API, worker and web
make migrate            # S03: apply migrations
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

Runbooks (`docs/runbooks/`), model cards (`docs/model-cards/`) and the generated API schema
(`docs/api/`) are created by the build steps that need them.

## Safety and data handling

- Research only. Nothing in the system executes trades, transfers money, contacts anyone or publishes
  externally.
- Each source's license and retention policy is enforced, and restricted content is never sent to a
  model provider.
- Secrets are supplied through the environment only.
- Forecasts are probabilities, not certainties. Scenarios are conditional explorations, not forecasts.
