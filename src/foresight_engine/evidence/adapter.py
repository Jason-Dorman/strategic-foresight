"""The source adapter contract (spec 5.2): ``discover``, ``fetch``, ``normalize``, ``healthcheck``.

An adapter knows one source's protocol and format, and nothing else. It returns typed values
and never writes to the database: central ingestion
(:class:`~foresight_engine.evidence.ingestion.service.IngestionService`) handles identity,
validation, storage, quarantine and the cursor.

Concrete adapters are infrastructure and live in ``evidence.adapters`` (from S06). They receive
their HTTP client (:class:`~foresight_engine.evidence.fetching.HttpClient`) and any credentials
by injection from the entrypoints.

Errors an adapter may raise, and what ingestion does with them:

* ``discover``: any error fails the sync; nothing is written and the cursor stays put.
* ``fetch``: :class:`~foresight_engine.evidence.fetching.FetchRefusedError` (the fetch policy
  refused the destination or the response) quarantines the item. Anything else, such as
  :class:`~foresight_engine.evidence.fetching.FetchFailedError`, fails the sync so it can be
  retried.
* ``normalize``: any ``Exception`` quarantines the item. Its input is untrusted content, so a
  parsing failure says something about the item, not about the run.

References and cursors are stored, so they may not hold what PostgreSQL can't store (NUL, lone
surrogates). An adapter builds a reference from an untrusted upstream id with
:func:`reference_from`, so one malformed id quarantines one item instead of failing discovery.
"""

import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from foresight_engine.core.text import has_unsafe_identifier_characters, require_text
from foresight_engine.core.timestamps import UtcDateTime
from foresight_engine.evidence.envelopes import Envelope

MAX_REFERENCE_LENGTH = 512
MAX_CURSOR_LENGTH = 4096
BLANK_REFERENCE = "\\blank"
"""What :func:`reference_from` returns for a blank id."""


@dataclass(frozen=True)
class DiscoveryWindow:
    """The span of source time a sync asks about, inclusive. How it maps to the source's
    own parameters (release dates, update times) is the adapter's documented choice."""

    start: UtcDateTime
    end: UtcDateTime

    def __post_init__(self) -> None:
        if self.end < self.start:
            raise ValueError("a discovery window cannot end before it starts")


@dataclass(frozen=True)
class DiscoveredItem:
    """Something to fetch: the source's reference for it, and where to get it."""

    reference: str
    """The upstream id, or another stable name for the item (e.g. a series key and date).
    Build it with :func:`reference_from` when it comes from source text."""
    url: str | None = None

    def __post_init__(self) -> None:
        require_text("reference", self.reference)
        if len(self.reference) > MAX_REFERENCE_LENGTH:
            raise ValueError(f"reference must be at most {MAX_REFERENCE_LENGTH} characters")
        if has_unsafe_identifier_characters(self.reference):
            raise ValueError(
                "reference must not contain control, surrogate, format or separator "
                "characters; build it with reference_from()"
            )


@dataclass(frozen=True)
class Discovery:
    """What ``discover`` found, and where the next sync of the stream should start."""

    items: tuple[DiscoveredItem, ...]
    next_cursor: str
    """Opaque to everyone but the adapter. Stored only after the items are committed. An
    adapter that does not page returns the same value every time, e.g. ``""``."""

    def __post_init__(self) -> None:
        # Checked here, so a cursor PostgreSQL can't store fails discovery instead of failing
        # every commit of the stream. Anything else a source's token may contain is kept.
        if len(self.next_cursor) > MAX_CURSOR_LENGTH:
            raise ValueError(f"next_cursor must be at most {MAX_CURSOR_LENGTH} characters")
        if "\x00" in self.next_cursor or _has_surrogates(self.next_cursor):
            raise ValueError("next_cursor must not contain NUL or lone surrogate characters")


def reference_from(text: str) -> str:
    """A reference built from untrusted source text that :class:`DiscoveredItem` accepts.

    A backslash becomes ``\\\\`` and every other character a reference may not hold (control,
    surrogate, format, separator and non-space whitespace) becomes ``\\UXXXXXXXX``, so the
    escaping is one-to-one: different ids give different references. Only an id longer than
    :data:`MAX_REFERENCE_LENGTH` after escaping is cut, and two ids sharing that prefix then
    share a reference. An id that is blank (after the cut) becomes ``\\blank``, which escaping
    never produces: every backslash it writes is followed by another backslash or a ``U``.
    """
    escaped = "".join(_escaped(character) for character in text)[:MAX_REFERENCE_LENGTH]
    return escaped if escaped.strip() else BLANK_REFERENCE


def _escaped(character: str) -> str:
    if character == "\\":
        return "\\\\"
    if character != " " and (has_unsafe_identifier_characters(character) or character.isspace()):
        return f"\\U{ord(character):08x}"
    return character


def _has_surrogates(text: str) -> bool:
    return any(unicodedata.category(character) == "Cs" for character in text)


@dataclass(frozen=True)
class RawItem:
    """The bytes ``fetch`` retrieved for one item, exactly as received."""

    item: DiscoveredItem
    content: bytes
    media_type: str | None
    """The ``Content-Type`` the source declared, if any. Untrusted."""


@dataclass(frozen=True)
class AdapterHealth:
    """Whether the source answered a cheap probe. ``detail`` never contains credentials."""

    healthy: bool
    detail: str


class SourceAdapter(Protocol):
    """One source's protocol and format (spec 5.2)."""

    def discover(self, cursor: str | None, window: DiscoveryWindow) -> Discovery:
        """List the items to fetch after ``cursor`` (``None`` on a stream's first sync)."""
        ...

    def fetch(self, item: DiscoveredItem) -> RawItem:
        """Retrieve one item's content."""
        ...

    def normalize(self, raw: RawItem) -> Sequence[Envelope]:
        """Turn fetched content into envelopes. Pure: no I/O, no clock."""
        ...

    def healthcheck(self) -> AdapterHealth:
        """Probe the source without ingesting anything."""
        ...
