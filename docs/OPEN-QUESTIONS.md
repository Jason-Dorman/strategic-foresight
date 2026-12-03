# Open Questions — PO Decision Register

The Product Owner (PO) is the project operator. This file records every decision that belongs to the PO,
and is part of rule 4 in [CLAUDE.md](../CLAUDE.md): **ask, don't assume.**

How it works:

- Each question has a **proposed default**. A proposal is not a decision. Nothing that depends on a
  question gets built until the PO answers it.
- When the PO answers, record the answer and the date, set the status to `Answered`, and update every
  doc the answer affects. That includes ADRs, the [build plan](BUILD-PLAN.md) and `.env.example`.
- New questions that come up during the build are added here with the next ID, and then put to the PO.
- Spec §19 lists the operator decisions needed before production: Q-04, Q-05, Q-07, Q-10, Q-11, Q-09,
  Q-13 and Q-14. The spec notes that none of them blocks local work that uses fixtures.

## Summary

| ID | Question | Blocks | Status |
|---|---|---|---|
| Q-01 | Version control and remote hosting | S00 | Answered |
| Q-02 | Toolchain, versions and repository layout | S00 | Answered |
| Q-03 | Commit and branch policy for Claude | S00 | Answered |
| Q-04 | LLM provider and model | S15 | Open |
| Q-05 | LLM spend caps | S15 | Open |
| Q-06 | Operator authentication approach | S07 | Open |
| Q-07 | Deployment location for P0/P1 | S22 | Open |
| Q-08 | FRED API key | S06 (live smoke test only) | Open |
| Q-09 | Initial series shortlist | S06 | Open |
| Q-10 | Initial official release feed(s) | S08 | Open |
| Q-11 | Daily run and brief delivery time | S20 | Open |
| Q-12 | Claim extraction in P1: curated-only or LLM-assisted | S12 / S16 | Open |
| Q-13 | Initial live question set (≥ 10) | S23 | Open |
| Q-14 | Resolution reviewer | S18, S23 | Open |
| Q-15 | Spec amendment policy | Process (from S00) | Answered |
| Q-16 | Public visibility and container images | Q-07 / S22 | Deferred |
| Q-17 | Defer `evidence.lineage_id` from S03 to S08 | S03, S08 | Answered |
| Q-18 | Replay eligibility of versions ingested before the cutoff | S04 | Answered |
| Q-19 | Confidence label for archival date-only vintages (ALFRED) | S06 | Answered |
| Q-20 | History of source policy changes | S06 | Answered |

---

## Q-01 — Version control and remote hosting

The project folder isn't a git repository yet. The per-step code review (rule 2) needs a diff, so
version control is needed from S00.

- **Proposed default:**
  - `git init` with `main` as the default branch.
  - A **private** GitHub repository as the remote.
  - GitHub Actions for CI.
- **Need from PO:**
  - Confirm the proposal, or name another host.
  - The repository name. The spec calls it `foresight-engine`; the folder is `strategic-foresight`.
- **Answer (2026-11-30):** The PO initialized the repository and pushed it to GitHub as
  `Jason-Dorman/strategic-foresight`, with `main` as the default branch. CI uses GitHub Actions. S00 no
  longer needs to run `git init`.

## Q-02 — Toolchain, versions and repository layout

See [ADR-0002](adr/0002-repository-layout-and-toolchain.md).

- **Proposed default:**
  - **Python:** 3.13, managed by `uv`. 3.14 is acceptable if every dependency ships wheels for it.
  - **Python tools:** ruff, mypy (strict), pytest with hypothesis, import-linter.
  - **Web:** Node 24 LTS (22 is installed; it leaves maintenance in April 2027), pnpm, Next.js with
    TypeScript strict, Vitest, and Playwright from S21.
  - **Database:** PostgreSQL 17 in Docker.
  - **Layout:** A single Python package, `src/foresight_engine/`, instead of the spec's
    `apps/api`, `apps/worker` and `packages/*` directories. The module boundaries are unchanged.
    `apps/web` stays as the spec has it.
- **Need from PO:** Approve the proposal, or name changes. The layout deviates from spec §16, so it
  needs explicit approval.
- **Answer (2026-11-30):** Approved as proposed, both the toolchain and the layout.
  [ADR-0002](adr/0002-repository-layout-and-toolchain.md) is Accepted. Spec §16 is updated to the
  `src/foresight_engine/` layout in S00, in the same change that creates that layout (Q-15).

## Q-03 — Commit and branch policy for Claude

The engineering principles say "commit frequently". Claude's default is to commit only when asked.

- **Proposed default:**
  - One branch per build step: `step/sNN-short-name`.
  - Claude commits on that branch as it works, then runs the code review.
  - The PO merges to `main`, or tells Claude to.
  - Claude never pushes or force-pushes without being asked.
- **Need from PO:**
  - Standing permission for Claude to commit at checkpoints within a step.
  - Who merges.
  - Whether Claude may push.
- **Answer (2026-11-30):** The PO commits, pushes and merges. Claude:
  - never runs `git commit`, `git push`, merges, or branch creation and switching;
  - leaves each step's work as uncommitted changes in the working tree;
  - reviews the uncommitted diff against `HEAD` (rule 2);
  - at the end of a step, tells the PO the step is ready and gives a suggested commit message.

  Read-only git commands, such as `status`, `diff` and `log`, are fine.

## Q-04 — LLM provider and model

Spec §4.2 calls for one hosted provider behind a provider-neutral adapter. Until S15, everything uses a
fake client.

- **Proposed default:** Choose at S15 after a short comparison of quality on structured output, cost,
  latency, data-retention terms and training cutoff. No provider is locked in.
- **Need from PO:**
  - Your preferred provider and model.
  - Any constraint on sending source content to a provider.
- **Answer:** —

## Q-05 — LLM spend caps

- **Proposed default:** The planning ceilings in spec §15: **$3/day and $75/month**. Each is a hard
  preflight cutoff, and calls are refused once the cap is reached.
- **Need from PO:** Confirm the caps or set new ones, and choose what happens when a cap is reached.
  The spec's default is to degrade to a baseline-only forecast and the template brief.
- **Answer:** —

## Q-06 — Operator authentication approach

Spec §11 and §15 require authentication for a single operator, on every research endpoint.

- **Proposed default:**
  - **Local:** One operator account, with an argon2 password hash supplied through the environment.
    Sign-in creates an HTTP-only, secure session cookie.
  - **API:** Accepts the same session, or a bearer token for scripts.
  - **Hosted later:** Put the app behind an identity-aware proxy or OIDC.
- **Need from PO:** Approve the proposal, or say whether you already have an identity provider you
  want to use from the start.
- **Answer:** —

## Q-07 — Deployment location for P0/P1

- **Proposed default:** Local only (Docker Compose on this workstation) through the P1 gate. Hosting on
  AWS with Terraform comes later, after budget alerts are set up (spec §15). This choice determines the
  backup and restore design in S22.
- **Need from PO:** Confirm local-only, or name the target environment.
- **Answer:** —

## Q-08 — FRED API key

- **Proposed default:** Tests use recorded fixtures and never call FRED. A real key is only needed for
  live syncs and the opt-in smoke test. The PO registers the key and places it in the local `.env`,
  which is never committed.
- **Need from PO:** Register a key before S06's live verification. Don't paste the key into chat.
- **Answer:** —

## Q-09 — Initial series shortlist (10–20 series)

- **Proposed default (to be checked against FRED terms before use):**
  - **Policy rate:** upper bound of the fed funds target range (`DFEDTARU`).
  - **Inflation:** `CPIAUCSL`, `PCEPI`.
  - **Labour:** `UNRATE`, `PAYEMS`, `ICSA`.
  - **Growth:** `GDPC1`, `INDPRO`.
  - **Rates:** `DGS2`, `DGS10`, `T10Y2Y`.
  - **Money and balance sheet:** `M2SL`, `WALCL`.
  - **Credit:** a credit-spread series, but only if its license permits retention.

  Some FRED series are third-party copyrighted. A series is excluded if its terms don't allow
  retention.
- **Need from PO:** Approve or edit the list, and say which series matter most to your research.
- **Answer:** —

## Q-10 — Initial official release feed(s)

- **Proposed default:** Federal Reserve press releases (RSS). A second candidate is the BLS release
  schedule. Both are US-government publications, but their terms must still be confirmed before S08.
- **Need from PO:** Approve, or choose other feeds.
- **Answer:** —

## Q-11 — Daily run and brief delivery time

- **Proposed default:**
  - The sync starts at about 06:00 `America/New_York`.
  - The brief is published by 08:00 ET.
  - Scheduled releases that arrive after the cutoff go into the next run.
- **Need from PO:** Your preferred brief time and timezone.
- **Answer:** —

## Q-12 — Claim extraction in P1

Spec §5.4 calls for claims to be extracted with constrained schemas. Extraction with an LLM needs the
gateway built in S15.

- **Proposed default:** Until S15, the only claims are curated ones from operator notes. LLM-assisted
  extraction is added as a follow-up step after S16, with claims marked as model-extracted and needing
  review.
- **Need from PO:** Approve, or defer LLM extraction to P2.
- **Answer:** —

## Q-13 — Initial live question set (≥ 10 questions)

- **Proposed default:** Claude drafts candidate questions from the configured series and the Fed
  calendar. They should resolve within weeks to months, cover a mix of horizons and baseline types,
  and each has a verified resolution authority. The PO approves each one.
- **Need from PO:** The themes you most want forecasts on, and the final approval of each question.
- **Answer:** —

## Q-14 — Resolution reviewer

- **Proposed default:** The PO, as sole operator, confirms every resolution. Nothing resolves
  automatically.
- **Need from PO:** Confirm.
- **Answer:** —

## Q-15 — Spec amendment policy

Rule 3 requires docs to stay in lockstep with the code. The spec is the target design.

- **Proposed default:**
  - The spec is **not** edited silently.
  - An implementation decision that refines or deviates from the spec gets an ADR first.
  - The relevant spec section then gets a short "See ADR-NNNN" note, and the change-log line at the
    top of the spec is bumped.
  - A change to scope or a non-goal always needs explicit PO approval.
- **Need from PO:** Approve, or say that the spec stays frozen and ADRs alone record deviations.
- **Answer (2026-11-30):** **The spec changes with the code.** When implementation forces a change to
  what the spec describes, update the affected spec sections in the same change as the code, so the
  spec always matches what is built.
  - Significant architectural decisions still get an ADR (see the ADR README). The spec section then
    links to it.
  - Changes to scope, non-goals or requirements still need PO approval first (rule 4). Code may only
    "force" a spec change inside the scope the PO has already agreed.

## Q-16 — Public visibility and container images

The PO may later host the system as a personal website. The spec defines a private,
single-operator tool (§2, §11, §15): research endpoints need authentication, there's no public
research API, and nothing is published until it is manually exported. Some sources' licences also
limit public redistribution.

- **Proposed default:**
  - Keep the spec as it is.
  - Build Dockerfiles for the API, worker and web app, plus a CI job that builds them, once Q-07
    is answered.
- **Need from PO:**
  - Which parts, if any, should be publicly visible.
  - When to add container images.
- **Answer (2026-12-01):** **Deferred.** Keep building to the spec as it stands. The PO will
  decide what should be public, and how it is deployed, once the product is usable. Until then:
  - nothing is built for public access;
  - no container images are added for the API, worker or web app;
  - S02's process model (`make dev`) stays as it is.

## Q-17 — Defer `evidence.lineage_id` from S03 to S08

Spec §10.2 lists `lineage_id` on `evidence`, with a lineage index. S03 makes evidence rows
immutable (ADR-0005). The lineage clustering in S08 is a *second pass* after ingestion (spec §5.4),
so it can't write a lineage into rows that already exist. A column added now would either stay
empty forever, or force S08 into one particular design before anyone has worked on it.

- **Proposed default:** Leave `lineage_id` out of the S03 schema. S08 adds lineage when it builds
  clustering, either assigned at insert time or as a separate append-only assignment table, and
  updates spec §10.2 in the same change. Until then, spec §10.2 and DATA-MODEL.md record the
  deferral.
- **Need from PO:** Approve the deferral, or ask for a `lineage_id` column in S03.
- **Answer (2026-12-01):** **Defer to S08**, as proposed. S03 ships without `lineage_id`. S08
  designs lineage storage together with clustering, and updates spec §10.2, DATA-MODEL.md and
  ADR-0005 in the same change.

## Q-18 — Replay eligibility of versions ingested before the cutoff

Spec §5.3 says: "For historical replay, later ingestion is permitted only if the exact version is
verifiably available by T". Read literally, only versions ingested *after* the cutoff need
`verified` availability, and versions the system already held at T follow the live rule. The
build plan (S04: "It requires verified availability") and the glossary ("archived versions whose
availability has been verified") read as if *every* replayed version must be `verified`.

The two readings differ only for a version that was ingested by T, became available by T, and has
`publisher_stated` or `conservative_estimate` availability. Live mode admits it. Under the strict
reading, replay at the same T does not.

- **Proposed default:** follow spec §5.3. Replay admits a version when `available_at <= T` and
  either `ingested_at <= T` or `availability_confidence = 'verified'`. Replay at T is then live at T
  plus verified archival versions ingested later, so it never sees less than live did.
- **Need from PO:** the spec reading, or the strict reading (every replayed version `verified`).
- **Answer (2026-12-01):** **The spec §5.3 reading**, as proposed. Replay admits a version when
  `available_at <= T` and either `ingested_at <= T` or `availability_confidence = 'verified'`.
  Implemented in S04 (`evidence/point_in_time.py`); the build plan's S04 scope and the glossary's
  "Mode" entry are worded to match.

## Q-19 — Confidence label for archival date-only vintages (ALFRED)

ALFRED records each vintage by date only (`realtime_start`). S06 will store its availability as
the conservative end of that day in the release time zone (spec §5.3). The current
`AvailabilityConfidence` values describe two different things: `verified` means "from the
publishing authority or an archival record", and `conservative_estimate` means "derived from
coarser data, such as the end of day for a date-only release". An ALFRED vintage is both. The
choice decides whether ALFRED versions ingested after a cutoff are usable in historical replay
(Q-18): replay requires `verified` for those.

- **Proposed default:** label archival vintage dates `verified`, with `time_precision = 'day'` and
  the conservative end-of-day `available_at`. Precision is already recorded separately.
  `conservative_estimate` stays for dates that come from neither the authority nor an archive.
  S06 records this in its adapter docs and updates the `AvailabilityConfidence` docstrings.
- **Need from PO:** confirm, or keep ALFRED vintages `conservative_estimate` (then replay can't use
  ALFRED versions ingested after the cutoff).
- **Answer (2026-12-01):** **`verified` with day precision**, as proposed. An archival vintage date
  is `verified`, with `time_precision = 'day'` and the conservative end-of-day `available_at`.
  `conservative_estimate` is for dates that come from neither the authority nor an archive. The
  `AvailabilityConfidence` docstrings were updated in S04; S06 applies the rule in the ALFRED
  adapter and its docs.

## Q-20 — History of source policy changes

Raised by the S05 code review. The `sources` table is mutable (S03, ADR-0005): registering a
changed `sources.toml` overwrites the source's policy in place and records a `source.updated`
audit event. Audit events carry identifiers only, and sources have no versions, so the policy
in force at an earlier time (retention, export, provider transmission) can't be reconstructed.
Today that is partly covered: each evidence version records the licence it was ingested under,
and a refused snapshot is audited per version. Export (S21) and provider transmission (S15) will
decide from the current policy, and an audit of "was this allowed at the time?" needs history.

- **Proposed default:** an append-only `source_policy_versions` table (policy fields plus
  `effective_at`), written by source registration, with the `source.registered` and
  `source.updated` audit events pointing at the before and after policy versions. Built in
  S06, before the first real source is registered. No policy change can happen before then.
- **Need from PO:** when to build it (S06 as proposed, now in S05, or later with S15), or
  accept the current audit trail.
- **Answer (2026-12-02):** **Build it in S06**, as proposed, before the first real source is
  registered: an append-only `source_policy_versions` table written by source registration,
  with the registration audit events pointing at the before and after policy versions. Added to
  S06 scope in the build plan.
