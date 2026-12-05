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

# The synthetic subject: a leader that records its own process group, puts a child in a session of
# its own with setsid so that child leaves the group, records that child's exact pid, and exits.
# A process group sweep cannot reach the escapee; a cgroup can.
#
# The pid is taken from $! and not from a pgrep pattern: an earlier version matched `sleep 600` on
# the owner's live machine, where the other suite runs one too. And the leader's group is recorded
# **before** it exits, because afterwards ps has nothing to report and the comparison that was meant
# to prove the escapee had left the group held for any value at all.
cat > "$WORK/escapee.sh" <<'INNER'
set -u
ps -o pgid= -p $$ | tr -d ' ' > "$1/leader.pgid"
setsid sleep 600 &
# The shell has no job control here, so the background child is not a group leader and setsid execs
# rather than forking: $! is the escapee itself.
printf '%s\n' "$!" > "$1/escapee.pid"
sleep 0.3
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
leader_group=$(cat "$WORK/leader.pgid" 2>/dev/null || echo "")
escapee_comm=$(cat "/proc/$escapee/comm" 2>/dev/null || echo "")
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

# It is the right process, and it really left the leader's group -- otherwise the process group
# sweep would have reached it and the cgroup would not be what closed the case. Both groups must be
# known: comparing against an empty leader group would hold for any value.
if [ "$escapee_comm" = "sleep" ]; then
  ok "the escapee is the process the subject reported ($escapee, comm sleep)"
else
  bad "the escapee pid $escapee is not the expected process (comm '$escapee_comm')"
fi
escapee_group=$(ps -o pgid= -p "$escapee" 2>/dev/null | tr -d ' ' || echo "")
if [ -z "$leader_group" ] || [ -z "$escapee_group" ]; then
  bad "a process group could not be read, so nothing is established ($escapee_group vs $leader_group)"
elif [ "$escapee_group" != "$leader_group" ]; then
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
  # Through the verified path, like every other signal in this harness.
  guard__signal "$escapee" "$(guard__identity "$escapee")" KILL || true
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

# --- the scenario the targeted review reproduced ----------------------------------------------
#
# A descendant that leaves its group AND ignores SIGTERM. systemd then sends SIGKILL only after the
# scope's TimeoutStopSec, which is ninety seconds here, so for a long moment the unit sits in state
# `deactivating` with that process still inside its cgroup. `is-active` answers 3 for that state,
# which the guard used to read as a proven stop: cleanup returned 0, the registry was emptied, "no
# leftovers" was printed, and the process was still running. INC-001, with the guard asserting the
# machine was clean.
#
# What must happen now: the cleanup does not claim success, the entry is kept, and the report names
# it. The process may well still be alive at that point -- that is the honest outcome, and saying so
# is the whole point.
printf '\n=== a descendant that ignores SIGTERM must not be reported as cleaned ===\n'

cat > "$WORK/stubborn.sh" <<'INNER'
set -u
# A child of its own session that refuses SIGTERM, so systemd must wait out its stop timeout.
setsid bash -c 'trap "" TERM; printf "%s\n" "$$" > "$1/stubborn.pid"; sleep 600' _ "$1" &
sleep 0.5
exit 0
INNER

guard_begin "$WORK/state2" >/dev/null || { bad "the second session could not be opened"; exit 1; }
if guard_spawn stubborn - bash "$WORK/stubborn.sh" "$WORK" >/dev/null; then
  for _ in $(seq 1 30); do [ -s "$WORK/stubborn.pid" ] && break; sleep 0.5; done
  stubborn=$(cat "$WORK/stubborn.pid" 2>/dev/null || echo "")
  unit2=$(awk '{print $2}' "$GUARD_SCOPES" | tail -1)
  if [ -n "$stubborn" ] && kill -0 "$stubborn" 2>/dev/null; then
    ok "the stubborn descendant is alive and inside scope $unit2"
  else
    bad "the stubborn descendant never started, so the case proves nothing"
  fi
  # A short patience on purpose: the point is what the guard says while the stop is still running.
  GUARD_SCOPE_STOP_WAIT=5
  if guard_cleanup; then
    bad "the cleanup claimed success while the scope was still deactivating"
  else
    ok "the cleanup does not claim success while the scope is still being stopped"
  fi
  if grep -q "$unit2" "$GUARD_SCOPES" 2>/dev/null; then
    ok "the scope entry is kept, since its cleanup is not demonstrated"
  else
    bad "the scope entry was removed although nothing proved it stopped"
  fi
  if grep -qE 'ACTIVE|UNKNOWN' "$GUARD_UNRESOLVED" 2>/dev/null; then
    ok "the reason is written down, as active or as unverifiable"
  else
    bad "no reason was recorded"
  fi
  if guard_report_leftovers "$WORK/none-*" >/dev/null; then
    bad "the report says there are no leftovers while a scope is unresolved"
  else
    ok "the report names the unresolved scope instead of printing no leftovers"
  fi
  # And a session may not be opened over it, which is clause 8.
  if guard_begin "$WORK/state2" >/dev/null 2>&1; then
    bad "a new session opened over an unresolved registry"
  else
    ok "a new session is refused while the registry is unresolved"
  fi
  # Now wait it out properly and check the machine really does come clean.
  GUARD_SCOPE_STOP_WAIT=120
  if guard_cleanup; then
    ok "once the stop finishes, the cleanup succeeds and the entry is released"
  else
    bad "the cleanup never succeeded even after waiting out the stop timeout"
    guard__run_bounded 20 systemctl --user stop "$unit2" >/dev/null 2>&1 || true
  fi
  sleep 1
  if [ -n "$stubborn" ] && kill -0 "$stubborn" 2>/dev/null; then
    bad "the stubborn descendant outlived the scope"
    guard__signal "$stubborn" "$(guard__identity "$stubborn")" KILL || true
  else
    ok "the stubborn descendant is gone, killed by the cgroup and not by a signal from here"
  fi
  guard_resolve "$WORK/state2" >/dev/null
else
  bad "the stubborn subject could not be started under a scope"
  guard_resolve "$WORK/state2" >/dev/null
fi

printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
