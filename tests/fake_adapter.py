"""A scripted source adapter for tests: the only adapter S05 ships (BUILD-PLAN S05 scope).

Each item's reference maps to what ``fetch`` and ``normalize`` should do: return bytes and
envelopes, or raise. Every call is recorded so tests can assert on the adapter's use.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field

from foresight_engine.evidence.adapter import (
    AdapterHealth,
    DiscoveredItem,
    Discovery,
    DiscoveryWindow,
    RawItem,
)
from foresight_engine.evidence.envelopes import Envelope


@dataclass(frozen=True)
class ScriptedItem:
    content: bytes = b"synthetic content"
    envelopes: Sequence[object] = ()
    """What ``normalize`` returns. Objects other than envelopes are allowed on purpose."""
    fetch_error: Exception | None = None
    normalize_error: Exception | None = None
    media_type: str | None = "text/plain"


@dataclass
class ScriptedAdapter:
    items: dict[str, ScriptedItem]
    next_cursor: str = "syn-cursor-1"
    discover_error: Exception | None = None
    discovered_with: list[tuple[str | None, DiscoveryWindow]] = field(default_factory=list)
    fetched: list[str] = field(default_factory=list)

    def discover(self, cursor: str | None, window: DiscoveryWindow) -> Discovery:
        self.discovered_with.append((cursor, window))
        if self.discover_error is not None:
            raise self.discover_error
        items = tuple(DiscoveredItem(reference) for reference in self.items)
        return Discovery(items, self.next_cursor)

    def fetch(self, item: DiscoveredItem) -> RawItem:
        self.fetched.append(item.reference)
        scripted = self.items[item.reference]
        if scripted.fetch_error is not None:
            raise scripted.fetch_error
        return RawItem(item, scripted.content, scripted.media_type)

    def normalize(self, raw: RawItem) -> Sequence[Envelope]:
        scripted = self.items[raw.item.reference]
        if scripted.normalize_error is not None:
            raise scripted.normalize_error
        return scripted.envelopes  # type: ignore[return-value]  # may hold non-envelopes on purpose

    def healthcheck(self) -> AdapterHealth:
        return AdapterHealth(healthy=True, detail="scripted")
