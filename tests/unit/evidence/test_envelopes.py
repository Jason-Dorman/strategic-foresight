"""Envelopes: strict, closed, bounded, and revalidated even when built without validation."""

from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from foresight_engine.evidence.envelopes import (
    ENVELOPE,
    MAX_CONTENT_CHARACTERS,
    EvidenceDocument,
    ObservationReport,
    SeriesPeriod,
    StatedTime,
)
from tests.envelopes import a_document, a_period, a_report, a_withdrawal, released


def _document_fields(**changes: Any) -> dict[str, Any]:
    fields = a_document().model_dump()
    fields["times"] = released()
    return fields | changes


def test_a_valid_document_validates_as_an_envelope() -> None:
    document = a_document()

    assert ENVELOPE.validate_python(document) == document


def test_the_envelope_kind_selects_the_model() -> None:
    assert isinstance(ENVELOPE.validate_python(a_report()), ObservationReport)
    assert ENVELOPE.validate_python(a_withdrawal()).kind == "evidence_withdrawal"


@pytest.mark.parametrize(
    "changes",
    [
        {"upstream_id": ""},
        {"upstream_id": "   "},
        {"upstream_id": "syn-doc\n1"},  # control character
        {"upstream_id": "syn-doc\x851"},  # C1 control character
        {"upstream_id": "x" * 513},
        {"upstream_id": "syn-doc\ud8001"},  # lone surrogate: PostgreSQL can't store it
        {"upstream_id": "syn-doc\u202e1"},  # bidi override: spoofs the operator's screen
        {"document_type": "Press Release"},
        {"extraction_method": ""},
        {"title": "line one\rline two"},
        {"title": "Fed" + chr(0x2028) + "statement"},  # line separator in a single line
        {"title": "rates " + chr(0x202E) + "cut"},  # bidi override
        {"canonical_url": "https://example.org/" + chr(0x202E) + "gro.elgoog"},
        {"canonical_url": "javascript:alert(1)"},
        {"canonical_url": "https://example.invalid/has space"},
        {"unexpected": "field"},
    ],
)
def test_invalid_document_fields_are_refused(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        EvidenceDocument(**_document_fields(**changes))


def test_content_may_be_multi_line_but_is_bounded() -> None:
    EvidenceDocument(**_document_fields(content="line one\nline two\ttabbed"))

    with pytest.raises(ValidationError):
        EvidenceDocument(**_document_fields(content="x" * (MAX_CONTENT_CHARACTERS + 1)))


def test_types_are_strict_so_nothing_is_coerced() -> None:
    with pytest.raises(ValidationError):
        ObservationReport(
            period=a_period(),
            value="101.5",  # type: ignore[arg-type]  # a string is not a Decimal
            unit="index",
            times=released(),
        )


@pytest.mark.parametrize("value", [Decimal("NaN"), Decimal("Infinity"), Decimal("-Infinity")])
def test_an_observation_value_must_be_finite(value: Decimal) -> None:
    with pytest.raises(ValidationError):
        a_report(value=value)


def test_a_missing_value_is_none_not_zero() -> None:
    assert a_report(value=None).value is None


def test_a_period_cannot_end_before_it_starts() -> None:
    with pytest.raises(ValidationError, match="period_end"):
        SeriesPeriod(
            series_key="syn-CPI", period_start=date(2026, 3, 1), period_end=date(2026, 2, 1)
        )


def test_a_stated_zone_must_be_an_iana_name() -> None:
    StatedTime(text="2026-03-16T08:30", timezone="America/New_York")

    with pytest.raises(ValidationError):
        StatedTime(text="2026-03-16T08:30", timezone="Eastern Time")


def test_real_text_with_joiners_and_direction_marks_is_accepted_in_titles() -> None:
    title = "\u0645\u06cc\u200c\u0634\u0648\u062f \u200f(ZWNJ and RLM are ordinary text)"

    assert a_document(title=title).title == title


@pytest.mark.parametrize("name", ["localtime", "posixrules", "Factory"])
def test_a_host_dependent_zone_name_is_refused(name: str) -> None:
    # "localtime" would read the same text as different instants on different hosts.
    with pytest.raises(ValidationError):
        StatedTime(text="2026-03-16T08:30", timezone=name)


def test_an_over_long_zone_name_is_a_validation_error_not_an_os_error() -> None:
    # ZoneInfo("A" * 300) raises OSError (file name too long), which pydantic doesn't wrap.
    with pytest.raises(ValidationError):
        StatedTime(text="2026-03-16T08:30", timezone="A" * 300)
    with pytest.raises(ValidationError):
        StatedTime(text="2026-03-16T08:30", timezone="Europe/" + "A" * 300)


def test_envelopes_are_frozen() -> None:
    document = a_document()

    with pytest.raises(ValidationError):
        document.upstream_id = "syn-other"


def test_an_envelope_built_without_validation_is_validated_again() -> None:
    # model_construct skips validation; ingestion's validation must not.
    forged = EvidenceDocument.model_construct(**_document_fields(upstream_id=""))

    with pytest.raises(ValidationError):
        ENVELOPE.validate_python(forged)


def test_an_object_that_is_not_an_envelope_is_refused() -> None:
    with pytest.raises(ValidationError):
        ENVELOPE.validate_python({"kind": "evidence_document"})
