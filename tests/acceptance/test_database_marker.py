"""Acceptance tests that use the database are marked ``integration`` (tests/conftest.py)."""

import pytest


@pytest.mark.usefixtures("session")
def test_a_test_outside_tests_integration_that_uses_the_database_is_marked_integration(
    request: pytest.FixtureRequest,
) -> None:
    assert request.node.get_closest_marker("integration") is not None


def test_a_test_that_does_not_use_the_database_is_not_marked(
    request: pytest.FixtureRequest,
) -> None:
    assert request.node.get_closest_marker("integration") is None
