"""Required text fields reject empty and whitespace-only values without echoing them."""

import pytest

from foresight_engine.core.text import require_optional_text, require_text


@pytest.mark.parametrize("value", ["", " ", "\t\n", "\N{NO-BREAK SPACE}"])
def test_blank_values_are_rejected_by_field_name(value: str) -> None:
    with pytest.raises(ValueError, match=r"^unit must not be empty or whitespace$"):
        require_text("unit", value)


def test_text_with_a_visible_character_is_accepted() -> None:
    require_text("unit", " % ")


def test_an_optional_field_may_be_absent_but_not_blank() -> None:
    require_optional_text("title", None)
    with pytest.raises(ValueError, match="title"):
        require_optional_text("title", " ")
