"""Alembic environment: runs migrations on the connection the caller provides.

The caller (``foresight-migrate`` or the integration-test harness) opens the connection and
puts it in ``config.attributes["connection"]``, so this file reads no settings and builds no
engine. Offline (``--sql``) mode is not supported.
"""

from alembic import context
from sqlalchemy import Connection

from foresight_engine.persistence.schema import metadata


def _run_online(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=metadata,
        compare_type=True,
        compare_server_default=True,
        transaction_per_migration=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def _main() -> None:
    if context.is_offline_mode():
        raise RuntimeError("offline (--sql) migrations are not supported")
    connection = context.config.attributes.get("connection")
    if not isinstance(connection, Connection):
        raise RuntimeError(
            "no database connection was provided; run migrations with `foresight-migrate`"
        )
    _run_online(connection)


_main()
