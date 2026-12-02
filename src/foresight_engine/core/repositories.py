"""Contracts shared by every repository port.

Repository ports are ``Protocol`` classes owned by the module whose records they store (for
example :mod:`foresight_engine.evidence.repositories`). Their implementations live in
:mod:`foresight_engine.persistence`. Ports never expose database types. Of the database's
refusals, only a duplicate identity is an expected outcome, and implementations translate it
into :class:`DuplicateRecordError`.

Every other failure (a refused constraint, a missing referenced record, a naive datetime, a lost
connection) is a programming or infrastructure fault. It propagates unchanged as the
infrastructure library's exception, so the caller's job fails and is retried or dead-lettered.
A read can also raise ``ValueError`` or ``KeyError`` (e.g. ``ZoneInfoNotFoundError``) when a
stored row, written by something other than these ports, fails domain validation. Domain code
must not try to handle any of these.
"""


class DuplicateRecordError(Exception):
    """A record with the same identity is already stored, so nothing was written.

    "Identity" is the record's id or its natural version identity, for example the same
    (series, period, version) for an observation. Writers that may legitimately retry, such as
    idempotent ingestion, catch this and look up the stored record instead.

    It is not a :class:`~foresight_engine.core.errors.DomainError`: it reports a storage
    outcome to the calling service and is never returned to an API client as it is.
    """
