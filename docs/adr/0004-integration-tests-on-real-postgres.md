# ADR-0004 — Integration tests run on real PostgreSQL

- **Status:** Proposed. To be accepted at S03.
- **Deciders:** PO, Claude
- **Spec references:** §16 ("integration tests against an ephemeral PostgreSQL instance"), §18

## Context

Correctness depends on PostgreSQL-specific behaviour:

- `timestamptz` semantics;
- check constraints, including the dossier XOR constraint;
- partial and unique indexes;
- `DISTINCT ON`;
- `FOR UPDATE SKIP LOCKED`;
- full-text search;
- triggers that keep tables append-only.

SQLite or mocked repositories would let exactly the bugs this system must prevent go undetected:
temporal leakage, duplicate versions and double-claimed jobs.

## Decision

- **Database:** Integration and acceptance tests that touch persistence run against real PostgreSQL, at
  the same major version as production (ADR-0002).
- **Locally:** A session-scoped pytest fixture starts a disposable container through `testcontainers`.
  If `TEST_DATABASE_URL` is set, for example to a CI service container, it uses that instead.
- **Migrations:** The schema is created by running the Alembic migrations, never `create_all`, so the
  migrations themselves are tested.
- **Isolation:** Each test runs in a transaction that is rolled back. Tests that need real commits, such
  as concurrency or crash-after-commit tests, use a fresh database or truncate the tables afterwards.
- **Unit tests** never touch a database. They use in-memory fakes of the repository ports.
- **Markers:** `pytest -m "not integration"` runs fast with no Docker. `make test` runs everything.

## Consequences

- Integration tests require Docker. Docker is already installed and is used by `make dev`.
- Slower than SQLite, but the results can be trusted.

## Alternatives considered

- **SQLite in-memory:** Its semantics are wrong for this system.
- **A shared long-lived dev database:** Leaves state behind between runs, and tests become order-dependent.

## Revisit when

The test suite's runtime becomes a bottleneck. Template databases or parallel workers would be the next
step.
