"""make dev derives the web app's API_BASE_URL from the API's own settings."""

import pytest
from tools.api_base_url import api_base_url

from foresight_engine.core.settings import Settings


@pytest.mark.parametrize(
    ("host", "port", "expected"),
    [
        ("127.0.0.1", 8000, "http://127.0.0.1:8000"),
        ("localhost", 9100, "http://localhost:9100"),
        ("::1", 8000, "http://[::1]:8000"),
        ("0.0.0.0", 8000, "http://127.0.0.1:8000"),  # noqa: S104 - a client cannot dial 0.0.0.0
        ("::", 8000, "http://[::1]:8000"),
    ],
)
def test_base_url_is_a_dialable_http_url(host: str, port: int, expected: str) -> None:
    assert api_base_url(Settings(api_host=host, api_port=port)) == expected
