"""Builders of valid, clearly synthetic envelopes (TESTING-STRATEGY "Fixture rules").

Upstream ids and series keys start with ``syn-``. Tests vary one thing at a time through the
keyword arguments.
"""

from datetime import date
from decimal import Decimal

from foresight_engine.core.timestamps import AvailabilityConfidence
from foresight_engine.evidence.envelopes import (
    EvidenceDocument,
    EvidenceWithdrawal,
    ObservationReport,
    ObservationWithdrawal,
    ReportedTimes,
    SeriesPeriod,
    StatedAvailability,
    StatedTime,
)

RELEASED = "2026-03-16T08:30:00-04:00"
"""A release timed to the second with its offset: 12:30 UTC."""
WITHDRAWN = "2026-03-20T09:00:00-04:00"


def released(
    text: str = RELEASED,
    confidence: AvailabilityConfidence = AvailabilityConfidence.PUBLISHER_STATED,
    timezone: str | None = None,
) -> ReportedTimes:
    """Times of an item published and available at ``text``."""
    stated = StatedTime(text=text, timezone=timezone)
    return ReportedTimes(
        published=stated, availability=StatedAvailability(at=stated, confidence=confidence)
    )


def a_document(
    upstream_id: str = "syn-doc-1",
    content: str = "Synthetic press release body.",
    times: ReportedTimes | None = None,
    title: str | None = "Synthetic press release",
) -> EvidenceDocument:
    return EvidenceDocument(
        upstream_id=upstream_id,
        document_type="press_release",
        content=content,
        extraction_method="syn-extractor-v1",
        times=released() if times is None else times,
        title=title,
        canonical_url="https://example.invalid/syn/doc-1",
    )


def a_withdrawal(upstream_id: str = "syn-doc-1", at: str = WITHDRAWN) -> EvidenceWithdrawal:
    return EvidenceWithdrawal(
        upstream_id=upstream_id, extraction_method="syn-extractor-v1", times=released(at)
    )


def a_period(series_key: str = "syn-CPI") -> SeriesPeriod:
    return SeriesPeriod(
        series_key=series_key, period_start=date(2026, 2, 1), period_end=date(2026, 2, 28)
    )


def a_report(
    value: Decimal | None = Decimal("101.5"),
    series_key: str = "syn-CPI",
    unit: str = "index",
    times: ReportedTimes | None = None,
) -> ObservationReport:
    return ObservationReport(
        period=a_period(series_key),
        value=value,
        unit=unit,
        times=released() if times is None else times,
    )


def a_period_withdrawal(series_key: str = "syn-CPI", at: str = WITHDRAWN) -> ObservationWithdrawal:
    return ObservationWithdrawal(period=a_period(series_key), times=released(at))
