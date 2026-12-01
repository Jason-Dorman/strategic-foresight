"""Run the repository's own dev tools against synthetic inputs.

Tooling tests prove that the quality gates (lint, import contracts, git hygiene) reject what
they are meant to reject. They run real tool binaries from the project's virtual environment,
so their results match ``make check`` exactly. They never use the network.
"""

import os
import shutil
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PYPROJECT = REPO_ROOT / "pyproject.toml"
_VENV_BIN = Path(sys.executable).parent
_TOOL_TIMEOUT_SECONDS = 120
# Ignore the developer's global and system git config (e.g. a global excludes file) so git
# behaves the same locally and in CI.
_HERMETIC_GIT_ENV = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def run_venv_tool(
    name: str,
    *args: str,
    cwd: Path,
    extra_env: Mapping[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run a console script installed in the project's virtual environment."""
    return _run([str(_VENV_BIN / name), *args], cwd=cwd, extra_env=extra_env)


def run_git(*args: str, cwd: Path = REPO_ROOT) -> subprocess.CompletedProcess[str]:
    """Run git (a documented prerequisite) isolated from global and system git config."""
    git = shutil.which("git")
    assert git is not None, "git is a required prerequisite (see README)"
    return _run([git, *args], cwd=cwd, extra_env=_HERMETIC_GIT_ENV)


def run_compose_config(
    project_dir: Path, settings: Mapping[str, str]
) -> subprocess.CompletedProcess[str]:
    """Render ``compose.yaml`` as JSON with exactly ``settings`` as its ``FORESIGHT_*`` input.

    ``project_dir`` (normally an empty temporary directory) is where compose looks for ``.env``,
    so the developer's real ``.env`` and ``FORESIGHT_*`` variables never leak into the result.
    ``docker compose config`` is client-side only: it needs no daemon and no network.
    """
    docker = shutil.which("docker")
    assert docker is not None, "Docker with Compose is a required prerequisite (see README)"
    command = [
        docker,
        "compose",
        "--project-directory",
        str(project_dir),
        "--file",
        str(REPO_ROOT / "compose.yaml"),
        "config",
        "--format",
        "json",
    ]
    env = {name: value for name, value in os.environ.items() if not name.startswith("FORESIGHT_")}
    return _run_with_env(command, cwd=project_dir, env={**env, **settings})


def _run(
    command: list[str],
    *,
    cwd: Path,
    extra_env: Mapping[str, str] | None,
) -> subprocess.CompletedProcess[str]:
    return _run_with_env(command, cwd=cwd, env={**os.environ, **(extra_env or {})})


def _run_with_env(
    command: list[str], *, cwd: Path, env: Mapping[str, str]
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=_TOOL_TIMEOUT_SECONDS,
    )
