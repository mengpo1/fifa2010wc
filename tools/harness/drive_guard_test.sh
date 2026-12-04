#!/usr/bin/env bash
#
# Scenario tests for tools/harness/drive_guard.sh.
#
# The point of these is the failure path, not the nominal one. Incident INC-001 happened because
# every script was written for the run that works: a wait with no deadline is invisible until the
# day the thing it waits for never arrives. So each case below drives the guard into a state it was
# built to refuse, and checks that it refuses rather than hangs.
#
# No display, no game and no input device are needed; the focus check is injected.
#
# Copyright (c) 2026 fifa2010wc project. BSD 3-Clause, see LICENSE.

set -u
HERE=$(cd -- "$(dirname -- "$0")" && pwd)
PASS=0
FAIL=0

ok()   { PASS=$((PASS + 1)); printf 'ok   %s\n' "$1"; }
bad()  { FAIL=$((FAIL + 1)); printf 'FAIL %s\n' "$1"; }
check() { if [ "$2" = "$3" ]; then ok "$1"; else bad "$1 (expected '$3', got '$2')"; fi; }

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

# Each case runs in a subshell: guard_begin installs traps, and one case must not inherit another's.

# --- 1. a wait that would never end ------------------------------------------------------------
(
  . "$HERE/drive_guard.sh"
  GUARD_POLL=1
  guard_begin "$WORK/s1" >/dev/null
  start=$(date +%s)
  guard_wait_until 2 false; rc=$?
  elapsed=$(( $(date +%s) - start ))
  [ "$rc" -eq 124 ] || { echo "rc=$rc"; exit 1; }
  [ "$elapsed" -le 6 ] || { echo "took ${elapsed}s"; exit 1; }
) >/dev/null 2>&1 && ok "a predicate that never holds gives up with 124, inside its deadline" \
                 || bad "a predicate that never holds gives up with 124, inside its deadline"

# --- 2. a deadline passing on a live process ---------------------------------------------------
(
  . "$HERE/drive_guard.sh"
  GUARD_POLL=1
  guard_begin "$WORK/s2" >/dev/null
  pid=$(guard_spawn sleeper - sleep 60)
  guard_wait_pid "$pid" 2; rc=$?
  [ "$rc" -eq 124 ] || { echo "rc=$rc"; exit 1; }
  guard_alive "$pid" || { echo "the wait killed what it was watching"; exit 1; }
  guard_cleanup
  guard_alive "$pid" && { echo "cleanup left it alive"; exit 1; }
  exit 0
) >/dev/null 2>&1 && ok "a deadline on a live process expires with 124 and does not kill it" \
                 || bad "a deadline on a live process expires with 124 and does not kill it"

# --- 3. an interruption by SIGTERM -------------------------------------------------------------
cat > "$WORK/termee.sh" <<'INNER'
#!/usr/bin/env bash
set -u
. "$1/drive_guard.sh"
guard_begin "$2" >/dev/null
pid=$(guard_spawn sleeper - sleep 300)
printf '%s\n' "$pid" > "$2/child.pid"
printf 'ready\n' > "$2/ready"
# Not `sleep 300`: a non-interactive bash defers a trap until the running foreground command
# returns, so a long sleep would swallow the SIGTERM for its whole duration. That is exactly how a
# driver becomes unkillable, so the wait polls. Found by this suite timing out, not by reading.
guard_wait_until 300 false
INNER
# Run it through bash rather than by its shebang: /usr/bin/env does not exist inside the Nix
# build sandbox, so executing it directly fails there and the case would report a survivor when in
# truth it never started. Found by the flake check, not by the local run.
bash "$WORK/termee.sh" "$HERE" "$WORK/s3" >/dev/null 2>&1 &
outer=$!
for _ in 1 2 3 4 5 6 7 8 9 10; do [ -f "$WORK/s3/ready" ] && break; sleep 1; done
child=$(cat "$WORK/s3/child.pid" 2>/dev/null || echo "")
if [ -z "$child" ]; then
  bad "a SIGTERM to the driver takes its children with it (the case never started)"
  kill -TERM "$outer" 2>/dev/null
else
  kill -TERM "$outer" 2>/dev/null
  wait "$outer" 2>/dev/null
  sleep 2
  if kill -0 "$child" 2>/dev/null; then
    bad "a SIGTERM to the driver takes its children with it (child $child survived)"
  else
    ok "a SIGTERM to the driver takes its children with it"
  fi
fi

# --- 4. a grandchild must not be orphaned ------------------------------------------------------
(
  . "$HERE/drive_guard.sh"
  guard_begin "$WORK/s4" >/dev/null
  pid=$(guard_spawn nest - bash -c 'sleep 300 & echo $! > '"$WORK"'/s4/grandchild.pid; wait')
  for _ in 1 2 3 4 5 6 7 8 9 10; do [ -s "$WORK/s4/grandchild.pid" ] && break; sleep 1; done
  grand=$(cat "$WORK/s4/grandchild.pid" 2>/dev/null || echo "")
  [ -n "$grand" ] || { echo "no grandchild recorded"; exit 1; }
  guard_cleanup
  sleep 1
  kill -0 "$grand" 2>/dev/null && { echo "grandchild $grand survived"; exit 1; }
  exit 0
) >/dev/null 2>&1 && ok "cleanup kills the process group, so a grandchild is not orphaned" \
                 || bad "cleanup kills the process group, so a grandchild is not orphaned"

# --- 5. the focus is lost, or cannot be read ---------------------------------------------------
(
  . "$HERE/drive_guard.sh"
  guard_begin "$WORK/s5" >/dev/null
  pid=$(guard_spawn sleeper - sleep 60)
  unset GUARD_FOCUS_CMD
  guard_target_is_verified "$pid" && { echo "accepted with no focus command"; exit 1; }
  GUARD_FOCUS_CMD="echo 999999"
  guard_target_is_verified "$pid" && { echo "accepted a foreign window"; exit 1; }
  GUARD_FOCUS_CMD="echo"
  guard_target_is_verified "$pid" && { echo "accepted an empty answer"; exit 1; }
  GUARD_FOCUS_CMD="echo $pid"
  guard_target_is_verified "$pid" || { echo "refused the real target"; exit 1; }
  exit 0
) >/dev/null 2>&1 && ok "injection is refused unless the focused window belongs to the game" \
                 || bad "injection is refused unless the focused window belongs to the game"

# --- 6. the game stops in the middle of a navigation -------------------------------------------
(
  . "$HERE/drive_guard.sh"
  GUARD_POLL=1
  guard_begin "$WORK/s6" >/dev/null
  pid=$(guard_spawn shortlived - sleep 2)
  : > "$WORK/s6/game.log"
  start=$(date +%s)
  guard_wait_file "$WORK/s6/game.log" "a frame)" 120 "$pid"; rc=$?
  elapsed=$(( $(date +%s) - start ))
  [ "$rc" -eq 125 ] || { echo "rc=$rc"; exit 1; }
  [ "$elapsed" -le 20 ] || { echo "waited ${elapsed}s after the game died"; exit 1; }
  exit 0
) >/dev/null 2>&1 && ok "a wait returns at once when the game it watches stops, not at its deadline" \
                 || bad "a wait returns at once when the game it watches stops, not at its deadline"

# --- 7. a wait that would match its own process ------------------------------------------------
(
  . "$HERE/drive_guard.sh"
  guard_begin "$WORK/s7" >/dev/null
  # The literal defect of INC-001: this very script's command line contains the pattern.
  guard_pattern_is_self "drive_guard_test" || { echo "did not recognise itself"; exit 1; }
  guard_pattern_is_self "a-string-no-command-line-holds-42" && { echo "false positive"; exit 1; }
  exit 0
) >/dev/null 2>&1 && ok "a pattern that matches the caller is recognised as such" \
                 || bad "a pattern that matches the caller is recognised as such"

# --- 8. no wait helper is built on a process-name pattern --------------------------------------
if grep -nE '(until|while).*pgrep' "$HERE/drive_guard.sh" >/dev/null 2>&1; then
  bad "the guard itself contains no wait loop built on pgrep"
else
  ok "the guard itself contains no wait loop built on pgrep"
fi

# --- 9. the withdrawn injection mechanism ------------------------------------------------------
(
  . "$HERE/drive_guard.sh"
  guard_begin "$WORK/s9" >/dev/null
  unset GUARD_ALLOW_YDOTOOL
  guard_ydotoold_start "$WORK/s9/sock"; [ "$?" -eq 2 ] || { echo "the daemon was not refused"; exit 1; }
  [ -e "$WORK/s9/sock" ] && { echo "a socket was created anyway"; exit 1; }
  GUARD_FOCUS_CMD="echo $$"
  guard_inject "$$" true; [ "$?" -eq 2 ] || { echo "the injection was not refused"; exit 1; }
  exit 0
) >/dev/null 2>&1 && ok "ydotoold and injection are refused while the restriction stands" \
                 || bad "ydotoold and injection are refused while the restriction stands"

# --- 10. leftovers are reported, not assumed away ----------------------------------------------
(
  . "$HERE/drive_guard.sh"
  guard_begin "$WORK/s10" >/dev/null
  pid=$(guard_spawn sleeper - sleep 60)
  guard_report_leftovers "$WORK/s10/no-such-shm-*" >/dev/null && { echo "a live process was not reported"; exit 1; }
  guard_cleanup
  guard_report_leftovers "$WORK/s10/no-such-shm-*" >/dev/null || { echo "clean, yet reported dirty"; exit 1; }
  touch "$WORK/s10/no-such-shm-1"
  guard_report_leftovers "$WORK/s10/no-such-shm-*" >/dev/null && { echo "a shm object was not reported"; exit 1; }
  exit 0
) >/dev/null 2>&1 && ok "leftover processes and shared memory objects are reported as findings" \
                 || bad "leftover processes and shared memory objects are reported as findings"

# --- 11. refusing to work unbegun --------------------------------------------------------------
(
  . "$HERE/drive_guard.sh"
  unset GUARD_REGISTRY
  guard_spawn orphan - sleep 60 && { echo "spawned without a registry"; exit 1; }
  exit 0
) >/dev/null 2>&1 && ok "nothing is spawned before the registry is open" \
                 || bad "nothing is spawned before the registry is open"

# --- 12. a nominal session, for contrast -------------------------------------------------------
(
  . "$HERE/drive_guard.sh"
  GUARD_POLL=1
  guard_begin "$WORK/s12" >/dev/null
  pid=$(guard_spawn worker - bash -c 'sleep 1; echo "a frame), 60.0 a frame" >> '"$WORK"'/s12/log')
  : > "$WORK/s12/log"
  guard_wait_file "$WORK/s12/log" "a frame)" 30 "$pid" || { echo "missed the line"; exit 1; }
  guard_wait_pid "$pid" 30 || { echo "the worker outlived its deadline"; exit 1; }
  guard_cleanup || { echo "cleanup reported a failure"; exit 1; }
  guard_report_leftovers "$WORK/s12/none-*" >/dev/null || { echo "leftovers after a clean session"; exit 1; }
  exit 0
) >/dev/null 2>&1 && ok "a nominal session waits, finishes and leaves nothing" \
                 || bad "a nominal session waits, finishes and leaves nothing"

printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
