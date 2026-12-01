# ADR-0001 — Modular monolith with enforced dependency direction

- **Status:** Accepted (2026-11-30). This decision comes directly from spec §4.1, §4.2 and §16.
- **Deciders:** PO (via the spec), Claude
- **Spec references:** §4.1, §4.2, §16
- **Related questions:** Q-02 (physical layout)

## Context

The spec calls for a modular monolith with workers that can each run on their own. Microservices are
ruled out: "the arrows represent logical dependencies, not a requirement for separate microservices".
All loops across layers have to go through persisted records and scheduled jobs. The spec also fixes
the dependency direction: "core contracts → no infrastructure dependencies; domain services → core
interfaces; persistence and adapters implement those interfaces; entrypoints compose the system."
Clocks, RNGs, repositories and external clients have to be injected so tests are deterministic.

[ENGINEERING-PRINCIPLES.md](../../ENGINEERING-PRINCIPLES.md) asks for low coupling, dependency inversion
and explicit dependencies. A dependency direction that nothing enforces erodes over time, so this one
is checked automatically.

## Decision

One deployable Python codebase is split into modules with a **strict layer order**. A module may
import only modules in layers below it, so there are no upward imports and no cycles.

```mermaid
flowchart TD
    E["entrypoints (api, worker, cli): compose the system"]
    P["persistence: implements repository ports"]
    R[reporting]
    V[evaluation]
    F[forecasting]
    S[signals]
    EV[evidence]
    C["core: types, ports, clock, config, errors"]
    A["*.adapters subpackages: source adapters, LLM providers, HTTP, snapshot store"]
    E --> P --> R --> V --> F --> S --> EV --> C
    E -->|wires in| A
    A -.->|implements ports of| EV
    A -.->|implements ports of| F
```

The arrows show the allowed import direction: each layer may import any layer beneath it.
`foresight` (P2) and `simulation` (P3) are placed in the order when they are created, and this ADR is
updated in the same change.

The configuration lives in `[tool.importlinter]` in `pyproject.toml`. `make check` runs it, and
`tests/tooling/test_import_contracts.py` proves that each rule rejects a violation. These are the
rules:

1. **Layers contract**, which is exhaustive:
   - `entrypoints` > `persistence` > `reporting` > `evaluation` > `forecasting` > `signals` >
     `evidence` > `core`.
   - Every subpackage of `foresight_engine` must appear in the order. An unlisted module would
     otherwise escape every rule, so `make check` fails until it is placed.
   - Nothing imports `entrypoints`.
   - Domain modules never import `persistence`.
   - `core` imports no other project module.
2. **External-package allow-lists** (custom contract `external_allowlist`):
   - `core` may import only the standard library, `pydantic` and `pydantic_settings`. The settings
     module lives in core (S01).
   - Domain modules may import only the standard library, `pydantic` and the analysis libraries
     approved in ADR-0002 (`numpy`, `pandas`, `scipy`, `statsmodels`).
   - The root package's own `__init__` may import only the standard library.
   - Infrastructure libraries (`sqlalchemy`, `httpx`, `fastapi`, provider SDKs, `boto3`, …) are used
     only in `*.adapters` subpackages, which are exempt, and in `persistence` and `entrypoints`.
   - The standard-library equivalents (`urllib.request`, `http.client`, `socket`, `ssl`,
     `subprocess`, `sqlite3`, `ctypes`, …) are banned everywhere by ruff `TID251`. They get a
     per-file exception only where an adapter genuinely needs one.
   - Domain code depends on ports instead, defined as `Protocol` classes in `core` or in the owning
     domain module.

   An allow-list, rather than a deny-list, makes every new dependency in domain code a visible,
   reviewed change to `pyproject.toml`.
3. **Adapters contract** (custom contract `adapter_isolation`):
   - Only `entrypoints` may import an adapters package. That excludes `persistence` and domain code,
     *including the adapter's own domain module*.
   - Other adapters packages may also import one.
   - An adapters package is any module path segment named `adapters`, at any depth. For example
     `evidence.adapters` and `evidence.sources.adapters` both count.

The built-in import-linter contract types can't express rules 2 and 3. A forbidden contract misses
imports from a package into its own sub-package, and it has no allow-list for external packages.
These two rules are therefore implemented as small custom contracts in `tools/import_contracts.py`.
4. **Composition:** Entrypoints are the only place where concrete implementations are wired together,
   by constructor injection. There is no service locator and no global mutable state.
5. **Domain packs:** `domain_packs/` holds configuration and data, loaded through a port. Core code
   doesn't branch on a domain-pack name.

Rules 4 and 5 are checked in code review. Rules 1–3 are checked automatically.

**Why a strict order rather than a hand-picked set of allowed module-to-module imports?** It enforces
the same direction with one contract, and it rules out cycles by construction. One consequence is that
a higher domain layer may import *any* lower one; evaluation may import evidence, for example. Use
code review to keep those imports necessary and minimal.

## Consequences

- Domain logic can be tested with fakes, with no DB, network or clock. Persistence is tested separately
  against real PostgreSQL (ADR-0004).
- Adding a source, provider or detector means adding an implementation of an existing port, which
  satisfies Open/Closed.
- There's some boilerplate for ports and wiring. That is accepted as the price of testability.
- If a worker pool ever needs to be separated out, that's a deployment change, not a rewrite.

## Alternatives considered

- **Microservices:** The spec rules them out for the MVP, and they add operational cost for a single
  operator.
- **Layering by convention only:** Without enforcement it erodes. Automated contracts are cheap.
- **Agent frameworks:** Spec §16 says to avoid premature agent frameworks. A bounded, typed function
  pipeline is enough.

## Revisit when

Measured load or isolation needs justify separate worker pools or services (spec §4.2 scale path).
