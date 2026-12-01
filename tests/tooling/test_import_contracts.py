"""The import-linter contracts enforce the dependency rules in ADR-0001.

Each test copies the real package into a temporary directory, adds synthetic modules, and runs
``lint-imports`` with the repository's real configuration (including the custom contracts in
``tools/import_contracts.py``) against the copy.
"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.tooling._tools import PYPROJECT, REPO_ROOT, run_venv_tool

pytestmark = pytest.mark.tooling

_PACKAGE = "foresight_engine"
_PACKAGE_SOURCE = REPO_ROOT / "src" / _PACKAGE


def _lint_imports_with(
    tmp_path: Path, extra_modules: dict[str, str]
) -> subprocess.CompletedProcess[str]:
    source_root = tmp_path / "src"
    package_copy = source_root / _PACKAGE
    shutil.copytree(_PACKAGE_SOURCE, package_copy, ignore=shutil.ignore_patterns("__pycache__"))
    for relative_path, source in extra_modules.items():
        module = package_copy / relative_path
        module.parent.mkdir(parents=True, exist_ok=True)
        module.write_text(source)
    return run_venv_tool(
        "lint-imports",
        "--config",
        str(PYPROJECT),
        "--no-cache",
        cwd=tmp_path,
        # The copy shadows the installed package; REPO_ROOT makes the custom contracts importable.
        extra_env={"PYTHONPATH": os.pathsep.join([str(source_root), str(REPO_ROOT)])},
    )


def test_unmodified_package_keeps_every_contract(tmp_path: Path) -> None:
    result = _lint_imports_with(tmp_path, {})

    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize(
    "extra_modules",
    [
        pytest.param(
            {
                "evidence/adapters/__init__.py": "",
                "evidence/adapters/http_client.py": "import httpx\n",
            },
            id="adapter-module-uses-infrastructure-library",
        ),
        pytest.param(
            {"evidence/adapters/__init__.py": "import httpx\n"},
            id="adapters-package-init-uses-infrastructure-library",
        ),
        pytest.param(
            {
                "evidence/sources/__init__.py": "",
                "evidence/sources/adapters/__init__.py": "import httpx\n",
            },
            id="nested-adapters-package-uses-infrastructure-library",
        ),
        pytest.param(
            {
                "evidence/adapters/__init__.py": "",
                "evidence/adapters/fred.py": "from foresight_engine.evidence.adapters import x\n",
                "evidence/adapters/x.py": "",
            },
            id="adapter-imports-adapter",
        ),
        pytest.param(
            {
                "evidence/adapters/__init__.py": "",
                "entrypoints/cli/wiring.py": "import foresight_engine.evidence.adapters\n",
            },
            id="entrypoint-imports-adapter",
        ),
        pytest.param(
            {"core/clock.py": "import datetime\nimport zoneinfo\n"},
            id="core-uses-standard-library",
        ),
        pytest.param({"core/values.py": "import pydantic\n"}, id="core-uses-pydantic"),
        pytest.param({"signals/robust.py": "import numpy\n"}, id="domain-uses-analysis-library"),
        pytest.param(
            {"persistence/models.py": "import sqlalchemy\n"},
            id="persistence-uses-infrastructure-library",
        ),
    ],
)
def test_permitted_import_is_accepted(tmp_path: Path, extra_modules: dict[str, str]) -> None:
    result = _lint_imports_with(tmp_path, extra_modules)

    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize(
    ("extra_modules", "expected_in_output"),
    [
        pytest.param(
            {"core/violation.py": "import foresight_engine.persistence\n"},
            "foresight_engine.core.violation",
            id="core-imports-persistence",
        ),
        pytest.param(
            {"evidence/violation.py": "import foresight_engine.forecasting\n"},
            "foresight_engine.evidence.violation",
            id="lower-domain-layer-imports-higher",
        ),
        pytest.param(
            {"persistence/violation.py": "import foresight_engine.entrypoints\n"},
            "foresight_engine.persistence.violation",
            id="persistence-imports-entrypoints",
        ),
        pytest.param(
            {"forecasting/violation.py": "import sqlalchemy\n"},
            "foresight_engine.forecasting.violation",
            id="domain-imports-infrastructure-library",
        ),
        pytest.param(
            {"core/violation.py": "import httpx\n"},
            "foresight_engine.core.violation",
            id="core-imports-infrastructure-library",
        ),
        pytest.param(
            {"core/violation.py": "import numpy\n"},
            "foresight_engine.core.violation",
            id="core-imports-unlisted-third-party-package",
        ),
        pytest.param(
            {
                "evidence/adapters/__init__.py": "",
                "forecasting/violation.py": "import foresight_engine.evidence.adapters\n",
            },
            "foresight_engine.forecasting.violation",
            id="domain-imports-other-modules-adapter",
        ),
        pytest.param(
            {
                "evidence/adapters/__init__.py": "",
                "evidence/adapters/fred.py": "",
                "evidence/violation.py": "from foresight_engine.evidence.adapters import fred\n",
            },
            "foresight_engine.evidence.violation",
            id="domain-imports-own-modules-adapter",
        ),
        pytest.param(
            {
                "evidence/sources/__init__.py": "",
                "evidence/sources/adapters/__init__.py": "",
                "forecasting/violation.py": "import foresight_engine.evidence.sources.adapters\n",
            },
            "foresight_engine.forecasting.violation",
            id="domain-imports-nested-adapter",
        ),
        pytest.param(
            {
                "evidence/adapters/__init__.py": "",
                "persistence/violation.py": "import foresight_engine.evidence.adapters\n",
            },
            "foresight_engine.persistence.violation",
            id="persistence-imports-adapter",
        ),
        pytest.param(
            {"signals/violation.py": "import pydantic_settings\n"},
            "foresight_engine.signals.violation",
            id="domain-imports-core-only-package",
        ),
        pytest.param(
            {
                "shared.py": "import httpx\n",
                "signals/violation.py": "from foresight_engine import shared\n",
            },
            "foresight_engine.shared",
            id="undeclared-top-level-module",
        ),
        pytest.param(
            {"__init__.py": "import httpx\n"},
            "foresight_engine -> httpx",
            id="root-package-imports-external-package",
        ),
    ],
)
def test_contract_violation_is_rejected(
    tmp_path: Path, extra_modules: dict[str, str], expected_in_output: str
) -> None:
    result = _lint_imports_with(tmp_path, extra_modules)

    assert result.returncode != 0
    assert expected_in_output in result.stdout
