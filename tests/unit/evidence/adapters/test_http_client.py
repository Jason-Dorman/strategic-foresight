"""The hardened HTTP client with a fake resolver and transport: no network (S05 acceptance).

Covers the S05 SSRF criteria: a private IP, a redirect to a private IP, and DNS rebinding are
all refused, and the connection is always pinned to the address that was checked.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from ipaddress import ip_address

import pytest

from foresight_engine.core.clock import ManualMonotonicClock, ManualSleeper
from foresight_engine.evidence.adapters.http.client import HardenedHttpClient
from foresight_engine.evidence.adapters.http.destinations import FetchPolicy, IpAddress
from foresight_engine.evidence.adapters.http.ports import PinnedRequest, TransportResponse
from foresight_engine.evidence.adapters.http.rate_limit import RequestSpacing
from foresight_engine.evidence.fetching import (
    BlockedAddressError,
    DestinationNotAllowedError,
    FetchTimeoutError,
    TooManyRedirectsError,
    UnexpectedContentEncodingError,
)

PUBLIC = ip_address("93.184.216.34")
OTHER_PUBLIC = ip_address("93.184.216.35")
PRIVATE = ip_address("10.0.0.7")
METADATA = ip_address("169.254.169.254")


@dataclass
class ScriptedResolver:
    """Answers per host, consumed in order: a later lookup can get a different answer."""

    answers: dict[str, list[list[IpAddress]]]
    lookups: list[str] = field(default_factory=list)

    def resolve(self, host: str, port: int) -> Sequence[IpAddress]:
        assert port == 443
        self.lookups.append(host)
        queue = self.answers[host]
        return queue.pop(0) if len(queue) > 1 else queue[0]


@dataclass
class ScriptedTransport:
    responses: list[TransportResponse]
    sent: list[PinnedRequest] = field(default_factory=list)
    clock: ManualMonotonicClock | None = None
    seconds_per_request: float = 0.0

    def send(self, request: PinnedRequest) -> TransportResponse:
        self.sent.append(request)
        if self.clock is not None:
            self.clock.advance(self.seconds_per_request)
        return self.responses.pop(0)


def _ok(body: bytes = b"data", *headers: tuple[str, str]) -> TransportResponse:
    return TransportResponse(200, headers, body)


def _redirect(location: str, status: int = 302) -> TransportResponse:
    return TransportResponse(status, (("location", location),), b"")


@dataclass
class Rig:
    resolver: ScriptedResolver
    transport: ScriptedTransport
    clock: ManualMonotonicClock
    sleeper: ManualSleeper
    client: HardenedHttpClient


def _rig(
    answers: dict[str, list[list[IpAddress]]],
    responses: list[TransportResponse],
    policy: FetchPolicy | None = None,
    per_minute: int = 600,
) -> Rig:
    clock = ManualMonotonicClock()
    sleeper = ManualSleeper(clock)
    resolver = ScriptedResolver(answers)
    transport = ScriptedTransport(responses, clock=clock)
    hosts = frozenset({"api.example.org", "files.example.org"})
    client = HardenedHttpClient(
        policy or FetchPolicy(allowed_hosts=hosts),
        resolver,
        transport,
        RequestSpacing(per_minute, clock, sleeper),
        clock,
    )
    return Rig(resolver, transport, clock, sleeper, client)


def test_a_fetch_connects_to_the_checked_address_and_returns_the_body() -> None:
    rig = _rig({"api.example.org": [[PUBLIC]]}, [_ok(b"payload", ("content-type", "text/xml"))])

    response = rig.client.get("https://api.example.org/feed?x=1", {"Accept": "text/xml"})

    (sent,) = rig.transport.sent
    assert (response.status, response.body, response.url) == (
        200,
        b"payload",
        "https://api.example.org/feed?x=1",
    )
    assert response.header("Content-Type") == "text/xml"
    assert (sent.host, sent.address, sent.target) == ("api.example.org", PUBLIC, "/feed?x=1")
    assert dict(sent.headers) == {
        "User-Agent": "foresight-engine/0.1",
        "Accept-Encoding": "identity",
        "Connection": "close",
        "Accept": "text/xml",
    }


# --- SSRF (S05 acceptance) ---


@pytest.mark.parametrize("blocked", [PRIVATE, METADATA, ip_address("::1")])
def test_a_host_resolving_to_a_private_address_is_refused_before_connecting(
    blocked: IpAddress,
) -> None:
    rig = _rig({"api.example.org": [[blocked]]}, [_ok()])

    with pytest.raises(BlockedAddressError):
        rig.client.get("https://api.example.org/")

    assert rig.transport.sent == []


def test_a_redirect_to_a_private_address_is_refused() -> None:
    rig = _rig(
        {"api.example.org": [[PUBLIC]], "files.example.org": [[PRIVATE]]},
        [_redirect("https://files.example.org/internal"), _ok()],
    )

    with pytest.raises(BlockedAddressError):
        rig.client.get("https://api.example.org/")

    assert [request.address for request in rig.transport.sent] == [PUBLIC]


@pytest.mark.parametrize(
    "location",
    [
        "https://169.254.169.254/latest/meta-data/",  # IP literal
        "http://api.example.org/",  # downgrade to clear text
        "https://evil.example.net/",  # off the allowlist
        "https://api.example.org:8080/",
    ],
)
def test_a_redirect_to_a_disallowed_destination_is_refused(location: str) -> None:
    rig = _rig({"api.example.org": [[PUBLIC]]}, [_redirect(location), _ok()])

    with pytest.raises(DestinationNotAllowedError):
        rig.client.get("https://api.example.org/")

    assert len(rig.transport.sent) == 1


@pytest.mark.parametrize("location", ["https://[api.example.org]/x", "//[bad"])
def test_a_malformed_redirect_target_is_a_refusal_not_a_crash(location: str) -> None:
    rig = _rig({"api.example.org": [[PUBLIC]]}, [_redirect(location), _ok()])

    with pytest.raises(DestinationNotAllowedError):
        rig.client.get("https://api.example.org/")


def test_dns_rebinding_is_refused_when_the_second_lookup_turns_private() -> None:
    # First answer public; the same name answers private on the next lookup (rebinding).
    rig = _rig(
        {"api.example.org": [[PUBLIC], [PRIVATE]]},
        [_redirect("/next"), _ok()],
    )

    with pytest.raises(BlockedAddressError):
        rig.client.get("https://api.example.org/")

    assert rig.resolver.lookups == ["api.example.org", "api.example.org"]
    assert [request.address for request in rig.transport.sent] == [PUBLIC]


def test_a_rebinding_answer_mixing_public_and_private_is_refused() -> None:
    rig = _rig({"api.example.org": [[PUBLIC, PRIVATE]]}, [_ok()])

    with pytest.raises(BlockedAddressError):
        rig.client.get("https://api.example.org/")

    assert rig.transport.sent == []


def test_each_hop_connects_only_to_the_address_checked_for_it() -> None:
    rig = _rig(
        {"api.example.org": [[PUBLIC], [OTHER_PUBLIC]]},
        [_redirect("/v2", 301), _ok()],
    )

    rig.client.get("https://api.example.org/v1")

    assert [(r.address, r.target) for r in rig.transport.sent] == [
        (PUBLIC, "/v1"),
        (OTHER_PUBLIC, "/v2"),
    ]


# --- redirects ---


def test_caller_headers_are_dropped_when_a_redirect_leaves_the_first_host() -> None:
    rig = _rig(
        {"api.example.org": [[PUBLIC]], "files.example.org": [[OTHER_PUBLIC]]},
        [_redirect("/same-host"), _redirect("https://files.example.org/f"), _ok()],
    )

    rig.client.get("https://api.example.org/", {"X-Api-Key": "k"})

    first, same_host, other_host = (dict(r.headers) for r in rig.transport.sent)
    assert first["X-Api-Key"] == "k"
    assert same_host["X-Api-Key"] == "k"
    assert "X-Api-Key" not in other_host


def test_a_redirect_chain_longer_than_the_policy_allows_is_refused() -> None:
    policy = FetchPolicy(allowed_hosts=frozenset({"api.example.org"}), max_redirects=2)
    rig = _rig({"api.example.org": [[PUBLIC]]}, [_redirect("/again")] * 3, policy=policy)

    with pytest.raises(TooManyRedirectsError):
        rig.client.get("https://api.example.org/")

    assert len(rig.transport.sent) == 3


def test_a_redirect_without_a_location_is_returned_as_it_is() -> None:
    rig = _rig({"api.example.org": [[PUBLIC]]}, [TransportResponse(302, (), b"")])

    assert rig.client.get("https://api.example.org/").status == 302


def test_error_statuses_are_returned_for_the_adapter_to_judge() -> None:
    rig = _rig({"api.example.org": [[PUBLIC]]}, [TransportResponse(404, (), b"missing")])

    assert rig.client.get("https://api.example.org/").status == 404


# --- limits ---


def test_a_compressed_body_is_refused_rather_than_expanded() -> None:
    rig = _rig({"api.example.org": [[PUBLIC]]}, [_ok(b"\x1f\x8b", ("content-encoding", "gzip"))])

    with pytest.raises(UnexpectedContentEncodingError):
        rig.client.get("https://api.example.org/")


def test_the_total_time_limit_spans_every_redirect() -> None:
    policy = FetchPolicy(allowed_hosts=frozenset({"api.example.org"}), total_timeout_seconds=10.0)
    rig = _rig({"api.example.org": [[PUBLIC]]}, [_redirect("/a"), _redirect("/b"), _ok()], policy)
    rig.transport.seconds_per_request = 6.0

    with pytest.raises(FetchTimeoutError):
        rig.client.get("https://api.example.org/")

    first, second = rig.transport.sent
    assert first.total_timeout_seconds == 10.0
    assert second.total_timeout_seconds == pytest.approx(4.0)


def test_the_policy_limits_are_passed_to_the_transport() -> None:
    policy = FetchPolicy(
        allowed_hosts=frozenset({"api.example.org"}),
        max_bytes=1234,
        connect_timeout_seconds=3.0,
        read_timeout_seconds=7.0,
    )
    rig = _rig({"api.example.org": [[PUBLIC]]}, [_ok()], policy)

    rig.client.get("https://api.example.org/")

    (sent,) = rig.transport.sent
    assert (sent.max_bytes, sent.connect_timeout_seconds, sent.read_timeout_seconds) == (
        1234,
        3.0,
        7.0,
    )


def test_requests_are_spaced_by_the_source_rate_limit_redirects_included() -> None:
    rig = _rig({"api.example.org": [[PUBLIC]]}, [_redirect("/a"), _ok(), _ok()], per_minute=30)

    rig.client.get("https://api.example.org/")
    rig.client.get("https://api.example.org/")

    assert rig.sleeper.pauses == [2.0, 2.0]


@pytest.mark.parametrize("header", ["Host", "accept-encoding", "User-Agent", "Connection"])
def test_a_caller_cannot_override_the_headers_the_client_sets(header: str) -> None:
    rig = _rig({"api.example.org": [[PUBLIC]]}, [_ok()])

    with pytest.raises(ValueError, match="sets these headers itself"):
        rig.client.get("https://api.example.org/", {header: "x"})
