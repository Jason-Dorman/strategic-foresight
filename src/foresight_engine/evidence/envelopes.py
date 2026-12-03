"""Typed envelopes: what a source adapter's ``normalize`` returns (spec 5.2).

An envelope describes one item exactly as the source reported it. It never carries anything
central ingestion decides: no record id, version number, ``ingested_at``, license or snapshot
location. Ingestion validates the envelope again, parses its timestamps, deduplicates it and
stores a versioned record, or quarantines it with a reason.

There are four kinds, told apart by ``kind``:

* :class:`EvidenceDocument`: a document-like item (press release, speech, filing).
* :class:`EvidenceWithdrawal`: the source withdrew or deleted a document (a tombstone).
* :class:`ObservationReport`: one series value for one period; ``value=None`` reports the
  period without a value (stored as ``missing``, never as zero).
* :class:`ObservationWithdrawal`: the source withdrew a period's value (a tombstone).

All of their content is untrusted remote data (spec 5.4). The models are strict (no type
coercion), frozen and closed (unknown fields are refused), and a model instance is validated
again whenever it is validated, so an envelope built with ``model_construct`` can't skip the
checks. Text fields are bounded in length; single-line fields refuse control characters.
"""

import re
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from foresight_engine.core.text import (
    has_unsafe_display_characters,
    has_unsafe_identifier_characters,
)
from foresight_engine.core.timestamps import AvailabilityConfidence, iana_zone
from foresight_engine.evidence.records import WEB_URL_PATTERN

MAX_CONTENT_CHARACTERS = 16 * 1024 * 1024
"""Largest canonical content accepted for hashing. Fetches are bounded in bytes before this."""

MAX_DECIMAL_EXPONENT = 1000
MAX_DECIMAL_DIGITS = 1000
"""Bounds on an observation value. PostgreSQL ``numeric`` holds 131072 digits before the point
and 16383 after; a value past that would abort the whole write instead of being quarantined."""

_WEB_URL = re.compile(WEB_URL_PATTERN)

_ENVELOPE_CONFIG = ConfigDict(
    frozen=True, extra="forbid", strict=True, revalidate_instances="always"
)


def _single_line(value: str) -> str:
    if not value.strip():
        raise ValueError("must not be empty or whitespace")
    if has_unsafe_display_characters(value):
        raise ValueError(
            "must not contain control, surrogate, bidi-override or line-separator characters"
        )
    return value


def _identifier(value: str) -> str:
    _single_line(value)
    if has_unsafe_identifier_characters(value):
        raise ValueError("must not contain control, surrogate, format or separator characters")
    return value


def _iana_zone(value: str) -> str:
    iana_zone(value)
    return value


def _storable_number(value: Decimal) -> Decimal:
    """Finite, and small enough for PostgreSQL ``numeric`` with a wide margin."""
    if not value.is_finite():
        raise ValueError("must be a finite number")
    exponent = value.as_tuple().exponent
    if not isinstance(exponent, int) or abs(exponent) > MAX_DECIMAL_EXPONENT:
        raise ValueError(f"must have an exponent within ±{MAX_DECIMAL_EXPONENT}")
    if len(value.as_tuple().digits) > MAX_DECIMAL_DIGITS:
        raise ValueError(f"must have at most {MAX_DECIMAL_DIGITS} digits")
    return value


def _web_url(value: str) -> str:
    """http(s), no whitespace or control characters: the same rule the records apply."""
    if _WEB_URL.fullmatch(value) is None or has_unsafe_identifier_characters(value):
        raise ValueError("must be an http(s) URL without whitespace or control characters")
    return value


Identifier = Annotated[str, Field(max_length=512), AfterValidator(_identifier)]
"""An upstream identifier or series key, as the source spells it."""

Label = Annotated[str, Field(max_length=100, pattern=r"^[a-z0-9][a-z0-9_.-]*$")]
"""A lowercase code such as a document type (``press_release``) or method (``rss-v1``)."""

ShortText = Annotated[str, Field(max_length=1000), AfterValidator(_single_line)]

WebUrl = Annotated[str, Field(max_length=2048), AfterValidator(_web_url)]

Content = Annotated[str, Field(max_length=MAX_CONTENT_CHARACTERS)]


class StatedTime(BaseModel):
    """A timestamp as the source wrote it. Parsed by ingestion, not by the adapter."""

    model_config = _ENVELOPE_CONFIG

    text: Annotated[str, Field(max_length=64), AfterValidator(_single_line)]
    timezone: Annotated[str, Field(max_length=64), AfterValidator(_iana_zone)] | None = None
    """The IANA zone of a local time without an offset. Default: the source's own zone."""


class StatedAvailability(BaseModel):
    """When this exact version became publicly available, and where that time comes from."""

    model_config = _ENVELOPE_CONFIG

    at: StatedTime
    confidence: AvailabilityConfidence


class ReportedTimes(BaseModel):
    """The time facts a source gives about an item (spec 5.2). Every one is optional.

    Leave ``availability`` out when it cannot be established: the item is then stored with a
    null ``available_at`` and is never eligible for live forecasting. Never fill it in from
    ``published``; ingestion doesn't either.
    """

    model_config = _ENVELOPE_CONFIG

    published: StatedTime | None = None
    availability: StatedAvailability | None = None
    vintage: StatedTime | None = None
    """For series values: when this value was released or revised."""


class EvidenceDocument(BaseModel):
    """One version of a document-like item."""

    model_config = _ENVELOPE_CONFIG

    kind: Literal["evidence_document"] = "evidence_document"
    upstream_id: Identifier
    document_type: Label
    content: Content
    """The canonical text used for the content hash. It is hashed, never stored."""
    extraction_method: Label
    times: ReportedTimes
    title: ShortText | None = None
    canonical_url: WebUrl | None = None
    publisher: ShortText | None = None
    """Who published it, when not the source itself (e.g. a syndicated item)."""
    event_time: StatedTime | None = None


class EvidenceWithdrawal(BaseModel):
    """The source withdrew or deleted a document it published before."""

    model_config = _ENVELOPE_CONFIG

    kind: Literal["evidence_withdrawal"] = "evidence_withdrawal"
    upstream_id: Identifier
    extraction_method: Label
    times: ReportedTimes
    """When the withdrawal was published and became available."""


class SeriesPeriod(BaseModel):
    """The series (by the source's key) and the calendar period an observation is about."""

    model_config = _ENVELOPE_CONFIG

    series_key: Identifier
    period_start: date
    period_end: date

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.period_end < self.period_start:
            raise ValueError("period_end must not be before period_start")
        return self


class ObservationReport(BaseModel):
    """One series value for one period, or the period reported without a value."""

    model_config = _ENVELOPE_CONFIG

    kind: Literal["observation_report"] = "observation_report"
    period: SeriesPeriod
    value: Annotated[Decimal, AfterValidator(_storable_number)] | None
    """``None`` when the source reported the period without a value (stored as ``missing``)."""
    unit: ShortText
    times: ReportedTimes


class ObservationWithdrawal(BaseModel):
    """The source withdrew a period's value."""

    model_config = _ENVELOPE_CONFIG

    kind: Literal["observation_withdrawal"] = "observation_withdrawal"
    period: SeriesPeriod
    times: ReportedTimes


Envelope = Annotated[
    EvidenceDocument | EvidenceWithdrawal | ObservationReport | ObservationWithdrawal,
    Field(discriminator="kind"),
]
"""Any envelope an adapter may return."""

ENVELOPE = TypeAdapter[Envelope](Envelope)
"""Validates an object as an :data:`Envelope`, revalidating model instances."""

ENVELOPE_MODELS: tuple[type[BaseModel], ...] = (
    EvidenceDocument,
    EvidenceWithdrawal,
    ObservationReport,
    ObservationWithdrawal,
    ReportedTimes,
    StatedAvailability,
    StatedTime,
    SeriesPeriod,
)
"""Every model an envelope is built from."""

KNOWN_FIELD_NAMES = frozenset(
    {name for model in ENVELOPE_MODELS for name in model.model_fields}
    | {"evidence_document", "evidence_withdrawal", "observation_report", "observation_withdrawal"}
)
"""Field names and envelope kinds: the only names that may appear in a validation report."""
