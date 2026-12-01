"""Shared pytest configuration.

Hypothesis is derandomized so property-based tests are deterministic and reproducible
(docs/TESTING-STRATEGY.md, determinism rule 5). No example database: runs never depend on
state left behind by earlier runs.
"""

from hypothesis import settings

settings.register_profile("deterministic", derandomize=True, database=None, deadline=None)
settings.load_profile("deterministic")
