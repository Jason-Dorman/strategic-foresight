"""The fetch policy and the rules a destination must pass before any connection is made.

A URL is allowed only when all of these hold:

* it is ASCII without whitespace or control characters (adapters percent-encode the rest);
* its scheme is ``https``; plain HTTP is refused, so content and credentials are never sent in
  clear text and can't be altered on the way;
* it has no user name or password, and its port is absent or 443;
* its host is a name (not an IP literal) that is on the source's allowlist, matched exactly.

The host's addresses must then all be public (:func:`is_public_address`): one private answer
among public ones refuses the fetch, since an attacker controlling DNS chooses the order.

Error messages never contain the URL: its query string may hold an API key.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv6Address, IPv6Network, ip_address
from urllib.parse import SplitResult, urlsplit, urlunsplit

from foresight_engine.evidence.fetching import BlockedAddressError, DestinationNotAllowedError

IpAddress = IPv4Address | IPv6Address

HTTPS_PORT = 443
_NAT64 = IPv6Network("64:ff9b::/96")
_REFUSED_IPV6 = (
    IPv6Network("::/96"),  # deprecated IPv4-compatible addresses
    IPv6Network("::ffff:0:0:0/96"),  # SIIT IPv4-translated addresses
)
_LOW_32_BITS = 0xFFFFFFFF
_FIRST_PRINTABLE = 0x21
_LAST_PRINTABLE = 0x7E


@dataclass(frozen=True)
class FetchPolicy:
    """What one source's HTTP client may do. Defaults suit official data APIs and feeds."""

    allowed_hosts: frozenset[str]
    """Exact, lowercase host names (``SourceConfig.allowed_hosts``)."""
    max_bytes: int = 20 * 1024 * 1024
    """Largest response body accepted, after which the fetch is refused."""
    connect_timeout_seconds: float = 10.0
    read_timeout_seconds: float = 30.0
    """Longest wait for any single network read."""
    total_timeout_seconds: float = 60.0
    """Longest a whole fetch may take, redirects included, once its first request starts."""
    max_redirects: int = 5
    user_agent: str = "foresight-engine/0.1"
    """Generic on purpose: no operator name or contact address is sent to sources."""

    def __post_init__(self) -> None:
        if not self.allowed_hosts:
            raise ValueError("a fetch policy needs at least one allowed host")
        if any(host != host.lower() for host in self.allowed_hosts):
            raise ValueError("allowed hosts must be lowercase")
        for name in (
            "max_bytes",
            "connect_timeout_seconds",
            "read_timeout_seconds",
            "total_timeout_seconds",
        ):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be positive")
        if self.max_redirects < 0:
            raise ValueError("max_redirects must not be negative")


@dataclass(frozen=True)
class Destination:
    """A URL that passed the policy, split into what a request needs."""

    url: str
    """The normalised URL (no fragment), used to resolve relative redirects."""
    host: str
    port: int
    target: str
    """The request target: path and query."""


def destination_for(url: str, policy: FetchPolicy) -> Destination:
    """Check ``url`` against ``policy`` (see the module docstring).

    Raises:
        DestinationNotAllowedError: any rule is broken.
    """
    if any(not _FIRST_PRINTABLE <= ord(character) <= _LAST_PRINTABLE for character in url):
        raise DestinationNotAllowedError(
            "the URL contains whitespace, control or non-ASCII characters"
        )
    try:
        parts = urlsplit(url)
    except ValueError as error:  # e.g. an unbalanced IPv6 bracket
        raise DestinationNotAllowedError("the URL is not valid") from error
    if parts.scheme.lower() != "https":
        raise DestinationNotAllowedError("only https URLs are fetched")
    if parts.username is not None or parts.password is not None:
        raise DestinationNotAllowedError("URLs with credentials are not fetched")
    host = _allowed_host(parts, policy)
    _require_https_port(parts)
    path = parts.path or "/"
    target = f"{path}?{parts.query}" if parts.query else path
    normalised = urlunsplit(("https", host, path, parts.query, ""))
    return Destination(url=normalised, host=host, port=HTTPS_PORT, target=target)


def _allowed_host(parts: SplitResult, policy: FetchPolicy) -> str:
    host = parts.hostname
    if not host:
        raise DestinationNotAllowedError("the URL has no host")
    if _is_ip_literal(host):
        raise DestinationNotAllowedError("IP-literal hosts are not fetched; use the host name")
    if host not in policy.allowed_hosts:
        raise DestinationNotAllowedError("the host is not on the source's allowlist")
    return host


def _require_https_port(parts: SplitResult) -> None:
    try:
        port = parts.port
    except ValueError as error:
        raise DestinationNotAllowedError("the URL has an invalid port") from error
    if port not in {None, HTTPS_PORT}:
        raise DestinationNotAllowedError("only the default https port (443) is fetched")


def _is_ip_literal(host: str) -> bool:
    try:
        ip_address(host)
    except ValueError:
        return False
    return True


def require_public_address(addresses: Sequence[IpAddress]) -> IpAddress:
    """The address to connect to: the first one, provided every one is public.

    Raises:
        BlockedAddressError: there are no addresses, or any is not public.
    """
    if not addresses:
        raise BlockedAddressError("the host resolved to no address")
    if not all(is_public_address(address) for address in addresses):
        raise BlockedAddressError("the host resolved to a non-public address")
    return addresses[0]


def is_public_address(address: IpAddress) -> bool:
    """True for a globally routable unicast address.

    Refused: private, loopback, link-local, shared (CGNAT), reserved, documentation,
    unspecified and multicast addresses; IPv6 site-local, IPv4-compatible and IPv4-translated
    addresses; and IPv6 forms that embed a refused IPv4 address (IPv4-mapped, 6to4, Teredo,
    NAT64).
    """
    if address.is_multicast or not address.is_global:
        return False
    if isinstance(address, IPv4Address):
        return not address.is_reserved
    embedded = _embedded_ipv4(address)
    if embedded is not None:
        # Judged by the IPv4 address it reaches. Checked before the reserved ranges, which
        # include the NAT64 prefix that DNS64 resolvers return for public IPv4-only hosts.
        return is_public_address(embedded)
    return not (
        address.is_reserved
        or address.is_site_local
        or any(address in network for network in _REFUSED_IPV6)
    )


def _embedded_ipv4(address: IPv6Address) -> IPv4Address | None:
    if address.ipv4_mapped is not None:
        return address.ipv4_mapped
    if address.sixtofour is not None:
        return address.sixtofour
    if address.teredo is not None:
        return address.teredo[1]
    if address in _NAT64:
        return IPv4Address(int(address) & _LOW_32_BITS)
    return None
