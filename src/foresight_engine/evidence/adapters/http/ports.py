"""What the HTTP client needs from DNS and from the wire, as ports, so the client's rules can
be tested without a network."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from foresight_engine.evidence.adapters.http.destinations import IpAddress


class Resolver(Protocol):
    """Looks up a host's addresses."""

    def resolve(self, host: str, port: int) -> Sequence[IpAddress]:
        """Every address ``host`` resolves to, in the resolver's order.

        Raises:
            FetchFailedError: the lookup failed.
        """
        ...


@dataclass(frozen=True)
class PinnedRequest:
    """One ``GET`` sent to an address that has already been checked.

    The transport connects to ``address`` and never resolves ``host`` itself; ``host`` is used
    only for TLS (SNI and certificate verification) and the ``Host`` header. A DNS answer that
    changes after the check (DNS rebinding) therefore can't redirect the connection.
    """

    host: str
    port: int
    address: IpAddress
    target: str
    headers: tuple[tuple[str, str], ...]
    max_bytes: int
    connect_timeout_seconds: float
    read_timeout_seconds: float
    total_timeout_seconds: float
    """Hard limit for the whole exchange, connection included."""


@dataclass(frozen=True)
class TransportResponse:
    status: int
    headers: tuple[tuple[str, str], ...]
    """Names lowercased."""
    body: bytes


class Transport(Protocol):
    """Performs one pinned exchange."""

    def send(self, request: PinnedRequest) -> TransportResponse:
        """Send ``request`` and read the whole response body.

        Raises:
            ResponseTooLargeError: the body is larger than ``request.max_bytes``.
            FetchTimeoutError: a timeout expired.
            FetchFailedError: the connection, TLS or HTTP failed.
        """
        ...
