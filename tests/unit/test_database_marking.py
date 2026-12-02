"""Tests that use the database are marked ``integration``; unit tests may not use it at all."""

import pytest

from tests.database_marking import (
    DATABASE_FIXTURE,
    INTEGRATION_TESTS,
    TESTS,
    UNIT_TESTS,
    needs_database,
)


def test_an_acceptance_test_that_uses_the_database_is_marked() -> None:
    path = TESTS / "acceptance" / "test_a02_economic_revision.py"

    assert needs_database(path, ["session", "connection", DATABASE_FIXTURE])


def test_a_test_without_the_database_outside_tests_integration_is_not_marked() -> None:
    assert not needs_database(TESTS / "acceptance" / "test_x.py", ["tmp_path"])


def test_everything_under_tests_integration_is_marked() -> None:
    assert needs_database(INTEGRATION_TESTS / "test_x.py", [])


def test_a_unit_test_that_uses_the_database_stops_the_run() -> None:
    with pytest.raises(pytest.UsageError, match="unit tests never use the database"):
        needs_database(UNIT_TESTS / "evidence" / "test_x.py", ["session", DATABASE_FIXTURE])
