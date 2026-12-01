"""Bootstrap the git-ignored ``.env`` for local development (run by ``make dev``).

The local PostgreSQL container needs a password, and committing one, even a "dev only" one,
would break CLAUDE.md invariant 11. On the first ``make dev`` this tool:

* creates ``.env`` from ``.env.example`` (mode 0600) if there is none, and
* fills ``FORESIGHT_DATABASE_PASSWORD`` with a random value if it is missing or empty.

It never overwrites a password that is already set, and never prints one. PostgreSQL stores the
password when its data volume is first created, so changing it later means recreating the
volume (README, "Getting started").

Usage, from the repository root: ``uv run --locked python -m tools.local_env``
"""

import re
import secrets
import sys
from collections.abc import Callable
from enum import Enum
from pathlib import Path

SETTING_NAME = "FORESIGHT_DATABASE_PASSWORD"
_PASSWORD_BYTES = 24
_ASSIGNMENT = re.compile(rf"^\s*(?:export\s+)?{SETTING_NAME}\s*=(?P<value>.*)$")
# In an unquoted value, a "#" preceded by whitespace starts a comment, as in python-dotenv and
# compose. A "#" anywhere else ("#secret", "pass#word") is part of the value.
_INLINE_COMMENT = re.compile(r"\s+#.*$")
_QUOTES = frozenset({'"', "'"})


class EnvChange(Enum):
    """What :func:`ensure_database_password` did to the file."""

    CREATED = "created .env from .env.example with a generated database password"
    FILLED = "added a generated database password to .env"
    UNCHANGED = ".env already sets a database password"


def generate_password(random_bytes: Callable[[int], bytes] = secrets.token_bytes) -> str:
    """A random hex password: no characters that need quoting in .env or compose."""
    return random_bytes(_PASSWORD_BYTES).hex()


def ensure_database_password(
    env_file: Path, example_file: Path, new_password: Callable[[], str]
) -> EnvChange:
    """Make sure ``env_file`` sets a non-empty database password, creating the file if needed."""
    if not env_file.exists():
        _create_private_file(env_file, _with_password(example_file.read_text(), new_password()))
        return EnvChange.CREATED
    text = env_file.read_text()
    if _has_password(text):
        return EnvChange.UNCHANGED
    env_file.chmod(0o600)  # it is about to hold a secret, whatever mode it was created with
    env_file.write_text(_with_password(text, new_password()))
    return EnvChange.FILLED


def _has_password(text: str) -> bool:
    """True when the *last* assignment (the one dotenv and compose use) is non-empty."""
    values = [match["value"] for line in text.splitlines() if (match := _ASSIGNMENT.match(line))]
    return bool(values) and _effective_value(values[-1]) != ""


def _effective_value(raw: str) -> str:
    """The value dotenv and compose would read, accurately enough to tell empty from set.

    ``raw`` is everything after ``=``. A quoted value ends at its closing quote (anything after
    it, such as a comment, is ignored); an unterminated quote is kept as written.

    Limitation: variable references are not expanded. ``${UNSET}`` counts as a set password
    although dotenv and compose would read it as empty, so compose then refuses to start.
    """
    stripped = raw.strip()
    quote = stripped[:1]
    if quote in _QUOTES:
        closing = stripped.find(quote, 1)
        return stripped[1:closing] if closing > 0 else stripped
    return _INLINE_COMMENT.sub("", raw).strip()


def _with_password(text: str, password: str) -> str:
    """Set every assignment of the key to ``password``, or append one on its own line."""
    assignment = f"{SETTING_NAME}={password}"
    lines = text.splitlines()
    if not any(_ASSIGNMENT.match(line) for line in lines):
        return "\n".join([*lines, assignment]) + "\n"
    return "\n".join(assignment if _ASSIGNMENT.match(line) else line for line in lines) + "\n"


def _create_private_file(path: Path, text: str) -> None:
    path.touch(mode=0o600, exist_ok=False)
    path.chmod(0o600)  # touch's mode is filtered by the umask
    path.write_text(text)


def main() -> None:
    change = ensure_database_password(Path(".env"), Path(".env.example"), generate_password)
    sys.stdout.write(f"local env: {change.value}\n")


if __name__ == "__main__":
    main()
