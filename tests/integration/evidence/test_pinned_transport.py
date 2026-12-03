"""The pinned transport against a real loopback HTTP server (no TLS, no external network).

The TLS step is replaced by a pass-through wrapper so the exchange can be observed in plain
HTTP; TLS settings are unit-tested in tests/unit/evidence/adapters/test_transport_tls.py.
These tests open loopback sockets, which unit tests never do, so they live with the
integration tests, and measure real elapsed time to prove the watchdog's hard limit.
"""

import http.server
import socket
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from ipaddress import ip_address

import pytest

from foresight_engine.evidence.adapters.http.ports import PinnedRequest
from foresight_engine.evidence.adapters.http.transport import PinnedHttpsTransport
from foresight_engine.evidence.fetching import (
    FetchFailedError,
    FetchTimeoutError,
    ResponseTooLargeError,
)

_LOOPBACK = ip_address("127.0.0.1")
_DRIP_INTERVAL_SECONDS = 0.05


@dataclass
class _Seen:
    hosts: list[str | None] = field(default_factory=list)
    headers: list[dict[str, str]] = field(default_factory=list)


class _Handler(http.server.BaseHTTPRequestHandler):
    seen: _Seen

    def do_GET(self) -> None:
        self.seen.hosts.append(self.headers.get("Host"))
        self.seen.headers.append(dict(self.headers.items()))
        route = {
            "/ok": self._ok,
            "/declared-too-large": self._declared_too_large,
            "/streamed-too-large": self._streamed_too_large,
            "/drip": self._drip,
            "/truncated": self._truncated,
            "/not-modified": self._not_modified,
            "/chunked": self._chunked,
            "/identity-truncated": self._identity_truncated,
            "/plus-length-truncated": self._plus_length_truncated,
            "/huge-length": self._huge_length,
            "/listed-length": self._listed_length,
        }[self.path.split("?")[0]]
        route()

    def _ok(self) -> None:
        body = b"payload"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _declared_too_large(self) -> None:
        self.send_response(200)
        self.send_header("Content-Length", "1000000")
        self.end_headers()

    def _streamed_too_large(self) -> None:
        self.send_response(200)
        self.end_headers()  # no Content-Length: the body runs until the connection closes
        for _ in range(64):
            self.wfile.write(b"x" * 1024)

    def _not_modified(self) -> None:
        # A 304 may declare the representation's length but never carries a body.
        self.send_response(304)
        self.send_header("Content-Length", "5123")
        self.end_headers()

    def _chunked(self) -> None:
        # Transfer-Encoding wins over a (misleading) Content-Length.
        self.send_response(200)
        self.send_header("Transfer-Encoding", "chunked")
        self.send_header("Content-Length", "999")
        self.end_headers()
        self.wfile.write(b"5\r\nhello\r\n0\r\n\r\n")
        self.close_connection = True

    def _cut_short(self, *headers: tuple[str, str]) -> None:
        self.send_response(200)
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(b"ten bytes!")
        self.close_connection = True

    def _identity_truncated(self) -> None:
        # Not "chunked", so http.client frames the body by Content-Length after all.
        self._cut_short(("Transfer-Encoding", "identity"), ("Content-Length", "100"))

    def _plus_length_truncated(self) -> None:
        self._cut_short(("Content-Length", "+100"))  # http.client's int() accepts the sign

    def _huge_length(self) -> None:
        # Over Python's 4300-digit int() limit: http.client ignores it; nothing may crash.
        self._cut_short(("Content-Length", "9" * 5000))

    def _listed_length(self) -> None:
        self._cut_short(("Content-Length", "100, 100"))

    def _truncated(self) -> None:
        self.send_response(200)
        self.send_header("Content-Length", "100")
        self.end_headers()
        self.wfile.write(b"only part of the body")
        self.close_connection = True

    def _drip(self) -> None:
        # One byte at a time, each well within a per-read timeout: only a total limit stops it.
        self.send_response(200)
        self.send_header("Content-Length", "10000")
        self.end_headers()
        try:
            for _ in range(10000):
                self.wfile.write(b"x")
                self.wfile.flush()
                time.sleep(_DRIP_INTERVAL_SECONDS)
        except OSError:
            return  # the client gave up, as it should

    def log_message(self, format: str, *args: object) -> None:
        """Silence the default stderr access log."""


@dataclass
class _Server:
    port: int
    seen: _Seen


@pytest.fixture
def server() -> Iterator[_Server]:
    seen = _Seen()
    handler = type("Handler", (_Handler,), {"seen": seen})
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    httpd.daemon_threads = True
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield _Server(httpd.server_address[1], seen)
    httpd.shutdown()
    httpd.server_close()


def _plaintext(raw: socket.socket, _host: str) -> socket.socket:
    return raw


def _transport() -> PinnedHttpsTransport:
    return PinnedHttpsTransport(socket.create_connection, _plaintext)


def _request(port: int, target: str, **limits: float) -> PinnedRequest:
    values: dict[str, float] = {
        "max_bytes": 4096,
        "connect_timeout_seconds": 2.0,
        "read_timeout_seconds": 2.0,
        "total_timeout_seconds": 5.0,
    } | limits
    return PinnedRequest(
        host="api.example.org",
        port=port,
        address=_LOOPBACK,
        target=target,
        headers=(("Accept-Encoding", "identity"), ("Connection", "close")),
        max_bytes=int(values["max_bytes"]),
        connect_timeout_seconds=values["connect_timeout_seconds"],
        read_timeout_seconds=values["read_timeout_seconds"],
        total_timeout_seconds=values["total_timeout_seconds"],
    )


def test_the_exchange_goes_to_the_pinned_address_under_the_host_name(server: _Server) -> None:
    # api.example.org never resolves here: the connection can only go to the pinned address.
    response = _transport().send(_request(server.port, "/ok?q=1"))

    assert (response.status, response.body) == (200, b"payload")
    assert ("content-type", "text/plain") in response.headers
    assert server.seen.hosts == [f"api.example.org:{server.port}"]
    assert server.seen.headers[0]["Accept-Encoding"] == "identity"


def test_a_declared_size_over_the_limit_is_refused_before_reading(server: _Server) -> None:
    with pytest.raises(ResponseTooLargeError, match="declared"):
        _transport().send(_request(server.port, "/declared-too-large"))


def test_a_body_that_grows_past_the_limit_is_refused(server: _Server) -> None:
    with pytest.raises(ResponseTooLargeError):
        _transport().send(_request(server.port, "/streamed-too-large", max_bytes=10_000))


def test_a_server_dripping_bytes_is_cut_off_at_the_total_time_limit(server: _Server) -> None:
    started = time.monotonic()

    with pytest.raises(FetchTimeoutError):
        _transport().send(
            _request(server.port, "/drip", total_timeout_seconds=0.5, max_bytes=100_000)
        )

    assert time.monotonic() - started < 3.0


def test_a_body_cut_short_of_its_declared_length_is_a_failure_not_content(
    server: _Server,
) -> None:
    with pytest.raises(FetchFailedError, match="ended before its declared length"):
        _transport().send(_request(server.port, "/truncated"))


def test_a_not_modified_response_with_a_declared_length_is_not_truncation(
    server: _Server,
) -> None:
    response = _transport().send(_request(server.port, "/not-modified"))

    assert (response.status, response.body) == (304, b"")


def test_a_chunked_body_is_framed_by_its_chunks_not_its_content_length(server: _Server) -> None:
    response = _transport().send(_request(server.port, "/chunked"))

    assert response.body == b"hello"


@pytest.mark.parametrize("target", ["/identity-truncated", "/plus-length-truncated"])
def test_a_body_framed_the_way_http_client_frames_it_is_checked_for_completeness(
    server: _Server, target: str
) -> None:
    # Round-2 review: a second parser of Content-Length disagreed with http.client's and let a
    # truncated body through. The check now uses http.client's own framing.
    with pytest.raises(FetchFailedError, match="ended before its declared length"):
        _transport().send(_request(server.port, target))


@pytest.mark.parametrize("target", ["/huge-length", "/listed-length"])
def test_an_invalid_content_length_is_a_failure_not_a_read_to_the_end(
    server: _Server, target: str
) -> None:
    # Round 3 (RFC 9112 6.3): reading to EOF instead could return a fragment as the body.
    with pytest.raises(FetchFailedError, match="invalid Content-Length"):
        _transport().send(_request(server.port, target))


def test_a_refused_connection_is_a_transient_failure() -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        closed_port = probe.getsockname()[1]

    with pytest.raises(FetchFailedError, match="ConnectionRefusedError"):
        _transport().send(_request(closed_port, "/ok"))
