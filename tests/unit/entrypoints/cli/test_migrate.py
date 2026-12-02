"""``foresight-migrate`` argument handling and configuration errors (no database needed)."""

import pytest

from foresight_engine.core.settings import Settings
from foresight_engine.entrypoints.cli.migrate import main, migrate


def test_a_command_is_required(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exited:
        migrate([], Settings())

    assert exited.value.code == 2
    assert "a command is required" in capsys.readouterr().err


def test_an_unknown_command_is_a_usage_error() -> None:
    with pytest.raises(SystemExit) as exited:
        migrate(["explode"], Settings())

    assert exited.value.code == 2


def test_without_a_password_it_exits_with_a_hint_and_never_connects(
    monkeypatch: pytest.MonkeyPatch, tmp_path: object
) -> None:
    monkeypatch.chdir(tmp_path)  # type: ignore[arg-type]  # no developer .env
    monkeypatch.delenv("FORESIGHT_DATABASE_PASSWORD", raising=False)
    monkeypatch.setattr(
        "foresight_engine.entrypoints.cli.migrate.configure_logging", lambda *_args: None
    )

    with pytest.raises(SystemExit) as exited:
        main(["upgrade", "head"])

    assert str(exited.value.code).startswith("foresight-migrate: FORESIGHT_DATABASE_PASSWORD")
