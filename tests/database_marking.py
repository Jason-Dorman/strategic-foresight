"""Which tests are marked ``integration``, and which may not use the database at all.

Used by ``tests/conftest.py``. The database fixtures are registered for the whole suite, so
acceptance tests can use them; this keeps unit tests away from them (TESTING-STRATEGY: unit
tests never touch a database).
"""

from collections.abc import Iterable
from pathlib import Path

import pytest

TESTS = Path(__file__).parent
INTEGRATION_TESTS = TESTS / "integration"
UNIT_TESTS = TESTS / "unit"
DATABASE_FIXTURE = "postgres_server"
"""Every database fixture depends on this one, so it appears in any test's fixture closure."""


def needs_database(path: Path, fixture_names: Iterable[str]) -> bool:
    """Whether the test at ``path``, using ``fixture_names``, gets the ``integration`` marker.

    Raises:
        pytest.UsageError: a unit test uses the database.
    """
    uses_server = DATABASE_FIXTURE in fixture_names
    if uses_server and path.is_relative_to(UNIT_TESTS):
        raise pytest.UsageError(
            f"{path}: unit tests never use the database; move the test to tests/integration"
        )
    return uses_server or path.is_relative_to(INTEGRATION_TESTS)
