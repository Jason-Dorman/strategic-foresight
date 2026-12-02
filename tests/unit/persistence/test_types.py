"""``UtcTimestamp`` refuses naive datetimes and always hands back UTC."""

from datetime import UTC, datetime, timedelta, timezone

import pytest
from sqlalchemy.dialects import postgresql

from foresight_engine.core.timestamps import NaiveDatetimeError
from foresight_engine.persistence.types import UtcTimestamp

_DIALECT = postgresql.dialect()  # type: ignore[no-untyped-call]  # untyped in SQLAlchemy
_TYPE = UtcTimestamp()
_NEW_YORK_WINTER = timezone(timedelta(hours=-5))


def test_a_naive_datetime_is_refused_before_it_reaches_the_database() -> None:
    with pytest.raises(NaiveDatetimeError):
        _TYPE.process_bind_param(datetime(2026, 3, 16, 9), _DIALECT)  # noqa: DTZ001


@pytest.mark.parametrize("convert", [_TYPE.process_bind_param, _TYPE.process_result_value])
def test_an_aware_datetime_becomes_the_same_instant_in_utc(convert: object) -> None:
    local = datetime(2026, 3, 16, 9, tzinfo=_NEW_YORK_WINTER)

    converted = convert(local, _DIALECT)  # type: ignore[operator]

    assert converted == local
    assert converted.tzinfo is UTC


@pytest.mark.parametrize("convert", [_TYPE.process_bind_param, _TYPE.process_result_value])
def test_null_stays_null(convert: object) -> None:
    assert convert(None, _DIALECT) is None  # type: ignore[operator]


def test_the_column_is_timestamptz() -> None:
    assert str(_TYPE.compile(dialect=_DIALECT)) == "TIMESTAMP WITH TIME ZONE"
