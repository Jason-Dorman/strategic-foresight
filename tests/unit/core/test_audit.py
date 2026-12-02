"""Audit events name an actor, an action and an object type."""

from dataclasses import replace
from typing import Any
from uuid import UUID

import pytest

from tests.synthetic import an_audit_event


@pytest.mark.parametrize("field", ["actor", "action", "object_type"])
def test_required_text_fields_cannot_be_blank(field: str) -> None:
    event = an_audit_event(UUID(int=1), UUID(int=2))

    blank: dict[str, Any] = {field: " "}

    with pytest.raises(ValueError, match=field):
        replace(event, **blank)


def test_version_ids_are_optional() -> None:
    event = an_audit_event(UUID(int=1), UUID(int=2))

    assert event.before_version_id is None
    assert event.after_version_id is None
