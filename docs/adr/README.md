# Architecture Decision Records

An ADR records a significant technical decision: its context, the decision itself, and the
consequences. The [system spec](../strategic-foresight-system-spec.md) describes the system as built.
Following [Q-15](../OPEN-QUESTIONS.md#q-15--spec-amendment-policy), the spec changes with the code.
ADRs record *why* a significant decision was made: one the spec left open, or one that changed what
the spec said. When an ADR changes the design, the affected spec section is updated in the same change
and links to the ADR.

## When to write one

- A choice of technology, library or infrastructure that would be costly to reverse.
- A change to module boundaries, the dependency direction, or a persistence or API contract.
- Any deviation from the spec.
- Any decision the PO made that shapes the code.

## Process

1. Copy the template below to `NNNN-short-title.md`, using the next number.
2. Set the status to `Proposed`. If the decision belongs to the PO, ask the PO, and link the question
   in [OPEN-QUESTIONS.md](../OPEN-QUESTIONS.md).
3. Once the decision is approved, set the status to `Accepted` and record the date.
4. ADRs are never deleted. To replace one, write a new ADR and mark the old one
   `Superseded by ADR-NNNN`.
5. Add the ADR to the index below **in the same change**.

## Index

| ADR | Title | Status |
|---|---|---|
| [0001](0001-modular-monolith.md) | Modular monolith with enforced dependency direction | Accepted (spec §4, §16) |
| [0002](0002-repository-layout-and-toolchain.md) | Repository layout and toolchain | Accepted (Q-02) |
| [0003](0003-postgres-job-queue.md) | PostgreSQL-backed durable job queue | Accepted (spec §4.2, §12) |
| [0004](0004-integration-tests-on-real-postgres.md) | Integration tests run on real PostgreSQL | Accepted (S03) |
| [0005](0005-versioned-append-only-records.md) | Versioned, append-only observations, evidence and audit events | Accepted (S03) |
| [0006](0006-point-in-time-observation-retrieval.md) | Point-in-time observation retrieval | Accepted (S04, Q-18, Q-19) |
| [0007](0007-central-ingestion.md) | Central ingestion: envelopes, deduplication, quarantine, cursors and snapshots | Accepted (S05) |
| [0008](0008-hardened-http-fetching.md) | Hardened HTTP fetching on the standard library, pinned to checked addresses | Accepted (S05) |

## Template

```markdown
# ADR-NNNN — <Title>

- **Status:** Proposed | Accepted (YYYY-MM-DD) | Superseded by ADR-NNNN
- **Deciders:** PO, Claude
- **Spec references:** §x.y
- **Related questions:** Q-xx

## Context
What forces are at play? What does the spec say, and what does it leave open?

## Decision
What we will do, stated plainly.

## Consequences
What becomes easier or harder. The follow-up work this creates.

## Alternatives considered
Each option with the reason it was not chosen.

## Revisit when
The observable condition that should trigger reconsidering this decision.
```

Diagrams in ADRs use Mermaid.
