"""The canonical content hash ignores meaningless differences and nothing else."""

import hashlib

import pytest

from foresight_engine.evidence.content_hash import (
    canonical_content_hash,
    canonical_text,
    sha256_of,
)


@pytest.mark.parametrize(
    "variant",
    [
        "Rates held.\nOutlook unchanged.",
        "Rates held.\r\nOutlook unchanged.",
        "Rates held.\rOutlook unchanged.",
        "Rates held.   \nOutlook unchanged.\t",
        "\n\nRates held.\nOutlook unchanged.\n\n",
    ],
)
def test_line_endings_and_trailing_whitespace_do_not_change_the_hash(variant: str) -> None:
    assert canonical_content_hash(variant) == canonical_content_hash(
        "Rates held.\nOutlook unchanged."
    )


def test_composed_and_decomposed_characters_hash_the_same() -> None:
    assert canonical_content_hash("café") == canonical_content_hash("café")


@pytest.mark.parametrize(
    "different",
    ["Rates raised.\nOutlook unchanged.", "Rates held. Outlook unchanged.", "  Rates held."],
)
def test_a_change_of_meaning_or_layout_within_a_line_changes_the_hash(different: str) -> None:
    assert canonical_content_hash(different) != canonical_content_hash(
        "Rates held.\nOutlook unchanged."
    )


def test_the_hash_is_sha256_of_the_utf8_canonical_text() -> None:
    expected = hashlib.sha256(canonical_text("café \r\n").encode()).hexdigest()

    assert canonical_content_hash("café \r\n") == expected
    assert canonical_text("café \r\n") == "café"


def test_raw_bytes_are_hashed_as_they_are() -> None:
    assert sha256_of(b"a\r\n") == hashlib.sha256(b"a\r\n").hexdigest()
