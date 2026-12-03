"""One HTTPS exchange on a connection pinned to an address the client already checked.

Built on the standard library's ``http.client`` (ADR-0008), which gives full control of the
connection: it never reads proxy settings from the environment, never resolves the host itself
here, and never decompresses a body.

* **Pinning:** the TCP connection goes to ``PinnedRequest.address``. TLS still verifies the
  certificate against the host name (SNI and hostname check), so pinning weakens nothing.
* **TLS:** the system trust store, certificate and hostname verification, TLS 1.2 or later.
* **Time:** a connect timeout, a per-read timeout, and a hard limit for the whole exchange. A
  per-read timeout alone can't stop a server that sends one byte just before each read would
  time out, so a watchdog thread shuts the socket down when the total limit expires.
* **Size:** a declared ``Content-Length`` over the limit is refused before reading, and the
  body is read in chunks and refused as soon as it passes the limit.
* **Completeness:** a body shorter than its declared ``Content-Length``, a response with an
  invalid ``Content-Length``, a TLS connection closed without ``close_notify``, or a body cut
  off by the time limit is a failure, never returned as if it were the whole response.

This is the only module that may use ``socket``, ``ssl`` and ``http.client`` (the TID251
``per-file-ignores`` in pyproject.toml), with ``resolver`` for DNS.
"""

import http.client
import socket
import ssl
import threading
from collections.abc import Callable
from contextlib import suppress

from foresight_engine.evidence.adapters.http.ports import PinnedRequest, TransportResponse
from foresight_engine.evidence.fetching import (
    FetchFailedError,
    FetchTimeoutError,
    ResponseTooLargeError,
)

ConnectTcp = Callable[[tuple[str, int], float], socket.socket]
"""Opens a TCP connection to (address, port) within a timeout. Default:
``socket.create_connection``; tests inject a loopback connector."""

WrapTls = Callable[[socket.socket, str], socket.socket]
"""Wraps a connected socket in TLS for a host name. Default: :func:`tls_wrapper`."""

_CHUNK_BYTES = 64 * 1024


def default_tls_context() -> ssl.SSLContext:
    """The system trust store, certificate and hostname verification, TLS 1.2 or later."""
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    return context


def tls_wrapper(context: ssl.SSLContext) -> WrapTls:
    """Wraps sockets in TLS with ``context``, verifying the certificate for the host name."""

    def wrap(raw: socket.socket, host: str) -> socket.socket:
        # A connection closed without a TLS close_notify is an error, not the end of the body:
        # otherwise a forged TCP FIN would cut a close-delimited body short undetected.
        return context.wrap_socket(raw, server_hostname=host, suppress_ragged_eofs=False)

    return wrap


class PinnedHttpsTransport:
    """Implements :class:`~foresight_engine.evidence.adapters.http.ports.Transport`."""

    def __init__(self, connect_tcp: ConnectTcp, wrap_tls: WrapTls) -> None:
        self._connect_tcp = connect_tcp
        self._wrap_tls = wrap_tls

    @classmethod
    def system(cls) -> "PinnedHttpsTransport":
        """A transport using the operating system's sockets and trust store."""
        return cls(socket.create_connection, tls_wrapper(default_tls_context()))

    def send(self, request: PinnedRequest) -> TransportResponse:
        watchdog = _Watchdog(request.total_timeout_seconds)
        connection = _PinnedConnection(request, self._connect_tcp, self._wrap_tls, watchdog)
        watchdog.start()
        try:
            connection.request("GET", request.target, headers=dict(request.headers))
            response = connection.getresponse()
            headers = tuple((name.lower(), value) for name, value in response.getheaders())
            body = _read_body(response, request.max_bytes)
            if watchdog.expired:
                # A shut-down socket reads as end of file, so a cut-off body can look complete.
                raise FetchTimeoutError("the request timed out")
            _require_complete(response)
        except (OSError, http.client.HTTPException) as error:
            if watchdog.expired or isinstance(error, TimeoutError):
                raise FetchTimeoutError("the request timed out") from error
            raise FetchFailedError(f"the request failed ({type(error).__name__})") from error
        finally:
            watchdog.cancel()
            connection.close()
        return TransportResponse(response.status, headers, body)


class _PinnedConnection(http.client.HTTPConnection):
    """An HTTP/1.1 connection whose socket goes to a fixed address, wrapped in TLS."""

    default_port = 443  # so the Host header is the bare host name

    def __init__(
        self,
        request: PinnedRequest,
        connect_tcp: ConnectTcp,
        wrap_tls: WrapTls,
        watchdog: "_Watchdog",
    ) -> None:
        connect_timeout = min(request.connect_timeout_seconds, request.total_timeout_seconds)
        super().__init__(request.host, request.port, timeout=connect_timeout)
        self._connect_timeout = connect_timeout
        self._address = str(request.address)
        self._read_timeout = request.read_timeout_seconds
        self._connect_tcp = connect_tcp
        self._wrap_tls = wrap_tls
        self._watchdog = watchdog

    def connect(self) -> None:
        raw = self._connect_tcp((self._address, self.port), self._connect_timeout)
        self._watchdog.watch(raw)  # covers the TLS handshake too
        secured = self._wrap_tls(raw, self.host)
        self._watchdog.watch(secured)
        secured.settimeout(self._read_timeout)
        self.sock = secured


class _Watchdog:
    """Shuts the watched socket down when the exchange's total time limit expires.

    Shutting a socket down wakes a thread blocked reading it, which then fails with an
    ``OSError`` that the transport reports as a timeout.
    """

    def __init__(self, seconds: float) -> None:
        self._timer = threading.Timer(seconds, self._expire)
        self._timer.daemon = True
        self._lock = threading.Lock()
        self._socket: socket.socket | None = None
        self.expired = False

    def start(self) -> None:
        self._timer.start()

    def cancel(self) -> None:
        self._timer.cancel()

    def watch(self, watched: socket.socket) -> None:
        with self._lock:
            self._socket = watched
            if self.expired:
                _shut_down(watched)

    def _expire(self) -> None:
        with self._lock:
            self.expired = True
            if self._socket is not None:
                _shut_down(self._socket)


def _shut_down(watched: socket.socket) -> None:
    with suppress(OSError):  # already closed: nothing left to interrupt
        watched.shutdown(socket.SHUT_RDWR)


def _read_body(response: http.client.HTTPResponse, max_bytes: int) -> bytes:
    """Read the whole body within ``max_bytes``, framed exactly as http.client frames it.

    ``response.length`` is http.client's own view of the framing: the bytes still to come
    when ``Content-Length`` frames the body (``0`` for a 204 or 304), and ``None`` when the
    body is chunked or runs until the connection closes. Using it, rather than parsing the
    header again, means the size and completeness checks can never disagree with what was
    actually read (RFC 9112 6.3).
    """
    if response.length is None and not response.chunked and response.getheader("content-length"):
        # RFC 9112 6.3: an invalid Content-Length is unrecoverable. Reading to the end of the
        # connection instead could return a fragment as the whole body.
        raise FetchFailedError("the response has an invalid Content-Length")
    if response.length is not None and response.length > max_bytes:
        raise ResponseTooLargeError("the declared response size is over the limit")
    chunks: list[bytes] = []
    size = 0
    while chunk := response.read(_CHUNK_BYTES):
        size += len(chunk)
        if size > max_bytes:
            raise ResponseTooLargeError("the response is larger than the limit")
        chunks.append(chunk)
    return b"".join(chunks)


def _require_complete(response: http.client.HTTPResponse) -> None:
    """http.client returns a short body silently when the peer hangs up early; what it still
    expected is left in ``response.length``. Checked after the time limit, so a body cut off by
    the watchdog is reported as a timeout."""
    if response.length:
        raise FetchFailedError("the response ended before its declared length")
