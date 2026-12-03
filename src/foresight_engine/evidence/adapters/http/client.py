"""The hardened HTTP client: implements :class:`~foresight_engine.evidence.fetching.HttpClient`.

For every request, the first and each redirect alike:

1. the URL must pass the source's fetch policy (``destinations``);
2. the request waits its turn under the source's rate limit;
3. the host is resolved, and every address must be public;
4. the request goes to the first address over a pinned connection (``transport``), so a DNS
   answer that changes afterwards (DNS rebinding) can't redirect it;
5. a compressed body is refused (``Accept-Encoding: identity`` is always sent).

A redirect is followed only to a destination that passes the same checks, at most
``max_redirects`` times, all within one total time limit. Headers the caller passes (an API
key, say) go to the first host only and are dropped when a redirect leaves it.
"""

from collections.abc import Mapping
from urllib.parse import urljoin

from foresight_engine.core.clock import MonotonicClock
from foresight_engine.evidence.adapters.http.destinations import (
    Destination,
    FetchPolicy,
    destination_for,
    require_public_address,
)
from foresight_engine.evidence.adapters.http.ports import PinnedRequest, Resolver, Transport
from foresight_engine.evidence.adapters.http.rate_limit import RequestSpacing
from foresight_engine.evidence.fetching import (
    DestinationNotAllowedError,
    FetchTimeoutError,
    HttpResponse,
    TooManyRedirectsError,
    UnexpectedContentEncodingError,
)

REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
RESERVED_HEADERS = frozenset(
    {"host", "connection", "accept-encoding", "content-length", "transfer-encoding", "user-agent"}
)
"""Headers the client sets itself; a caller may not pass them."""


class HardenedHttpClient:
    """One source's HTTP client. Build one per source, with that source's policy and limit."""

    def __init__(
        self,
        policy: FetchPolicy,
        resolver: Resolver,
        transport: Transport,
        spacing: RequestSpacing,
        clock: MonotonicClock,
    ) -> None:
        self._policy = policy
        self._resolver = resolver
        self._transport = transport
        self._spacing = spacing
        self._clock = clock

    def get(self, url: str, headers: Mapping[str, str] | None = None) -> HttpResponse:
        """See :meth:`HttpClient.get <foresight_engine.evidence.fetching.HttpClient.get>`.

        Raises:
            ValueError: ``headers`` include one the client sets itself.
        """
        caller_headers = _caller_headers(headers or {})
        destination = destination_for(url, self._policy)
        origin = destination.host
        deadline: float | None = None
        for _ in range(self._policy.max_redirects + 1):
            self._spacing.acquire()
            if deadline is None:
                deadline = self._clock.seconds() + self._policy.total_timeout_seconds
            extra = caller_headers if destination.host == origin else ()
            response = self._exchange(destination, extra, deadline)
            location = _redirect_location(response)
            if location is None:
                return response
            destination = _redirect_destination(destination, location, self._policy)
        raise TooManyRedirectsError(
            f"more than {self._policy.max_redirects} redirects were offered"
        )

    def _exchange(
        self, destination: Destination, extra: tuple[tuple[str, str], ...], deadline: float
    ) -> HttpResponse:
        remaining = deadline - self._clock.seconds()
        if remaining <= 0:
            raise FetchTimeoutError("the fetch ran out of time")
        address = require_public_address(self._resolver.resolve(destination.host, destination.port))
        policy = self._policy
        sent = self._transport.send(
            PinnedRequest(
                host=destination.host,
                port=destination.port,
                address=address,
                target=destination.target,
                headers=self._base_headers() + extra,
                max_bytes=policy.max_bytes,
                connect_timeout_seconds=policy.connect_timeout_seconds,
                read_timeout_seconds=policy.read_timeout_seconds,
                total_timeout_seconds=remaining,
            )
        )
        response = HttpResponse(destination.url, sent.status, sent.headers, sent.body)
        _require_identity_encoding(response)
        return response

    def _base_headers(self) -> tuple[tuple[str, str], ...]:
        return (
            ("User-Agent", self._policy.user_agent),
            ("Accept-Encoding", "identity"),
            ("Connection", "close"),
        )


def _caller_headers(headers: Mapping[str, str]) -> tuple[tuple[str, str], ...]:
    reserved = sorted(name for name in headers if name.lower() in RESERVED_HEADERS)
    if reserved:
        raise ValueError(f"the client sets these headers itself: {', '.join(reserved)}")
    return tuple(headers.items())


def _redirect_location(response: HttpResponse) -> str | None:
    if response.status not in REDIRECT_STATUSES:
        return None
    return response.header("location")


def _require_identity_encoding(response: HttpResponse) -> None:
    encoding = (response.header("content-encoding") or "identity").strip().lower()
    if encoding != "identity":
        raise UnexpectedContentEncodingError("the server compressed the body; it is not expanded")


def _redirect_destination(current: Destination, location: str, policy: FetchPolicy) -> Destination:
    try:
        target = urljoin(current.url, location)
    except ValueError as error:  # e.g. an unbalanced IPv6 bracket in the Location header
        raise DestinationNotAllowedError("the redirect target is not a valid URL") from error
    return destination_for(target, policy)
