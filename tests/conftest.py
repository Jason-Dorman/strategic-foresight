"""Shared pytest configuration.

Hypothesis is derandomized so property-based tests are deterministic and reproducible
(docs/TESTING-STRATEGY.md, determinism rule 5). No example database: runs never depend on
state left behind by earlier runs.

The database fixtures (``tests/integration/database_fixtures.py``) are registered here, so
acceptance tests can use them too. Every test under ``tests/integration``, and every test
anywhere that uses the PostgreSQL server, is marked ``integration`` here. A new module cannot
forget the marker that ``make test-integration`` selects on. A unit test that asks for the
database stops the run (``tests/database_marking.py``).
"""

import pytest
from hypothesis import settings

from tests.database_marking import needs_database

pytest_plugins = ("tests.integration.database_fixtures",)

settings.register_profile("deterministic", derandomize=True, database=None, deadline=None)
settings.load_profile("deterministic")


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if needs_database(item.path, getattr(item, "fixturenames", ())):
            item.add_marker(pytest.mark.integration)
