# ADR-0002 — Repository layout and toolchain

- **Status:** Accepted (2026-11-30). The PO approved it in [Q-02](../OPEN-QUESTIONS.md#q-02--toolchain-versions-and-repository-layout).
- **Deciders:** PO, Claude
- **Spec references:** §4.2, §16
- **Related questions:** Q-01, Q-02

## Context

Spec §16 proposes this layout: `apps/{api,web,worker}`, `packages/{core,evidence,...}`,
`domain_packs/`, `tests/` and `infra/`. It also says: "Use a single Python workspace or package
initially; directories are module boundaries, not a mandate for individually published packages."
Laid out literally in Python, `packages/core` would need either path hacks or one `pyproject.toml` per
directory. That is overhead the spec explicitly says isn't required.

The spec asks for strict typing, linting, formatting, migration checks, CI, pinned dependencies and a
lockfile. The engineering principles add a cyclomatic-complexity limit of under 10, with 5 as the
ideal.

The workstation already has: Python 3.12.3, uv 0.12, Docker 29 with Compose v5, Node 22.20, pnpm 11,
GNU Make 4.3, the psql 16 client and gh.

## Decision

### Layout

The spec's module boundaries are kept, inside one importable Python package. `apps/web` stays where the
spec puts it.

```text
strategic-foresight/
  README.md  CLAUDE.md  ENGINEERING-PRINCIPLES.md
  docs/                       # spec, build plan, ADRs, runbooks, model cards, generated API schema
  src/foresight_engine/
    core/                     # spec packages/core
    evidence/                 #   └─ adapters/ (infrastructure: HTTP, FRED, feeds, snapshot store)
    signals/
    forecasting/              #   └─ adapters/ (LLM provider clients)
    evaluation/
    reporting/
    persistence/              # SQLAlchemy models, repositories, Alembic migrations
    foresight/                # P2
    simulation/               # P3
    entrypoints/
      api/                    # spec apps/api  (FastAPI routers and wiring)
      worker/                 # spec apps/worker (scheduler and job runner)
      cli/                    # make ingest / daily / evaluate / seed-demo
  apps/web/                   # Next.js research dashboard
  domain_packs/{macro_us,financial_infrastructure,emerging_technology}/
  tests/{unit,integration,acceptance,replay,fixtures,tooling}/
  tools/                      # dev tooling (custom import-linter contracts); not shipped
  infra/terraform/            # only when hosting is approved (Q-07)
  compose.yaml  pyproject.toml  uv.lock  Makefile  .env.example  .github/workflows/
```

Here is how the spec's paths map to the proposed ones:

| Spec path | Proposed path |
|---|---|
| `apps/api`, `apps/worker` | `src/foresight_engine/entrypoints/{api,worker}` |
| `packages/<module>` | `src/foresight_engine/<module>` |

### Toolchain

Exact versions are pinned in the lockfiles at S00, after a compatibility check (spec §4.2: "pin stable
dependency versions after compatibility tests").

| Concern | Choice |
|---|---|
| Python | 3.13, managed by `uv`, pinned in `.python-version`. 3.14 is acceptable if every dependency ships wheels for it. |
| Packaging and environments | `uv` with `uv.lock` |
| Format and lint | `ruff`, with mccabe `max-complexity = 10` |
| Types | `mypy --strict`. The pydantic plugin is enabled in S01, the step that adds pydantic, because mypy can't load the plugin before the package is installed. |
| Tests | `pytest`, `hypothesis`, and `testcontainers` per ADR-0004. `httpx2` drives FastAPI's `TestClient` in process, with no network (Starlette 1.10 deprecated plain `httpx` for it; added in S02). |
| Layering | `import-linter` (ADR-0001), with custom contracts in `tools/import_contracts.py` |
| Backend | FastAPI served by `uvicorn` (added in S02), Pydantic v2, pydantic-settings, SQLAlchemy 2.x, Alembic, psycopg 3 (`psycopg[binary]`, which bundles libpq; S02), httpx (not used for source fetching: S05 builds the hardened client on the standard library's `http.client` instead, so the connection can be pinned to a checked address; [ADR-0008](0008-hardened-http-fetching.md)). `tzdata` supplies the IANA timezone database to `zoneinfo` where the OS doesn't, e.g. slim containers and Windows (added in S01). |
| Analysis | NumPy, pandas, SciPy, statsmodels, each added only when a step needs it |
| Database | PostgreSQL 17 (Docker image, pinned by tag and digest in `compose.yaml`; 17.12 at S02) |
| Web | Node 24 LTS, pnpm, Next.js (App Router), TypeScript strict, ESLint, Vitest with Testing Library (jsdom), and Playwright from S21. Since S02: pnpm is pinned by `packageManager` and Node by `devEngines.runtime` in `apps/web/package.json`; pnpm downloads that Node and locks it in `pnpm-lock.yaml`, so the host's Node (22 here) doesn't matter. TypeScript is held at 6.0 because `typescript-eslint` supports `<6.1`, and ESLint at 9 because `eslint-plugin-react`, `-import` and `-jsx-a11y`, used by `eslint-config-next`, support only up to 9. Next.js telemetry and its generated `AGENTS.md` are switched off. |
| API client | TypeScript client generated from the committed OpenAPI schema (e.g. `openapi-typescript`), so the web app can't drift from the API |
| Secret scanning | `gitleaks` in pre-commit and CI |
| CI | GitHub Actions (repository `Jason-Dorman/strategic-foresight`, Q-01) |

### Local runtime (S02)

`make dev` runs PostgreSQL in Docker Compose and the API, worker and web app as local processes
(`tools/dev.sh`). The API and web app reload on changes; the worker stub does not.
`tools/supervise.sh` runs each process in its own process group and stops them together, on
Ctrl-C, SIGTERM or SIGHUP, or when any one of them exits. It sends SIGTERM, then SIGKILL after a
grace period, and its pseudo-terminal tests are in `tests/tooling/test_supervise.py`. Only the database is containerised: the Python and Node
toolchains are already pinned by their lockfiles, and host processes reload faster than
bind-mounted containers on WSL2. Container images for the API and worker come when hosting is
approved (Q-07).

```mermaid
flowchart LR
    subgraph Host[make dev: local processes]
        Web["Next.js dev server<br/>127.0.0.1:3000"] -->|"server-side fetch<br/>/health/ready"| API["foresight-api (uvicorn)<br/>127.0.0.1:8000"]
        Worker[foresight-worker]
    end
    subgraph Compose[Docker Compose]
        DB[("PostgreSQL 17<br/>127.0.0.1:55432")]
    end
    API -->|readiness probe| DB
```

- Everything binds to loopback. The database's host port defaults to 55432, so it can't clash
  with a PostgreSQL already installed on 5432.
- The database password is never committed. The first `make dev` generates a random one into the
  git-ignored `.env` (`tools/local_env.py`), and compose refuses to start without it.
- Every process logs one redacting JSON line per entry. uvicorn runs with `log_config=None`, so
  its server and access logs go through the same handler.

## Consequences

- One `pyproject.toml` and one lockfile. Module boundaries are enforced by `import-linter`, not by
  packaging.
- The layout differs from the original spec §16. Under Q-15 the spec changes with the code, so S00
  rewrites spec §16 to show this layout, and links to this ADR, in the same change that creates it.
- Generating the API client turns API drift into a compile error in the web app.

## Alternatives considered

- **Spec layout literally, as a uv workspace with one member per package:** Faithful to the spec, but
  it means 9 or more `pyproject.toml` files and cross-member version management for no benefit at MVP
  scale.
- **Poetry:** It isn't installed. uv is faster and is already present.
- **Python 3.12 (system):** Works, but reaches end of life sooner. uv makes the interpreter version
  independent of the system Python.

## Revisit when

A module needs to be released or deployed independently.
