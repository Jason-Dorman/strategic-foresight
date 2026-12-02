"""Validation of required text fields on domain records."""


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
