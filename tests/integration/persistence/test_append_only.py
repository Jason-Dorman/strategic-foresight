"""Observation versions, evidence versions and audit events cannot be overwritten or removed.

S03 acceptance: "observation versions can't be overwritten" and "audit events are
append-only: an update or delete is refused by a trigger". The trigger acts on every
statement, so it refuses even an UPDATE or DELETE that matches no row, and it refuses
TRUNCATE, which row-level triggers would not see.
"""

from uuid import UUID

import psycopg.errors
import pytest
from sqlalchemy import Connection, func, insert, select, text, update
from sqlalchemy.exc import IntegrityError

from foresight_engine.persistence.schema import (
    AuditEventRow,
    Base,
    EvidenceRow,
    ObservationRow,
    QuarantinedItemRow,
    SourceRow,
)
from tests.integration.persistence._raw_rows import ROW_BUILDERS, SOURCE_ID, insert_parents

_APPEND_ONLY = [ObservationRow, EvidenceRow, AuditEventRow, QuarantinedItemRow]
_REFUSED_STATEMENTS = {
    "update": "UPDATE {table} SET id = id",
    "update-matching-no-row": "UPDATE {table} SET id = id WHERE false",
    "delete": "DELETE FROM {table}",
    "delete-matching-no-row": "DELETE FROM {table} WHERE false",
    "truncate": "TRUNCATE {table}",
}


@pytest.fixture(autouse=True)
def _stored_rows(connection: Connection) -> None:
    insert_parents(connection)
    for model in _APPEND_ONLY:
        connection.execute(insert(model).values(ROW_BUILDERS[model]()))


@pytest.mark.parametrize("model", _APPEND_ONLY, ids=lambda model: model.__tablename__)
@pytest.mark.parametrize("statement", _REFUSED_STATEMENTS.values(), ids=list(_REFUSED_STATEMENTS))
def test_changing_or_removing_stored_rows_is_refused(
    connection: Connection, model: type[Base], statement: str
) -> None:
    table = model.__tablename__
    before = connection.execute(select(model.__table__)).all()

    with pytest.raises(IntegrityError) as refused, connection.begin_nested():
        connection.execute(text(statement.format(table=table)))

    assert isinstance(refused.value.orig, psycopg.errors.RestrictViolation)
    assert f"on table {table} is refused: the table is append-only" in str(refused.value.orig)
    assert connection.execute(select(model.__table__)).all() == before


def test_an_observation_value_cannot_be_overwritten_in_place(connection: Connection) -> None:
    with pytest.raises(IntegrityError), connection.begin_nested():
        connection.execute(update(ObservationRow).values(value=999))

    original = ROW_BUILDERS[ObservationRow]()["value"]
    assert connection.execute(select(ObservationRow.value)).scalar_one() == original


def test_appending_more_rows_is_still_allowed(connection: Connection) -> None:
    connection.execute(insert(AuditEventRow).values(ROW_BUILDERS[AuditEventRow](id=UUID(int=0xA1))))

    assert connection.execute(select(func.count()).select_from(AuditEventRow)).scalar_one() == 2


def test_mutable_registry_tables_are_not_append_only(connection: Connection) -> None:
    # The source registry changes (e.g. disabling a source); those changes are audited
    # instead. Guarding it by mistake would break the registry.
    connection.execute(update(SourceRow).where(SourceRow.id == SOURCE_ID).values(enabled=False))

    assert connection.execute(select(SourceRow.enabled)).scalar_one() is False
