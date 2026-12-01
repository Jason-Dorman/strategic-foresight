# Data Model — as implemented

The **target** data model is spec §10. This file describes **what actually exists in the database**,
so it must change in the same change as every migration (rule 3 in [CLAUDE.md](../CLAUDE.md)). The
Alembic migrations in `src/foresight_engine/persistence/migrations/` are the source of truth. If this
file and the migrations disagree, fix this file.

## Conventions (apply to every table)

- **Keys:** UUID primary keys. All timestamps are `timestamptz` and stored in UTC.
- **Typed columns:** Probabilities, timestamps and identities are typed columns with check constraints.
  JSONB is used only for versioned structured model inputs and outputs.
- **Append-only:** These tables are never updated in place:
  - observations
  - evidence versions
  - question versions after approval
  - forecast revisions
  - resolution events
  - audit events
  - scores (recomputed per metric version, never overwritten)

  Corrections create new rows.
- **Missing values:** A missing value is stored distinct from zero.

## Implemented tables

_None yet. Tables are added starting at S03 ([BUILD-PLAN](BUILD-PLAN.md))._

For each table, add an entry in this format:

```text
### <table> (since Sxx, migration <revision id>)
Purpose:
Key columns:
Constraints and indexes enforcing invariants:
Append-only / mutability rules:
Deviations from spec §10.2: none | <description + ADR link>
```

## Entity relationships (implemented subset)

_Starting at S03, add a Mermaid `erDiagram` here. Keep it limited to the tables that actually exist.
The full target diagram is in spec §10.1._

## Point-in-time rules (from S04)

_Document the implemented eligibility rules, the order of tombstone handling, and the conversion of
date-only releases here once S04 is done._

## Deviations from spec §10

_None._
