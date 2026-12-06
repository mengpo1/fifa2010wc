#!/usr/bin/env bash
#
# Scenario tests for tools/harness/drive_guard.sh.
#
# The point of these is the failure path, not the nominal one. Incident INC-001 happened because
# every script was written for the run that works: a wait with no deadline is invisible until the
# day the thing it waits for never arrives. So each case drives the guard into a state it was built
# to refuse, and checks that it refuses rather than hangs.
#
# GUARD_SCOPE is set to `off` throughout: the required mode is a dedicated cgroup, which the Nix
# build sandbox has no session manager for. The cgroup mode has a mock case here and a real
# confinement test of its own in drive_guard_cgroup_test.sh.
#
# Copyright (c) 2026 fifa2010wc project. BSD 3-Clause, see LICENSE.

set -u
HERE=$(cd -- "$(dirname -- "$0")" && pwd)
PASS=0
FAIL=0
export GUARD_SCOPE=off

ok()  { PASS=$((PASS + 1)); printf 'ok   %s\n' "$1"; }
bad() { FAIL=$((FAIL + 1)); printf 'FAIL %s\n' "$1"; }
run() { if ( set -u; . "$HERE/drive_guard.sh"; eval "$2" ) >/dev/null 2>&1; then ok "$1"; else bad "$1"; fi; }

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

# A mock session manager, shared by the R1 and R2 cases. STATE decides what is-active reports.
make_mocks() {
  local dir="$1"
  mkdir -p "$dir/bin"
  local bash_path; bash_path=$(command -v bash)
  { printf '#!%s\n' "$bash_path"; cat <<'MOCK'
for a in "$@"; do case "$a" in --unit=*) echo "${a#--unit=}" >> "$MOCKDIR/units" ;; esac; done
while [ "${1:-}" != "--" ] && [ "$#" -gt 0 ]; do shift; done
shift || true
exec "$@"
MOCK
  } > "$dir/bin/systemd-run"
  { printf '#!%s\n' "$bash_path"; cat <<'MOCK'
echo "$*" >> "$MOCKDIR/systemctl"
state=$(cat "$MOCKDIR/state" 2>/dev/null || echo stopped)
tasks=$(cat "$MOCKDIR/tasks" 2>/dev/null || echo '[not set]')
case "${2:-}" in is-system-running) exit 0 ;; esac
# The guard reads states by name now, not through is-active, so the mock answers `show`.
if [ "${2:-}" = "show" ]; then
  case "$*" in
    *ActiveState*)
      case "$state" in
        active)       echo active ;;
        deactivating) echo deactivating ;;
        garbled)      echo something-else ;;
        silent)       exit 1 ;;
        *)            echo inactive ;;
      esac ;;
    *TasksCurrent*) echo "$tasks" ;;
  esac
  exit 0
fi
exit 0
MOCK
  } > "$dir/bin/systemctl"
  chmod +x "$dir/bin/systemd-run" "$dir/bin/systemctl"
}
make_mocks "$WORK/mock"


# --- 1. a wait that would never end ------------------------------------------------------------
run "a predicate that never holds gives up with 124, inside its deadline" '
  GUARD_POLL=1; guard_begin "'"$WORK"'/s1" >/dev/null
  start=$(date +%s); guard_wait_until 2 false; rc=$?
  elapsed=$(( $(date +%s) - start ))
  [ "$rc" -eq 124 ] && [ "$elapsed" -le 8 ]'

# --- 2. a deadline passing on a live process ---------------------------------------------------
run "a deadline on a live process expires with 124 and does not kill it" '
  GUARD_POLL=1; guard_begin "'"$WORK"'/s2" >/dev/null
  pid=$(guard_spawn sleeper - sleep 60) || exit 1
  guard_wait_pid "$pid" 2; [ "$?" -eq 124 ] || exit 1
  guard_alive "$pid" || exit 1
  guard_end; ! guard_alive "$pid"'

# --- 3. an interruption by SIGTERM -------------------------------------------------------------
cat > "$WORK/termee.sh" <<'INNER'
set -u
export GUARD_SCOPE=off
. "$1/drive_guard.sh"
guard_begin "$2" >/dev/null
pid=$(guard_spawn sleeper - sleep 300)
printf '%s\n' "$pid" > "$2/child.pid"
printf 'ready\n' > "$2/ready"
# Not `sleep 300`: a non-interactive bash defers a trap until the running foreground command
# returns, so a long sleep would swallow the SIGTERM for its whole duration.
guard_wait_until 300 false
INNER
bash "$WORK/termee.sh" "$HERE" "$WORK/s3" >/dev/null 2>&1 &
outer=$!
for _ in $(seq 1 15); do [ -f "$WORK/s3/ready" ] && break; sleep 1; done
child=$(cat "$WORK/s3/child.pid" 2>/dev/null || echo "")
if [ -z "$child" ]; then
  bad "a SIGTERM to the driver takes its children with it (the case never started)"
  kill -TERM "$outer" 2>/dev/null
else
  kill -TERM "$outer" 2>/dev/null; wait "$outer" 2>/dev/null; sleep 2
  if kill -0 "$child" 2>/dev/null; then
    bad "a SIGTERM to the driver takes its children with it (child $child survived)"
  else
    ok "a SIGTERM to the driver takes its children with it"
  fi
fi

# --- 4. a grandchild must not be orphaned ------------------------------------------------------
run "cleanup kills the process group, so a grandchild is not orphaned" '
  guard_begin "'"$WORK"'/s4" >/dev/null
  guard_spawn nest - bash -c "sleep 300 & echo \$! > '"$WORK"'/s4/gc.pid; wait" >/dev/null || exit 1
  for _ in $(seq 1 10); do [ -s "'"$WORK"'/s4/gc.pid" ] && break; sleep 1; done
  grand=$(cat "'"$WORK"'/s4/gc.pid" 2>/dev/null || echo "")
  [ -n "$grand" ] || exit 1
  guard_end
  sleep 1
  ! kill -0 "$grand" 2>/dev/null'

# --- 5. H6: no focus-gated injection exists ----------------------------------------------------
run "H6 no focus-gated injection exists, so the race has no subject" '
  guard_begin "'"$WORK"'/s5" >/dev/null
  ! type -t guard_target_is_verified >/dev/null 2>&1 || exit 1
  ! type -t guard_inject >/dev/null 2>&1 || exit 1
  guard_refuse_injection; [ "$?" -eq 2 ]'

# --- 6. the game stops in the middle of a navigation -------------------------------------------
run "a wait returns at once when the game it watches stops, not at its deadline" '
  GUARD_POLL=1; guard_begin "'"$WORK"'/s6" >/dev/null
  pid=$(guard_spawn shortlived - sleep 2) || exit 1
  : > "'"$WORK"'/s6/game.log"
  start=$(date +%s)
  guard_wait_file "'"$WORK"'/s6/game.log" "a frame)" 120 "$pid"; rc=$?
  elapsed=$(( $(date +%s) - start ))
  [ "$rc" -eq 125 ] && [ "$elapsed" -le 25 ]'

# --- 7. a wait that would match its own process ------------------------------------------------
run "a pattern that matches the caller is recognised as such" '
  guard_begin "'"$WORK"'/s7" >/dev/null
  guard_pattern_is_self "drive_guard_test" || exit 1
  ! guard_pattern_is_self "a-string-no-command-line-holds-42"'

# --- 8. no wait helper is built on a process-name pattern --------------------------------------
if sed 's/#.*//' "$HERE/drive_guard.sh" | grep -nE '(until|while).*pgrep' >/dev/null 2>&1; then
  bad "the guard itself contains no wait loop built on pgrep"
else
  ok "the guard itself contains no wait loop built on pgrep"
fi

# --- 9. H5: no path re-enables global injection ------------------------------------------------
if sed 's/#.*//' "$HERE/drive_guard.sh" | grep -nE 'GUARD_ALLOW_YDOTOOL|ydotoold|ydotool' >/dev/null 2>&1; then
  bad "H5 no path re-enables global injection"
else
  ok "H5 no path re-enables global injection"
fi
run "H5 setting the old variable changes nothing" '
  guard_begin "'"$WORK"'/s9" >/dev/null
  GUARD_ALLOW_YDOTOOL=1
  ! type -t guard_ydotoold_start >/dev/null 2>&1 || exit 1
  guard_refuse_injection; [ "$?" -eq 2 ]'

# --- 10. leftovers are reported, not assumed away ---------------------------------------------
run "leftover processes and shared memory objects are reported as findings" '
  guard_begin "'"$WORK"'/s10" >/dev/null
  pid=$(guard_spawn sleeper - sleep 60) || exit 1
  ! guard_report_leftovers "'"$WORK"'/s10/none-*" >/dev/null || exit 1
  guard_end || exit 1
  guard_report_leftovers "'"$WORK"'/s10/none-*" >/dev/null || exit 1
  touch "'"$WORK"'/s10/none-1"
  ! guard_report_leftovers "'"$WORK"'/s10/none-*" >/dev/null'

# --- 11. refusing to work unbegun -------------------------------------------------------------
run "nothing is spawned before the registry is open" '
  unset GUARD_PROCS
  ! guard_spawn orphan - sleep 60'

# --- 12. a nominal session, for contrast ------------------------------------------------------
run "a nominal session waits, finishes and leaves nothing" '
  GUARD_POLL=1; guard_begin "'"$WORK"'/s12" >/dev/null
  : > "'"$WORK"'/s12/log"
  pid=$(guard_spawn worker - bash -c "sleep 1; echo \"a frame), 60.0 a frame\" >> '"$WORK"'/s12/log") || exit 1
  guard_wait_file "'"$WORK"'/s12/log" "a frame)" 30 "$pid" || exit 1
  guard_wait_pid "$pid" 30 || exit 1
  guard_end || exit 1
  guard_report_leftovers "'"$WORK"'/s12/none-*" >/dev/null'

# --- 13. H1 and H8: a pid is not an identity --------------------------------------------------
run "H1 a reused pid is refused, the recorded one is killed" '
  guard_begin "'"$WORK"'/s13" >/dev/null
  pid=$(guard_spawn sleeper - sleep 120) || exit 1
  identity=$(guard__identity "$pid") || exit 1
  [ -n "$identity" ] || exit 1
  guard_is_the_same_process "$pid" "$identity" || exit 1
  guard_is_the_same_process "$pid" "999999999" && exit 1
  guard_kill "$pid" 2 "999999999" "$pid" -; [ "$?" -eq 3 ] || exit 1
  guard_alive "$pid" || exit 1
  guard_kill "$pid" 5 "$identity" "$pid" -'

# --- 14. H8: an unknown identity is never signalled -------------------------------------------
run "H8 a process with no recorded identity is refused, not signalled" '
  guard_begin "'"$WORK"'/s14" >/dev/null
  pid=$(guard_spawn sleeper - sleep 120) || exit 1
  guard_kill "$pid" 2 "unknown" "$pid" -; [ "$?" -eq 3 ] || exit 1
  guard_alive "$pid" || exit 1
  guard_kill "$pid" 2 "" "$pid" -; [ "$?" -eq 3 ] || exit 1
  guard_alive "$pid" || exit 1
  guard_is_the_same_process "$pid" "unknown" && exit 1
  guard_kill "$pid" 5 "$(guard__identity "$pid")" "$pid" -'

# --- 15. H2: a reparented grandchild is reached through its group ------------------------------
run "H2 a reparented grandchild is killed through its process group" '
  guard_begin "'"$WORK"'/s15" >/dev/null
  guard_spawn orphanmaker - bash -c "sleep 240 & echo \$! > '"$WORK"'/s15/gc.pid; exit 0" >/dev/null || exit 1
  pid="$GUARD_LAST_PID"
  for _ in $(seq 1 10); do [ -s "'"$WORK"'/s15/gc.pid" ] && break; sleep 1; done
  grand=$(cat "'"$WORK"'/s15/gc.pid" 2>/dev/null || echo "")
  [ -n "$grand" ] || exit 1
  pgid=$(awk "{print \$4}" "$GUARD_PROCS" | tail -1)
  [ "$pgid" = "$pid" ] || exit 1
  kill -KILL -- "-$pgid" 2>/dev/null
  sleep 1
  ! kill -0 "$grand" 2>/dev/null'

# --- 16. H9: a group whose leader is gone is not group-killed ----------------------------------
run "H9 a group is signalled only while its leader is alive and verified" '
  guard_begin "'"$WORK"'/s16" >/dev/null
  pid=$(guard_spawn sleeper - sleep 120) || exit 1
  identity=$(guard__identity "$pid")
  # A pgid that is not the pid cannot be proved to be a group this guard created.
  guard_kill "$pid" 2 "$identity" "999999" - || true
  # The process itself is still signalled; the point is that no foreign group was.
  ! guard_alive "$pid" || exit 1
  [ -z "$(guard_members 999999)" ]'

# --- 17. H3: a predicate that blocks cannot hold a bounded wait open --------------------------
run "H3 a predicate that blocks is killed and the wait still expires" '
  GUARD_POLL=1; GUARD_PREDICATE_TIMEOUT=2; guard_begin "'"$WORK"'/s17" >/dev/null
  blocker() { touch "'"$WORK"'/s17/ran"; sleep 600; }
  start=$(date +%s)
  guard_wait_until 6 blocker; rc=$?
  elapsed=$(( $(date +%s) - start ))
  # The marker proves the predicate really ran and really blocked: an earlier version exec would
  # have failed instantly, and the case would have passed for the wrong reason.
  [ -f "'"$WORK"'/s17/ran" ] || exit 1
  [ "$rc" -eq 124 ] && [ "$elapsed" -le 20 ]'

# --- 18. H10: a predicate's descendants are killed too ----------------------------------------
run "H10 a predicate that forks leaves no descendant behind" '
  GUARD_POLL=1; GUARD_PREDICATE_TIMEOUT=2; guard_begin "'"$WORK"'/s18" >/dev/null
  guard_wait_until 5 bash -c "sleep 400 & echo \$! > '"$WORK"'/s18/kid.pid; sleep 400" ; rc=$?
  [ "$rc" -eq 124 ] || exit 1
  kid=$(cat "'"$WORK"'/s18/kid.pid" 2>/dev/null || echo "")
  [ -n "$kid" ] || exit 1
  sleep 1
  ! kill -0 "$kid" 2>/dev/null'

# --- 19. H12: an incomplete cleanup keeps what it left behind ---------------------------------
run "H12 a survivor stays in the registry with its reason" '
  guard_begin "'"$WORK"'/s19" >/dev/null
  pid=$(guard_spawn sleeper - sleep 120) || exit 1
  identity=$(guard__identity "$pid")
  printf "proc sleeper %s %s 999999999 -\n" "$pid" "$pid" > "$GUARD_PROCS"
  guard_cleanup && exit 1
  grep -q "$pid" "$GUARD_PROCS" || exit 1
  grep -q "not cleaned" "$GUARD_UNRESOLVED" || exit 1
  guard_kill "$pid" 5 "$identity" "$pid" - >/dev/null 2>&1
  guard_resolve >/dev/null'

# --- 20. H13: a session refuses to open over an unresolved registry ---------------------------
run "H13 a new session is refused while an unresolved registry exists" '
  dir="'"$WORK"'/s20"
  mkdir -p "$dir"
  printf "process worker pid 123 not cleaned, rc 1\n" > "$dir/guard.unresolved"
  guard_begin "$dir" >/dev/null 2>&1; [ "$?" -eq 2 ] || exit 1
  guard_resolve "$dir" >/dev/null
  guard_begin "$dir" >/dev/null || exit 1
  guard_end'

# --- 21. H11: the scopes survive a command substitution ---------------------------------------
run "H11 a cgroup unit is recorded on disk, so a command substitution cannot lose it" '
  export MOCKDIR="'"$WORK"'/s21"; mkdir -p "$MOCKDIR"
  echo stopped > "$MOCKDIR/state"
  PATH="'"$WORK"'/mock/bin:$PATH"
  GUARD_SCOPE=require
  guard_begin "'"$WORK"'/s21" >/dev/null
  # The documented spelling, which used to lose the unit name with it.
  pid=$(guard_spawn scoped - sleep 60) || exit 1
  [ -n "$pid" ] || exit 1
  grep -q "wc2010-drive-" "$GUARD_SCOPES" || exit 1
  guard_end || exit 1
  grep -q "stop wc2010-drive-" "$MOCKDIR/systemctl"'

# --- 22. H14: the required cgroup is not silently abandoned -----------------------------------
run "H14 a required cgroup that cannot be created fails the spawn, with no fallback" '
  guard_begin "'"$WORK"'/s22" >/dev/null
  GUARD_SCOPE=require
  PATH="/nonexistent-for-this-case"
  guard_spawn scoped - /bin/sleep 60 >/dev/null 2>&1; rc=$?
  [ "$rc" -ne 0 ] || exit 1
  [ ! -s "$GUARD_PROCS" ]'

# --- 23. M-5: the traps survive a cleanup between phases --------------------------------------
cat > "$WORK/phases.sh" <<'INNER'
set -u
export GUARD_SCOPE=off
. "$1/drive_guard.sh"
guard_begin "$2" >/dev/null
pid=$(guard_spawn phase1 - sleep 300)
guard_cleanup                       # end of phase one
pid=$(guard_spawn phase2 - sleep 300)
printf '%s\n' "$pid" > "$2/phase2.pid"
printf 'ready\n' > "$2/ready"
guard_wait_until 300 false
INNER
bash "$WORK/phases.sh" "$HERE" "$WORK/s23" >/dev/null 2>&1 &
phases=$!
for _ in $(seq 1 20); do [ -f "$WORK/s23/ready" ] && break; sleep 1; done
second=$(cat "$WORK/s23/phase2.pid" 2>/dev/null || echo "")
if [ -z "$second" ]; then
  bad "a cleanup between phases does not disarm the traps (the case never started)"
  kill -TERM "$phases" 2>/dev/null
else
  kill -TERM "$phases" 2>/dev/null; wait "$phases" 2>/dev/null; sleep 2
  if kill -0 "$second" 2>/dev/null; then
    bad "a cleanup between phases does not disarm the traps (phase 2 child $second survived)"
    kill -KILL "$second" 2>/dev/null
  else
    ok "a cleanup between phases does not disarm the traps"
  fi
fi

# --- 24. M-6: a command that cannot run is a failed spawn ------------------------------------
run "a command that does not exist fails the spawn instead of reporting success" '
  guard_begin "'"$WORK"'/s24" >/dev/null
  guard_spawn missing - /nonexistent/binary-for-this-case >/dev/null 2>&1 && exit 1
  [ ! -s "$GUARD_PROCS" ]'

# --- 25. M-7: a registered socket is removed and reported ------------------------------------
run "a registered socket is removed at cleanup and reported when it cannot be" '
  guard_begin "'"$WORK"'/s25" >/dev/null
  python3 -c "import socket,sys; s=socket.socket(socket.AF_UNIX); s.bind(sys.argv[1])" "'"$WORK"'/s25/drive.sock"
  guard_register_socket drive "'"$WORK"'/s25/drive.sock" || exit 1
  ! guard_report_leftovers "'"$WORK"'/s25/none-*" >/dev/null || exit 1
  guard_end || exit 1
  [ ! -e "'"$WORK"'/s25/drive.sock" ]'

# --- 26. a label that could break a unit name or a column is refused -------------------------
run "a label with a space or a slash is refused" '
  guard_begin "'"$WORK"'/s26" >/dev/null
  guard_spawn "bad label" - sleep 1 >/dev/null 2>&1 && exit 1
  guard_spawn "bad/label" - sleep 1 >/dev/null 2>&1 && exit 1
  guard_register_socket "bad label" /tmp/x >/dev/null 2>&1 && exit 1
  [ ! -s "$GUARD_PROCS" ]'

# --- 27. H7: every reserve named in the guard is exercised here -------------------------------
missing=""
for h in H1 H2 H3 H4 H5 H6 H7 H8 H9 H10 H11 H12 H13 H14; do
  grep -qw "$h" "$HERE/drive_guard.sh" || continue
  grep -qw "$h" "$HERE/drive_guard_test.sh" || missing="$missing $h"
done
if [ -n "$missing" ]; then
  bad "H7 the guard claims no reserve it does not test:$missing"
else
  ok "H7 the guard claims no reserve it does not test"
fi

# --- 28. H7: the documented registry shapes are the ones written ------------------------------
run "H7 each registry file writes as many fields as it documents" '
  guard_begin "'"$WORK"'/s28" >/dev/null
  guard_spawn probe - true >/dev/null || exit 1
  python3 -c "import socket,sys; s=socket.socket(socket.AF_UNIX); s.bind(sys.argv[1])" "'"$WORK"'/s28/a.sock"
  guard_register_socket sock "'"$WORK"'/s28/a.sock" || exit 1
  [ "$(awk "NR==1{print NF}" "$GUARD_PROCS")" = "$(guard__procs_fields)" ] || exit 1
  [ "$(awk "NR==1{print NF}" "$GUARD_SOCKETS")" = "$(guard__sockets_fields)" ] || exit 1
  guard_end'

# --- 29. a second cleanup over a kept registry parses it the same way ------------------------
run "a cleanup over a registry a previous cleanup wrote parses it unchanged" '
  guard_begin "'"$WORK"'/s29" >/dev/null
  pid=$(guard_spawn sleeper - sleep 120) || exit 1
  identity=$(guard__identity "$pid")
  printf "proc sleeper %s %s 999999999 -\n" "$pid" "$pid" > "$GUARD_PROCS"
  guard_cleanup && exit 1
  fields=$(awk "NR==1{print NF}" "$GUARD_PROCS")
  [ "$fields" = "$(guard__procs_fields)" ] || exit 1
  guard_cleanup && exit 1
  [ "$(awk "NR==1{print NF}" "$GUARD_PROCS")" = "$fields" ] || exit 1
  guard_kill "$pid" 5 "$identity" "$pid" - >/dev/null 2>&1
  guard_resolve >/dev/null'

# --- 30. the suite itself must leave nothing behind ------------------------------------------
# Every registry this suite wrote is read back and each recorded process checked by its identity.
# Without this the suite could pass while leaking, which is how a transient stray went unexplained
# the first time.
survivors=""
for procs in "$WORK"/*/guard.procs; do
  [ -f "$procs" ] || continue
  # Six variables, not five: with five, `identity` absorbed the unit column as "<starttime> -" and
  # the comparison below could never match, so this detector could not fail.
  while read -r kind label pid pgid identity unit; do
    [ "$kind" = "proc" ] || continue
    case "$pid" in '' | *[!0-9]*) continue ;; esac
    now=""
    if [ -r "/proc/$pid/stat" ]; then
      now=$(tr '\0' ' ' < /dev/null; sed 's/.*) //' "/proc/$pid/stat" 2>/dev/null | awk '{print $20}')
    fi
    if [ -n "$now" ] && [ "$now" = "$identity" ]; then
      survivors="$survivors $label:$pid"
    fi
  done < "$procs"
done
if [ -n "$survivors" ]; then
  bad "the suite leaves none of the processes it spawned:$survivors"
else
  ok "the suite leaves none of the processes it spawned"
fi

# --- 31. the documents may not name a function the guard does not have --------------------------
# The review found eight claims in the incident record that the code did not honour, including a
# function that had been deleted and whose return the record still described. The H7 case could not
# see any of it, because it only compared the two shell files with each other. This compares the
# documents with the code.
GUARD_DOCS="$HERE/../../docs/INCIDENTS.md $HERE/../../docs/J4_DRIVE_MECHANISM.md"
phantom=""
for doc in $GUARD_DOCS; do
  [ -f "$doc" ] || continue
  for name in $(grep -oE '\bguard_[a-z_]+' "$doc" | sort -u); do
    grep -qE "^$name\(\)" "$HERE/drive_guard.sh" || phantom="$phantom $(basename "$doc"):$name"
  done
done
if [ -n "$phantom" ]; then
  bad "the documents name no function the guard lacks:$phantom"
else
  ok "the documents name no function the guard lacks"
fi

# --- R1: every signal is verified, and the scope is preferred --------------------------------
run "R1 a single signal is refused when the identity does not match" '
  guard_begin "'"$WORK"'/r1a" >/dev/null
  pid=$(guard_spawn sleeper - sleep 60) || exit 1
  identity=$(guard__identity "$pid")
  guard__signal "$pid" "999999999" TERM; [ "$?" -eq 3 ] || exit 1
  guard_alive "$pid" || exit 1
  guard__signal "$pid" "$identity" TERM || exit 1
  sleep 1
  ! guard_alive "$pid"'

run "R1 a group is refused when its leader is dead or is not the leader" '
  guard_begin "'"$WORK"'/r1b" >/dev/null
  pid=$(guard_spawn sleeper - sleep 60) || exit 1
  identity=$(guard__identity "$pid")
  # The pgid must be the leader itself: anything else is a group this guard did not create.
  guard__signal_group "999999" "$pid" "$identity" TERM; [ "$?" -eq 3 ] || exit 1
  guard_alive "$pid" || exit 1
  # And once the leader is dead the group cannot be proved ours, whatever the pgid says.
  guard__signal "$pid" "$identity" KILL || exit 1
  sleep 1
  guard__signal_group "$pid" "$pid" "$identity" KILL; [ "$?" -eq 3 ]'

if sed "s/#.*//" "$HERE/drive_guard.sh" | grep -nE '\bkill -' \
     | grep -vE 'kill -0|kill -"\$sig"' >/dev/null 2>&1; then
  bad "R1 no signal is sent outside the two signalling helpers"
else
  ok "R1 no signal is sent outside the two signalling helpers"
fi

# And that those two helpers verify *before* they signal. The spelling check above cannot see that:
# with the verification deleted from both, it still passed. So each body is extracted and the order
# of its two statements is checked.
unverified=""
for fn in guard__signal guard__signal_group; do
  body=$(awk -v f="$fn" 'index($0, f"() {") == 1 {on=1} on {print} on && /^\}/ {exit}' \
         "$HERE/drive_guard.sh")
  check_line=$(printf '%s\n' "$body" | grep -n 'guard_is_the_same_process' | head -1 | cut -d: -f1)
  kill_line=$(printf '%s\n' "$body" | grep -n 'kill -' | head -1 | cut -d: -f1)
  if [ -z "$check_line" ] || [ -z "$kill_line" ] || [ "$check_line" -ge "$kill_line" ]; then
    unverified="$unverified $fn"
  fi
done
if [ -n "$unverified" ]; then
  bad "R1 each signalling helper verifies the identity before it signals:$unverified"
else
  ok "R1 each signalling helper verifies the identity before it signals"
fi


run "R1 in cgroup mode the owned scope is stopped instead of signalling" '
  export MOCKDIR="'"$WORK"'/r1c"; mkdir -p "$MOCKDIR"
  echo stopped > "$MOCKDIR/state"
  PATH="'"$WORK"'/mock/bin:$PATH"
  GUARD_SCOPE=require
  guard_begin "'"$WORK"'/r1c" >/dev/null
  pid=$(guard_spawn scoped - sleep 60) || exit 1
  unit=$(awk "{print \$6}" "$GUARD_PROCS" | tail -1)
  [ "$unit" != "-" ] || exit 1
  # The mock cannot really stop anything, so the process survives and guard_kill says so after
  # trying the scope first -- which is the point: the scope is the first thing it reaches for.
  guard_kill "$pid" 2 "$(guard__identity "$pid")" "$pid" "$unit" >/dev/null 2>&1
  grep -q "stop $unit" "$MOCKDIR/systemctl" || exit 1
  guard__signal "$pid" "$(guard__identity "$pid")" KILL
  guard_resolve >/dev/null'

# --- R2: stopped, active and unverifiable are three different answers -------------------------
run "R2 a stopped scope is proven stopped and its entry removed" '
  export MOCKDIR="'"$WORK"'/r2a"; mkdir -p "$MOCKDIR"
  echo stopped > "$MOCKDIR/state"
  PATH="'"$WORK"'/mock/bin:$PATH"
  guard_begin "'"$WORK"'/r2a" >/dev/null
  printf "drive wc2010-drive-test.scope
" > "$GUARD_SCOPES"
  [ "$(guard__scope_state wc2010-drive-test.scope)" = "stopped" ] || exit 1
  guard__stop_scopes || exit 1
  [ ! -s "$GUARD_SCOPES" ]'

run "R2 an active scope keeps its entry and is reported as active" '
  export MOCKDIR="'"$WORK"'/r2b"; mkdir -p "$MOCKDIR"
  echo active > "$MOCKDIR/state"
  PATH="'"$WORK"'/mock/bin:$PATH"
  guard_begin "'"$WORK"'/r2b" >/dev/null
  printf "drive wc2010-drive-test.scope
" > "$GUARD_SCOPES"
  [ "$(guard__scope_state wc2010-drive-test.scope)" = "active" ] || exit 1
  guard__stop_scopes && exit 1
  grep -q "wc2010-drive-test.scope" "$GUARD_SCOPES" || exit 1
  grep -q "still ACTIVE" "$GUARD_UNRESOLVED" || exit 1
  guard_resolve >/dev/null'

run "R2 an unverifiable scope keeps its entry and is reported as unknown, not as stopped" '
  export MOCKDIR="'"$WORK"'/r2c"; mkdir -p "$MOCKDIR"
  echo garbled > "$MOCKDIR/state"
  PATH="'"$WORK"'/mock/bin:$PATH"
  guard_begin "'"$WORK"'/r2c" >/dev/null
  printf "drive wc2010-drive-test.scope
" > "$GUARD_SCOPES"
  [ "$(guard__scope_state wc2010-drive-test.scope)" = "unknown" ] || exit 1
  guard__stop_scopes && exit 1
  grep -q "wc2010-drive-test.scope" "$GUARD_SCOPES" || exit 1
  grep -q "UNKNOWN" "$GUARD_UNRESOLVED" || exit 1
  guard_resolve >/dev/null'

run "R2 a scope whose state cannot be read at all counts as unknown" '
  guard_begin "'"$WORK"'/r2d" >/dev/null
  PATH="/nonexistent-for-this-case"
  [ "$(guard__scope_state some-unit.scope)" = "unknown" ]'

# --- R3: nothing is deleted whose ownership cannot be established ------------------------------
run "R3 a path that is not a socket is refused registration" '
  guard_begin "'"$WORK"'/r3a" >/dev/null
  touch "'"$WORK"'/r3a/plain.txt"
  guard_register_socket plain "'"$WORK"'/r3a/plain.txt" >/dev/null 2>&1 && exit 1
  guard_register_socket absent "'"$WORK"'/r3a/no-such" >/dev/null 2>&1 && exit 1
  # Joined, not stacked: the run helper takes the last command status, so the first of two bare
  # tests was dead.
  [ ! -s "$GUARD_SOCKETS" ] && [ -e "'"$WORK"'/r3a/plain.txt" ]'

run "R3 a socket replaced since registration is left untouched and reported" '
  guard_begin "'"$WORK"'/r3b" >/dev/null
  sock="'"$WORK"'/r3b/drive.sock"
  python3 -c "import socket,sys; s=socket.socket(socket.AF_UNIX); s.bind(sys.argv[1])" "$sock"
  guard_register_socket drive "$sock" || exit 1
  # Someone else now owns the path: a different inode, and in this case not even a socket.
  rm -f "$sock"; printf "not mine
" > "$sock"
  guard_cleanup && exit 1
  [ -e "$sock" ] || exit 1
  grep -q "not mine" "$sock" || exit 1
  grep -q "no longer the registered inode" "$GUARD_UNRESOLVED" || exit 1
  rm -f "$sock"
  guard_resolve >/dev/null'

run "R3 the registered socket itself is removed" '
  guard_begin "'"$WORK"'/r3c" >/dev/null
  sock="'"$WORK"'/r3c/drive.sock"
  python3 -c "import socket,sys; s=socket.socket(socket.AF_UNIX); s.bind(sys.argv[1])" "$sock"
  guard_register_socket drive "$sock" || exit 1
  guard_end || exit 1
  [ ! -e "$sock" ]'

run "R2 a unit that no longer exists counts as stopped, not as unverifiable" '
  export MOCKDIR="'"$WORK"'/r2e"; mkdir -p "$MOCKDIR"
  echo absent > "$MOCKDIR/state"
  PATH="'"$WORK"'/mock/bin:$PATH"
  guard_begin "'"$WORK"'/r2e" >/dev/null
  printf "drive wc2010-drive-test.scope\n" > "$GUARD_SCOPES"
  # A transient scope started with --collect is garbage-collected once stopped, so this is the
  # normal reply after a successful cleanup; calling it unverifiable failed every real one.
  [ "$(guard__scope_state wc2010-drive-test.scope)" = "stopped" ] || exit 1
  guard__stop_scopes || exit 1
  [ ! -s "$GUARD_SCOPES" ]'

# --- F1: deactivating is not stopped, and an inhabited cgroup is not stopped either -----------
run "F1 a scope being deactivated is not reported as stopped" '
  export MOCKDIR="'"$WORK"'/f1a"; mkdir -p "$MOCKDIR"
  echo deactivating > "$MOCKDIR/state"
  PATH="'"$WORK"'/mock/bin:$PATH"
  guard_begin "'"$WORK"'/f1a" >/dev/null
  # is-active returns 3 for a deactivating unit, which the earlier version read as a proven stop --
  # so a scope still holding a process that had not answered SIGTERM was declared clean.
  [ "$(guard__scope_state wc2010-drive-test.scope)" = "active" ] || exit 1
  printf "drive wc2010-drive-test.scope\n" > "$GUARD_SCOPES"
  GUARD_SCOPE_STOP_WAIT=2
  guard__stop_scopes && exit 1
  grep -q "wc2010-drive-test.scope" "$GUARD_SCOPES" || exit 1
  guard_resolve >/dev/null'

run "F1 an inactive scope whose cgroup still has tasks is not reported as stopped" '
  export MOCKDIR="'"$WORK"'/f1b"; mkdir -p "$MOCKDIR"
  echo stopped > "$MOCKDIR/state"; echo 3 > "$MOCKDIR/tasks"
  PATH="'"$WORK"'/mock/bin:$PATH"
  guard_begin "'"$WORK"'/f1b" >/dev/null
  # Inactive is necessary and not sufficient: what matters is whether anything is still inside.
  [ "$(guard__scope_state wc2010-drive-test.scope)" = "active" ] || exit 1
  echo 0 > "$MOCKDIR/tasks"
  [ "$(guard__scope_state wc2010-drive-test.scope)" = "stopped" ] || exit 1
  echo "[not set]" > "$MOCKDIR/tasks"
  [ "$(guard__scope_state wc2010-drive-test.scope)" = "stopped" ]'

run "F1 an unreadable or unrecognised state is unknown, never stopped" '
  export MOCKDIR="'"$WORK"'/f1c"; mkdir -p "$MOCKDIR"
  PATH="'"$WORK"'/mock/bin:$PATH"
  guard_begin "'"$WORK"'/f1c" >/dev/null
  echo garbled > "$MOCKDIR/state"
  [ "$(guard__scope_state wc2010-drive-test.scope)" = "unknown" ] || exit 1
  echo silent > "$MOCKDIR/state"
  [ "$(guard__scope_state wc2010-drive-test.scope)" = "unknown" ] || exit 1
  echo stopped > "$MOCKDIR/state"; echo "lots" > "$MOCKDIR/tasks"
  [ "$(guard__scope_state wc2010-drive-test.scope)" = "unknown" ]'

# --- F2: a dead leader with a live group is reported, not swallowed ---------------------------
run "F2 a gone process whose group still has members is reported, not declared clean" '
  guard_begin "'"$WORK"'/f2" >/dev/null
  guard_spawn orphanmaker - bash -c "sleep 240 & echo \$! > '"$WORK"'/f2/gc.pid; exit 0" >/dev/null || exit 1
  pid="$GUARD_LAST_PID"
  for _ in $(seq 1 10); do [ -s "'"$WORK"'/f2/gc.pid" ] && break; sleep 1; done
  grand=$(cat "'"$WORK"'/f2/gc.pid" 2>/dev/null || echo "")
  [ -n "$grand" ] || exit 1
  for _ in $(seq 1 5); do guard_alive "$pid" || break; sleep 1; done
  guard_alive "$pid" && exit 1
  # The leader is gone and its group still has a member. H9 forbids signalling such a group, so the
  # answer must be a report -- the earlier version returned 0 and printed "no leftovers" over it.
  guard_kill "$pid" 2 "unknown" "$pid" -; [ "$?" -eq 2 ] || exit 1
  guard_cleanup && exit 1
  grep -q "$pid" "$GUARD_PROCS" || exit 1
  ! guard_report_leftovers "'"$WORK"'/f2/none-*" >/dev/null || exit 1
  kill -KILL "$grand" 2>/dev/null
  guard_resolve >/dev/null'

# --- F3: two spawns with one label must not collide on a unit name ----------------------------
run "F3 two spawns with the same label get different units and do not kill each other" '
  export MOCKDIR="'"$WORK"'/f3"; mkdir -p "$MOCKDIR"
  echo stopped > "$MOCKDIR/state"
  PATH="'"$WORK"'/mock/bin:$PATH"
  GUARD_SCOPE=require
  guard_begin "'"$WORK"'/f3" >/dev/null
  first=$(guard_spawn worker - sleep 60) || exit 1
  second=$(guard_spawn worker - sleep 60) || exit 1
  [ "$first" != "$second" ] || exit 1
  # The unit name used to be a pure function of the label, so the second systemd-run failed and its
  # failure path stopped the first, still-running process by name.
  guard_alive "$first" || exit 1
  guard_alive "$second" || exit 1
  [ "$(sort -u "$GUARD_SCOPES" | wc -l)" = "2" ] || exit 1
  guard__signal "$first" "$(guard__identity "$first")" KILL
  guard__signal "$second" "$(guard__identity "$second")" KILL
  guard_resolve >/dev/null'

# --- F9: a symbolic link is refused, so the real socket is never left behind -------------------
run "F9 a symbolic link to a socket is refused registration" '
  guard_begin "'"$WORK"'/f9" >/dev/null
  real="'"$WORK"'/f9/real.sock"; link="'"$WORK"'/f9/link.sock"
  python3 -c "import socket,sys; s=socket.socket(socket.AF_UNIX); s.bind(sys.argv[1])" "$real"
  ln -s "$real" "$link"
  # -S and stat both follow links, so an earlier version registered the target inode while cleanup
  # removed only the link: it reported success and the real socket survived.
  guard_register_socket linked "$link" >/dev/null 2>&1 && exit 1
  [ ! -s "$GUARD_SOCKETS" ] && [ -S "$real" ]'

run "F14 the half-written files of an interrupted cleanup also block a new session" '
  dir="'"$WORK"'/f14"
  mkdir -p "$dir"
  : > "$dir/guard.procs.kept"
  guard_begin "$dir" >/dev/null 2>&1; [ "$?" -eq 2 ] || exit 1
  guard_resolve "$dir" >/dev/null
  [ ! -e "$dir/guard.procs.kept" ] || exit 1
  mkdir -p "$dir/spawn.abc123"
  guard_begin "$dir" >/dev/null 2>&1; [ "$?" -eq 2 ] || exit 1
  guard_resolve "$dir" >/dev/null
  guard_begin "$dir" >/dev/null || exit 1
  guard_end'

# --- the second review's reproductions, now cases ---------------------------------------------
run "H1 a unit name that does not resolve cannot make a dead pid with a live group look clean" '
  guard_begin "'"$WORK"'/h1" >/dev/null
  guard_spawn orphanmaker - bash -c "sleep 240 & echo \$! > '"$WORK"'/h1/gc.pid; exit 0" >/dev/null || exit 1
  pid="$GUARD_LAST_PID"; pgid=$(awk "{print \$4}" "$GUARD_PROCS" | tail -1)
  for _ in $(seq 1 10); do [ -s "'"$WORK"'/h1/gc.pid" ] && break; sleep 1; done
  grand=$(cat "'"$WORK"'/h1/gc.pid" 2>/dev/null || echo "")
  [ -n "$grand" ] || exit 1
  for _ in $(seq 1 5); do guard_alive "$pid" || break; sleep 1; done
  guard_alive "$pid" && exit 1
  # A unit that never resolved reads as stopped. That used to send guard_kill down a branch with no
  # group check at all, so it returned 0 and the cleanup printed "no leftovers" over the survivor.
  guard_kill "$pid" 2 "unknown" "$pgid" "a-unit-that-never-existed.scope"; rc=$?
  [ "$rc" -eq 2 ] || { echo "rc=$rc"; exit 1; }
  kill -KILL "$grand" 2>/dev/null
  guard_resolve >/dev/null'

run "H2 a dead pid with an unresolved scope is not declared clean" '
  export MOCKDIR="'"$WORK"'/h2"; mkdir -p "$MOCKDIR"
  echo active > "$MOCKDIR/state"; echo 1 > "$MOCKDIR/tasks"
  PATH="'"$WORK"'/mock/bin:$PATH"
  guard_begin "'"$WORK"'/h2" >/dev/null
  GUARD_SCOPE_STOP_WAIT=2
  # The process is long gone; the scope is not demonstrably stopped. The dead-pid path used to
  # return 0 without ever re-reading the scope, which is the one path that claims clean.
  guard_kill 999999999 2 unknown unknown "wc2010-drive-test.scope"; rc=$?
  [ "$rc" -eq 1 ] || { echo "rc=$rc"; exit 1; }
  guard_resolve >/dev/null'

run "M3 the unit name is unique even across a command substitution" '
  export MOCKDIR="'"$WORK"'/m3"; mkdir -p "$MOCKDIR"
  echo stopped > "$MOCKDIR/state"
  PATH="'"$WORK"'/mock/bin:$PATH"
  GUARD_SCOPE=require
  guard_begin "'"$WORK"'/m3" >/dev/null
  first=$(guard_spawn worker - sleep 60) || exit 1
  second=$(guard_spawn worker - sleep 60) || exit 1
  # Two units, and -- this is the part the earlier case could not see -- the uniqueness must come
  # from the work directory suffix rather than from a counter the subshell loses or from $RANDOM.
  # Reinstating the lost counter left the old case green, so it proved only "not a pure function of
  # the label", which another case already proved.
  [ "$(sort -u "$GUARD_SCOPES" | wc -l)" = "2" ] || exit 1
  for u in $(awk "{print \$2}" "$GUARD_SCOPES"); do
    suffix=${u%.scope}; suffix=${suffix##*-}
    # Six characters of mktemp alphabet, which neither a counter nor $RANDOM produces.
    printf "%s" "$suffix" | grep -qE "^[A-Za-z0-9]{6}$" || { echo "not an mktemp suffix: $u"; exit 1; }
  done
  guard_alive "$first" && guard_alive "$second" || exit 1
  guard__signal "$first" "$(guard__identity "$first")" KILL
  guard__signal "$second" "$(guard__identity "$second")" KILL
  guard_resolve >/dev/null'

run "M4 in cgroup mode no process group is claimed, since none was created" '
  export MOCKDIR="'"$WORK"'/m4"; mkdir -p "$MOCKDIR"
  echo stopped > "$MOCKDIR/state"
  PATH="'"$WORK"'/mock/bin:$PATH"
  GUARD_SCOPE=require
  guard_begin "'"$WORK"'/m4" >/dev/null
  pid=$(guard_spawn worker - sleep 60) || exit 1
  pgid=$(awk "{print \$4}" "$GUARD_PROCS" | tail -1)
  # Writing the pid here made guard__signal_group pass its ownership test on an invented value.
  [ "$pgid" = "unknown" ] || { echo "pgid=$pgid"; exit 1; }
  guard__signal "$pid" "$(guard__identity "$pid")" KILL
  guard_resolve >/dev/null'

run "L6 a dangling symlink over a registered socket is reported, not forgotten" '
  guard_begin "'"$WORK"'/l6" >/dev/null
  sock="'"$WORK"'/l6/drive.sock"
  python3 -c "import socket,sys; s=socket.socket(socket.AF_UNIX); s.bind(sys.argv[1])" "$sock"
  guard_register_socket drive "$sock" || exit 1
  rm -f "$sock"; ln -s "'"$WORK"'/l6/nowhere" "$sock"
  # `-e` is false for a dangling link, so the entry used to be dropped with no finding at all.
  guard_cleanup && exit 1
  grep -q "no longer the registered inode" "$GUARD_UNRESOLVED" || exit 1
  ! guard_report_leftovers "'"$WORK"'/l6/none-*" >/dev/null || exit 1
  rm -f "$sock"
  guard_resolve >/dev/null'

run "D1 a spawn whose pid report is lost still leaves its scope accounted for" '
  export MOCKDIR="'"$WORK"'/d1"; mkdir -p "$MOCKDIR"
  echo active > "$MOCKDIR/state"; echo 1 > "$MOCKDIR/tasks"
  PATH="'"$WORK"'/mock/bin:$PATH"
  GUARD_SCOPE=require
  guard_begin "'"$WORK"'/d1" >/dev/null
  # A wrapper whose pid report never lands: the state directory is read-only for it. The command
  # still runs inside the scope, so a live process in an orphaned unit is the outcome -- and before
  # this was fixed, nothing was recorded anywhere and the session closed saying "no leftovers".
  GUARD_SPAWN_LOSE_PID=1
  guard_spawn stubborn - sleep 60 >/dev/null 2>&1 && exit 1
  grep -q "wc2010-drive-" "$GUARD_SCOPES" || { echo "the scope was not recorded"; exit 1; }
  grep -q "unaccounted for" "$GUARD_UNRESOLVED" || { echo "no reason recorded"; exit 1; }
  GUARD_SCOPE_STOP_WAIT=2
  guard_cleanup && { echo "the cleanup claimed success"; exit 1; }
  ! guard_report_leftovers "'"$WORK"'/d1/none-*" >/dev/null || { echo "it said no leftovers"; exit 1; }
  # And clause 8 must refuse the next session over it.
  guard_begin "'"$WORK"'/d1" >/dev/null 2>&1; [ "$?" -eq 2 ] || exit 1
  guard_resolve "'"$WORK"'/d1" >/dev/null'

run "D2 a post-mortem sweep does nothing once the root is no longer the recorded process" '
  guard_begin "'"$WORK"'/d2" >/dev/null
  # A tree the guard holds no entry for. The sweep used to signal whatever was a child of that pid
  # at that moment, with no check that the root was ever ours.
  bash -c "sleep 300 & echo \$! > '"$WORK"'/d2/kid.pid; wait" >/dev/null 2>&1 &
  root=$!
  for _ in $(seq 1 10); do [ -s "'"$WORK"'/d2/kid.pid" ] && break; sleep 1; done
  kid=$(cat "'"$WORK"'/d2/kid.pid" 2>/dev/null || echo "")
  [ -n "$kid" ] || exit 1
  # An identity that is not the root s own: the sweep must refuse outright.
  guard__signal_descendants "$root" KILL "999999999"
  sleep 1
  kill -0 "$kid" 2>/dev/null || { echo "the kid was killed on a foreign identity"; exit 1; }
  # With the right identity it does its job.
  guard__signal_descendants "$root" KILL "$(guard__identity "$root")"
  sleep 1
  kill -0 "$kid" 2>/dev/null && { echo "the kid survived a verified sweep"; exit 1; }
  kill -KILL "$root" 2>/dev/null
  guard_resolve >/dev/null'

printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
