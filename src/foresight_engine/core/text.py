"""Validation of required text fields on domain records."""

import unicodedata


def require_text(field: str, value: str) -> None:
    """Reject an empty or whitespace-only value for a required text field.

    Raises:
        ValueError: ``value`` has no non-whitespace character. The message names ``field``
            but never echoes the value.
    """
    if not value.strip():
        raise ValueError(f"{field} must not be empty or whitespace")


def require_optional_text(field: str, value: str | None) -> None:
    """Like :func:`require_text`, but ``None`` (not given) is allowed."""
    if value is not None:
        require_text(field, value)


_UNSAFE_IN_IDENTIFIERS = frozenset({"Cc", "Cs", "Cf", "Zl", "Zp"})
"""Control, surrogate, format (incl. bidi overrides) and line/paragraph separator characters."""


def has_unsafe_identifier_characters(value: str) -> bool:
    """True when ``value`` holds a character an identifier never needs and a database or a
    screen may mishandle: a control character (NUL included), a lone surrogate (which
    PostgreSQL can't store), a format character such as a bidi override, or a line or
    paragraph separator."""
    return any(unicodedata.category(character) in _UNSAFE_IN_IDENTIFIERS for character in value)


_BIDI_CONTROLS = frozenset(chr(code) for code in (*range(0x202A, 0x202F), *range(0x2066, 0x206A)))
"""Bidi embeddings, overrides and isolates: they reorder how the text around them is shown,
so ``https://x/\u202egro.elgoog`` displays as another address. Zero-width joiners and the
left-to-right and right-to-left marks stay allowed: real text in several scripts uses them."""
_LINE_SEPARATORS = frozenset({"\u2028", "\u2029"})


def has_unsafe_display_characters(value: str) -> bool:
    """True when ``value``, meant to be shown on one line, holds a control character, a lone
    surrogate, a bidi embedding, override or isolate, or a line or paragraph separator."""
    return any(
        unicodedata.category(character) in {"Cc", "Cs"}
        or character in _BIDI_CONTROLS
        or character in _LINE_SEPARATORS
        for character in value
    )
