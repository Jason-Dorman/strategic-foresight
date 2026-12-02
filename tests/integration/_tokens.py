"""Random tokens for the integration harness: the only test code allowed to use ``secrets``.

Kept to this one function so the TID251 exemption in pyproject.toml covers nothing else.
Tokens are never used in a test's assertions, so the tests stay deterministic.
"""

import secrets


def random_hex(nbytes: int) -> str:
    """``nbytes`` random bytes as lowercase hex, e.g. a throwaway container password."""
    return secrets.token_hex(nbytes)
