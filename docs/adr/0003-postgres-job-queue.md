# ADR-0003 — PostgreSQL-backed durable job queue

- **Status:** Accepted (2026-11-30). This decision comes from spec §4.2 and §12. Implementation details
  are finalised in S09.
- **Deciders:** PO (via the spec), Claude
- **Spec references:** §4.2 (jobs row), §12, §10.2 (`job_runs`)

## Context

The workload is a single operator, a daily pipeline and a few ad-hoc jobs. The spec chooses "PostgreSQL
job table, lease-based worker; one cron scheduler" and rules out Kafka and managed queues for the MVP.
Jobs must be at-least-once with idempotent writes. They also need lease renewal, reclaiming of expired
leases, capped attempts, dead-letter status and audited manual replay.

## Decision

- `job_runs` is both the queue and the ledger. A row is unique per `idempotency_key`.
- A worker claims a job in a single transaction:
  `SELECT … WHERE status='queued' AND run_after <= now() ORDER BY priority, run_after FOR UPDATE SKIP LOCKED LIMIT 1`.
  It then sets `status='running'`, `lease_expires_at` and increments `attempts`.
- Long jobs renew their lease. A reaper requeues jobs whose lease has expired, until `max_attempts` is
  reached. After that the job goes to `dead_letter`.
- Retries use exponential backoff with jitter. Durations use a monotonic clock, and audit timestamps use
  wall-clock UTC.
- Handlers are idempotent. Their side effects use natural or idempotency keys, so a crash after commit
  followed by a retry produces no duplicate (A09).
- Every job is interruptible between bounded external calls, and checks the kill switch before any
  network or model call.
- A single scheduler process enqueues cron jobs (in `America/New_York` per config). It uses
  deterministic idempotency keys, such as `sync_source:<source>:<date>`, so a duplicate enqueue does
  nothing.

```mermaid
stateDiagram-v2
    [*] --> queued
    queued --> running: claimed (SKIP LOCKED + lease)
    running --> succeeded: commit
    running --> queued: failure, attempts < max (backoff)
    running --> queued: lease expired (reaper)
    running --> dead_letter: attempts exhausted
    dead_letter --> queued: audited manual replay
    succeeded --> [*]
```

## Consequences

- There's no extra infrastructure, and job state lives in the same transactional store as the results.
- Throughput is limited by PostgreSQL, which is far beyond MVP needs.

## Alternatives considered

- **Celery or RQ with Redis:** An extra service, and weaker transactional coupling with the results.
- **Prefect or another managed orchestrator:** This is the spec's scale path, for when DAGs become complex.

## Revisit when

Pipeline DAGs become complex enough that hand-written orchestration is a maintenance burden, or job
volume degrades database performance.
