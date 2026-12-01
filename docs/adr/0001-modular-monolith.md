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

One deployable Python codebase is split into modules with a strict layering. Two levels of contract
enforce the layering:

- **Coarse contracts** (`layers`, `forbidden`): run with `import-linter` in `make check`.
- **Fine contracts** (the "may import" list for each domain module): added to the `import-linter`
  config as each module is created. A new edge in the domain graph needs an update to this ADR.

```mermaid
flowchart TD
    subgraph Entrypoints[entrypoints: compose the system]
        API[api]
        WRK[worker]
        CLI[cli]
    end
    subgraph Infra[infrastructure implementations]
        PER[persistence]
        ADP["*.adapters (source adapters, LLM providers, HTTP, snapshot store)"]
    end
    subgraph Domain[domain services]
        EVI[evidence]
        SIG[signals]
        FOR[forecasting]
        EVA[evaluation]
        REP[reporting]
        FOS["foresight (P2)"]
        SIM["simulation (P3)"]
    end
    CORE[core: types, ports, clock, config, errors]

    Entrypoints --> Infra
    Entrypoints --> Domain
    Infra --> Domain
    Infra --> CORE
    Domain --> CORE
    SIG --> EVI
    FOR --> EVI
    FOR --> SIG
    EVA --> FOR
    REP --> EVI & SIG & FOR & EVA
    FOS --> EVI & SIG & FOR
    SIM --> FOS
```

These are the rules that `import-linter` enforces:

1. `core` imports only the standard library and `pydantic`. It never imports any other project module.
2. Domain modules never import `persistence`, any `adapters` subpackage, `entrypoints`, or
   infrastructure libraries: `sqlalchemy`, `httpx`, `fastapi`, provider SDKs and `boto3`. They depend
   on ports, defined as `Protocol` classes, that live in `core` or in the owning domain module.
3. Only the domain-to-domain edges shown in the diagram are allowed. Cycles are forbidden.
4. `persistence` and the `*.adapters` subpackages implement ports. They never import `entrypoints`.
5. Nothing imports `entrypoints`. Entrypoints are the only place where concrete implementations are
   wired together, by constructor injection. There is no service locator and no global mutable state.
6. Domain packs (`domain_packs/`) are configuration and data, loaded through a port. Core code doesn't
   branch on a domain-pack name.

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
