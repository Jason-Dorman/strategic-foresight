"""Print the API's base URL from the typed settings (used by ``make dev`` for the web app).

The web app reaches the API through ``API_BASE_URL``. Deriving it from ``FORESIGHT_API_HOST``
and ``FORESIGHT_API_PORT`` keeps one source of truth.

Usage, from the repository root: ``uv run --locked python -m tools.api_base_url``
"""

import sys
from ipaddress import IPv6Address, ip_address

from foresight_engine.core.settings import Settings, load_settings

# Binding to every interface is fine for a server, but a client must name one address.
_WILDCARD_TO_LOOPBACK = {"0.0.0.0": "127.0.0.1", "::": "::1"}  # noqa: S104 - matched, never bound


def api_base_url(settings: Settings) -> str:
    """``http://host:port`` for a client of the configured API, bracketing IPv6 literals."""
    host = _WILDCARD_TO_LOOPBACK.get(settings.api_host, settings.api_host)
    return f"http://{_bracketed(host)}:{settings.api_port}"


def _bracketed(host: str) -> str:
    try:
        address = ip_address(host)
    except ValueError:
        return host  # a host name
    return f"[{address}]" if isinstance(address, IPv6Address) else host


def main() -> None:
    sys.stdout.write(api_base_url(load_settings()) + "\n")


if __name__ == "__main__":
    main()
