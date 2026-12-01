"""Git ignores secrets, runtime data and build output, but tracks the documented templates."""

import pytest

from tests.tooling._tools import run_git

pytestmark = pytest.mark.tooling

_GIT_CHECK_IGNORE_MATCHED = 0
_GIT_CHECK_IGNORE_NOT_MATCHED = 1


@pytest.mark.parametrize(
    "path",
    [
        ".env",
        ".env.local",
        "var/snapshots/source/item.bin",
        "apps/web/node_modules/package/index.js",
        "apps/web/.next/cache/file",
        "apps/web/next-env.d.ts",
        "apps/web/tsconfig.tsbuildinfo",
        ".venv/bin/python",
        ".claude/settings.local.json",
    ],
)
def test_path_is_ignored(path: str) -> None:
    result = run_git("check-ignore", "--no-index", "--quiet", path)

    assert result.returncode == _GIT_CHECK_IGNORE_MATCHED, f"{path} must be git-ignored"


@pytest.mark.parametrize(
    "path",
    [
        ".env.example",
        "uv.lock",
        ".python-version",
        "compose.yaml",
        "apps/web/pnpm-lock.yaml",
        "apps/web/package.json",
    ],
)
def test_path_is_not_ignored(path: str) -> None:
    result = run_git("check-ignore", "--no-index", "--quiet", path)

    assert result.returncode == _GIT_CHECK_IGNORE_NOT_MATCHED, f"{path} must be tracked"
