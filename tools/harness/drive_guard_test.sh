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
if [ -e "$MOCKDIR/refuse" ]; then
  # A refused creation means no scope exists, so the state must read inactive from here on.
  echo stopped > "$MOCKDIR/state"
  echo "[not set]" > "$MOCKDIR/tasks"
  exit 1
fi
for a in "$@"; do case "$a" in --unit=*) echo "${a#--unit=}" >> "$MOCKDIR/units" ;; esac; done
for a in "$@"; do case "$a" in --property=RuntimeMaxSec=*) echo "${a#--property=RuntimeMaxSec=}" >> "$MOCKDIR/maxsec" ;; esac; done
while [ "${1:-}" != "--" ] && [ "$#" -gt 0 ]; do shift; done
shift || true
exec "$@"
MOCK
  } > "$dir/bin/systemd-run"
  { printf '#!%s\n' "$bash_path"; cat <<'MOCK'
echo "$*" >> "$MOCKDIR/systemctl"
state=$(cat "$MOCKDIR/state" 2>/dev/null || echo active)
tasks=$(cat "$MOCKDIR/tasks" 2>/dev/null || echo 1)
case "${2:-}" in is-system-running) [ -e "$MOCKDIR/no-manager" ] && exit 1; exit 0 ;; esac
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
if sed 's/#.*//' "$HERE/drive_guard.sh" | grep -E '\brm\b' | grep -vE 'GUARD_UNRESOLVED|\$dir/guard\.|\$dir"/guard\.|\$dir"/ask\.|\$out' >/dev/null 2>&1; then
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
sleep 300
INNER
mock_session "$WORK/s4" active
bash "$WORK/interrupted.sh" "$HERE" "$WORK/s4" "$WORK/mock/bin" >/dev/null 2>&1 &
inner=$!
for _ in $(seq 1 20); do [ -f "$WORK/s4/ready" ] && break; sleep 1; done
if [ ! -f "$WORK/s4/ready" ]; then
  bad "an interruption during a session leaves its scope recorded (the case never started)"
  kill -TERM "$inner" 2>/dev/null
else
  kill -TERM "$inner" 2>/dev/null; wait "$inner" 2>/dev/null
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
for doc in "$HERE/../../docs/INCIDENTS.md" "$HERE/../../docs/J4_DRIVE_MECHANISM.md"; do
  [ -f "$doc" ] || continue
  for name in $(grep -oE '\bguard_[a-z_]+' "$doc" | sort -u); do
    grep -qE "^$name\(\)" "$HERE/drive_guard.sh" ||
      grep -qE "^$name\(\)" "$HERE/archive/drive_guard_full.sh" ||
        phantom="$phantom $(basename "$doc"):$name"
  done
done
if [ -n "$phantom" ]; then
  bad "the documents name no function that exists nowhere:$phantom"
else
  ok "the documents name no function that exists nowhere"
fi

printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
