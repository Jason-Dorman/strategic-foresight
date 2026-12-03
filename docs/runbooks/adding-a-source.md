# Runbook — Adding a source

How to register a new source in a domain pack and write the adapter that reads it. The design is
[ADR-0007](../adr/0007-central-ingestion.md) (central ingestion) and
[ADR-0008](../adr/0008-hardened-http-fetching.md) (fetching). Spec §5.1–§5.4 and §15 are the
requirements.

Before you start, check that the PO has approved the source and its licence terms (rule 4 in
[CLAUDE.md](../../CLAUDE.md)): a source, its retention and its provider-transmission permission
are PO decisions.

## 1. Declare the source in its domain pack

Each pack is a directory under `domain_packs/`; its name is the domain (for example
`macro_us`). Sources are listed in `domain_packs/<pack>/sources.toml`:

```toml
[[sources]]
key = "fred"                          # lowercase slug, unique across all packs
name = "FRED"
publisher = "Federal Reserve Bank of St. Louis"
content_kind = "time_series"          # time_series | document
retrieval_method = "api"              # api | feed | manual
canonical_url = "https://fred.stlouisfed.org"
trust_tier = "primary"                # primary | secondary | tertiary
cadence = "daily"                     # intraday … annual, or irregular
rate_limit_per_minute = 60            # request starts are spaced evenly at this rate
timezone = "America/Chicago"          # IANA zone the source writes local times in
enabled = true
adapter = "fred"                      # the adapter implementation's name
allowed_hosts = ["api.stlouisfed.org"]  # exact host names the HTTP client may contact

[sources.policy]                      # every field is required; there are no defaults
license = "FRED terms of use"
retention = "metadata_only"           # metadata_only | excerpts | full_content
export_allowed = false
provider_transmission_allowed = false
```

The values above are an illustration of the format, not a decision about FRED (that is S06,
Q-08 and Q-09).

- **Retention** decides what is kept. Only `full_content` keeps a snapshot of what was fetched.
  `metadata_only` and `excerpts` keep identifiers, timestamps, links and hashes; each refused
  snapshot is audited (`snapshot.retention_refused`). Excerpt storage does not exist yet.
- **`allowed_hosts`** are matched exactly: list every host the source redirects to. Only HTTPS
  on port 443 is fetched, and only from public addresses (ADR-0008).
- Unknown keys, a missing policy field, a bad zone or a non-hostname in `allowed_hosts` make the
  whole file invalid. The error names the pack and the field.
- Registration (`register_sources`) adds new sources and updates changed ones in one audited
  transaction. Removing a source from the file leaves its row as it was; set
  `enabled = false` to stop ingesting from it.

## 2. Write the adapter

An adapter lives in `src/foresight_engine/evidence/adapters/` and implements the
`SourceAdapter` protocol (`evidence/adapter.py`). It receives a `HttpClient` and any
credentials by injection from the entrypoint; it never reads settings, the clock or the
database itself.

| Method | Does | Must not |
|---|---|---|
| `discover(cursor, window)` | List items to fetch after `cursor` (`None` on the first sync), and return the next cursor. A source that doesn't page returns the same cursor, e.g. `""`. Build each item's reference from the source's id with `reference_from(...)`, which escapes characters a reference may not hold. | Fetch content, or put raw source text in a reference or cursor. |
| `fetch(item)` | Retrieve one item's bytes through the injected `HttpClient`. | Parse, or retry a refused fetch. |
| `normalize(raw)` | Turn the bytes into envelopes. Pure: no I/O, no clock. | Decide ids, versions, licences, `ingested_at`. |
| `healthcheck()` | A cheap probe, reporting healthy or not, without credentials in the detail. | Ingest anything. |

### Envelopes

`normalize` returns envelopes from `evidence/envelopes.py`:

| Envelope | For | Notes |
|---|---|---|
| `EvidenceDocument` | One version of a document | `content` is the canonical text: it is hashed, never stored. `publisher` only when not the source itself. |
| `EvidenceWithdrawal` | The source withdrew a document | Stored as a tombstone; ignored if the item was never stored. |
| `ObservationReport` | One series value for one period | `value=None` reports the period without a value (`missing`, never zero). `unit` must equal the registered series' unit. |
| `ObservationWithdrawal` | The source withdrew a period's value | Stored as a tombstone. |

Times go in `ReportedTimes` **as the source wrote them**:

- `availability`: when this exact version became public, and where that time comes from
  (`verified`, `publisher_stated`, `conservative_estimate`). Leave it out when it can't be
  established; never copy `published` into it. An archival vintage date (ALFRED) is `verified`
  (Q-19).
- `published` and `vintage` (series values), and `event_time` on documents.
- A version is matched to stored versions by its as-of times (availability and vintage). Give a republication, restoration or
  correction its own time when the source provides one; a change without new times is stored
  only if it differs from the latest version with those times. Zone names must be IANA names;
  host-dependent names such as `localtime` are refused.
- Accepted forms: ISO 8601 dates and date-times (with or without an offset), and RFC 5322 dates
  with a zone. A date means the conservative end of that day in the zone. A local time without
  an offset is read in `StatedTime.timezone`, else the source's `timezone`; if it falls in the
  hour repeated when clocks go back, the item is quarantined. Give the offset in the text when
  the source provides one.

### What ingestion does with your output

Ingestion revalidates every envelope, parses the times, and then stores a new version,
acknowledges a duplicate, or quarantines the item with a reason (`quarantined_items`). A
re-fetch of something already stored is acknowledged, not stored again, so an adapter can
safely return its whole window every time. A refused fetch (`FetchRefusedError`) or an exception
from `normalize` quarantines the item; any other `fetch` error fails the sync, which is retried
with nothing written and the cursor unchanged.

## 3. Test it

- **Unit tests** use recorded responses under `tests/fixtures/<source>/` (public data only,
  credentials stripped) and a fake `HttpClient`. Never the network.
- **Ingestion tests** can drive the adapter through `IngestionService` on the in-memory store
  (`tests/in_memory.py`), as `tests/unit/evidence/ingestion/test_service.py` does with the
  scripted adapter (`tests/fake_adapter.py`).
- An opt-in live smoke test (`make smoke`, from S06) may call the real source.

## 4. Wire it

Entrypoints build the source's client from its definition: a `FetchPolicy` with the source's
`allowed_hosts`, `RequestSpacing` at its `rate_limit_per_minute`, the `SystemResolver`, and
`PinnedHttpsTransport.system()`. They map the definition's `adapter` name to the adapter's
factory and pass the client in. `make ingest` does this from S06.
