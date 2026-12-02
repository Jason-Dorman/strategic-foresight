"""Alembic configuration for this project's migrations, built in code rather than an ini file.

Both ``foresight-migrate`` and the integration-test harness use it, so the migrations always
run through the same environment (``migrations/env.py``).
"""

from alembic.config import Config
from sqlalchemy import Connection

SCRIPT_LOCATION = "foresight_engine.persistence:migrations"
_FILE_TEMPLATE = "migration_%%(rev)s_%%(slug)s"


def migration_config(connection: Connection) -> Config:
    """An Alembic config that migrates the database behind ``connection``.

    The caller owns the connection and its transaction: migrations are committed when the
    caller commits.
    """
    config = Config()
    config.set_main_option("script_location", SCRIPT_LOCATION)
    config.set_main_option("file_template", _FILE_TEMPLATE)
    config.set_main_option("path_separator", "os")
    config.attributes["connection"] = connection
    return config
