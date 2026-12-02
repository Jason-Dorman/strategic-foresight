"""Engines built from settings use UTC sessions and identify themselves to the server."""

from sqlalchemy import text

from foresight_engine.persistence.database import create_database_engine, database_url
from tests.integration._postgres import PostgresServer


def test_connections_use_utc_and_carry_the_application_name(
    postgres_server: PostgresServer, empty_database: str
) -> None:
    url = database_url(postgres_server.settings(empty_database))
    engine = create_database_engine(url, application_name="syn-engine-test")
    try:
        with engine.connect() as connection:
            zone = connection.execute(text("SHOW TimeZone")).scalar()
            name = connection.execute(text("SHOW application_name")).scalar()
    finally:
        engine.dispose()

    assert (zone, name) == ("UTC", "syn-engine-test")
