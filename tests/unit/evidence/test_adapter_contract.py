"""Values of the adapter contract, quarantine records and cursor moves validate themselves."""

from uuid import UUID

import pytest

from foresight_engine.evidence.adapter import (
    BLANK_REFERENCE,
    MAX_CURSOR_LENGTH,
    MAX_REFERENCE_LENGTH,
    DiscoveredItem,
    Discovery,
    DiscoveryWindow,
    reference_from,
)
from foresight_engine.evidence.cursors import CursorAdvance
from foresight_engine.evidence.fetching import HttpResponse
from foresight_engine.evidence.quarantine import (
    MAX_DETAIL_LENGTH,
    QuarantinedItem,
    QuarantineReason,
)
from tests.synthetic import INGESTED_AT, instant


def test_a_discovery_window_cannot_end_before_it_starts() -> None:
    DiscoveryWindow(instant(2026, 3, 1), instant(2026, 3, 1))

    with pytest.raises(ValueError, match="end before"):
        DiscoveryWindow(instant(2026, 3, 2), instant(2026, 3, 1))


@pytest.mark.parametrize("reference", ["", " ", "x" * (MAX_REFERENCE_LENGTH + 1)])
def test_a_discovered_item_needs_a_bounded_reference(reference: str) -> None:
    with pytest.raises(ValueError, match="reference"):
        DiscoveredItem(reference)


def _quarantined(detail: str = "refused", reference: str = "syn-1") -> QuarantinedItem:
    return QuarantinedItem(
        id=UUID(int=1),
        source_id=UUID(int=2),
        reference=reference,
        reason=QuarantineReason.INVALID_ENVELOPE,
        detail=detail,
        raw_content_hash=None,
        quarantined_at=INGESTED_AT,
    )


@pytest.mark.parametrize(
    ("detail", "reference"), [("", "syn-1"), ("x" * (MAX_DETAIL_LENGTH + 1), "syn-1"), ("d", " ")]
)
def test_a_quarantine_record_needs_a_reference_and_a_bounded_detail(
    detail: str, reference: str
) -> None:
    with pytest.raises(ValueError, match=r"detail|reference"):
        _quarantined(detail, reference)


def test_a_cursor_move_needs_a_stream() -> None:
    with pytest.raises(ValueError, match="stream"):
        CursorAdvance(UUID(int=1), UUID(int=2), " ", None, "c", INGESTED_AT)


def test_response_headers_are_looked_up_case_insensitively() -> None:
    response = HttpResponse("https://x.example/", 200, (("content-type", "text/xml"),), b"")

    assert response.header("Content-Type") == "text/xml"
    assert response.header("Location") is None


# --- security review regressions (S05): values PostgreSQL can't store must not reach it ---


@pytest.mark.parametrize("unsafe", ["\ud800", "\x00", chr(0x202E), chr(0x2028), chr(0x200B)])
def test_a_discovered_reference_refuses_characters_a_database_or_screen_mishandles(
    unsafe: str,
) -> None:
    with pytest.raises(ValueError, match="reference_from"):
        DiscoveredItem(f"syn{unsafe}item")


def test_reference_from_escapes_untrusted_text_into_an_acceptable_reference() -> None:
    reference = reference_from("syn\ud800item" + chr(0x202E))

    assert reference == "syn\\U0000d800item\\U0000202e"
    assert DiscoveredItem(reference).reference == reference
    assert reference_from("x" * 600) == "x" * MAX_REFERENCE_LENGTH
    assert reference_from("  ") == BLANK_REFERENCE


def test_an_id_that_is_blank_after_the_cut_still_gives_a_usable_reference() -> None:
    # Round 3: 600 spaces and an "x" used to be cut to 512 spaces, which failed discovery.
    reference = reference_from(" " * 600 + "x")

    assert DiscoveredItem(reference).reference == BLANK_REFERENCE


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("doc" + chr(0xE0001), "doc" + chr(0xE000) + "1"),  # 8-digit escapes: no overlap
        ("doc\x00", "doc\\U00000000"),  # a literal escape text vs the escaped character
        ("", "\x00"),  # the blank fallback is not the escape of NUL
        (" ", "\\blank"),
        ("a\\b", "a\\\\b"),
        ("x\ty", "x y"),
    ],
)
def test_reference_from_gives_different_ids_different_references(first: str, second: str) -> None:
    assert reference_from(first) != reference_from(second)


@pytest.mark.parametrize("cursor", ["tok\x00en", "tok\ud800", "x" * (MAX_CURSOR_LENGTH + 1)])
def test_a_cursor_postgres_cannot_store_fails_discovery_not_the_commit(cursor: str) -> None:
    with pytest.raises(ValueError, match="next_cursor"):
        Discovery((), cursor)


@pytest.mark.parametrize("token", ["page" + chr(0x200B) + "2", "a\tb", "emoji" + chr(0x200D)])
def test_a_cursor_keeps_any_token_postgres_can_store(token: str) -> None:
    assert Discovery((), token).next_cursor == token
