"""Shared pytest configuration.

Hypothesis is derandomized so property-based tests are deterministic and reproducible
(docs/TESTING-STRATEGY.md, determinism rule 5). No example database: runs never depend on
state left behind by earlier runs.

Every test under ``tests/integration`` is marked ``integration`` here, so a new integration
module cannot forget the marker that ``make test-integration`` selects on.
"""

from pathlib import Path

import pytest
from hypothesis import settings

settings.register_profile("deterministic", derandomize=True, database=None, deadline=None)
settings.load_profile("deterministic")

_INTEGRATION_TESTS = Path(__file__).parent / "integration"


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if item.path.is_relative_to(_INTEGRATION_TESTS):
            item.add_marker(pytest.mark.integration)
