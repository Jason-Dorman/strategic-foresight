#!/usr/bin/env bash
# Run each argument as a shell command in its own process group, and stop them all together.
#
#   tools/supervise.sh "command one" "command two" ...
#
# - Ctrl-C, SIGTERM or SIGHUP (e.g. the terminal closing) stops every command: SIGTERM to each
#   process group, then SIGKILL after SUPERVISE_GRACE_SECONDS (a whole number, default 10).
# - A second stop request during that grace period sends SIGKILL at once.
# - When any command exits, the others are stopped, and its exit status is returned.
# - Exit status: the first command's status when one exits; 130 / 143 / 129 after SIGINT /
#   SIGTERM / SIGHUP; 2 for a usage error.
#
# Used by tools/dev.sh (make dev); tests/tooling/test_supervise.py drives it through a real
# pseudo-terminal. Requires bash >= 4.3 (`wait -n`).
set -euo pipefail

if ((BASH_VERSINFO[0] < 4 || (BASH_VERSINFO[0] == 4 && BASH_VERSINFO[1] < 3))); then
  echo "supervise.sh needs bash >= 4.3 (found ${BASH_VERSION})" >&2
  exit 1
fi
if (($# == 0)); then
  echo "usage: supervise.sh COMMAND [COMMAND ...]" >&2
  exit 2
fi
grace_seconds="${SUPERVISE_GRACE_SECONDS:-10}"
if [[ ! ${grace_seconds} =~ ^[0-9]{1,4}$ ]]; then
  echo "SUPERVISE_GRACE_SECONDS must be a whole number of seconds (0-9999)" >&2
  exit 2
fi
readonly grace_tenths=$((10#${grace_seconds} * 10))

# Every command's process group, recorded at launch. A group can outlive its leader (e.g. pnpm
# exits before the next dev server it started), so groups are tracked here, not only through
# the job table. `jobs -p` is added in case a signal arrives between a fork and its recording.
groups=()

signal_groups() {
  local group
  for group in ${groups[@]+"${groups[@]}"} $(jobs -p); do
    kill "-$1" -- "-${group}" 2>/dev/null || true
  done
}

any_group_alive() {
  local group
  for group in ${groups[@]+"${groups[@]}"} $(jobs -p); do
    kill -0 -- "-${group}" 2>/dev/null && return 0
  done
  return 1
}

stop_all() {
  set +m # in case a stop arrives mid-launch: keep the grace loop's sleep in this group
  trap - EXIT
  trap 'signal_groups KILL' INT TERM HUP # a second request skips the grace period
  signal_groups TERM
  signal_groups CONT # a stopped process group cannot act on TERM until it is continued
  local tenth
  for ((tenth = 0; tenth < grace_tenths; tenth++)); do
    any_group_alive || break
    sleep 0.1 || true # interrupted by a second Ctrl-C: the trap above has already run
  done
  signal_groups KILL
  wait || true
}
trap stop_all EXIT
trap 'stop_all; exit 130' INT
trap 'stop_all; exit 143' TERM
# The commands run in their own process groups, so closing the terminal does not reach them.
trap 'stop_all; exit 129' HUP

# Job control only while launching, so each command gets its own process group (its leader's
# PID). Off again afterwards, so later foreground commands (the grace loop's sleep) stay in this
# script's group and a Ctrl-C reaches this script's traps rather than only the sleep.
# stdin from /dev/null: a background process group that reads the terminal would be stopped.
set -m
for command in "$@"; do
  bash -c "${command}" </dev/null &
  groups+=("$!")
done
set +m

wait -n
