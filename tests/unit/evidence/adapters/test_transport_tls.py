"""TLS set-up of the pinned transport, checked without opening a connection.

The test doesn't import ``ssl`` (banned outside the transport); it reads the context's
settings by name and passes a stand-in context to the wrapper.
"""

from dataclasses import dataclass, field

from foresight_engine.evidence.adapters.http.transport import default_tls_context, tls_wrapper


def test_the_default_context_verifies_certificates_and_host_names() -> None:
    context = default_tls_context()

    assert context.verify_mode.name == "CERT_REQUIRED"
    assert context.check_hostname is True
    assert context.minimum_version.name == "TLSv1_2"


@dataclass
class _RecordingContext:
    calls: list[tuple[object, str | None, bool]] = field(default_factory=list)

    def wrap_socket(
        self, sock: object, server_hostname: str | None = None, suppress_ragged_eofs: bool = True
    ) -> object:
        self.calls.append((sock, server_hostname, suppress_ragged_eofs))
        return sock


def test_the_wrapper_verifies_the_host_name_not_the_pinned_address() -> None:
    context = _RecordingContext()
    raw = object()

    tls_wrapper(context)(raw, "api.example.org")  # type: ignore[arg-type]

    # suppress_ragged_eofs=False: a close without close_notify is a cut, not the end (round 3).
    assert context.calls == [(raw, "api.example.org", False)]
