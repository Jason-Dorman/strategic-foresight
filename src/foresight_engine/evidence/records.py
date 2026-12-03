"""Evidence-layer records: sources, series, observation versions and evidence versions.

These are the domain values stored by the S03 schema (spec 5.2, 10.2; DATA-MODEL.md). Each one
validates its own invariants on construction. The database enforces the same invariants with
check constraints, so a record that bypasses this code is still refused.

Versioning (spec 5.2: "Source corrections create new versions; deletions produce tombstones"):

* An observation or evidence item is never changed once stored. A revision, correction or
  withdrawal is a new *version* with the next ``version`` number for the same item: the same
  (series, period) for an observation, or the same (source, upstream id) for evidence.
* ``version`` orders versions as the system stored them. It is not the order in which the
  source published them; point-in-time queries (S04) order by availability and vintage.
* A withdrawal is a version whose status is ``withdrawn`` (a tombstone).

Assumptions and limitations:

* Deciding the next version number and deduplicating a re-fetched item belong to central
  ingestion (``evidence.ingestion``, ADR-0007). The store only guarantees that a version
  identity is never stored twice.
* Observation periods are calendar dates, inclusive at both ends, because a period such as
  "March 2024" has no time zone. It is not a release date: release and revision instants are
  ``vintage_at`` and ``available_at`` in :class:`TimeProvenance`.
* Source lineage (``lineage_id``) is not stored yet. It arrives with S08 (PO decision Q-17),
  which decides how it relates to immutable evidence rows. Quarantine is not a status of these
  records but a record of its own (``evidence.quarantine``).
* Time zones are validated as IANA names when a record is built. The database only checks that
  a stored zone name is not blank, so a name written by raw SQL that ``zoneinfo`` doesn't know
  makes reads of that row fail loudly rather than guess a zone.
"""

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum
from uuid import UUID
from zoneinfo import ZoneInfo

from foresight_engine.core.digests import Sha256Digest
from foresight_engine.core.text import require_optional_text, require_text
from foresight_engine.core.timestamps import (
    AvailabilityConfidence,
    TimePrecision,
    UtcDateTime,
    iana_zone,
)

SOURCE_KEY_PATTERN = "^[a-z0-9][a-z0-9_.-]*$"
"""Source keys: lowercase letters, digits, ``_``, ``.`` and ``-``. Shared with the database."""

DOMAIN_PATTERN = "^[a-z][a-z0-9_]*$"
"""Domain names, which match domain-pack directory names (e.g. ``macro_us``)."""

WEB_URL_PATTERN = r"^https?://\S+$"
"""A link that may be shown to the operator: http or https, without whitespace."""

_SOURCE_KEY = re.compile(SOURCE_KEY_PATTERN)
_DOMAIN = re.compile(DOMAIN_PATTERN)
_WEB_URL = re.compile(WEB_URL_PATTERN)


class Cadence(StrEnum):
    """How often a source publishes, or how far apart a series' periods are. Persisted."""

    INTRADAY = "intraday"
    DAILY = "daily"
    WEEKLY = "weekly"
    BIWEEKLY = "biweekly"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    SEMIANNUAL = "semiannual"
    ANNUAL = "annual"
    IRREGULAR = "irregular"


class ContentKind(StrEnum):
    """What a source supplies. Persisted."""

    TIME_SERIES = "time_series"
    DOCUMENT = "document"


class RetrievalMethod(StrEnum):
    """How the system obtains a source's content. Persisted."""

    API = "api"
    FEED = "feed"
    MANUAL = "manual"
    """Entered by the operator, e.g. curated notes."""


class TrustTier(StrEnum):
    """How directly a source speaks for the information it carries. Persisted.

    A tier describes the source, not the truth of any one item; corroboration is judged on
    source lineage (S08).
    """

    PRIMARY = "primary"
    """The authority that produces the information, e.g. a statistical agency or central bank."""

    SECONDARY = "secondary"
    """An established outlet reporting or redistributing primary information."""

    TERTIARY = "tertiary"
    """Anything else, including aggregators and unverified reports."""


class RetentionPolicy(StrEnum):
    """What a source's license lets the system keep (spec 5.1, 15). Persisted.

    Enforced by central ingestion: only ``FULL_CONTENT`` keeps a snapshot
    (``evidence.snapshots.retention_permits_snapshot``).
    """

    METADATA_ONLY = "metadata_only"
    """Identifiers, timestamps, links and hashes only."""

    EXCERPTS = "excerpts"
    """Metadata plus permitted excerpts."""

    FULL_CONTENT = "full_content"
    """A complete snapshot of the content."""


class Transform(StrEnum):
    """A transformation that signal detectors may apply to a series (spec 5.5). Persisted.

    The level itself is always usable; these are the additional transforms a series' units
    and domain permit.
    """

    DIFFERENCE = "difference"
    PERCENT_CHANGE = "percent_change"
    LOG_CHANGE = "log_change"


class ObservationStatus(StrEnum):
    """What one observation version says about its period. Persisted.

    A missing value is stored as ``missing`` with no value, never as zero.
    """

    VALID = "valid"
    """The source reported a value."""

    MISSING = "missing"
    """The source reported the period but gave no value for it."""

    WITHDRAWN = "withdrawn"
    """A tombstone: the source withdrew the period's value. It suppresses earlier versions."""


class EvidenceStatus(StrEnum):
    """The state one evidence version records. Persisted."""

    VALID = "valid"
    WITHDRAWN = "withdrawn"
    """A tombstone: the source withdrew or deleted the item."""


@dataclass(frozen=True)
class SourcePolicy:
    """A source's license and the uses it permits (CLAUDE.md invariant 9)."""

    license: str
    retention: RetentionPolicy
    export_allowed: bool
    provider_transmission_allowed: bool
    """Whether content may be sent to an external model provider (spec 15)."""

    def __post_init__(self) -> None:
        require_text("license", self.license)


@dataclass(frozen=True)
class Source:
    """A registered origin of information, with its policy (spec 5.2 source metadata)."""

    id: UUID
    key: str
    name: str
    publisher: str
    domain: str
    content_kind: ContentKind
    retrieval_method: RetrievalMethod
    canonical_url: str | None
    trust_tier: TrustTier
    cadence: Cadence
    rate_limit_per_minute: int
    timezone: ZoneInfo
    """The zone in which the source states local dates and times (spec 5.3)."""
    policy: SourcePolicy
    enabled: bool

    def __post_init__(self) -> None:
        _require_named_zone("timezone", self.timezone)
        _require_match("key", self.key, _SOURCE_KEY)
        require_text("name", self.name)
        require_text("publisher", self.publisher)
        _require_match("domain", self.domain, _DOMAIN)
        _require_optional_web_url("canonical_url", self.canonical_url)
        if self.rate_limit_per_minute < 1:
            raise ValueError("rate_limit_per_minute must be at least 1")


@dataclass(frozen=True)
class Series:
    """A configured time series from a source, e.g. ``DFEDTARU`` from FRED."""

    id: UUID
    source_id: UUID
    upstream_key: str
    title: str
    frequency: Cadence
    unit: str
    geography: str
    allowed_transforms: frozenset[Transform]

    def __post_init__(self) -> None:
        require_text("upstream_key", self.upstream_key)
        require_text("title", self.title)
        require_text("unit", self.unit)
        require_text("geography", self.geography)


@dataclass(frozen=True)
class TimeProvenance:
    """When an item happened, appeared and was acquired, and how well that is known (spec 5.2).

    ``available_at`` is null when availability cannot be established, which makes the item
    ineligible for live forecasting (spec 5.3). It is never filled in from ``published_at`` or
    ``ingested_at``: those are different facts.
    """

    ingested_at: UtcDateTime
    """When this system acquired the item. Always known."""
    available_at: UtcDateTime | None = None
    availability_confidence: AvailabilityConfidence | None = None
    """How ``available_at`` was established; present exactly when ``available_at`` is."""
    published_at: UtcDateTime | None = None
    vintage_at: UtcDateTime | None = None
    original_timestamp_text: str | None = None
    """The source's timestamp exactly as written, before parsing."""
    time_precision: TimePrecision | None = None
    """The granularity of the source's timestamp; present exactly when its text is."""
    source_timezone: ZoneInfo | None = None
    """The zone used to interpret a local timestamp, when the text had no offset."""

    def __post_init__(self) -> None:
        if (self.available_at is None) != (self.availability_confidence is None):
            raise ValueError("availability_confidence is required exactly when available_at is set")
        if (self.original_timestamp_text is None) != (self.time_precision is None):
            raise ValueError(
                "time_precision is required exactly when original_timestamp_text is set"
            )
        require_optional_text("original_timestamp_text", self.original_timestamp_text)
        if self.source_timezone is not None:
            _require_named_zone("source_timezone", self.source_timezone)


@dataclass(frozen=True)
class ObservationPeriod:
    """The calendar period one observation describes, inclusive at both ends."""

    start: date
    end: date

    def __post_init__(self) -> None:
        if self.end < self.start:
            raise ValueError("an observation period cannot end before it starts")


@dataclass(frozen=True)
class ObservationVersion:
    """One version of one series value for one period. Never changed once stored."""

    id: UUID
    series_id: UUID
    period: ObservationPeriod
    version: int
    status: ObservationStatus
    value: Decimal | None
    """Present exactly when ``status`` is ``valid``. Never NaN or infinite."""
    unit: str
    provenance: TimeProvenance

    def __post_init__(self) -> None:
        _require_version(self.version)
        require_text("unit", self.unit)
        if (self.status is ObservationStatus.VALID) != (self.value is not None):
            raise ValueError("an observation has a value exactly when its status is 'valid'")
        if self.value is not None and not self.value.is_finite():
            raise ValueError("an observation value must be a finite number")


@dataclass(frozen=True)
class EvidenceVersion:
    """One version of a document-like item from a source. Never changed once stored."""

    id: UUID
    source_id: UUID
    upstream_id: str
    version: int
    status: EvidenceStatus
    content_hash: Sha256Digest
    document_type: str
    """The source's kind of document, e.g. ``press_release`` or ``speech``."""
    publisher: str
    license: str
    """The license that applied when this version was ingested."""
    extraction_method: str
    """The versioned procedure that produced this record, e.g. ``rss-v1``."""
    provenance: TimeProvenance
    title: str | None = None
    canonical_url: str | None = None
    snapshot_uri: str | None = None
    """Where the permitted snapshot is stored, if the source policy allows one."""
    event_time: UtcDateTime | None = None
    """When the described event occurred, if known. Distinct from publication."""

    def __post_init__(self) -> None:
        _require_version(self.version)
        for field, value in (
            ("upstream_id", self.upstream_id),
            ("document_type", self.document_type),
            ("publisher", self.publisher),
            ("license", self.license),
            ("extraction_method", self.extraction_method),
        ):
            require_text(field, value)
        require_optional_text("title", self.title)
        require_optional_text("snapshot_uri", self.snapshot_uri)
        _require_optional_web_url("canonical_url", self.canonical_url)


def _require_version(version: int) -> None:
    if version < 1:
        raise ValueError("version numbers start at 1")


def _require_match(field: str, value: str, pattern: re.Pattern[str]) -> None:
    if pattern.fullmatch(value) is None:
        raise ValueError(f"{field} must match {pattern.pattern}")


def _require_named_zone(field: str, zone: ZoneInfo) -> None:
    """Only a zone with a loadable IANA name can be stored and loaded again by that name.

    Limitation: a zone read from a file under another zone's name (``ZoneInfo.from_file(f,
    key="America/New_York")``) is not detected; it would be loaded back with the named rules.
    """
    if zone.key is None or not _is_loadable_zone_name(zone.key):
        raise ValueError(f"{field} must be a time zone loaded by its IANA name")


def _is_loadable_zone_name(key: str) -> bool:
    try:
        iana_zone(key)
    except ValueError:
        return False
    return True


def _require_optional_web_url(field: str, value: str | None) -> None:
    if value is not None:
        _require_match(field, value, _WEB_URL)
