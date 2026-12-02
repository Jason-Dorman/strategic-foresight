"""SHA-256 digests have exactly one stored spelling: 64 lowercase hexadecimal characters."""

import hashlib

import pytest

from foresight_engine.core.digests import as_sha256


def test_accepts_a_lowercase_hex_sha256_digest() -> None:
    digest = hashlib.sha256(b"syn").hexdigest()

    assert as_sha256(digest) == digest


@pytest.mark.parametrize(
    "value",
    [
        "",
        "abc",
        "A" * 64,  # uppercase is refused, not normalised
        "g" * 64,
        "a" * 63,
        "a" * 65,
        "a" * 64 + "\n",
        " " + "a" * 63,
    ],
)
def test_rejects_anything_else(value: str) -> None:
    with pytest.raises(ValueError, match="64 lowercase hexadecimal"):
        as_sha256(value)
