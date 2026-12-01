"""Secret redaction: turn arbitrary data into secret-free, JSON-serialisable values.

Used by structured logging (CLAUDE.md invariant 11). :class:`Redactor` hides secrets three ways:

* **By name.** Values under sensitive names are hidden in mappings, in pydantic models and
  dataclasses (by field name), and in lists of ``(name, value)`` pairs such as HTTP headers
  (``str`` or ``bytes`` names). A name is compared lower-cased with separators removed, so
  ``DBPassword``, ``api-keys`` and ``accesstoken`` all count. It is sensitive if it is ``auth``,
  contains ``password``, ``passwd``, ``secret``, ``credential``, ``authorization``, ``cookie``,
  ``apikey``, ``accesskey`` or ``privatekey``, or contains ``token`` not followed by ``s``.
  So ``input_tokens`` stays readable, while ``token_count`` is deliberately hidden.
* **By value.** Every occurrence of a registered secret (from ``Settings.secret_values()``) is
  hidden in any text, keys and numbers included. So are its escaped forms (``repr``, JSON,
  quote-escaped and ``ascii``, applied up to twice). Overlapping matches are merged, so no
  fragment survives.
* **By type.** ``SecretStr`` and ``SecretBytes`` values are never revealed.

Redaction never raises. Cycles render as ``"<cycle>"`` and nesting beyond 32 levels as
``"<max depth>"``. A value that fails to render (e.g. a raising property) becomes
``"<unrepresentable>"`` without affecting its siblings. Non-finite floats render as text, so
output stays strict JSON. NamedTuples are redacted by field name, like dataclasses.

Limitations: this is a safety net, not a licence to handle secrets carelessly. An unregistered
secret under an innocuous name cannot be recognised; register every credential as a secret
setting. A lone ``(name, value)`` tuple is treated as plain data; only lists of pairs are read
as named values. Very short secrets would redact unrelated text.
"""

import dataclasses
import json
import math
import re
from collections.abc import Iterable, Iterator, Mapping
from typing import Any, TypeGuard, cast

from pydantic import BaseModel, SecretBytes, SecretStr

REDACTED = "[REDACTED]"
CYCLE = "<cycle>"
MAX_DEPTH = "<max depth>"
UNREPRESENTABLE = "<unrepresentable>"
_HIDING_MARKERS = (REDACTED, MAX_DEPTH, UNREPRESENTABLE)

_DEPTH_LIMIT = 32
_ESCAPE_DEPTH = 2
_PAIR_LENGTH = 2
_SENSITIVE_NAMES = frozenset({"auth"})
_SENSITIVE_FRAGMENTS = (
    "password",
    "passwd",
    "secret",
    "credential",
    "authorization",
    "cookie",
    "apikey",
    "accesskey",
    "privatekey",
)
_TOKEN_NOT_PLURAL = re.compile(r"token(?!s)")
_NOT_ALPHANUMERIC = re.compile(r"[^a-z0-9]")


def is_sensitive_name(name: str) -> bool:
    """Whether a field or header called ``name`` should never have its value logged."""
    compact = _NOT_ALPHANUMERIC.sub("", name.lower())
    return (
        compact in _SENSITIVE_NAMES
        or any(fragment in compact for fragment in _SENSITIVE_FRAGMENTS)
        or _TOKEN_NOT_PLURAL.search(compact) is not None
    )


def unique_key(key: str, existing: Mapping[str, object]) -> str:
    """``key``, suffixed (``#2``, ``#3`` ...) if needed so it never overwrites an entry."""
    candidate, suffix = key, 2
    while candidate in existing:
        candidate, suffix = f"{key}#{suffix}", suffix + 1
    return candidate


def was_altered(redacted: object) -> bool:
    """Whether redacted output hides anything, or could not inspect everything.

    Output truncated by depth or replaced because it failed to render counts as altered: the
    original may contain secrets that were never examined.
    """
    text = json.dumps(redacted, default=str)
    return any(marker in text for marker in _HIDING_MARKERS)


def _escape_variants(text: str) -> Iterator[str]:
    """How ``text`` can appear once escaped by Python or JSON (enclosing quotes stripped)."""
    yield repr(text)[1:-1]
    yield json.dumps(text)[1:-1]
    yield ascii(text)[1:-1]
    escaped_backslashes = text.replace("\\", "\\\\")
    yield escaped_backslashes.replace("'", "\\'")
    yield escaped_backslashes.replace('"', '\\"')


def _known_forms(secret: str) -> set[str]:
    forms = {secret}
    for _ in range(_ESCAPE_DEPTH):
        forms |= {variant for form in forms for variant in _escape_variants(form)}
    return forms


def _occurrences(text: str, form: str) -> Iterator[tuple[int, int]]:
    start = text.find(form)
    while start != -1:
        yield start, start + len(form)
        start = text.find(form, start + 1)


def _merged(spans: list[tuple[int, int]]) -> Iterator[tuple[int, int]]:
    """Merge sorted, possibly overlapping spans into disjoint ones."""
    current_start, current_end = spans[0]
    for start, end in spans[1:]:
        if start < current_end:
            current_end = max(current_end, end)
        else:
            yield current_start, current_end
            current_start, current_end = start, end
    yield current_start, current_end


def _is_named_pair(value: object) -> TypeGuard[tuple[str | bytes, object] | list[object]]:
    return (
        isinstance(value, tuple | list)
        and len(value) == _PAIR_LENGTH
        and isinstance(value[0], str | bytes)
    )


def _pair_name(name: str | bytes) -> str:
    return name.decode("latin-1") if isinstance(name, bytes) else name


def _fields_of(value: object) -> Mapping[str, object] | None:
    """Named fields of a pydantic model (incl. extra and computed) or dataclass, else ``None``."""
    if isinstance(value, BaseModel):
        names = [*type(value).model_fields, *type(value).model_computed_fields]
        return {**{name: getattr(value, name) for name in names}, **(value.model_extra or {})}
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {field.name: getattr(value, field.name) for field in dataclasses.fields(value)}
    if isinstance(value, tuple) and hasattr(value, "_fields"):  # NamedTuple
        return dict(zip(value._fields, value, strict=True))
    return None


class Redactor:
    """Removes secrets from data and converts it to JSON-serialisable values."""

    def __init__(self, secret_values: Iterable[str]) -> None:
        self._forms = sorted({f for value in secret_values if value for f in _known_forms(value)})

    def redact(self, value: object) -> object:
        """Return ``value`` with secrets removed, as JSON-serialisable data."""
        return self._redact(value, ())

    def redact_named(self, name: str, value: object) -> object:
        """Redact ``value`` called ``name``; hidden entirely when the name is sensitive."""
        return self._redact_named(name, value, ())

    def redact_text(self, text: str) -> str:
        """Hide every occurrence of a registered secret in ``text``."""
        spans = sorted(span for form in self._forms for span in _occurrences(text, form))
        if not spans:
            return text
        pieces, cursor = [], 0
        for start, end in _merged(spans):
            pieces += [text[cursor:start], REDACTED]
            cursor = end
        pieces.append(text[cursor:])
        return "".join(pieces)

    def _redact(self, value: object, path: tuple[int, ...]) -> object:
        if isinstance(value, SecretStr | SecretBytes):
            return REDACTED
        if value is None or isinstance(value, bool):
            return value
        if isinstance(value, int | float):
            return self._redact_number(value)
        if isinstance(value, str):
            return self.redact_text(value)
        return self._redact_container(value, path)

    def _redact_container(self, value: object, path: tuple[int, ...]) -> object:
        """Descend into ``value``, guarding against cycles and excessive nesting."""
        if id(value) in path:
            return CYCLE
        if len(path) >= _DEPTH_LIMIT:
            return MAX_DEPTH
        try:
            return self._redact_structure(value, (*path, id(value)))
        except Exception:  # a raising property or __str__ must not lose the rest of the data
            return UNREPRESENTABLE

    def _redact_structure(self, value: object, path: tuple[int, ...]) -> object:
        if isinstance(value, Mapping):
            return self._redact_mapping(value, path)
        fields = _fields_of(value)
        if fields is not None:
            return self._redact_mapping(fields, path)
        if isinstance(value, list | tuple | set | frozenset):
            return self._redact_sequence(list(value), path)
        return self.redact_text(str(value))

    def _redact_mapping(self, mapping: Mapping[Any, object], path: tuple[int, ...]) -> object:
        result: dict[str, object] = {}
        for key, item in mapping.items():
            name = str(key)
            result[unique_key(self.redact_text(name), result)] = self._redact_named(
                name, item, path
            )
        return result

    def _redact_sequence(self, items: list[object], path: tuple[int, ...]) -> list[object]:
        # A list made only of (name, value) pairs, e.g. headers, is redacted by name.
        if items and all(_is_named_pair(item) for item in items):
            pairs = cast(list[tuple[str | bytes, object]], items)
            return [self._redact_pair(_pair_name(n), n, v, path) for n, v in pairs]
        return [self._redact(item, path) for item in items]

    def _redact_pair(
        self, name: str, raw_name: str | bytes, value: object, path: tuple[int, ...]
    ) -> list[object]:
        return [self.redact_text(str(raw_name)), self._redact_named(name, value, path)]

    def _redact_named(self, name: str, value: object, path: tuple[int, ...]) -> object:
        return REDACTED if is_sensitive_name(name) else self._redact(value, path)

    def _redact_number(self, value: float) -> object:
        text = str(value)
        if self.redact_text(text) != text:
            return REDACTED
        return value if math.isfinite(value) else text
