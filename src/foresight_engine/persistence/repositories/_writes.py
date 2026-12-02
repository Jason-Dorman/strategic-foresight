"""Inserting one row so that a duplicate identity is reported as a domain-level outcome."""

from typing import Any

import psycopg.errors
from sqlalchemy import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from foresight_engine.core.repositories import DuplicateRecordError
from foresight_engine.persistence.schema import Base


def insert_row(session: Session, model: type[Base], values: dict[str, Any]) -> None:
    """Insert one row inside a savepoint.

    A unique-key violation (same id, or same natural identity) becomes
    :class:`DuplicateRecordError`. The savepoint is rolled back, so the caller's transaction
    stays usable, which idempotent ingestion relies on. Every other error (a check constraint, a
    missing foreign key, a naive datetime) is a programming error and propagates unchanged as
    SQLAlchemy's exception (see :mod:`foresight_engine.core.repositories`).
    """
    try:
        with session.begin_nested():
            session.execute(insert(model).values(values))
    except IntegrityError as error:
        if isinstance(error.orig, psycopg.errors.UniqueViolation):
            constraint = error.orig.diag.constraint_name
            raise DuplicateRecordError(
                f"{model.__tablename__}: a record with the same identity exists ({constraint})"
            ) from error
        raise
