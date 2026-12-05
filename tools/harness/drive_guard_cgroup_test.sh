#!/usr/bin/env bash
#
# The reduced harness against the real session manager, with synthetic processes and no game.
#
# Three things cannot be mocked and are the reason this file exists:
#
#   1. that a transient scope really confines a descendant which left its process group -- the case
#      a process-group sweep could never reach, and the reason the cgroup is mandatory (D-039);
#   2. that RuntimeMaxSec on the scope really ends the run, **independently of this script**, which
#      is the deadline the mandate asked be carried by the process manager;
#   3. that a process ignoring SIGTERM is reported as unresolved rather than as cleaned.
#
# Skips cleanly where there is no systemd user session, which is the Nix build sandbox. It changes
# no system setting: `systemd-run --user` is the user's own manager and needs no privilege.
#
# Copyright (c) 2026 fifa2010wc project. BSD 3-Clause, see LICENSE.

set -u
HERE=$(cd -- "$(dirname -- "$0")" && pwd)
. "$HERE/drive_guard.sh"

PASS=0
FAIL=0
ok()  { PASS=$((PASS + 1)); printf 'ok   %s\n' "$1"; }
bad() { FAIL=$((FAIL + 1)); printf 'FAIL %s\n' "$1"; }

if ! guard_manager_ready; then
  # A failure, not a skip. The fourth review reached a state where this printed "0 passed, 0 failed"
  # and exited 0 while being the only gate over the three properties no mock can show -- so it
  # passed green having run nothing. Skipping must be asked for by name, and only where there
  # genuinely is no session manager, such as a build sandbox.
  if [ "${GUARD_ALLOW_SKIP:-0}" = "1" ]; then
    printf 'SKIP no systemd user session, and skipping was asked for\n'
    printf '\n0 passed, 0 failed, skipped\n'
    exit 0
  fi
  printf 'FAIL no systemd user session: the three un-mockable properties cannot be tested\n'
  printf '      set GUARD_ALLOW_SKIP=1 only where there is genuinely no manager\n'
  printf '\n0 passed, 1 failed\n'
  exit 1
fi

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

printf '=== the reduced harness against the real session manager ===\n'

# --- 1. real confinement: a descendant that leaves its process group --------------------------
#
# The subject records its own group, puts a child in a session of its own with setsid so that child
# leaves the group, records that child's exact pid from $!, and exits. The harness never signals
# anything; the cgroup is what reaches the escapee.
cat > "$WORK/escapee.sh" <<'INNER'
set -u
ps -o pgid= -p $$ | tr -d ' ' > "$1/leader.pgid"
setsid sleep 600 &
printf '%s\n' "$!" > "$1/escapee.pid"
sleep 0.3
exit 0
INNER

guard_begin "$WORK/s1" >/dev/null || { bad "the session could not be opened"; exit 1; }
unit=$(guard_launch escapee - 120 bash "$WORK/escapee.sh" "$WORK") || {
  bad "the subject could not be launched under a scope"; guard_end >/dev/null 2>&1
  printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"; exit 1; }
ok "a dedicated scope was created: $unit"

for _ in $(seq 1 30); do [ -s "$WORK/escapee.pid" ] && break; sleep 0.5; done
escapee=$(cat "$WORK/escapee.pid" 2>/dev/null || echo "")
leader_group=$(cat "$WORK/leader.pgid" 2>/dev/null || echo "")
escapee_comm=$(cat "/proc/$escapee/comm" 2>/dev/null || echo "")

if [ "$escapee_comm" = "sleep" ]; then
  ok "the escapee is the process the subject reported ($escapee)"
else
  bad "the escapee pid '$escapee' is not the expected process (comm '$escapee_comm')"
fi
escapee_group=$(ps -o pgid= -p "$escapee" 2>/dev/null | tr -d ' ' || echo "")
if [ -z "$leader_group" ] || [ -z "$escapee_group" ]; then
  bad "a process group could not be read, so nothing is established"
elif [ "$escapee_group" != "$leader_group" ]; then
  ok "the escapee left its leader's process group ($escapee_group, not $leader_group)"
else
  bad "the escapee is still in the leader's group, so this is not the case it claims to be"
fi
case "$(cat "/proc/$escapee/cgroup" 2>/dev/null | head -1)" in
  *"$unit"*) ok "the escapee is inside the scope's cgroup" ;;
  *)         bad "the escapee is not in the scope's cgroup" ;;
esac

if guard_end; then
  ok "the close reported success"
else
  bad "the close reported a failure"
fi
sleep 1
if [ -n "$escapee" ] && kill -0 "$escapee" 2>/dev/null; then
  bad "the escapee survived: the cgroup did not confine it"
else
  ok "the escapee is gone, ended by the cgroup and by no signal from this harness"
fi
if guard_observe >/dev/null 2>&1; then ok "nothing is left behind"; else bad "leftovers"; fi

# --- 2. the deadline belongs to systemd, not to this script -----------------------------------
printf '\n=== the deadline survives the death of the script that asked for it ===\n'
cat > "$WORK/driver.sh" <<'INNER'
set -u
. "$1/drive_guard.sh"
guard_begin "$2" >/dev/null
unit=$(guard_launch longrunner - 5 sleep 600)
printf '%s\n' "$unit" > "$2/unit"
printf 'ready\n' > "$2/ready"
# Killed from outside before this returns, so nothing here can do the stopping. A poll loop rather
# than one long sleep, so a signal would be handled promptly if one were ever sent -- here it is a
# SIGKILL, which no handler can catch, which is the point of the case.
for _ in $(seq 1 6000); do sleep 0.1; done
INNER
mkdir -p "$WORK/s2"
bash "$WORK/driver.sh" "$HERE" "$WORK/s2" >/dev/null 2>&1 &
driver=$!
for _ in $(seq 1 30); do [ -f "$WORK/s2/ready" ] && break; sleep 0.5; done
unit2=$(cat "$WORK/s2/unit" 2>/dev/null || echo "")
if [ -z "$unit2" ]; then
  bad "the long-running scope was never launched"
  kill -KILL "$driver" 2>/dev/null
else
  ok "a scope with RuntimeMaxSec=5 was launched: $unit2"
  # SIGKILL, so no trap of the driver's can run: whatever ends the scope is systemd.
  kill -KILL "$driver" 2>/dev/null
  wait "$driver" 2>/dev/null
  if [ "$(guard_scope_state "$unit2")" = "active" ]; then
    ok "the scope is still active with its driver killed outright"
  else
    bad "the scope was already gone, so the case proves nothing about the deadline"
  fi
  if guard_wait_stopped "$unit2" 30; then
    ok "systemd ended the run on its own deadline, with no script alive to ask"
  else
    bad "the scope outlived RuntimeMaxSec with no script to stop it"
  fi
  # And the registry it left behind must block a new session, since nothing resolved it.
  if guard_begin "$WORK/s2" >/dev/null 2>&1; then
    bad "a session opened over the killed driver's registry"
  else
    ok "the killed driver's registry blocks the next session"
  fi
  guard_resolve "$WORK/s2" >/dev/null
fi

# --- 3. a process that ignores SIGTERM is reported, never declared clean -----------------------
printf '\n=== a descendant that ignores SIGTERM must not be reported as cleaned ===\n'
cat > "$WORK/stubborn.sh" <<'INNER'
set -u
setsid bash -c 'trap "" TERM; printf "%s\n" "$$" > "$1/stubborn.pid"; sleep 600' _ "$1" &
sleep 0.5
exit 0
INNER
guard_begin "$WORK/s3" >/dev/null || { bad "the third session could not be opened"; exit 1; }
if unit3=$(guard_launch stubborn - 300 bash "$WORK/stubborn.sh" "$WORK"); then
  for _ in $(seq 1 30); do [ -s "$WORK/stubborn.pid" ] && break; sleep 0.5; done
  stubborn=$(cat "$WORK/stubborn.pid" 2>/dev/null || echo "")
  if [ -n "$stubborn" ] && kill -0 "$stubborn" 2>/dev/null; then
    ok "the stubborn descendant is alive inside $unit3"
  else
    bad "the stubborn descendant never started"
  fi
  GUARD_STOP_WAIT=5
  if guard_close; then
    bad "the close claimed success while the scope was still being stopped"
  else
    ok "the close does not claim success while the stop is still running"
  fi
  grep -q "$unit3" "$GUARD_UNITS" 2>/dev/null &&
    ok "the entry is kept, its cleanup not being demonstrated" ||
    bad "the entry was removed although nothing proved it stopped"
  guard_observe >/dev/null 2>&1 &&
    bad "the report says there are no leftovers" ||
    ok "the report names the unresolved scope"
  guard_begin "$WORK/s3" >/dev/null 2>&1 &&
    bad "a session opened over an unresolved registry" ||
    ok "a new session is refused while it is unresolved"
  # Now wait it out properly: systemd's own TimeoutStopSec must finish the job.
  GUARD_STOP_WAIT=120
  guard_close
  # The close still reports a failure, and that is right: findings already written stay until a
  # person clears them with guard_resolve. What must be true now is that the scope itself is gone
  # from the registry, which is the part systemd's timeout settles.
  if grep -q "$unit3" "$GUARD_UNITS" 2>/dev/null; then
    bad "the unit entry survived systemd's own stop timeout"
  else
    ok "once systemd's stop timeout elapses, the unit entry is released"
  fi
  if [ -s "$GUARD_UNRESOLVED" ]; then
    ok "the findings already written are kept until a person resolves them"
  else
    bad "the findings were cleared by a close rather than by guard_resolve"
  fi
  sleep 1
  if [ -n "$stubborn" ] && kill -0 "$stubborn" 2>/dev/null; then
    bad "the stubborn descendant outlived its scope"
  else
    ok "the stubborn descendant is gone, ended by the cgroup"
  fi
  guard_resolve "$WORK/s3" >/dev/null
else
  bad "the stubborn subject could not be launched"
  guard_resolve "$WORK/s3" >/dev/null
fi

printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
