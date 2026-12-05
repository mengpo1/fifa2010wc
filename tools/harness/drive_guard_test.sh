#!/usr/bin/env bash
#
# Scenario tests for the reduced harness, tools/harness/drive_guard.sh (D-039).
#
# The architecture changed, so these are not the previous suite with names adjusted. The mechanisms
# the earlier cases exercised -- signals to pids and to groups, descendant walking, socket deletion,
# the fallback to a process group -- no longer exist, so the cases that covered only those are
# archived with the code they covered, in archive/. What survives is every case about a property the
# reduced harness still has to hold, rewritten against its API.
#
# systemd is mocked here so the suite runs anywhere, including the Nix build sandbox. The real
# session manager is exercised by drive_guard_cgroup_test.sh, which cannot be mocked and is run on
# the owner's machine.
#
# Copyright (c) 2026 fifa2010wc project. BSD 3-Clause, see LICENSE.

set -u
HERE=$(cd -- "$(dirname -- "$0")" && pwd)
PASS=0
FAIL=0
# The harness waits up to a hundred seconds for a stop to finish, which is right against a real
# scope whose TimeoutStopSec is ninety. Against a mock that never stops it is a hundred seconds a
# case, so the patience is shortened here -- the cases that care about the waiting itself set their
# own.
export GUARD_STOP_WAIT=3
export GUARD_ASK_TIMEOUT=5

ok()  { PASS=$((PASS + 1)); printf 'ok   %s\n' "$1"; }
bad() { FAIL=$((FAIL + 1)); printf 'FAIL %s\n' "$1"; }
run() { if ( set -u; . "$HERE/drive_guard.sh"; eval "$2" ) >/dev/null 2>&1; then ok "$1"; else bad "$1"; fi; }

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

# A mock session manager. $MOCKDIR/state and $MOCKDIR/tasks decide what it reports; $MOCKDIR/refuse
# makes systemd-run fail, which is the only way to reach the no-scope path without breaking the real
# machine.
make_mocks() {
  local dir="$1" bash_path
  mkdir -p "$dir/bin"
  bash_path=$(command -v bash)
  { printf '#!%s\n' "$bash_path"; cat <<'MOCK'
echo "$*" >> "$MOCKDIR/run"
# The ordering sentinel: a copy of the intents file as it stands at the moment systemd-run runs.
# Moving the intent write after the fork used to pass every case, because every case only looked
# at the file afterwards.
[ -n "${MOCK_INTENTS:-}" ] && [ -f "$MOCK_INTENTS" ] && cp "$MOCK_INTENTS" "$MOCKDIR/intents-at-run"
if [ -e "$MOCKDIR/refuse" ]; then
  # A refused creation means no scope exists, so the state must read inactive from here on.
  echo stopped > "$MOCKDIR/state"
  echo "[not set]" > "$MOCKDIR/tasks"
  exit 1
fi
for a in "$@"; do case "$a" in --unit=*) echo "${a#--unit=}" >> "$MOCKDIR/units" ;; esac; done
for a in "$@"; do case "$a" in --property=RuntimeMaxSec=*) echo "${a#--property=RuntimeMaxSec=}" >> "$MOCKDIR/maxsec"; echo "${a#--property=RuntimeMaxSec=}" > "$MOCKDIR/asked" ;; esac; done
for a in "$@"; do case "$a" in --property=TimeoutStopSec=*) echo "${a#--property=TimeoutStopSec=}" >> "$MOCKDIR/stopsec" ;; esac; done
while [ "${1:-}" != "--" ] && [ "$#" -gt 0 ]; do shift; done
shift || true
exec "$@"
MOCK
  } > "$dir/bin/systemd-run"
  { printf '#!%s\n' "$bash_path"; cat <<'MOCK'
echo "$*" >> "$MOCKDIR/systemctl"
state=$(cat "$MOCKDIR/state" 2>/dev/null || echo active)
tasks=$(cat "$MOCKDIR/tasks" 2>/dev/null || echo 1)
# A degraded manager answers `degraded` and exits 1 while being perfectly able to create scopes.
# The guard must not consult this, which is what the B2 case checks.
case "${2:-}" in
  is-system-running)
    [ -e "$MOCKDIR/no-manager" ] && exit 1
    [ -e "$MOCKDIR/degraded" ] && { echo degraded; exit 1; }
    echo running; exit 0 ;;
esac
if [ "${2:-}" = "show" ]; then
  case "$*" in
    *ActiveState*)
      case "$state" in
        active)       echo active ;;
        deactivating) echo deactivating ;;
        stopped)      echo inactive ;;
        garbled)      echo something-else ;;
        silent)       sleep 30 ;;          # never answers, so the ask must expire
        *)            echo inactive ;;
      esac ;;
    *Version*)
      [ -e "$MOCKDIR/no-manager" ] && exit 1
      echo "260.5" ;;
    *RuntimeMaxUSec*)
      if [ -e "$MOCKDIR/no-deadline" ]; then
        echo infinity
      elif [ -e "$MOCKDIR/wrong-deadline" ]; then
        echo "9s"
      else
        # Humanised exactly as systemd does, read back from the requested seconds.
        asked=$(cat "$MOCKDIR/asked" 2>/dev/null || echo 300)
        if [ "$(( asked % 60 ))" = "0" ]; then echo "$(( asked / 60 ))min"
        elif [ "$asked" -gt 60 ]; then echo "$(( asked / 60 ))min $(( asked % 60 ))s"
        else echo "${asked}s"; fi
      fi ;;
    *TimeoutStopUSec*)
      if [ -e "$MOCKDIR/wrong-stop" ]; then echo "1min 30s"; else echo "20s"; fi ;;
    *KillMode*)
      if [ -e "$MOCKDIR/wrong-killmode" ]; then echo mixed; else echo control-group; fi ;;
    *SendSIGKILL*)
      if [ -e "$MOCKDIR/no-sigkill" ]; then echo no; else echo yes; fi ;;
    *TasksCurrent*)
      case "$state" in
        stopped) echo "${tasks:-[not set]}" ;;
        *)       echo "$tasks" ;;
      esac ;;
  esac
  exit 0
fi
if [ "${2:-}" = "stop" ]; then
  [ -e "$MOCKDIR/stop-works" ] && { echo stopped > "$MOCKDIR/state"; echo "[not set]" > "$MOCKDIR/tasks"; }
  exit 0
fi
exit 0
MOCK
  } > "$dir/bin/systemctl"
  chmod +x "$dir/bin/systemd-run" "$dir/bin/systemctl"
}
make_mocks "$WORK/mock"

mock_session() {   # mock_session <dir> <state> [tasks]
  export MOCKDIR="$1"; mkdir -p "$MOCKDIR"
  printf '%s\n' "${2:-active}" > "$MOCKDIR/state"
  printf '%s\n' "${3:-1}" > "$MOCKDIR/tasks"
  PATH="$WORK/mock/bin:$PATH"
}

# --- 1. the architecture itself: the removed mechanisms must not come back --------------------
missing=""
for pat in 'kill ' 'pgrep' 'setsid'; do
  sed 's/#.*//' "$HERE/drive_guard.sh" | grep -q "$pat" && missing="$missing$pat"
done
if [ -n "$missing" ]; then
  bad "the harness sends no signal and walks no process tree ($missing)"
else
  ok "the harness sends no signal and walks no process tree"
fi

# Every rm must name one of the harness's own registry files, never a path it was given.
if sed 's/#.*//' "$HERE/drive_guard.sh" | grep -E '\brm\b' | grep -vE 'GUARD_UNRESOLVED|GUARD_INTENTS|\$dir/guard\.|\$dir"/guard\.|\$dir"/ask\.|\$out|\$probe' >/dev/null 2>&1; then
  bad "the harness deletes nothing but its own registry"
else
  ok "the harness deletes nothing but its own registry"
fi

# --- 2. the scope cannot be created ------------------------------------------------------------
run "a launch with no usable session manager is refused, with no weaker mode to fall back to" '
  mock_session "'"$WORK"'/s2a" active
  touch "$MOCKDIR/no-manager"
  guard_begin "'"$WORK"'/s2a" >/dev/null
  guard_launch game - 300 sleep 60 >/dev/null 2>&1; [ "$?" -eq 3 ] || exit 1
  # Nothing was attempted, so nothing was recorded.
  [ ! -s "$GUARD_INTENTS" ] && [ ! -s "$GUARD_UNITS" ]'

run "a scope that systemd refuses to create leaves the intention recorded" '
  mock_session "'"$WORK"'/s2b" active
  touch "$MOCKDIR/refuse"
  guard_begin "'"$WORK"'/s2b" >/dev/null
  guard_launch game - 300 sleep 60 >/dev/null 2>&1 && exit 1
  # The intention is on disk and the unit is not: that is the finding a person settles.
  grep -q "wc2010-drive-" "$GUARD_INTENTS" || exit 1
  [ ! -s "$GUARD_UNITS" ] || exit 1
  ! guard_observe >/dev/null || exit 1
  guard_resolve >/dev/null'

run "a scope that never becomes active is recorded as an unresolved intention" '
  mock_session "'"$WORK"'/s2c" stopped "[not set]"
  guard_begin "'"$WORK"'/s2c" >/dev/null
  # systemd-run succeeds but the scope never reports active, which is what the lost pid report of
  # the old architecture became: the harness no longer learns a pid at all.
  guard_launch game - 300 true >/dev/null 2>&1 && exit 1
  grep -q "wc2010-drive-" "$GUARD_INTENTS" || exit 1
  grep -q "never became active" "$GUARD_UNRESOLVED" || exit 1
  guard_resolve >/dev/null'

# --- 3. the intention is on disk before the scope exists ---------------------------------------
run "the intention is written before systemd-run is called" '
  mock_session "'"$WORK"'/s3" active
  guard_begin "'"$WORK"'/s3" >/dev/null
  unit=$(guard_launch game - 300 sleep 60) || exit 1
  # Both files name it, and the intention came first: its line exists even on the paths where the
  # unit line never does, which the two cases above check.
  grep -qxF "game $unit" "$GUARD_INTENTS" || exit 1
  grep -qxF "game $unit" "$GUARD_UNITS" || exit 1
  grep -q "RuntimeMaxSec=300" "$MOCKDIR/run" || exit 1
  touch "$MOCKDIR/stop-works"
  guard_end'

run "the deadline is handed to systemd, not kept by the script" '
  mock_session "'"$WORK"'/s3b" active
  guard_begin "'"$WORK"'/s3b" >/dev/null
  guard_launch game - 42 sleep 60 >/dev/null || exit 1
  # RuntimeMaxSec is what survives this script dying, which is the whole reason it is used.
  [ "$(cat "$MOCKDIR/maxsec")" = "42" ] || exit 1
  touch "$MOCKDIR/stop-works"
  guard_end'

# --- 4. an interruption during the launch -------------------------------------------------------
cat > "$WORK/interrupted.sh" <<'INNER'
set -u
. "$1/drive_guard.sh"
export MOCKDIR="$2"
PATH="$3:$PATH"
guard_begin "$2" >/dev/null
guard_launch game - 300 sleep 300 >/dev/null
printf 'ready\n' > "$2/ready"
# A poll loop, not `sleep 300`: a non-interactive bash defers a trap until the running foreground
# command returns, so the close used to happen five minutes later as an ordinary exit -- the case
# tested no interruption at all, and was five of the suite's six minutes.
for _ in $(seq 1 3000); do sleep 0.1; done
INNER
mock_session "$WORK/s4" active
bash "$WORK/interrupted.sh" "$HERE" "$WORK/s4" "$WORK/mock/bin" >/dev/null 2>&1 &
inner=$!
for _ in $(seq 1 20); do [ -f "$WORK/s4/ready" ] && break; sleep 1; done
if [ ! -f "$WORK/s4/ready" ]; then
  bad "an interruption during a session leaves its scope recorded (the case never started)"
  kill -TERM "$inner" 2>/dev/null
else
  before=$(date +%s)
  kill -TERM "$inner" 2>/dev/null; wait "$inner" 2>/dev/null
  # It must react promptly, which is the half of this case that was missing.
  [ $(( $(date +%s) - before )) -le 30 ] || bad "the interruption took too long to be handled"
  # The scope was active and the mock cannot stop it, so the entry must survive the interruption.
  if grep -q 'wc2010-drive-' "$WORK/s4/guard.units" 2>/dev/null &&
     grep -q 'ACTIVE' "$WORK/s4/guard.unresolved" 2>/dev/null; then
    ok "an interruption during a session leaves its scope recorded and reported"
  else
    bad "an interruption during a session leaves its scope recorded and reported"
  fi
fi

# --- 5. the state cannot be established --------------------------------------------------------
run "an unrecognised state is unknown, and unknown is never stopped" '
  mock_session "'"$WORK"'/s5a" garbled
  guard_begin "'"$WORK"'/s5a" >/dev/null
  [ "$(guard_scope_state some.scope)" = "unknown" ] || exit 1
  printf "game some.scope\n" > "$GUARD_UNITS"
  guard_close && exit 1
  grep -q "UNKNOWN" "$GUARD_UNRESOLVED" || exit 1
  grep -q "some.scope" "$GUARD_UNITS" || exit 1
  guard_resolve >/dev/null'

run "a manager that never answers makes the state unknown, bounded" '
  mock_session "'"$WORK"'/s5b" silent
  GUARD_ASK_TIMEOUT=2
  guard_begin "'"$WORK"'/s5b" >/dev/null
  start=$(date +%s)
  [ "$(guard_scope_state some.scope)" = "unknown" ] || exit 1
  [ $(( $(date +%s) - start )) -le 8 ] || exit 1'

run "a deactivating scope is active, not stopped" '
  mock_session "'"$WORK"'/s5c" deactivating
  guard_begin "'"$WORK"'/s5c" >/dev/null
  [ "$(guard_scope_state some.scope)" = "active" ]'

run "an inactive scope whose cgroup still holds tasks is active, not stopped" '
  mock_session "'"$WORK"'/s5d" stopped 3
  guard_begin "'"$WORK"'/s5d" >/dev/null
  [ "$(guard_scope_state some.scope)" = "active" ] || exit 1
  printf "[not set]\n" > "$MOCKDIR/tasks"
  [ "$(guard_scope_state some.scope)" = "stopped" ]'

# --- 6. an unresolved registry persists and blocks ---------------------------------------------
run "a session is refused while anything is unresolved, and guard_resolve is the only way past" '
  dir="'"$WORK"'/s6"; mkdir -p "$dir"
  printf "scope x still ACTIVE\n" > "$dir/guard.unresolved"
  guard_begin "$dir" >/dev/null 2>&1; [ "$?" -eq 2 ] || exit 1
  guard_resolve "$dir" >/dev/null
  guard_begin "$dir" >/dev/null || exit 1
  guard_end'

run "a recorded intention alone blocks the next session" '
  dir="'"$WORK"'/s6b"; mkdir -p "$dir"
  printf "game wc2010-drive-ghost.scope\n" > "$dir/guard.intents"
  guard_begin "$dir" >/dev/null 2>&1; [ "$?" -eq 2 ] || exit 1
  guard_resolve "$dir" >/dev/null'

run "a half-written file from an interrupted close also blocks" '
  dir="'"$WORK"'/s6c"; mkdir -p "$dir"
  : > "$dir/guard.units.kept"
  guard_begin "$dir" >/dev/null 2>&1; [ "$?" -eq 2 ] || exit 1
  guard_resolve "$dir" >/dev/null
  mkdir -p "$dir"; : > "$dir/ask.abc123"
  guard_begin "$dir" >/dev/null 2>&1; [ "$?" -eq 2 ] || exit 1
  guard_resolve "$dir" >/dev/null
  guard_begin "$dir" >/dev/null || exit 1
  guard_end'

# --- 7. no leftovers after a clean session -----------------------------------------------------
run "a session whose scope stops leaves nothing and says so" '
  mock_session "'"$WORK"'/s7" active
  touch "$MOCKDIR/stop-works"
  guard_begin "'"$WORK"'/s7" >/dev/null
  guard_launch game - 300 sleep 60 >/dev/null || exit 1
  guard_end || exit 1
  [ ! -s "$GUARD_UNITS" ] && [ ! -s "$GUARD_INTENTS" ] || exit 1
  guard_observe | grep -q "no leftovers"'

run "a scope still active after a stop is kept, reported, and blocks the next session" '
  mock_session "'"$WORK"'/s7b" active
  guard_begin "'"$WORK"'/s7b" >/dev/null
  guard_launch game - 300 sleep 60 >/dev/null || exit 1
  # The mock refuses to stop, which is what a title ignoring SIGTERM looks like from here.
  guard_close && exit 1
  ! guard_observe >/dev/null || exit 1
  guard_begin "'"$WORK"'/s7b" >/dev/null 2>&1; [ "$?" -eq 2 ] || exit 1
  guard_resolve "'"$WORK"'/s7b" >/dev/null'

# --- 8. a foreign file is observed and never touched -------------------------------------------
run "a watched path is reported and never removed, whatever it holds" '
  mock_session "'"$WORK"'/s8" active
  touch "$MOCKDIR/stop-works"
  guard_begin "'"$WORK"'/s8" >/dev/null
  sock="'"$WORK"'/s8/drive.sock"
  printf "someone else\n" > "$sock"
  guard_watch drive "$sock" || exit 1
  guard_close && exit 1
  # Still there, with its contents, and named as a finding rather than tidied away.
  grep -q "someone else" "$sock" || exit 1
  grep -q "not removed by this harness" "$GUARD_UNRESOLVED" || exit 1
  rm -f "$sock"
  guard_resolve >/dev/null'

run "a watched path that its owner removed is not a finding" '
  mock_session "'"$WORK"'/s8b" active
  touch "$MOCKDIR/stop-works"
  guard_begin "'"$WORK"'/s8b" >/dev/null
  sock="'"$WORK"'/s8b/drive.sock"
  printf "x\n" > "$sock"
  guard_watch drive "$sock" || exit 1
  rm -f "$sock"      # the driver removes its own socket, which is whose job it is
  guard_end || exit 1
  guard_observe | grep -q "no leftovers"'

run "a dangling symlink at a watched path is still a finding" '
  mock_session "'"$WORK"'/s8c" active
  touch "$MOCKDIR/stop-works"
  guard_begin "'"$WORK"'/s8c" >/dev/null
  link="'"$WORK"'/s8c/drive.sock"
  ln -s "'"$WORK"'/s8c/nowhere" "$link"
  guard_watch drive "$link" || exit 1
  guard_close && exit 1
  [ -h "$link" ] || exit 1
  rm -f "$link"
  guard_resolve >/dev/null'

# --- 9. the client stops abruptly --------------------------------------------------------------
run "a wait gives up when the scope it watches has stopped, and does not sit out its deadline" '
  mock_session "'"$WORK"'/s9" stopped "[not set]"
  GUARD_POLL=1
  guard_begin "'"$WORK"'/s9" >/dev/null
  : > "'"$WORK"'/s9/game.log"
  start=$(date +%s)
  guard_wait_file "'"$WORK"'/s9/game.log" "a frame)" 120 some.scope; rc=$?
  [ "$rc" -eq 125 ] || exit 1
  [ $(( $(date +%s) - start )) -le 20 ]'

run "a wait expires with 124 when nothing arrives and the scope is alive" '
  mock_session "'"$WORK"'/s9b" active
  GUARD_POLL=1
  guard_begin "'"$WORK"'/s9b" >/dev/null
  : > "'"$WORK"'/s9b/game.log"
  guard_wait_file "'"$WORK"'/s9b/game.log" "a frame)" 2 some.scope; [ "$?" -eq 124 ]'

run "a wait returns at once when the string is already there" '
  mock_session "'"$WORK"'/s9c" active
  guard_begin "'"$WORK"'/s9c" >/dev/null
  printf "drawing (61 a frame), fine\n" > "'"$WORK"'/s9c/game.log"
  guard_wait_file "'"$WORK"'/s9c/game.log" "a frame)" 5 some.scope'

# --- 10. the refusals that are not about scopes ------------------------------------------------
run "nothing is launched or watched before a session is opened" '
  unset GUARD_INTENTS
  ! guard_launch game - 300 sleep 60 && ! guard_watch drive /tmp/x'

run "a label or a path that would break a unit name or a column is refused" '
  mock_session "'"$WORK"'/s10" active
  guard_begin "'"$WORK"'/s10" >/dev/null
  guard_launch "bad label" - 300 sleep 1 >/dev/null 2>&1 && exit 1
  guard_launch "bad/label" - 300 sleep 1 >/dev/null 2>&1 && exit 1
  guard_launch good - notanumber sleep 1 >/dev/null 2>&1 && exit 1
  guard_launch good - 300 /nonexistent/binary >/dev/null 2>&1 && exit 1
  guard_watch "bad label" /tmp/x >/dev/null 2>&1 && exit 1
  [ ! -s "$GUARD_INTENTS" ]'

run "injection is refused, there being none" '
  guard_begin "'"$WORK"'/s10b" >/dev/null
  guard_refuse_injection; [ "$?" -eq 2 ]'

# --- 11. the documents may not name a function the harness lacks ------------------------------
phantom=""
# Only INCIDENTS.md may name the archived harness, being the record of what was found in it.
# J4_DRIVE_MECHANISM.md describes the live procedure, so every name in it must exist now --
# otherwise the acceptance procedure for the real run cannot be followed as written, which the
# fourth review found to be the case.
# Lines marked <!-- archived-names --> describe what was replaced, so the names in them are meant
# to be absent. Everything else in that document is the live procedure.
for name in $(grep -v 'archived-names' "$HERE/../../docs/J4_DRIVE_MECHANISM.md" 2>/dev/null \
                | grep -oE '\bguard_[a-z_]+' | sort -u); do
  grep -qE "^$name\(\)" "$HERE/drive_guard.sh" || phantom="$phantom mechanism:$name"
done
for name in $(grep -oE '\bguard_[a-z_]+' "$HERE/../../docs/INCIDENTS.md" 2>/dev/null | sort -u); do
  grep -qE "^$name\(\)" "$HERE/drive_guard.sh" ||
    grep -qE "^$name\(\)" "$HERE/archive/drive_guard_full.sh" ||
      phantom="$phantom incidents:$name"
done
if [ -n "$phantom" ]; then
  bad "the documents name no function that exists nowhere:$phantom"
else
  ok "the documents name no function that exists nowhere"
fi

# --- B1: a registry that cannot be written poisons every verdict -------------------------------
run "B1 a state directory that cannot be written refuses the session outright" '
  dir="'"$WORK"'/b1a"; mkdir -p "$dir"; chmod 500 "$dir"
  guard_begin "$dir" >/dev/null 2>&1 && { chmod 700 "$dir"; exit 1; }
  chmod 700 "$dir"'

run "B1 a write that fails mid-session makes every later verdict a failure" '
  mock_session "'"$WORK"'/b1b" active
  guard_begin "'"$WORK"'/b1b" >/dev/null
  # Simulated the only way a shell can: the file is replaced by a directory, so appends fail.
  rm -f "$GUARD_INTENTS"; mkdir -p "$GUARD_INTENTS"
  guard_launch game - 300 sleep 60 >/dev/null 2>&1 && exit 1
  guard_broken || exit 1
  # No path may report success once the registry is untrustworthy.
  guard_observe >/dev/null && exit 1
  guard_close && exit 1
  rmdir "$GUARD_INTENTS" 2>/dev/null
  guard_resolve >/dev/null'

# --- B2: the manager probe asks a capability question, not a health one ------------------------
run "B2 a degraded manager is still usable, and only an unreachable one is refused" '
  mock_session "'"$WORK"'/b2" active
  guard_begin "'"$WORK"'/b2" >/dev/null
  # The mock reports degraded for is-system-running, which used to refuse every launch.
  touch "$MOCKDIR/degraded"
  guard_manager_ready || exit 1
  guard_launch game - 300 sleep 60 >/dev/null || exit 1
  touch "$MOCKDIR/stop-works"
  guard_end'

run "B2 a manager that does not answer at all is refused" '
  mock_session "'"$WORK"'/b2b" active
  touch "$MOCKDIR/no-manager"
  guard_begin "'"$WORK"'/b2b" >/dev/null
  guard_manager_ready && exit 1
  guard_launch game - 300 sleep 60 >/dev/null 2>&1; [ "$?" -eq 3 ]'

# --- B3: an intention is never cleared on `stopped` alone --------------------------------------
run "B3 an intention with no unit record is kept, whatever the state reads" '
  mock_session "'"$WORK"'/b3" stopped "[not set]"
  guard_begin "'"$WORK"'/b3" >/dev/null
  # Exactly what a unit that never existed reports: inactive with no tasks.
  printf "game wc2010-drive-ghost.scope\n" > "$GUARD_INTENTS"
  [ "$(guard_scope_state wc2010-drive-ghost.scope)" = "stopped" ] || exit 1
  guard_close && exit 1
  grep -q "wc2010-drive-ghost.scope" "$GUARD_INTENTS" || exit 1
  grep -q "never been recorded as created\|never was\|was never recorded" "$GUARD_UNRESOLVED" || exit 1
  guard_observe >/dev/null && exit 1
  guard_resolve >/dev/null'

run "B3 an intention whose unit was recorded and stopped is settled with it" '
  mock_session "'"$WORK"'/b3b" active
  touch "$MOCKDIR/stop-works"
  guard_begin "'"$WORK"'/b3b" >/dev/null
  guard_launch game - 300 sleep 60 >/dev/null || exit 1
  guard_end || exit 1
  [ ! -s "$GUARD_INTENTS" ] && [ ! -s "$GUARD_UNITS" ]'

# --- the sentinels the fourth review found missing ---------------------------------------------
# The ordering is checked structurally, because it cannot be checked at run time: systemd-run is
# backgrounded, so a copy-the-file-when-it-runs sentinel is a race the parent almost always wins --
# I wrote one, and it passed against the mutant. The property is "the append appears before the
# call in the function body", and that is what is asserted.
launch_body=$(awk '/^guard_launch\(\) \{/{on=1} on{print} on&&/^\}/{exit}' "$HERE/drive_guard.sh")
intent_line=$(printf '%s\n' "$launch_body" | grep -n 'guard__append "\$GUARD_INTENTS"' | head -1 | cut -d: -f1)
run_line=$(printf '%s\n' "$launch_body" | grep -n 'systemd-run' | head -1 | cut -d: -f1)
if [ -z "$intent_line" ] || [ -z "$run_line" ] || [ "$intent_line" -ge "$run_line" ]; then
  bad "the intention is appended before systemd-run is called (intent $intent_line, run $run_line)"
else
  ok "the intention is appended before systemd-run is called"
fi

run "deactivating alone makes a scope active, with no task count to lean on" '
  mock_session "'"$WORK"'/sent2" deactivating "[not set]"
  guard_begin "'"$WORK"'/sent2" >/dev/null
  # Tasks report none, so only the ActiveState name can carry this. Removing deactivating from the
  # live states used to pass because the mock default task count said active anyway.
  [ "$(guard_scope_state some.scope)" = "active" ]'

run "a deadline of zero or an absurd one is refused" '
  mock_session "'"$WORK"'/sent3" active
  guard_begin "'"$WORK"'/sent3" >/dev/null
  guard_launch game - 0 sleep 60 >/dev/null 2>&1 && exit 1
  guard_launch game - 999999999 sleep 60 >/dev/null 2>&1 && exit 1
  [ ! -s "$GUARD_INTENTS" ]'

run "a scope systemd gave no deadline is a finding, not a launch" '
  mock_session "'"$WORK"'/sent4" active
  touch "$MOCKDIR/no-deadline"
  guard_begin "'"$WORK"'/sent4" >/dev/null
  guard_launch game - 300 sleep 60 >/dev/null 2>&1 && exit 1
  grep -q "not the 300s asked for" "$GUARD_UNRESOLVED" || exit 1
  touch "$MOCKDIR/stop-works"
  guard_close >/dev/null 2>&1
  guard_resolve >/dev/null'

run "an unparsable registry line is kept and reported, never dropped" '
  mock_session "'"$WORK"'/sent5" active
  touch "$MOCKDIR/stop-works"
  guard_begin "'"$WORK"'/sent5" >/dev/null
  printf "truncated\n" > "$GUARD_UNITS"
  guard_close && exit 1
  grep -q "could not be parsed" "$GUARD_UNRESOLVED" || exit 1
  grep -q "truncated" "$GUARD_UNITS" || exit 1
  guard_resolve >/dev/null'

# --- the two sentinels the fourth review's mutation testing found missing ----------------------
cat > "$WORK/phases.sh" <<'INNER'
set -u
. "$1/drive_guard.sh"
export MOCKDIR="$2"
PATH="$3:$PATH"
guard_begin "$2" >/dev/null
guard_launch first - 300 sleep 300 >/dev/null
guard_close                      # end of phase one
# The mock keeps one state for all units, so the stop above left it reading `stopped` and the next
# launch would never see `active`. A limitation of the mock, not of the harness, reset here.
printf 'active\n' > "$2/state"; printf '1\n' > "$2/tasks"
guard_launch second - 300 sleep 300 >/dev/null
printf 'ready\n' > "$2/ready"
for _ in $(seq 1 3000); do sleep 0.1; done
INNER
mock_session "$WORK/sent6" active
touch "$MOCKDIR/stop-works"
bash "$WORK/phases.sh" "$HERE" "$WORK/sent6" "$WORK/mock/bin" >/dev/null 2>&1 &
phases=$!
for _ in $(seq 1 40); do [ -f "$WORK/sent6/ready" ] && break; sleep 0.5; done
if [ ! -f "$WORK/sent6/ready" ]; then
  bad "a close between phases leaves the traps armed (the case never started)"
  kill -TERM "$phases" 2>/dev/null
else
  kill -TERM "$phases" 2>/dev/null; wait "$phases" 2>/dev/null; sleep 1
  # The second phase's unit must have been stopped by the interrupted close, which can only happen
  # if the first close left the handlers in place.
  if grep -q 'stop wc2010-drive-.*second' "$WORK/sent6/systemctl" 2>/dev/null ||
     [ "$(grep -c 'stop wc2010-drive-' "$WORK/sent6/systemctl" 2>/dev/null || echo 0)" -ge 2 ]; then
    ok "a close between phases leaves the traps armed, so the second phase is still covered"
  else
    bad "a close between phases leaves the traps armed, so the second phase is still covered"
  fi
fi

run "a shared memory object of the title is a finding" '
  mock_session "'"$WORK"'/sent7" active
  guard_begin "'"$WORK"'/sent7" >/dev/null
  # The real glob, so removing the sweep makes this fail. The file is ours and is taken away again.
  shm="/dev/shm/xenia_memory_guardtest_$$"
  : > "$shm" || exit 0
  ! guard_observe >/dev/null || { rm -f "$shm"; exit 1; }
  guard_observe 2>/dev/null | grep -q "shared memory object" || { rm -f "$shm"; exit 1; }
  rm -f "$shm"
  guard_observe >/dev/null'

# --- the targeted pre-flight checks of the authorised trial ------------------------------------
run "A3 a deadline that does not match exactly is refused, not merely noted" '
  mock_session "'"$WORK"'/a3" active
  touch "$MOCKDIR/wrong-deadline"
  guard_begin "'"$WORK"'/a3" >/dev/null
  # systemd reports 9s for a 300s request. The old check asked only that it was not empty and not
  # infinity, which cannot tell five minutes from five seconds.
  guard_launch game - 300 sleep 60 >/dev/null 2>&1 && exit 1
  grep -q "not the 300s asked for" "$GUARD_UNRESOLVED" || exit 1
  touch "$MOCKDIR/stop-works"; guard_close >/dev/null 2>&1; guard_resolve >/dev/null'

run "A3 the humanised forms systemd uses are compared exactly" '
  guard_begin "'"$WORK"'/a3b" >/dev/null
  [ "$(guard__timespan_seconds "5min")" = "300" ] || exit 1
  [ "$(guard__timespan_seconds "3min 30s")" = "210" ] || exit 1
  [ "$(guard__timespan_seconds "1min")" = "60" ] || exit 1
  [ "$(guard__timespan_seconds "9s")" = "9" ] || exit 1
  [ "$(guard__timespan_seconds "2h")" = "7200" ] || exit 1
  # Anything that cannot be read exactly is refused rather than approximated.
  guard__timespan_seconds "500ms" && exit 1
  guard__timespan_seconds "infinity" && exit 1
  guard__timespan_seconds "garbage" && exit 1
  guard__timespan_seconds "" && exit 1
  true'

run "A4 a stop phase that is not the one asked for is refused" '
  mock_session "'"$WORK"'/a4" active
  touch "$MOCKDIR/wrong-stop"
  guard_begin "'"$WORK"'/a4" >/dev/null
  # Default on this machine is 1min 30s, measured, which would put a stop outside a five-minute
  # budget on its own.
  guard_launch game - 300 sleep 60 >/dev/null 2>&1 && exit 1
  grep -q "stop parameters are not the ones asked for" "$GUARD_UNRESOLVED" || exit 1
  grep -q "TimeoutStopSec=" "$MOCKDIR/stopsec" 2>/dev/null || [ -s "$MOCKDIR/stopsec" ] || exit 1
  touch "$MOCKDIR/stop-works"; guard_close >/dev/null 2>&1; guard_resolve >/dev/null'

run "A4 a scope systemd would never kill is refused" '
  mock_session "'"$WORK"'/a4b" active
  guard_begin "'"$WORK"'/a4b" >/dev/null
  touch "$MOCKDIR/no-sigkill"
  # Without a final SIGKILL a title that ignores SIGTERM is ended by nothing at all.
  guard_launch game - 300 sleep 60 >/dev/null 2>&1 && exit 1
  rm -f "$MOCKDIR/no-sigkill"; touch "$MOCKDIR/wrong-killmode"
  guard_launch game - 300 sleep 60 >/dev/null 2>&1 && exit 1
  touch "$MOCKDIR/stop-works"; guard_close >/dev/null 2>&1; guard_resolve >/dev/null'

run "A5 a stop can only ever target a unit of this session" '
  mock_session "'"$WORK"'/a5" active
  guard_begin "'"$WORK"'/a5" >/dev/null
  # Someone else'"'"'s unit, a plausible-looking one, and a corrupted line: none may be stopped.
  [ "$(guard_stop "some-other.scope")" = "unknown" ] || exit 1
  [ "$(guard_stop "wc2010-drive-another-session-game-1-2.scope")" = "unknown" ] || exit 1
  [ "$(guard_stop "garbage")" = "unknown" ] || exit 1
  grep -q "stop some-other.scope" "$MOCKDIR/systemctl" 2>/dev/null && exit 1
  # And its own it does stop.
  guard__unit_is_ours "wc2010-drive-${GUARD_SESSION_ID}-game-1-2.scope" || exit 1
  true'

run "A6 a failed write or replacement in the close is a failure, never a silent loss" '
  mock_session "'"$WORK"'/a6" active
  guard_begin "'"$WORK"'/a6" >/dev/null
  guard_launch game - 300 sleep 60 >/dev/null || exit 1
  # The survivor list cannot be written: the close must say so rather than lose what survived.
  mkdir -p "$GUARD_STATE_DIR/guard.units.kept"
  guard_close && exit 1
  guard_broken || exit 1
  rmdir "$GUARD_STATE_DIR/guard.units.kept" 2>/dev/null
  touch "$MOCKDIR/stop-works"; guard_close >/dev/null 2>&1; guard_resolve >/dev/null'

printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
