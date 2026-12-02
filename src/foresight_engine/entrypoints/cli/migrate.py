"""``foresight-migrate``: run Alembic commands against the configured database (``make migrate``).

Takes Alembic's own commands and options, e.g. ``upgrade head``, ``current``, ``check`` or
``revision --autogenerate --rev-id 0002 -m "..."``. The database comes from the typed settings
(``FORESIGHT_DATABASE_*``), never from an ini file, and the migration environment is
:mod:`foresight_engine.persistence.migration_config`.

Assumptions and limitations:

* Every command runs in one transaction, committed when the command succeeds. PostgreSQL
  DDL is transactional, so a failed upgrade leaves the schema unchanged.
* Every command opens a database connection, including those that only read the migration
  scripts (``history``, ``heads``). The database must be running (``make dev`` starts it).
* Alembic's ``-c``/``--config`` and ``-n``/``--name`` options are accepted but have no effect.
"""

import sys
from collections.abc import Sequence

from alembic.config import CommandLine

from foresight_engine.core.settings import Settings, load_settings
from foresight_engine.core.structured_logging import configure_logging
from foresight_engine.persistence.database import (
    DatabasePasswordNotConfiguredError,
    create_database_engine,
    database_url,
)
from foresight_engine.persistence.migration_config import migration_config

PROG = "foresight-migrate"


def migrate(argv: Sequence[str], settings: Settings) -> None:
    """Run the Alembic command in ``argv`` against the database ``settings`` describe.

    Raises:
        DatabasePasswordNotConfiguredError: no database password is configured.
        SystemExit: the arguments are invalid, or Alembic reports a failed command (for
            example ``check`` finding a difference between the models and the database).
    """
    cli = CommandLine(prog=PROG)
    options = cli.parser.parse_args(argv)
    if not hasattr(options, "cmd"):
        cli.parser.error("a command is required, e.g. `upgrade head`")
    engine = create_database_engine(database_url(settings), application_name=PROG)
    try:
        with engine.begin() as connection:
            config = migration_config(connection)
            config.cmd_opts = options
            cli.run_cmd(config, options)
    finally:
        engine.dispose()


def main(argv: Sequence[str] | None = None) -> None:
    """Load settings, configure logging and run the command; exit non-zero on failure."""
    settings = load_settings()
    configure_logging(settings.log_level, settings.secret_values())
    try:
        migrate(sys.argv[1:] if argv is None else argv, settings)
    except DatabasePasswordNotConfiguredError as error:
        raise SystemExit(f"{PROG}: {error}") from error
