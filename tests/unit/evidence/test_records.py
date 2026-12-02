"""Evidence-layer records refuse invalid values when built (the database refuses them too)."""

from dataclasses import replace
from datetime import date
from decimal import Decimal
from importlib import resources
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest

from foresight_engine.core.timestamps import AvailabilityConfidence, TimePrecision
from foresight_engine.evidence.records import (
    ObservationPeriod,
    ObservationStatus,
    SourcePolicy,
    TimeProvenance,
)
from tests.synthetic import (
    AVAILABLE_AT,
    INGESTED_AT,
    a_provenance,
    a_series,
    a_source,
    an_evidence,
    an_observation,
)

_ID = UUID(int=1)
_OTHER = UUID(int=2)


def _change(field: str, value: object) -> dict[str, Any]:
    """One field change for ``dataclasses.replace``, typed so any field name is accepted."""
    return {field: value}


class TestSource:
    def test_the_synthetic_source_is_valid(self) -> None:
        assert a_source(_ID).key == "syn-source"

    @pytest.mark.parametrize("key", ["", "Syn", "-syn", "syn source", "syn/source", "sýn"])
    def test_keys_are_lowercase_slugs(self, key: str) -> None:
        with pytest.raises(ValueError, match="key"):
            replace(a_source(_ID), key=key)

    @pytest.mark.parametrize("key", ["syn", "syn-fred", "syn_fred.v2", "0syn"])
    def test_slug_keys_are_accepted(self, key: str) -> None:
        assert replace(a_source(_ID), key=key).key == key

    @pytest.mark.parametrize("domain", ["", "Macro", "macro-us", "1macro"])
    def test_domains_match_domain_pack_names(self, domain: str) -> None:
        with pytest.raises(ValueError, match="domain"):
            replace(a_source(_ID), domain=domain)

    @pytest.mark.parametrize(
        "url", ["", "example.org", "ftp://example.org", "javascript:x", "https://a b"]
    )
    def test_canonical_url_must_be_an_http_link(self, url: str) -> None:
        with pytest.raises(ValueError, match="canonical_url"):
            replace(a_source(_ID), canonical_url=url)

    def test_canonical_url_is_optional(self) -> None:
        assert replace(a_source(_ID), canonical_url=None).canonical_url is None

    @pytest.mark.parametrize("field", ["name", "publisher"])
    def test_text_fields_cannot_be_blank(self, field: str) -> None:
        with pytest.raises(ValueError, match=field):
            replace(a_source(_ID), **_change(field, "  "))

    @pytest.mark.parametrize("limit", [0, -1])
    def test_rate_limit_must_be_positive(self, limit: int) -> None:
        with pytest.raises(ValueError, match="rate_limit_per_minute"):
            replace(a_source(_ID), rate_limit_per_minute=limit)

    def test_policy_needs_a_license(self) -> None:
        with pytest.raises(ValueError, match="license"):
            replace(a_source(_ID).policy, license="")

    def test_policy_is_a_value(self) -> None:
        policy = a_source(_ID).policy

        assert isinstance(policy, SourcePolicy)
        assert replace(policy) == policy


class TestSeries:
    @pytest.mark.parametrize("field", ["upstream_key", "title", "unit", "geography"])
    def test_text_fields_cannot_be_blank(self, field: str) -> None:
        with pytest.raises(ValueError, match=field):
            replace(a_series(_ID, _OTHER), **_change(field, ""))

    def test_no_transforms_means_levels_only(self) -> None:
        assert (
            replace(a_series(_ID, _OTHER), allowed_transforms=frozenset()).allowed_transforms
            == frozenset()
        )


class TestTimeProvenance:
    def test_unknown_availability_is_allowed_and_has_no_confidence(self) -> None:
        provenance = TimeProvenance(ingested_at=INGESTED_AT)

        assert provenance.available_at is None
        assert provenance.availability_confidence is None

    @pytest.mark.parametrize(
        "change",
        [
            {"availability_confidence": None},
            {"available_at": None},
        ],
    )
    def test_confidence_is_given_exactly_when_availability_is(self, change: dict[str, Any]) -> None:
        with pytest.raises(ValueError, match="availability_confidence"):
            replace(a_provenance(), **change)

    @pytest.mark.parametrize(
        "change",
        [{"time_precision": None}, {"original_timestamp_text": None}],
    )
    def test_precision_is_given_exactly_when_the_source_text_is(
        self, change: dict[str, Any]
    ) -> None:
        with pytest.raises(ValueError, match="time_precision"):
            replace(a_provenance(), **change)

    def test_source_text_cannot_be_blank(self) -> None:
        with pytest.raises(ValueError, match="original_timestamp_text"):
            replace(a_provenance(), original_timestamp_text=" ")

    def test_availability_is_never_derived_from_publication_or_ingestion(self) -> None:
        provenance = TimeProvenance(
            ingested_at=INGESTED_AT,
            published_at=AVAILABLE_AT,
            original_timestamp_text="Sun, 15 Mar 2026 08:30:00 -0400",
            time_precision=TimePrecision.SECOND,
        )

        assert provenance.available_at is None

    def test_a_verified_availability_is_accepted(self) -> None:
        provenance = TimeProvenance(
            ingested_at=INGESTED_AT,
            available_at=AVAILABLE_AT,
            availability_confidence=AvailabilityConfidence.VERIFIED,
        )

        assert provenance.availability_confidence is AvailabilityConfidence.VERIFIED


class TestObservationVersion:
    def test_a_period_cannot_end_before_it_starts(self) -> None:
        with pytest.raises(ValueError, match="period"):
            ObservationPeriod(date(2026, 3, 31), date(2026, 3, 1))

    def test_a_single_day_period_is_allowed(self) -> None:
        day = date(2026, 3, 16)

        assert ObservationPeriod(day, day).start == day

    @pytest.mark.parametrize("version", [0, -1])
    def test_versions_start_at_one(self, version: int) -> None:
        with pytest.raises(ValueError, match="version"):
            an_observation(_ID, _OTHER, version=version)

    @pytest.mark.parametrize(
        ("status", "value"),
        [
            (ObservationStatus.VALID, None),
            (ObservationStatus.MISSING, Decimal(0)),
            (ObservationStatus.WITHDRAWN, Decimal(1)),
        ],
    )
    def test_a_value_is_present_exactly_when_valid(
        self, status: ObservationStatus, value: Decimal | None
    ) -> None:
        with pytest.raises(ValueError, match="value exactly when"):
            an_observation(_ID, _OTHER, status=status, value=value)

    def test_missing_is_not_zero(self) -> None:
        missing = an_observation(_ID, _OTHER, status=ObservationStatus.MISSING, value=None)
        zero = an_observation(_ID, _OTHER, value=Decimal(0))

        assert missing != zero

    @pytest.mark.parametrize("value", ["NaN", "sNaN", "Infinity", "-Infinity"])
    def test_values_are_finite(self, value: str) -> None:
        with pytest.raises(ValueError, match="finite"):
            an_observation(_ID, _OTHER, value=Decimal(value))

    def test_unit_cannot_be_blank(self) -> None:
        with pytest.raises(ValueError, match="unit"):
            replace(an_observation(_ID, _OTHER), unit="")


class TestEvidenceVersion:
    @pytest.mark.parametrize(
        "field", ["upstream_id", "document_type", "publisher", "license", "extraction_method"]
    )
    def test_required_text_fields_cannot_be_blank(self, field: str) -> None:
        with pytest.raises(ValueError, match=field):
            replace(an_evidence(_ID, _OTHER), **_change(field, " "))

    @pytest.mark.parametrize("field", ["title", "snapshot_uri"])
    def test_optional_text_fields_may_be_absent_but_not_blank(self, field: str) -> None:
        assert getattr(replace(an_evidence(_ID, _OTHER), **_change(field, None)), field) is None
        with pytest.raises(ValueError, match=field):
            replace(an_evidence(_ID, _OTHER), **_change(field, ""))

    def test_canonical_url_must_be_an_http_link(self) -> None:
        with pytest.raises(ValueError, match="canonical_url"):
            replace(an_evidence(_ID, _OTHER), canonical_url="file:///etc/passwd")

    def test_versions_start_at_one(self) -> None:
        with pytest.raises(ValueError, match="version"):
            an_evidence(_ID, _OTHER, version=0)


def _unnamed_zone() -> ZoneInfo:
    """New York's rules loaded from a file, so the zone has no IANA name (``key is None``)."""
    with resources.files("tzdata.zoneinfo").joinpath("America/New_York").open("rb") as tzif:
        return ZoneInfo.from_file(tzif)


class TestTimeZones:
    def test_a_source_zone_must_have_an_iana_name(self) -> None:
        with pytest.raises(ValueError, match="timezone must be a time zone loaded by its IANA"):
            replace(a_source(_ID), timezone=_unnamed_zone())

    def test_a_provenance_zone_must_have_an_iana_name(self) -> None:
        with pytest.raises(ValueError, match="source_timezone"):
            replace(a_provenance(), source_timezone=_unnamed_zone())

    def test_a_zone_name_that_cannot_be_loaded_is_refused(self) -> None:
        with resources.files("tzdata.zoneinfo").joinpath("America/New_York").open("rb") as tzif:
            invented = ZoneInfo.from_file(tzif, key="Custom/Exchange")

        with pytest.raises(ValueError, match="timezone must be a time zone loaded by its IANA"):
            replace(a_source(_ID), timezone=invented)

    def test_named_zones_are_accepted(self) -> None:
        assert replace(a_provenance(), source_timezone=ZoneInfo("Europe/London")).source_timezone
