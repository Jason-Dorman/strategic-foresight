"""Identifier-generation port and its deterministic implementation.

Records use UUID primary keys (spec 10.2). Domain code asks an injected :class:`IdGenerator`
for them so tests and replays produce predictable identifiers. The random (UUIDv4) system
implementation lives in :mod:`foresight_engine.core.system`.
"""

from typing import Protocol
from uuid import UUID


class IdGenerator(Protocol):
    """Source of new unique identifiers."""

    def new_id(self) -> UUID:
        """Return an identifier never returned before by this generator."""
        ...


class SequentialIdGenerator:
    """Deterministic :class:`IdGenerator`: UUIDs whose integer values count up from ``start``."""

    def __init__(self, start: int = 1) -> None:
        self._next = start

    def new_id(self) -> UUID:
        identifier = UUID(int=self._next)
        self._next += 1
        return identifier
