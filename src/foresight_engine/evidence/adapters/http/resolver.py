"""System DNS resolution for the HTTP client.

Uses the operating system's resolver (``getaddrinfo``). Limitation: the lookup has no timeout
of its own; it is bounded by the system resolver's configuration (``/etc/resolv.conf``).
"""

import socket
from collections.abc import Sequence
from ipaddress import ip_address

from foresight_engine.evidence.adapters.http.destinations import IpAddress
from foresight_engine.evidence.fetching import FetchFailedError


class SystemResolver:
    """Implements :class:`~foresight_engine.evidence.adapters.http.ports.Resolver`."""

    def resolve(self, host: str, port: int) -> Sequence[IpAddress]:
        try:
            answers = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except (OSError, UnicodeError) as error:
            raise FetchFailedError("the host name could not be resolved") from error
        addresses = (ip_address(str(answer[4][0])) for answer in answers)
        return tuple(dict.fromkeys(addresses))
