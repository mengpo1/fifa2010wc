#!/usr/bin/env bash
#
# Real confinement by a dedicated cgroup, with synthetic processes and no game.
#
# This is the case the mocked one in drive_guard_test.sh cannot make: whether stopping a transient
# systemd scope actually kills a descendant that left its process group. That descendant is the
# residual hazard of reserve H2 -- a process group cannot hold a child that calls setsid for itself
# -- and closing it is the whole reason the cgroup is the required mode (H14).
#
# Needs a systemd user session, which the Nix build sandbox has none of, so it skips cleanly there
# and is run on the owner's machine instead. It changes no system setting: `systemd-run --user`
# is the user's own session manager and needs no privilege.
#
# Copyright (c) 2026 fifa2010wc project. BSD 3-Clause, see LICENSE.

set -u
HERE=$(cd -- "$(dirname -- "$0")" && pwd)
. "$HERE/drive_guard.sh"

PASS=0
FAIL=0
ok()  { PASS=$((PASS + 1)); printf 'ok   %s\n' "$1"; }
bad() { FAIL=$((FAIL + 1)); printf 'FAIL %s\n' "$1"; }

if ! command -v systemd-run >/dev/null 2>&1 || ! command -v systemctl >/dev/null 2>&1 ||
   ! systemctl --user is-system-running >/dev/null 2>&1; then
  printf 'SKIP no systemd user session: real cgroup confinement cannot be tested here\n'
  printf '\n0 passed, 0 failed, skipped\n'
  exit 0
fi

WORK=$(mktemp -d)
cleanup_work() { rm -rf "$WORK"; }
trap cleanup_work EXIT

export GUARD_SCOPE=require

# The synthetic subject: a leader that forks a child, puts that child in its OWN session with
# setsid so it leaves the leader's process group, records its pid, and then exits. A process group
# sweep cannot reach the escapee; a cgroup can.
cat > "$WORK/escapee.sh" <<'INNER'
set -u
setsid sleep 600 &
# The setsid'd process is the escapee; its pid is the one that matters.
sleep 0.3
pgrep -f 'sleep 600' | tail -1 > "$1/escapee.pid"
exit 0
INNER

printf '=== real cgroup confinement, synthetic processes only ===\n'

guard_begin "$WORK/state" >/dev/null || { bad "the session could not be opened"; exit 1; }

if ! guard_spawn escapee - bash "$WORK/escapee.sh" "$WORK" >/dev/null; then
  bad "the synthetic subject could not be started under a scope"
  guard_end >/dev/null 2>&1
  printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"
  exit 1
fi
leader="$GUARD_LAST_PID"

unit=$(awk '{print $2}' "$GUARD_SCOPES" | tail -1)
if [ -n "$unit" ]; then
  ok "a dedicated scope was created: $unit"
else
  bad "no scope unit was recorded"
fi

for _ in $(seq 1 30); do [ -s "$WORK/escapee.pid" ] && break; sleep 0.5; done
escapee=$(cat "$WORK/escapee.pid" 2>/dev/null || echo "")
if [ -z "$escapee" ]; then
  bad "the escapee never reported its pid"
else
  ok "the escapee reported its pid: $escapee"
fi

if [ -n "$escapee" ] && kill -0 "$escapee" 2>/dev/null; then
  ok "the escapee is alive before the cleanup"
else
  bad "the escapee is not alive before the cleanup, so the case proves nothing"
fi

# It must really have left the leader's group, or the process group sweep would have reached it and
# the cgroup would not be what closed the case.
leader_group=$(ps -o pgid= -p "$leader" 2>/dev/null | tr -d ' ' || echo "")
escapee_group=$(ps -o pgid= -p "$escapee" 2>/dev/null | tr -d ' ' || echo "")
if [ -n "$escapee_group" ] && [ "$escapee_group" != "$leader_group" ]; then
  ok "the escapee left the leader's process group ($escapee_group, not $leader_group)"
else
  bad "the escapee is still in the leader's group, so this is not the H2 residual case"
fi

# And it must be inside the scope's cgroup, which is what will reach it.
escapee_cgroup=$(cat "/proc/$escapee/cgroup" 2>/dev/null | head -1 || echo "")
case "$escapee_cgroup" in
  *"${unit:-no-unit}"*) ok "the escapee is inside the scope's cgroup" ;;
  *) bad "the escapee is not in the scope's cgroup: $escapee_cgroup" ;;
esac

if guard_end; then
  ok "the cleanup reported success"
else
  bad "the cleanup reported a failure"
fi

sleep 1
if [ -n "$escapee" ] && kill -0 "$escapee" 2>/dev/null; then
  bad "the escapee survived the cleanup: the cgroup did not confine it"
  kill -KILL "$escapee" 2>/dev/null
else
  ok "the escapee was killed by stopping the scope, which a process group could not have done"
fi

if [ -n "$unit" ] && systemctl --user is-active --quiet "$unit" 2>/dev/null; then
  bad "the scope is still active after the cleanup"
else
  ok "the scope is gone after the cleanup"
fi

if guard_report_leftovers "$WORK/none-*" >/dev/null; then
  ok "nothing is left behind"
else
  bad "leftovers after the session"
fi

printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
