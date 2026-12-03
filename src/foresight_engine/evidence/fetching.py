"""The HTTP port adapters fetch through, and the errors it raises (spec 15 "SSRF / fetching").

The implementation is the hardened client in ``evidence.adapters.http``: a per-source host
allowlist, HTTPS only, public destinations only (checked after DNS resolution and on every
redirect, with the connection pinned to the checked address), and size, time and rate limits.

Two families of error, because ingestion treats them differently:

* :class:`FetchRefusedError`: the fetch policy refused the destination or the response.
  Retrying would be refused again, so ingestion quarantines the item.
* :class:`FetchFailedError`: the fetch failed in transit (DNS failure, refused connection,
  timeout, malformed HTTP). Ingestion fails the sync so that it can be retried.

Error messages name the host at most. They never contain a query string, which may hold an API
key, or response content, which is untrusted.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class HttpResponse:
    """A final (non-redirect) response, with its body read in full within the size limit."""

    url: str
    """The URL that produced this response, after any redirects."""
    status: int
    headers: tuple[tuple[str, str], ...]
    """Header names lowercased, in the order received. Untrusted."""
    body: bytes

    def header(self, name: str) -> str | None:
        """The first value of the header ``name`` (case-insensitive), if present."""
        wanted = name.lower()
        return next((value for key, value in self.headers if key == wanted), None)


class HttpClient(Protocol):
    """Fetches one URL with ``GET``. Follows redirects only to allowed destinations."""

    def get(self, url: str, headers: Mapping[str, str] | None = None) -> HttpResponse:
        """Fetch ``url``.

        ``headers`` are sent to the first host only, and dropped if a redirect leaves it.
        Any status other than a followed redirect is returned, not raised: what a 404 means
        is the adapter's decision.

        Raises:
            FetchRefusedError: the policy refused a destination or the response.
            FetchFailedError: the request failed in transit.
        """
        ...


class FetchRefusedError(Exception):
    """The fetch policy refused this fetch. Ingestion quarantines the item."""


class DestinationNotAllowedError(FetchRefusedError):
    """The URL is not HTTPS, its host is not on the source's allowlist, or it is malformed."""


class BlockedAddressError(FetchRefusedError):
    """The host resolved to an address that is not public: private, loopback, link-local,
    multicast, reserved, or a public form embedding one of those (SSRF guard)."""


class TooManyRedirectsError(FetchRefusedError):
    """The redirect chain was longer than the policy allows."""


class ResponseTooLargeError(FetchRefusedError):
    """The response body was larger than the policy allows."""


class UnexpectedContentEncodingError(FetchRefusedError):
    """The server compressed the body although the client asked for ``identity``.

    Refused rather than decompressed, so a small response can't expand without bound.
    """


class FetchFailedError(Exception):
    """The request failed in transit. Ingestion fails the sync so it can be retried."""


class FetchTimeoutError(FetchFailedError):
    """The request took longer than the policy allows."""
