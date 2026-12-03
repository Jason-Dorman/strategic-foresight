"""The fetch policy's URL rules and the public-address rule (SSRF guard), with no I/O."""

from ipaddress import ip_address

import pytest

from foresight_engine.evidence.adapters.http.destinations import (
    FetchPolicy,
    destination_for,
    is_public_address,
    require_public_address,
)
from foresight_engine.evidence.fetching import BlockedAddressError, DestinationNotAllowedError

POLICY = FetchPolicy(allowed_hosts=frozenset({"api.example.org", "files.example.org"}))


def test_an_allowed_https_url_is_split_into_a_request_target() -> None:
    destination = destination_for("https://api.example.org/series?id=CPI&key=k#frag", POLICY)

    assert (destination.host, destination.port) == ("api.example.org", 443)
    assert destination.target == "/series?id=CPI&key=k"
    assert destination.url == "https://api.example.org/series?id=CPI&key=k"


def test_host_names_compare_case_insensitively_and_an_empty_path_is_root() -> None:
    destination = destination_for("HTTPS://API.Example.org:443", POLICY)

    assert (destination.host, destination.target) == ("api.example.org", "/")


@pytest.mark.parametrize(
    "url",
    [
        "http://api.example.org/series",  # clear text
        "ftp://api.example.org/series",
        "file:///etc/passwd",
        "https://evil.example.net/series",  # not allowlisted
        "https://api.example.org.evil.net/",  # suffix trick
        "https://example.org/",  # parent domain is not the host
        "https://user:pass@api.example.org/",  # credentials
        "https://api.example.org@evil.example.net/",  # userinfo trick: the host is evil
        "https://api.example.org:8443/",  # non-default port
        "https://api.example.org:0/",
        "https://api.example.org:99999/",  # invalid port
        "https://127.0.0.1/",  # IP literal
        "https://[::1]/",
        "https://2130706433/",  # integer IPv4 form
        "https:///path-only",
        "https://api.example.org/a b",  # whitespace
        "https://api.example.org/\r\nHost: evil",  # header injection attempt
        "https://api.exämple.org/",  # non-ASCII host
        "https://api.example.org./",  # trailing dot is not the allowlisted name
        "https://[api.example.org/x",  # unbalanced bracket: urlsplit raises ValueError
    ],
)
def test_disallowed_urls_are_refused(url: str) -> None:
    with pytest.raises(DestinationNotAllowedError):
        destination_for(url, POLICY)


def test_refusals_never_echo_the_url_which_may_hold_an_api_key() -> None:
    with pytest.raises(DestinationNotAllowedError) as refused:
        destination_for("http://api.example.org/x?api_key=SECRET123", POLICY)

    assert "SECRET123" not in str(refused.value)


@pytest.mark.parametrize(
    "address",
    [
        "10.0.0.1",
        "172.16.5.4",
        "192.168.1.1",
        "127.0.0.1",
        "169.254.169.254",  # cloud metadata
        "100.64.0.1",  # shared address space (CGNAT)
        "0.0.0.0",  # noqa: S104 - an address under test, not a bind
        "255.255.255.255",
        "224.0.0.1",  # multicast, which ipaddress calls global
        "192.0.2.1",  # documentation
        "::1",
        "fe80::1",
        "fc00::1",
        "ff02::1",
        "::ffff:127.0.0.1",  # IPv4-mapped loopback
        "::ffff:169.254.169.254",
        "2002:a00:1::",  # 6to4 of 10.0.0.1
        "64:ff9b::a00:1",  # NAT64 of 10.0.0.1, which ipaddress calls global
        "64:ff9b::a9fe:a9fe",  # NAT64 of 169.254.169.254
        "::7f00:1",  # deprecated IPv4-compatible form of 127.0.0.1
        "::ffff:0:7f00:1",  # SIIT IPv4-translated form of 127.0.0.1
        "fec0::1",  # deprecated site-local
        "5f00::1",  # reserved
    ],
)
def test_non_public_addresses_are_refused(address: str) -> None:
    assert not is_public_address(ip_address(address))


@pytest.mark.parametrize(
    "address", ["93.184.216.34", "8.8.8.8", "2606:4700:4700::1111", "64:ff9b::808:808"]
)
def test_public_addresses_are_accepted(address: str) -> None:
    assert is_public_address(ip_address(address))


def test_one_private_answer_among_public_ones_refuses_the_host() -> None:
    answers = [ip_address("93.184.216.34"), ip_address("10.0.0.1")]

    with pytest.raises(BlockedAddressError):
        require_public_address(answers)


def test_the_first_of_all_public_answers_is_used() -> None:
    answers = [ip_address("93.184.216.34"), ip_address("8.8.8.8")]

    assert require_public_address(answers) == answers[0]


def test_no_answer_is_refused() -> None:
    with pytest.raises(BlockedAddressError):
        require_public_address([])


@pytest.mark.parametrize(
    "changes",
    [
        {"allowed_hosts": frozenset()},
        {"allowed_hosts": frozenset({"API.example.org"})},
        {"max_bytes": 0},
        {"total_timeout_seconds": 0.0},
        {"connect_timeout_seconds": -1.0},
        {"max_redirects": -1},
    ],
)
def test_an_inconsistent_policy_is_refused(changes: dict[str, object]) -> None:
    fields: dict[str, object] = {"allowed_hosts": frozenset({"api.example.org"})} | changes
    with pytest.raises(ValueError, match=r"host|must"):
        FetchPolicy(**fields)  # type: ignore[arg-type]
