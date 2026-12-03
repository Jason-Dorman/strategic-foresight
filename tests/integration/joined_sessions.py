"""Sessions for services that open their own transactions, inside a test's rolled-back one.

A service using ``SqlTransactions`` opens and commits sessions itself. Each session made here
joins the test's connection through a savepoint, so its commit releases the savepoint and the
test's outer transaction still rolls everything back. ``fail_next_commit`` makes the next
session's commit fail before PostgreSQL commits, to test that a failed commit changes nothing.
"""

from sqlalchemy import Connection, event
from sqlalchemy.orm import Session


class CommitRefusedError(Exception):
    """Raised by a commit that ``JoinedSessions.fail_next_commit`` told to fail."""


class JoinedSessions:
    """A session factory for ``SqlTransactions`` that joins the test's connection."""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection
        self.fail_next_commit = False

    def __call__(self) -> Session:
        session = Session(bind=self._connection, join_transaction_mode="create_savepoint")
        if self.fail_next_commit:
            self.fail_next_commit = False
            event.listen(session, "before_commit", _refuse_commit)
        return session


def _refuse_commit(_session: Session) -> None:
    raise CommitRefusedError("injected: the commit was refused")
