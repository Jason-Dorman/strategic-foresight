"""tools/supervise.sh (behind make dev) stops every command together.

The supervisor runs as a session leader on a real pseudo-terminal (``setsid --ctty``), so a
Ctrl-C written to the terminal reaches it exactly as a keypress would: as SIGINT to the
terminal's foreground process group. The supervised commands are dummy shells that record
their PID and sleep; some ignore SIGTERM to force the SIGKILL paths. No network, no clock.
"""

import os
import pty
import shutil
import signal
import subprocess
import time
from collections.abc import Callable, Iterator
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests.tooling._tools import REPO_ROOT

pytestmark = pytest.mark.tooling

_SUPERVISE = REPO_ROOT / "tools" / "supervise.sh"
_CTRL_C = b"\x03"
_POLL_SECONDS = 0.05
_SETTLE_SECONDS = 10.0


def _cooperative(pid_file: Path) -> str:
    return f"echo $$ > {pid_file}; exec sleep 300"


def _ignores_sigterm(pid_file: Path) -> str:
    return f"trap '' TERM; echo $$ > {pid_file}; exec sleep 300"


@dataclass
class _Supervisor:
    process: subprocess.Popen[bytes]
    terminal: int

    def press_ctrl_c(self) -> None:
        os.write(self.terminal, _CTRL_C)

    def exit_status(self) -> int:
        return self.process.wait(timeout=_SETTLE_SECONDS)


_Start = Callable[..., _Supervisor]


@pytest.fixture
def supervise(tmp_path: Path) -> Iterator[_Start]:
    started: list[_Supervisor] = []

    def start(*commands: str, grace_seconds: str = "10") -> _Supervisor:
        setsid, bash = shutil.which("setsid"), shutil.which("bash")
        assert setsid is not None, "util-linux setsid is required"
        assert bash is not None, "bash is required"
        terminal, child_end = pty.openpty()
        process = subprocess.Popen(
            [setsid, "--ctty", bash, str(_SUPERVISE), *commands],
            stdin=child_end,
            stdout=child_end,
            stderr=child_end,
            cwd=tmp_path,
            env={**os.environ, "SUPERVISE_GRACE_SECONDS": grace_seconds},
        )
        os.close(child_end)
        supervisor = _Supervisor(process, terminal)
        started.append(supervisor)
        return supervisor

    yield start
    for supervisor in started:  # never leave a supervisor or its terminal behind
        if supervisor.process.poll() is None:
            supervisor.process.kill()
            supervisor.process.wait(timeout=_SETTLE_SECONDS)
        os.close(supervisor.terminal)
    _kill_recorded_commands(tmp_path)  # even when a failed test left them running


def _kill_recorded_commands(directory: Path) -> None:
    for pid_file in directory.glob("*.pid"):
        text = pid_file.read_text().strip()
        if not text:
            continue
        pid = int(text)
        for kill in (os.killpg, os.kill):  # its whole group if it leads one, else itself
            with suppress(ProcessLookupError, PermissionError):
                kill(pid, signal.SIGKILL)


def _wait_for_pid(pid_file: Path) -> int:
    for _ in range(int(_SETTLE_SECONDS / _POLL_SECONDS)):
        if pid_file.exists() and (text := pid_file.read_text().strip()):
            return int(text)
        time.sleep(_POLL_SECONDS)
    raise AssertionError(f"{pid_file.name} was never written")


def _is_gone(pid: int) -> bool:
    """True once ``pid`` no longer exists (reaped), polling for up to a few seconds."""
    for _ in range(int(_SETTLE_SECONDS / _POLL_SECONDS)):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(_POLL_SECONDS)
    return False


def test_ctrl_c_stops_every_command(supervise: _Start, tmp_path: Path) -> None:
    supervisor = supervise(_cooperative(tmp_path / "a.pid"), _cooperative(tmp_path / "b.pid"))
    pids = [_wait_for_pid(tmp_path / "a.pid"), _wait_for_pid(tmp_path / "b.pid")]

    supervisor.press_ctrl_c()

    assert supervisor.exit_status() == 130
    assert all(_is_gone(pid) for pid in pids)


def test_a_command_ignoring_sigterm_is_killed_after_the_grace_period(
    supervise: _Start, tmp_path: Path
) -> None:
    supervisor = supervise(_ignores_sigterm(tmp_path / "a.pid"), grace_seconds="1")
    pid = _wait_for_pid(tmp_path / "a.pid")

    supervisor.press_ctrl_c()

    assert supervisor.exit_status() == 130
    assert _is_gone(pid)


def test_a_second_ctrl_c_during_the_grace_period_kills_at_once(
    supervise: _Start, tmp_path: Path
) -> None:
    supervisor = supervise(_ignores_sigterm(tmp_path / "a.pid"), grace_seconds="120")
    pid = _wait_for_pid(tmp_path / "a.pid")
    supervisor.press_ctrl_c()
    time.sleep(0.5)
    assert supervisor.process.poll() is None, "the first Ctrl-C should start a grace period"

    supervisor.press_ctrl_c()

    assert supervisor.exit_status() == 130  # long before the 120 s grace period ends
    assert _is_gone(pid)


def test_when_one_command_exits_the_others_stop_and_its_status_is_returned(
    supervise: _Start, tmp_path: Path
) -> None:
    supervisor = supervise(_cooperative(tmp_path / "a.pid"), "sleep 0.5; exit 3")
    pid = _wait_for_pid(tmp_path / "a.pid")

    assert supervisor.exit_status() == 3
    assert _is_gone(pid)


def test_hangup_stops_every_command(supervise: _Start, tmp_path: Path) -> None:
    supervisor = supervise(_cooperative(tmp_path / "a.pid"))
    pid = _wait_for_pid(tmp_path / "a.pid")

    supervisor.process.send_signal(signal.SIGHUP)

    assert supervisor.exit_status() == 129
    assert _is_gone(pid)


def test_no_commands_is_a_usage_error(supervise: _Start) -> None:

    assert supervise().exit_status() == 2


def test_sigterm_stops_every_command(supervise: _Start, tmp_path: Path) -> None:
    supervisor = supervise(_cooperative(tmp_path / "a.pid"))
    pid = _wait_for_pid(tmp_path / "a.pid")

    supervisor.process.send_signal(signal.SIGTERM)

    assert supervisor.exit_status() == 143
    assert _is_gone(pid)


def test_a_command_exiting_cleanly_still_stops_the_others(
    supervise: _Start, tmp_path: Path
) -> None:
    supervisor = supervise(_cooperative(tmp_path / "a.pid"), "sleep 0.5; exit 0")
    pid = _wait_for_pid(tmp_path / "a.pid")

    assert supervisor.exit_status() == 0
    assert _is_gone(pid)


def test_a_process_outliving_its_group_leader_is_still_killed(
    supervise: _Start, tmp_path: Path
) -> None:
    # Like pnpm exiting on SIGTERM while the next dev server it started ignores it.
    leader_with_stubborn_child = (
        f"trap '' TERM; sleep 300 & echo $! > {tmp_path / 'child.pid'}; trap 'exit 0' TERM; wait"
    )
    supervisor = supervise(leader_with_stubborn_child, grace_seconds="1")
    child = _wait_for_pid(tmp_path / "child.pid")

    supervisor.press_ctrl_c()

    assert supervisor.exit_status() == 130
    assert _is_gone(child)


@pytest.mark.parametrize("grace", ["0.5", "-1", "ten", "BASH_VERSINFO[0]", "99999"])
def test_a_grace_period_that_is_not_a_whole_number_is_a_usage_error(
    supervise: _Start, tmp_path: Path, grace: str
) -> None:
    supervisor = supervise(_cooperative(tmp_path / "a.pid"), grace_seconds=grace)

    assert supervisor.exit_status() == 2
    assert not (tmp_path / "a.pid").exists()  # nothing was launched


def test_processes_left_in_the_group_of_a_command_that_exits_are_stopped(
    supervise: _Start, tmp_path: Path
) -> None:
    # Like pnpm crashing while the next dev server it started keeps running in its group.
    exits_leaving_a_child = f"sleep 300 & echo $! > {tmp_path / 'child.pid'}; sleep 0.5; exit 3"
    supervisor = supervise(exits_leaving_a_child)
    child = _wait_for_pid(tmp_path / "child.pid")

    assert supervisor.exit_status() == 3
    assert _is_gone(child)
