# ADR-0004 — Integration tests run on real PostgreSQL

- **Status:** Accepted (2026-12-01, S03). The S03 build step, approved by the PO, implements it as
  described below.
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
- **Locally and in CI:** A session-scoped pytest fixture starts a disposable container through
  `testcontainers`. It uses the same image, pinned by digest, as `compose.yaml`, and a tooling test
  checks that the two match. The container gets a random password. If `TEST_DATABASE_URL` is set,
  for example to a CI service container, that server is used instead. Its account needs `CREATEDB`.
- **Scratch databases:** Tests never use the server's own database. The harness creates uniquely
  named `foresight_test_<run id>_<n>` databases, where the run id is random, and drops them
  afterwards, even when setup fails. Runs that share a server never collide, including CI
  containers that reuse a PID.
- **Migrations:** The schema is created by running the Alembic migrations, never `create_all`, so the
  migrations themselves are tested.
- **Isolation:** Each test runs in a transaction that is rolled back. Repositories write through
  savepoints, so a test can provoke a refused write and carry on. Tests that need real commits, such
  as concurrency or crash-after-commit tests, use a fresh scratch database. Truncating isn't an
  option, because the append-only tables refuse `TRUNCATE` ([ADR-0005](0005-versioned-append-only-records.md)).
- **Drift:** Integration tests compare the migrated schema with the models in two ways:
  - Alembic's `compare_metadata`;
  - PostgreSQL's own constraint and index definitions, compared with a scratch database built from
    the models by `create_all`. That catches check constraints and partial-index predicates,
    which autogenerate can't see.

  `create_all` is used only to build this comparison oracle.
- **Unit tests** never touch a database. They use in-memory fakes of the repository ports.
- **Markers:** `tests/conftest.py` marks every test under `tests/integration` as `integration`, so
  none can be left unmarked. `pytest -m "not integration"` runs fast with no Docker. `make test`
  runs everything.

## Consequences

- Integration tests require Docker. Docker is already installed and is used by `make dev`.
  They fail, rather than skip, when no server is available, so a missing database can't pass for
  green.
- testcontainers starts its reaper container (Ryuk, `testcontainers/ryuk`, tag-pinned by
  testcontainers). Ryuk removes the PostgreSQL container even if pytest is killed, which means it
  mounts the Docker socket.
- testcontainers publishes the container port on every host interface. The container exists
  only for the session, holds synthetic data only, and has a random password.
- About 5 seconds of container start-up per session. The whole S03 integration suite runs in under
  10 seconds.

## Alternatives considered

- **SQLite in-memory:** Its semantics are wrong for this system.
- **A shared long-lived dev database:** Leaves state behind between runs, and tests become order-dependent.

## Revisit when

The test suite's runtime becomes a bottleneck. Template databases or parallel workers would be the next
step.
