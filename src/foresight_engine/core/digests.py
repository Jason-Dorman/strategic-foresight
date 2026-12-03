"""Content digests: the canonical form of a SHA-256 hash stored with versioned records.

A digest is stored as 64 lowercase hexadecimal characters, and the database checks the same
format. What exactly is hashed (the canonical content of an evidence item, a job payload) is
decided by the code that computes the digest (canonical evidence content:
``evidence.content_hash``).
"""

import re
from typing import NewType

Sha256Digest = NewType("Sha256Digest", str)
"""A SHA-256 digest as 64 lowercase hexadecimal characters. Build one with :func:`as_sha256`."""

SHA256_HEX_PATTERN = "^[0-9a-f]{64}$"
"""The stored format, shared with the database check constraints."""

_SHA256_HEX = re.compile(SHA256_HEX_PATTERN)


def as_sha256(value: str) -> Sha256Digest:
    """Validate that ``value`` is a SHA-256 digest in canonical form.

    Raises:
        ValueError: ``value`` is not exactly 64 lowercase hexadecimal characters. Uppercase is
            rejected rather than normalised, so one digest has exactly one stored spelling.
    """
    if _SHA256_HEX.fullmatch(value) is None:
        raise ValueError("a SHA-256 digest must be 64 lowercase hexadecimal characters")
    return Sha256Digest(value)
