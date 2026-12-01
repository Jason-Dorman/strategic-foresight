"""Redactor: turns arbitrary data into secret-free, JSON-serialisable values."""

import json
from dataclasses import dataclass, field
from typing import NamedTuple

import pytest
from pydantic import BaseModel, ConfigDict, SecretBytes, SecretStr, computed_field

from foresight_engine.core.redaction import (
    REDACTED,
    UNREPRESENTABLE,
    Redactor,
    unique_key,
    was_altered,
)

_SECRET = "s3cr3t-value-123"  # noqa: S105 - synthetic value used to prove redaction


def _redact(value: object, *secrets: str) -> object:
    return Redactor(secret_values=secrets).redact(value)


# --- Sensitive names -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "name",
    [
        "api_key",
        "Api-Key",
        "password",
        "passwords",
        "password_hash",
        "token",
        "accessToken",
        "refreshToken",
        "authToken",
        "authorization",
        "cookie",
        "cookies",
        "client_secret",
        "clientSecret",
        "secrets",
        "secretKey",
        "privateKey",
        "credentials",
        "APIToken",
        "DBPassword",
        "SMTPPassword",
        "AWSSecretKey",
        "JWTToken",
        "accesstoken",
        "clientsecret",
        "api_keys",
        "apiKeys",
        "AccessKeys",
        "privateKeyPem",
        "tokenValue",
        "auth",
        "token_count",  # over-redacted by design: "token" not followed by "s" is sensitive
    ],
)
def test_value_under_sensitive_name_is_redacted(name: str) -> None:
    assert _redact({name: "visible-if-not-redacted"}) == {name: REDACTED}


@pytest.mark.parametrize(
    "name",
    ["tokens_used", "input_tokens", "idempotency_key", "canonical_key", "resolution_authority"],
)
def test_ordinary_names_are_not_redacted(name: str) -> None:
    # Usage counts and identifiers must stay readable (e.g. LLM token usage from S15).
    assert _redact({name: 42}) == {name: 42}


def test_credential_tuple_under_auth_is_redacted() -> None:
    assert _redact({"auth": ("alice", "hunter2")}) == {"auth": REDACTED}


# --- Pairs, models and dataclasses -------------------------------------------------------------


def test_list_of_header_pairs_is_redacted_by_name() -> None:
    headers = [("Authorization", "Bearer abc"), ("Accept", "x")]

    assert _redact(headers) == [["Authorization", REDACTED], ["Accept", "x"]]


def test_list_of_bytes_header_pairs_is_redacted_by_name() -> None:
    # ASGI scope["headers"] and raw httpx headers are (bytes, bytes) pairs.
    headers = [(b"authorization", b"Bearer abc"), (b"accept", b"x")]

    redacted = _redact(headers)

    assert "Bearer abc" not in json.dumps(redacted)
    assert redacted == [["b'authorization'", REDACTED], ["b'accept'", "b'x'"]]


def test_a_two_item_list_that_is_not_a_list_of_pairs_is_plain_data() -> None:
    assert _redact({"tags": ["api_key", "x"]}) == {"tags": ["api_key", "x"]}


def test_pydantic_model_fields_are_checked_by_name() -> None:
    class _Config(BaseModel):
        password: str = "hunter2"  # noqa: S105 - synthetic value
        host: str = "db"

    assert _redact({"cfg": _Config()}) == {"cfg": {"password": REDACTED, "host": "db"}}


def test_pydantic_model_extra_and_computed_fields_are_kept() -> None:
    class _Flexible(BaseModel):
        model_config = ConfigDict(extra="allow")
        a: int = 1

        @computed_field  # type: ignore[prop-decorator]
        @property
        def doubled(self) -> int:
            return self.a * 2

    model = _Flexible.model_validate({"a": 1, "other": "y", "api_token": "t"})

    assert _redact(model) == {"a": 1, "other": "y", "api_token": REDACTED, "doubled": 2}


def test_dataclass_fields_are_checked_by_name() -> None:
    @dataclass
    class _Credentials:
        user: str
        token: str

    assert _redact(_Credentials("alice", "abc")) == {"user": "alice", "token": REDACTED}


class _Credentials(NamedTuple):
    user: str
    password: str


def test_named_tuple_fields_are_checked_by_name() -> None:
    assert _redact(_Credentials("bob", "pw")) == {"user": "bob", "password": REDACTED}


def test_value_that_fails_to_render_becomes_a_placeholder_without_losing_siblings() -> None:
    class _Broken(BaseModel):
        a: int = 1

        @computed_field  # type: ignore[prop-decorator]
        @property
        def boom(self) -> int:
            raise RuntimeError("cannot compute")

    assert _redact({"m": _Broken(), "other": 5}) == {"m": UNREPRESENTABLE, "other": 5}


# --- Cycles and depth --------------------------------------------------------------------------


@dataclass
class _Node:
    name: str
    children: list["_Node"] = field(default_factory=list)
    parent: "_Node | None" = None


def test_cyclic_structure_does_not_crash() -> None:
    root = _Node("root")
    root.children.append(_Node("child", parent=root))

    redacted = _redact(root)

    assert "<cycle>" in json.dumps(redacted)


def test_self_referencing_list_does_not_crash() -> None:
    items: list[object] = [1]
    items.append(items)

    assert _redact(items) == [1, "<cycle>"]


def test_very_deep_structure_is_truncated() -> None:
    deep: object = "leaf"
    for _ in range(500):
        deep = [deep]

    assert "<max depth>" in json.dumps(_redact(deep))


# --- Known secret values -----------------------------------------------------------------------


def test_known_secret_value_is_redacted_from_text() -> None:
    assert _redact(f"https://api/?key={_SECRET}&x=1", _SECRET) == f"https://api/?key={REDACTED}&x=1"


def test_secret_types_are_never_revealed() -> None:
    assert _redact([SecretStr("a"), SecretBytes(b"b")]) == [REDACTED, REDACTED]


def test_secret_used_as_a_key_is_redacted() -> None:
    assert _redact({_SECRET: 1}, _SECRET) == {REDACTED: 1}


def test_redacted_keys_never_overwrite_each_other() -> None:
    redacted = _redact({REDACTED: 1, _SECRET: 2}, _SECRET)

    assert isinstance(redacted, dict)
    assert sorted(redacted.values()) == [1, 2]


def test_numeric_secret_is_redacted() -> None:
    assert _redact({"pin_code": 98765}, "98765") == {"pin_code": REDACTED}


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_floats_become_text(value: float) -> None:
    # Strict JSON has no NaN/Infinity; logs must stay parseable.
    assert _redact(value) == str(value)


@pytest.mark.parametrize(
    ("secret", "text"),
    [
        pytest.param("ab'cd-1234", str(["x\"y ab'cd-1234"]), id="single-quote-escaped-in-repr"),
        pytest.param("ab\\cd-1234", repr(repr("ab\\cd-1234")), id="doubly-escaped-repr"),
        pytest.param("pässwörd-1234", ascii("pässwörd-1234"), id="ascii-escaped"),
    ],
)
def test_escaped_forms_of_a_secret_are_redacted(secret: str, text: str) -> None:
    redacted = _redact(text, secret)

    assert redacted != text
    assert "1234" not in str(redacted)


def test_overlapping_secrets_are_both_redacted() -> None:
    assert _redact("abcdef-1234-zzzz and more", "abcdef-1234", "f-1234-zzzz") == (
        f"{REDACTED} and more"
    )


def test_empty_secret_values_are_ignored() -> None:
    # An empty secret would otherwise redact every position in every string.
    assert _redact("plain text", "", _SECRET) == "plain text"


def test_unserializable_object_is_rendered_as_text() -> None:
    redacted = _redact(object())

    assert isinstance(redacted, str)
    assert redacted.startswith("<object object")


# --- was_altered ---


@pytest.mark.parametrize(
    ("original", "expected"),
    [
        pytest.param({"password": "x"}, True, id="redacted"),
        pytest.param({"note": "plain"}, False, id="unchanged"),
        pytest.param("x", False, id="text"),
    ],
)
def test_was_altered_reports_hidden_content(original: object, expected: bool) -> None:
    assert was_altered(_redact(original)) is expected


def test_truncated_or_unrepresentable_output_counts_as_altered() -> None:
    deep: object = {"password": "x"}
    for _ in range(40):
        deep = {"x": deep}

    assert was_altered(_redact(deep)) is True
    assert was_altered(UNREPRESENTABLE) is True


# --- unique_key ---------------------------------------------------------------------------------


def test_unique_key_suffixes_only_on_collision() -> None:
    existing = {"level": 1, "level#2": 2}

    assert unique_key("message", existing) == "message"
    assert unique_key("level", existing) == "level#3"
