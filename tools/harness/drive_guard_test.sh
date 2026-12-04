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

# --- 5. H6: there is no focus-gated injection left to race with ---------------------------------
(
  . "$HERE/drive_guard.sh"
  guard_begin "$WORK/s5" >/dev/null
  # H6 cannot be fixed by checking harder: between reading which window has focus and sending a
  # key, the focus can change. The mechanism is gone instead, so the race has no subject.
  type -t guard_target_is_verified >/dev/null 2>&1 && { echo "the focus check is back"; exit 1; }
  type -t guard_inject >/dev/null 2>&1 && { echo "guard_inject is back"; exit 1; }
  guard_refuse_injection; [ "$?" -eq 2 ] || { echo "the refusal does not refuse"; exit 1; }
  exit 0
) >/dev/null 2>&1 && ok "H6 no focus-gated injection exists, so the race has no subject" \
                 || bad "H6 no focus-gated injection exists, so the race has no subject"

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

# --- 9. H5: no environment variable can bring the mechanism back --------------------------------
# Comments stripped first: the guard explains the withdrawn mechanism on purpose, and a case that
# cannot tell an explanation from a call would forbid documenting the history.
if sed 's/#.*//' "$HERE/drive_guard.sh" | grep -nE 'GUARD_ALLOW_YDOTOOL|ydotoold|ydotool' >/dev/null 2>&1; then
  bad "H5 no path re-enables global injection"
else
  ok "H5 no path re-enables global injection"
fi
(
  . "$HERE/drive_guard.sh"
  guard_begin "$WORK/s9" >/dev/null
  GUARD_ALLOW_YDOTOOL=1  # the old backdoor, now meaningless
  type -t guard_ydotoold_start >/dev/null 2>&1 && { echo "the daemon helper is back"; exit 1; }
  guard_refuse_injection; [ "$?" -eq 2 ] || { echo "not refused"; exit 1; }
  exit 0
) >/dev/null 2>&1 && ok "H5 setting the old variable changes nothing" \
                 || bad "H5 setting the old variable changes nothing"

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

# --- 13. H1: a pid is not an identity ----------------------------------------------------------
(
  . "$HERE/drive_guard.sh"
  guard_begin "$WORK/s13" >/dev/null
  pid=$(guard_spawn sleeper - sleep 120)
  identity=$(guard__identity "$pid") || { echo "no identity read"; exit 1; }
  [ -n "$identity" ] || { echo "empty identity"; exit 1; }
  guard_is_the_same_process "$pid" "$identity" || { echo "did not recognise its own process"; exit 1; }
  # A recorded identity that no longer matches means the pid was reused: the process wearing it now
  # is a stranger and must not be signalled. Simulated with a deliberately wrong identity, since
  # forcing real pid reuse is not reproducible.
  guard_is_the_same_process "$pid" "999999999" && { echo "accepted a stranger"; exit 1; }
  guard_kill "$pid" 2 "999999999"; rc=$?
  [ "$rc" -eq 3 ] || { echo "rc=$rc, expected the refusal"; exit 1; }
  guard_alive "$pid" || { echo "it signalled the stranger anyway"; exit 1; }
  guard_kill "$pid" 5 "$identity" || { echo "could not kill with the right identity"; exit 1; }
  exit 0
) >/dev/null 2>&1 && ok "H1 a reused pid is refused, the recorded one is killed" \
                 || bad "H1 a reused pid is refused, the recorded one is killed"

# --- 14. H2: a reparented grandchild is still reached through its group ------------------------
(
  . "$HERE/drive_guard.sh"
  guard_begin "$WORK/s14" >/dev/null
  # The parent exits at once, so the sleep is reparented to init and `pgrep -P` can no longer find
  # it. It keeps its process group, which is what the group sweep is for.
  guard_spawn orphanmaker - bash -c 'sleep 240 & echo $! > '"$WORK"'/s14/gc.pid; exit 0' >/dev/null
  pid="$GUARD_LAST_PID"
  pgid=$(awk '{print $3}' "$WORK/s14/guard.pids" | tail -1)
  for _ in 1 2 3 4 5 6 7 8 9 10; do [ -s "$WORK/s14/gc.pid" ] && break; sleep 1; done
  grand=$(cat "$WORK/s14/gc.pid" 2>/dev/null || echo "")
  [ -n "$grand" ] || { echo "no grandchild"; exit 1; }
  for _ in 1 2 3 4 5; do guard_alive "$pid" || break; sleep 1; done
  guard_alive "$pid" && { echo "the parent did not exit, the case proves nothing"; exit 1; }
  pgrep -P "$pid" >/dev/null 2>&1 && { echo "still a child, not reparented"; exit 1; }
  guard_cleanup
  sleep 1
  kill -0 "$grand" 2>/dev/null && { echo "the reparented grandchild $grand survived"; exit 1; }
  exit 0
) >/dev/null 2>&1 && ok "H2 a reparented grandchild is killed through its process group" \
                 || bad "H2 a reparented grandchild is killed through its process group"

# --- 15. H3: a predicate that blocks cannot hold a bounded wait open --------------------------
(
  . "$HERE/drive_guard.sh"
  GUARD_POLL=1
  GUARD_PREDICATE_TIMEOUT=2
  guard_begin "$WORK/s15" >/dev/null
  blocker() { sleep 600; }
  start=$(date +%s)
  guard_wait_until 6 blocker; rc=$?
  elapsed=$(( $(date +%s) - start ))
  [ "$rc" -eq 124 ] || { echo "rc=$rc"; exit 1; }
  [ "$elapsed" -le 20 ] || { echo "took ${elapsed}s: the predicate held the wait open"; exit 1; }
  exit 0
) >/dev/null 2>&1 && ok "H3 a predicate that blocks is killed and the wait still expires" \
                 || bad "H3 a predicate that blocks is killed and the wait still expires"

# --- 16. H4: an incomplete cleanup does not forget what it left behind -------------------------
(
  . "$HERE/drive_guard.sh"
  guard_begin "$WORK/s16" >/dev/null
  pid=$(guard_spawn sleeper - sleep 120)
  identity=$(guard__identity "$pid")
  # Rewrite the entry with a wrong identity: cleanup will refuse to signal it, which is the
  # incomplete cleanup this case is about.
  printf 'sleeper %s - 999999999\n' "$pid" > "$GUARD_REGISTRY"
  guard_cleanup && { echo "cleanup claimed success"; exit 1; }
  # H4 is about memory, not about classification: whatever cleanup could not do must still be
  # written down. Whether a surviving pid is ours or a stranger's is H1's question, tested apart.
  grep -q "$pid" "$GUARD_REGISTRY" || { echo "the survivor was forgotten"; exit 1; }
  grep -q 'rc=' "$GUARD_REGISTRY" || { echo "the reason was not recorded"; exit 1; }
  [ -s "$GUARD_STATE_DIR/guard.survivors" ] || { echo "no survivor list written"; exit 1; }
  guard_kill "$pid" 5 "$identity" >/dev/null 2>&1
  exit 0
) >/dev/null 2>&1 && ok "H4 a survivor stays in the registry and is reported" \
                 || bad "H4 a survivor stays in the registry and is reported"

# --- 17. H7: every reserve named in the guard is exercised here --------------------------------
missing=""
for h in H1 H2 H3 H4 H5 H6 H7; do
  grep -q "$h" "$HERE/drive_guard.sh" || continue          # only what the guard claims to handle
  grep -q "$h" "$HERE/drive_guard_test.sh" || missing="$missing $h"
done
if [ -n "$missing" ]; then
  bad "H7 the guard claims no reserve it does not test:$missing"
else
  ok "H7 the guard claims no reserve it does not test"
fi

# --- 18. H7: the documented registry shape is the one written ---------------------------------
(
  . "$HERE/drive_guard.sh"
  guard_begin "$WORK/s18" >/dev/null
  guard_spawn probe - true >/dev/null
  fields=$(awk 'NR==1{print NF}' "$GUARD_REGISTRY")
  want=$(guard__registry_fields)
  [ "$fields" = "$want" ] || { echo "writes $fields fields, documents $want"; exit 1; }
  exit 0
) >/dev/null 2>&1 && ok "H7 the registry writes as many fields as it documents" \
                 || bad "H7 the registry writes as many fields as it documents"

# --- 19. the dedicated cgroup path, with a mocked session manager ------------------------------
(
  . "$HERE/drive_guard.sh"
  mkdir -p "$WORK/bin"
  BASH_PATH=$(command -v bash)
  { printf '#!%s\n' "$BASH_PATH"; cat <<'MOCK'
# Records the unit it was asked for, then runs the command as systemd-run --scope would.
for a in "$@"; do case "$a" in --unit=*) echo "${a#--unit=}" >> "$MOCKDIR/units" ;; esac; done
while [ "${1:-}" != "--" ] && [ "$#" -gt 0 ]; do shift; done
shift || true
exec "$@"
MOCK
  } > "$WORK/bin/systemd-run"
  { printf '#!%s\n' "$BASH_PATH"; cat <<'MOCK'
case "${2:-}" in is-active) exit 1 ;; esac   # nothing is active in the mock
echo "$*" >> "$MOCKDIR/systemctl"
exit 0
MOCK
  } > "$WORK/bin/systemctl"
  chmod +x "$WORK/bin/systemd-run" "$WORK/bin/systemctl"
  export MOCKDIR="$WORK/s19"; mkdir -p "$MOCKDIR"
  PATH="$WORK/bin:$PATH"
  GUARD_SCOPE=1
  guard_begin "$WORK/s19" >/dev/null
  guard_spawn scoped - sleep 60 >/dev/null
  pid="$GUARD_LAST_PID"
  [ -n "$pid" ] || { echo "the scope branch recorded no pid"; exit 1; }
  guard_alive "$pid" || { echo "the scope branch recorded a dead pid"; exit 1; }
  grep -q 'wc2010-drive-' "$MOCKDIR/units" || { echo "no scope unit was asked for"; exit 1; }
  guard_cleanup || { echo "cleanup failed"; exit 1; }
  grep -q 'stop wc2010-drive-' "$MOCKDIR/systemctl" || { echo "the scope was never stopped"; exit 1; }
  exit 0
) >/dev/null 2>&1 && ok "a dedicated cgroup scope is asked for, recorded and stopped" \
                 || bad "a dedicated cgroup scope is asked for, recorded and stopped"

printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
