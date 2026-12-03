"""Ruff enforces the complexity limit, the determinism bans and the UTC-only rule.

See ENGINEERING-PRINCIPLES.md (cyclomatic complexity), docs/TESTING-STRATEGY.md (determinism)
and CLAUDE.md invariant 1 (UTC only).
"""

import subprocess
import tomllib
from pathlib import Path

import pytest

from tests.tooling._tools import PYPROJECT, run_venv_tool

pytestmark = pytest.mark.tooling

_COMPLEXITY_LIMIT = 10


def _ruff_check(tmp_path: Path, source: str, rule: str) -> subprocess.CompletedProcess[str]:
    module = tmp_path / "module.py"
    module.write_text(source)
    return run_venv_tool(
        "ruff",
        "check",
        "--config",
        str(PYPROJECT),
        "--no-cache",
        "--select",
        rule,
        "--output-format",
        "concise",
        str(module),
        cwd=tmp_path,
    )


def _function_with_complexity(complexity: int) -> str:
    """Build a function whose McCabe complexity is exactly ``complexity`` (1 + one per branch)."""
    branches = [f"    if value == {n}:\n        return {n}\n" for n in range(complexity - 1)]
    return "def classify(value: int) -> int:\n" + "".join(branches) + "    return -1\n"


def test_function_at_complexity_limit_passes(tmp_path: Path) -> None:
    result = _ruff_check(tmp_path, _function_with_complexity(_COMPLEXITY_LIMIT), "C901")

    assert result.returncode == 0, result.stdout


def test_function_above_complexity_limit_fails(tmp_path: Path) -> None:
    result = _ruff_check(tmp_path, _function_with_complexity(_COMPLEXITY_LIMIT + 1), "C901")

    assert result.returncode != 0
    assert "C901" in result.stdout


_BANNED_API_SOURCES = {
    # System clock (standard library), attribute and from-import forms.
    "datetime-now": "from datetime import UTC, datetime\n\nNOW = datetime.now(tz=UTC)\n",
    "datetime-module-now": "import datetime\n\nNOW = datetime.datetime.now()\n",
    "date-today": "from datetime import date\n\nTODAY = date.today()\n",
    "time-time": "import time\n\nNOW = time.time()\n",
    "time-time-ns": "import time\n\nNOW = time.time_ns()\n",
    "time-monotonic": "from time import monotonic\n\nTICK = monotonic()\n",
    "time-monotonic-ns": "import time\n\nTICK = time.monotonic_ns()\n",
    "time-perf-counter": "import time\n\nTICK = time.perf_counter()\n",
    "time-perf-counter-ns": "import time\n\nTICK = time.perf_counter_ns()\n",
    "time-gmtime": "import time\n\nNOW = time.gmtime()\n",
    "time-localtime": "import time\n\nNOW = time.localtime()\n",
    "time-ctime": "import time\n\nNOW = time.ctime()\n",
    "time-asctime": "import time\n\nNOW = time.asctime()\n",
    "time-strftime": "import time\n\nNOW = time.strftime('%Y')\n",
    "time-clock-gettime": "import time\n\nNOW = time.clock_gettime(0)\n",
    "time-process-time": "import time\n\nTICK = time.process_time()\n",
    "time-thread-time": "import time\n\nTICK = time.thread_time()\n",
    # Unseeded randomness and clock-based identifiers.
    "global-random": "import random\n\nVALUE = random.random()\n",
    "secrets": "import secrets\n\nTOKEN = secrets.token_hex()\n",
    "os-urandom": "import os\n\nBYTES = os.urandom(8)\n",
    "os-getrandom": "import os\n\nBYTES = os.getrandom(8)\n",
    "uuid1": "import uuid\n\nIDENTIFIER = uuid.uuid1()\n",
    "uuid4": "from uuid import uuid4\n\nIDENTIFIER = uuid4()\n",
    "uuid7": "import uuid\n\nIDENTIFIER = uuid.uuid7()\n",
    # Clocks and global RNGs inside the allow-listed analysis libraries.
    "numpy-random-alias": "import numpy as np\n\nVALUE = np.random.rand()\n",
    "numpy-default-rng": "from numpy.random import default_rng\n\nRNG = default_rng()\n",
    "pandas-timestamp-now": "import pandas as pd\n\nNOW = pd.Timestamp.now()\n",
    "pandas-timestamp-today": "import pandas as pd\n\nNOW = pd.Timestamp.today()\n",
    # Direct network, process and database access (belongs in adapters via approved libraries).
    "urllib-request": "from urllib import request\n",
    "http-client": "import http.client\n",
    "socket": "import socket\n",
    "ssl": "import ssl\n",
    "subprocess": "import subprocess\n",
    "sqlite3": "import sqlite3\n",
    "ctypes": "import ctypes\n",
}

_PERMITTED_API_SOURCES = {
    "uuid5-is-deterministic": "import uuid\n\nID = uuid.uuid5(uuid.NAMESPACE_URL, 'x')\n",
    "urllib-parse": "from urllib.parse import urlsplit\n\nPARTS = urlsplit('https://x')\n",
    "datetime-parse": "from datetime import datetime\n\nT = datetime.fromisoformat('2026')\n",
    "time-timezone-constant": "import time\n\nZONE = time.timezone\n",
}


@pytest.mark.parametrize(
    "source", [pytest.param(s, id=name) for name, s in _BANNED_API_SOURCES.items()]
)
def test_nondeterministic_or_io_api_is_banned(tmp_path: Path, source: str) -> None:
    result = _ruff_check(tmp_path, source, "TID251")

    assert result.returncode != 0
    assert "TID251" in result.stdout


@pytest.mark.parametrize(
    "source", [pytest.param(s, id=name) for name, s in _PERMITTED_API_SOURCES.items()]
)
def test_deterministic_api_is_allowed(tmp_path: Path, source: str) -> None:
    result = _ruff_check(tmp_path, source, "TID251")

    assert result.returncode == 0, result.stdout


def test_naive_datetime_is_rejected(tmp_path: Path) -> None:
    source = "from datetime import datetime\n\nCUTOFF = datetime(2026, 12, 1)\n"

    result = _ruff_check(tmp_path, source, "DTZ")

    assert result.returncode != 0
    assert "DTZ001" in result.stdout


_TID251_EXEMPT = {
    "src/foresight_engine/core/system.py",  # implements the clock, random and ID ports
    "src/foresight_engine/evidence/adapters/http/resolver.py",  # DNS (ADR-0008)
    "src/foresight_engine/evidence/adapters/http/transport.py",  # pinned TLS connection
    "tools/local_env.py",  # generates the local database password
    "tests/integration/_tokens.py",  # random tokens for the test harness
    "tests/integration/evidence/test_pinned_transport.py",  # loopback HTTP server
    "tests/tooling/**",  # runs the dev tools as processes
}


def test_only_the_reviewed_modules_are_exempt_from_the_bans() -> None:
    # CLAUDE.md "Quality-gate notes": each exemption is one reviewed module, never a broad glob.
    ignores = tomllib.loads(PYPROJECT.read_text())["tool"]["ruff"]["lint"]["per-file-ignores"]

    exempt = {path for path, rules in ignores.items() if "TID251" in rules}

    assert exempt == _TID251_EXEMPT
