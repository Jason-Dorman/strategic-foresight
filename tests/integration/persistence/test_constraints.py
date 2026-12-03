"""The database itself refuses invalid rows, whatever code writes them (spec 10.2).

Each case starts from a valid row (``_raw_rows``), breaks one thing and expects the named
constraint to refuse it. The value tests pin the migration's enumerations to the domain
enums: every domain value is accepted, and nothing else is.
"""

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any
from uuid import UUID

import psycopg.errors
import pytest
from sqlalchemy import Connection, insert, literal_column
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.sql.elements import ColumnClause

from foresight_engine.core.timestamps import (
    AvailabilityConfidence,
    NaiveDatetimeError,
    TimePrecision,
)
from foresight_engine.evidence.quarantine import QuarantineReason
from foresight_engine.evidence.records import (
    Cadence,
    ContentKind,
    EvidenceStatus,
    ObservationStatus,
    RetentionPolicy,
    RetrievalMethod,
    Transform,
    TrustTier,
)
from foresight_engine.persistence.schema import (
    AuditEventRow,
    Base,
    EvidenceRow,
    JobRunRow,
    ObservationRow,
    QuarantinedItemRow,
    SeriesRow,
    SourceCursorRow,
    SourceRow,
)
from foresight_engine.persistence.types import UtcTimestamp
from tests.integration.persistence._raw_rows import ROW_BUILDERS, insert_parents
from tests.synthetic import instant

_LATER = instant(2026, 3, 16, 15)
_EARLIER = instant(2026, 3, 16, 14)


def _insert(connection: Connection, model: type[Base], **overrides: Any) -> None:
    with connection.begin_nested():
        connection.execute(insert(model).values(ROW_BUILDERS[model](**overrides)))


def _refusal(connection: Connection, model: type[Base], **overrides: Any) -> IntegrityError:
    """Insert a row with its own identity and ``overrides``; return the database's refusal."""
    with pytest.raises(IntegrityError) as refused:
        _insert(connection, model, **(_distinct_identity(model, 99) | overrides))
    return refused.value


@pytest.fixture(autouse=True)
def _parents(connection: Connection) -> None:
    insert_parents(connection)


_CHECK_CASES: list[tuple[type[Base], dict[str, Any], str]] = [
    # Observations: values, statuses and periods.
    (ObservationRow, {"value": None}, "ck_observations_value_iff_valid"),
    (ObservationRow, {"status": "missing"}, "ck_observations_value_iff_valid"),
    (ObservationRow, {"status": "withdrawn"}, "ck_observations_value_iff_valid"),
    (ObservationRow, {"value": Decimal("NaN")}, "ck_observations_value_finite"),
    (ObservationRow, {"value": Decimal("Infinity")}, "ck_observations_value_finite"),
    (ObservationRow, {"value": Decimal("-Infinity")}, "ck_observations_value_finite"),
    (ObservationRow, {"status": "quarantined"}, "ck_observations_status_values"),
    (ObservationRow, {"version": 0}, "ck_observations_version_positive"),
    (ObservationRow, {"unit": " "}, "ck_observations_unit_not_blank"),
    (ObservationRow, {"period_end": date(2026, 2, 28)}, "ck_observations_period_ordered"),
    # Time provenance (shared by observations and evidence).
    (
        ObservationRow,
        {"availability_confidence": None},
        "ck_observations_confidence_iff_available_at",
    ),
    (ObservationRow, {"available_at": None}, "ck_observations_confidence_iff_available_at"),
    (ObservationRow, {"time_precision": None}, "ck_observations_precision_iff_timestamp_text"),
    (
        ObservationRow,
        {"original_timestamp_text": None},
        "ck_observations_precision_iff_timestamp_text",
    ),
    (ObservationRow, {"time_precision": "fortnight"}, "ck_observations_time_precision_values"),
    (
        ObservationRow,
        {"availability_confidence": "guessed"},
        "ck_observations_availability_confidence_values",
    ),
    (
        ObservationRow,
        {"original_timestamp_text": "\t"},
        "ck_observations_original_timestamp_text_not_blank",
    ),
    (ObservationRow, {"source_timezone": ""}, "ck_observations_source_timezone_not_blank"),
    (EvidenceRow, {"available_at": None}, "ck_evidence_confidence_iff_available_at"),
    # Evidence.
    (EvidenceRow, {"content_hash": "ABC"}, "ck_evidence_content_hash_format"),
    (EvidenceRow, {"content_hash": "F" * 64}, "ck_evidence_content_hash_format"),
    (EvidenceRow, {"canonical_url": "javascript:alert(1)"}, "ck_evidence_canonical_url_format"),
    (EvidenceRow, {"status": "deleted"}, "ck_evidence_status_values"),
    (EvidenceRow, {"version": -1}, "ck_evidence_version_positive"),
    (EvidenceRow, {"upstream_id": ""}, "ck_evidence_upstream_id_not_blank"),
    (EvidenceRow, {"title": "  "}, "ck_evidence_title_not_blank"),
    # Sources and series.
    (SourceRow, {"key": "Syn Source"}, "ck_sources_key_format"),
    (SourceRow, {"domain": "Macro-US"}, "ck_sources_domain_format"),
    (SourceRow, {"canonical_url": "ftp://x"}, "ck_sources_canonical_url_format"),
    (SourceRow, {"rate_limit_per_minute": 0}, "ck_sources_rate_limit_positive"),
    (SourceRow, {"license": " "}, "ck_sources_license_not_blank"),
    (SourceRow, {"trust_tier": "gospel"}, "ck_sources_trust_tier_values"),
    (SeriesRow, {"allowed_transforms": ["cube"]}, "ck_series_allowed_transforms_values"),
    (SeriesRow, {"frequency": "hourly"}, "ck_series_frequency_values"),
    (SourceCursorRow, {"stream": ""}, "ck_source_cursors_stream_not_blank"),
    # Job runs: each status keeps its lease and timestamps consistent (ADR-0003).
    (JobRunRow, {"status": "failed", "started_at": _EARLIER}, "ck_job_runs_status_values"),
    (JobRunRow, {"payload": ["not", "an", "object"]}, "ck_job_runs_payload_is_object"),
    (JobRunRow, {"payload_hash": "x"}, "ck_job_runs_payload_hash_format"),
    (JobRunRow, {"attempts": -1}, "ck_job_runs_attempts_not_negative"),
    (JobRunRow, {"max_attempts": 0, "attempts": 0}, "ck_job_runs_max_attempts_positive"),
    (JobRunRow, {"attempts": 6, "max_attempts": 5}, "ck_job_runs_attempts_within_max"),
    (JobRunRow, {"status": "running", "started_at": _EARLIER}, "ck_job_runs_lease_iff_running"),
    (JobRunRow, {"lease_expires_at": _LATER}, "ck_job_runs_lease_iff_running"),
    (
        JobRunRow,
        {"status": "running", "lease_expires_at": _LATER},
        "ck_job_runs_started_unless_queued",
    ),
    (
        JobRunRow,
        {"status": "succeeded", "started_at": _EARLIER},
        "ck_job_runs_finished_iff_terminal",
    ),
    (JobRunRow, {"finished_at": _LATER}, "ck_job_runs_finished_iff_terminal"),
    (
        JobRunRow,
        {"status": "succeeded", "started_at": _LATER, "finished_at": _EARLIER},
        "ck_job_runs_finished_after_started",
    ),
    (JobRunRow, {"job_type": " "}, "ck_job_runs_job_type_not_blank"),
    # Audit events.
    (AuditEventRow, {"actor": ""}, "ck_audit_events_actor_not_blank"),
    (AuditEventRow, {"action": "\n"}, "ck_audit_events_action_not_blank"),
    # Quarantined items (S05).
    (QuarantinedItemRow, {"reason": "looked_odd"}, "ck_quarantined_items_reason_values"),
    (QuarantinedItemRow, {"reference": " "}, "ck_quarantined_items_reference_not_blank"),
    (QuarantinedItemRow, {"detail": ""}, "ck_quarantined_items_detail_not_blank"),
    (QuarantinedItemRow, {"detail": "x" * 2001}, "ck_quarantined_items_detail_length"),
    (
        QuarantinedItemRow,
        {"raw_content_hash": "F" * 64},
        "ck_quarantined_items_raw_content_hash_format",
    ),
]


@pytest.mark.parametrize(
    ("model", "overrides", "constraint"),
    _CHECK_CASES,
    ids=[case[2] + "-" + "-".join(case[1]) for case in _CHECK_CASES],
)
def test_check_constraint_refuses_invalid_row(
    connection: Connection, model: type[Base], overrides: dict[str, Any], constraint: str
) -> None:
    refusal = _refusal(connection, model, **overrides)

    assert isinstance(refusal.orig, psycopg.errors.CheckViolation)
    assert refusal.orig.diag.constraint_name == constraint


@pytest.mark.parametrize(
    "model",
    [
        ObservationRow,
        EvidenceRow,
        SourceRow,
        SeriesRow,
        SourceCursorRow,
        JobRunRow,
        AuditEventRow,
        QuarantinedItemRow,
    ],
)
def test_the_valid_baseline_row_is_accepted(connection: Connection, model: type[Base]) -> None:
    # Without this control, a constraint that refused everything would pass the cases above.
    _insert(connection, model, **_distinct_identity(model, 1))


_ENUM_COLUMNS: list[tuple[type[Base], str, type[StrEnum]]] = [
    (ObservationRow, "time_precision", TimePrecision),
    (ObservationRow, "availability_confidence", AvailabilityConfidence),
    (EvidenceRow, "time_precision", TimePrecision),
    (EvidenceRow, "availability_confidence", AvailabilityConfidence),
    (EvidenceRow, "status", EvidenceStatus),
    (SourceRow, "content_kind", ContentKind),
    (SourceRow, "retrieval_method", RetrievalMethod),
    (SourceRow, "trust_tier", TrustTier),
    (SourceRow, "cadence", Cadence),
    (SourceRow, "retention_policy", RetentionPolicy),
    (SeriesRow, "frequency", Cadence),
    (QuarantinedItemRow, "reason", QuarantineReason),
]


@pytest.mark.parametrize(
    ("model", "column", "values"),
    _ENUM_COLUMNS,
    ids=[f"{case[0].__tablename__}.{case[1]}" for case in _ENUM_COLUMNS],
)
def test_every_domain_value_of_an_enumerated_column_is_accepted(
    connection: Connection, model: type[Base], column: str, values: type[StrEnum]
) -> None:
    for number, value in enumerate(values, start=1):
        _insert(connection, model, **_distinct_identity(model, number), **{column: value})


def test_every_observation_status_is_accepted_with_its_value_rule(connection: Connection) -> None:
    for number, status in enumerate(ObservationStatus, start=1):
        value = Decimal(1) if status is ObservationStatus.VALID else None
        identity = _distinct_identity(ObservationRow, number)
        _insert(connection, ObservationRow, **identity, status=status, value=value)


def test_every_transform_is_accepted_together(connection: Connection) -> None:
    identity = _distinct_identity(SeriesRow, 1)
    _insert(connection, SeriesRow, **identity, allowed_transforms=list(Transform))


def test_no_transforms_means_levels_only_and_is_accepted(connection: Connection) -> None:
    _insert(connection, SeriesRow, **_distinct_identity(SeriesRow, 1), allowed_transforms=[])


def test_a_naive_timestamp_never_reaches_the_database(connection: Connection) -> None:
    naive = instant(2026, 3, 16, 14).replace(tzinfo=None)

    with pytest.raises(StatementError) as refused:
        _insert(connection, AuditEventRow, occurred_at=naive)

    assert isinstance(refused.value.orig, NaiveDatetimeError)


def _distinct_identity(model: type[Base], number: int) -> dict[str, Any]:
    """Overrides that give a row its own id and natural key, so many can coexist."""
    identity: dict[str, Any] = {"id": UUID(int=0x7E5700 + number)}
    natural_keys: dict[type[Base], dict[str, Any]] = {
        SourceRow: {"key": f"syn-enum-{number}"},
        SeriesRow: {"upstream_key": f"syn-ENUM-{number}"},
        ObservationRow: {"version": number},
        EvidenceRow: {"version": number},
        SourceCursorRow: {"stream": f"syn-stream-{number}"},
        JobRunRow: {"idempotency_key": f"syn-job-{number}"},
        QuarantinedItemRow: {"reference": f"syn-ref-{number}"},
    }
    return identity | natural_keys.get(model, {})


_PROVENANCE_INSTANTS = ("ingested_at", "available_at", "published_at", "vintage_at")
_RUNNING = {"status": "running", "started_at": _EARLIER, "lease_expires_at": _LATER}
_SUCCEEDED = {"status": "succeeded", "started_at": _EARLIER, "finished_at": _LATER}

# Every timestamptz column, each with a base row in which the column is set and every other
# check passes, so the finite check is the one that fires.
_INSTANT_COLUMNS: list[tuple[type[Base], str, dict[str, Any]]] = [
    *((ObservationRow, column, {}) for column in _PROVENANCE_INSTANTS),
    *((EvidenceRow, column, {}) for column in _PROVENANCE_INSTANTS),
    (EvidenceRow, "event_time", {}),
    (SourceCursorRow, "last_success_at", {}),
    (SourceCursorRow, "updated_at", {}),
    (JobRunRow, "run_after", {}),
    (JobRunRow, "enqueued_at", {}),
    (JobRunRow, "lease_expires_at", _RUNNING),
    (JobRunRow, "started_at", _RUNNING),
    (JobRunRow, "finished_at", _SUCCEEDED),
    (AuditEventRow, "occurred_at", {}),
    (QuarantinedItemRow, "quarantined_at", {}),
]


def test_every_timestamp_column_is_covered_by_the_infinity_test() -> None:
    covered = {(model.__tablename__, column) for model, column, _ in _INSTANT_COLUMNS}
    timestamps = {
        (table.name, column.name)
        for table in Base.metadata.sorted_tables
        for column in table.columns
        if isinstance(column.type, UtcTimestamp)
    }

    assert covered == timestamps


@pytest.mark.parametrize("infinity", ["infinity", "-infinity"])
@pytest.mark.parametrize(
    ("model", "column", "base"),
    _INSTANT_COLUMNS,
    ids=[f"{model.__tablename__}.{column}" for model, column, _ in _INSTANT_COLUMNS],
)
def test_infinite_instants_are_refused(
    connection: Connection, model: type[Base], column: str, base: dict[str, Any], infinity: str
) -> None:
    # '-infinity' would pass every `available_at <= cutoff` test, and Python can't load either.
    value: ColumnClause[datetime] = literal_column(f"'{infinity}'::timestamptz")

    refusal = _refusal(connection, model, **(base | {column: value}))

    expected = {f"ck_{model.__tablename__}_{column}_finite"}
    if (column, infinity) == ("finished_at", "-infinity"):
        # Also earlier than any start, and PostgreSQL reports that check first. Refused either way.
        expected.add("ck_job_runs_finished_after_started")
    assert isinstance(refusal.orig, psycopg.errors.CheckViolation)
    assert refusal.orig.diag.constraint_name in expected
