"""Column types that carry the system's invariants into and out of the database."""

from datetime import datetime

from sqlalchemy import DateTime, Dialect
from sqlalchemy.types import TypeDecorator

from foresight_engine.core.timestamps import UtcDateTime, as_utc


class UtcTimestamp(TypeDecorator[datetime]):
    """``timestamptz`` that accepts only timezone-aware values and always returns UTC.

    Writing a naive datetime fails instead of letting the database guess its zone. SQLAlchemy
    reports it as ``sqlalchemy.exc.StatementError`` whose ``orig`` is
    :class:`~foresight_engine.core.timestamps.NaiveDatetimeError`.

    Values read back are normalised to UTC whatever the session's ``TimeZone`` setting, so a
    server configured for local time cannot hand domain code a non-UTC instant (CLAUDE.md
    invariant 1).
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    # ``dialect`` is part of the overridden signature; the conversion is the same for every one.
    def process_bind_param(
        self,
        value: datetime | None,
        dialect: Dialect,  # noqa: ARG002
    ) -> UtcDateTime | None:
        return None if value is None else as_utc(value)

    def process_result_value(
        self,
        value: datetime | None,
        dialect: Dialect,  # noqa: ARG002
    ) -> UtcDateTime | None:
        return None if value is None else as_utc(value)
