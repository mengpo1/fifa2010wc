# shellcheck shell=bash
#
# Process lifecycle guard for the automated drive harness.
#
# Written after incident INC-001 (docs/INCIDENTS.md), in which four shells and one input daemon
# outlived their session by seven to twenty-eight hours. Two of them waited on
# `pgrep -f to_skinned`, a pattern their own command line contained, so they waited for their own
# disappearance and could never return.
#
# The rules this file enforces, one function at a time:
#
#   1. No wait may be able to detect its own process. Waits take an exact PID, a file predicate or
#      a command; none of them takes a process-name pattern. guard_pattern_is_self refuses a
#      pattern that matches the caller, for the one case where a pattern is unavoidable.
#   2. Every process this harness starts is recorded by exact PID and process group.
#   3. Every wait has a deadline and returns 124 on expiry, as timeout(1) does.
#   4. Children are reaped on a normal return, on an error and on an interruption, by killing the
#      process group so grandchildren go too.
#   5. ydotoold is owned by the guard: never inherited, never left behind, and refused outright
#      unless the owner has validated a mechanism (see restriction E of the mandate).
#   6. Cleanup verifies that sockets and shared memory objects are gone, and says so when they are
#      not instead of returning success.
#   7. Injection is refused when the destination cannot be verified.
#
# Sourced, not executed:  . tools/harness/drive_guard.sh
#
# Copyright (c) 2026 fifa2010wc project. BSD 3-Clause, see LICENSE.

GUARD_TERM_GRACE="${GUARD_TERM_GRACE:-5}"
GUARD_DEFAULT_TIMEOUT="${GUARD_DEFAULT_TIMEOUT:-300}"
GUARD_POLL="${GUARD_POLL:-1}"

guard__now() { date +%s; }

guard__log() { printf 'guard: %s\n' "$*" >&2; }

# --- the registry -----------------------------------------------------------------------------

# guard_begin <state_dir>
# Installs the traps and opens the registry. Idempotent within one shell.
guard_begin() {
  GUARD_STATE_DIR="${1:?guard_begin needs a state directory}"
  mkdir -p "$GUARD_STATE_DIR" || return 1
  GUARD_REGISTRY="$GUARD_STATE_DIR/guard.pids"
  GUARD_OWNED_YDOTOOLD=""
  GUARD_OWNED_SOCKETS=""
  # BASHPID and not $$: inside a subshell $$ still holds the parent's pid, so a cleanup guarded on
  # $$ would also run when a command substitution ends -- and would kill the very process that
  # substitution had just started. Found by case 2 of drive_guard_test.sh.
  GUARD_OWNER_PID="${BASHPID:-$$}"
  : > "$GUARD_REGISTRY"
  # EXIT covers a normal return and an error under set -e; INT and TERM cover an interruption.
  # The handler is idempotent so a TERM arriving during cleanup cannot double-kill.
  trap 'guard_cleanup' EXIT
  trap 'guard__log "interrupted"; guard_cleanup; exit 130' INT
  trap 'guard__log "terminated"; guard_cleanup; exit 143' TERM
  return 0
}

guard__require_begun() {
  if [ -z "${GUARD_REGISTRY:-}" ]; then
    guard__log "guard_begin was never called"
    return 1
  fi
  return 0
}

# guard_spawn <label> <log_path|-> <command> [args...]
# Starts the command with its output sent to log_path, or discarded when log_path is "-". Records
# the exact PID, sets GUARD_LAST_PID and prints the PID.
#
# The log argument is not a convenience. A child that inherits this shell's standard output holds
# the write end of the pipe that a `pid=$(guard_spawn ...)` reads, so the substitution blocks until
# the child exits -- a launcher that hangs for exactly as long as the thing it launched. Found by
# this file's own test suite hanging, not by reading it.
#
# setsid is deliberately not used either. It forks when the caller is already a process group
# leader, and then $! names a process that exits at once while the real child gets another pid, so
# the registry would hold a dead pid and the child would be the orphan this file exists to prevent.
# The pid from $! is exact; descendants are handled by walking the tree at kill time.
#
# Note for callers: in `pid=$(guard_spawn ...)` the function runs in a subshell, so the registry
# file is still written but GUARD_LAST_PID and the owned-socket list are not visible afterwards.
# Prefer `guard_spawn ... >/dev/null; pid=$GUARD_LAST_PID` when those matter.
guard_spawn() {
  guard__require_begun || return 1
  local label="${1:?guard_spawn needs a label}"
  local log="${2:?guard_spawn needs a log path, or - to discard}"
  shift 2
  if [ "$log" = "-" ]; then
    "$@" </dev/null >/dev/null 2>&1 &
  else
    "$@" </dev/null >>"$log" 2>&1 &
  fi
  GUARD_LAST_PID=$!
  printf '%s %s\n' "$label" "$GUARD_LAST_PID" >> "$GUARD_REGISTRY"
  printf '%s\n' "$GUARD_LAST_PID"
  return 0
}

# guard_registered_pids — the PIDs in the order they were started.
guard_registered_pids() {
  guard__require_begun || return 1
  [ -s "$GUARD_REGISTRY" ] || return 0
  awk '{print $2}' "$GUARD_REGISTRY"
}

guard_alive() { kill -0 "${1:?}" 2>/dev/null; }

# --- killing ----------------------------------------------------------------------------------

# guard__descendants <pid>
# Every descendant of a pid, deepest first, so children are killed before their parent can reap or
# re-spawn them. Built on `pgrep -P`, which asks for the children of a given pid: a pid query, not a
# name pattern, so it cannot match the caller the way the wait of INC-001 did.
guard__descendants() {
  local pid="${1:?}" child
  for child in $(pgrep -P "$pid" 2>/dev/null); do
    guard__descendants "$child"
    printf '%s\n' "$child"
  done
}

# guard_kill <pid> [grace_seconds]
# TERM the descendants deepest first and then the process, wait out the grace, then KILL whatever
# is left. Returns non-zero only if the process itself survives.
guard_kill() {
  local pid="${1:?guard_kill needs a pid}" grace="${2:-$GUARD_TERM_GRACE}" victim
  local victims
  victims=$(guard__descendants "$pid")
  for victim in $victims; do kill -TERM "$victim" 2>/dev/null; done
  kill -TERM "$pid" 2>/dev/null
  local deadline=$(( $(guard__now) + grace ))
  while guard_alive "$pid" && [ "$(guard__now)" -lt "$deadline" ]; do sleep 1; done
  for victim in $victims; do kill -KILL "$victim" 2>/dev/null; done
  if guard_alive "$pid"; then
    kill -KILL "$pid" 2>/dev/null
    sleep 1
  fi
  # A second sweep: a child started between the two passes would otherwise survive its parent.
  for victim in $(guard__descendants "$pid"); do kill -KILL "$victim" 2>/dev/null; done
  guard_alive "$pid" && return 1
  return 0
}

# --- bounded waits ----------------------------------------------------------------------------
# Every one of these returns 124 on expiry, like timeout(1). None takes a process-name pattern.

# guard_wait_pid <pid> <timeout_seconds>
guard_wait_pid() {
  local pid="${1:?}" limit="${2:-$GUARD_DEFAULT_TIMEOUT}"
  local deadline=$(( $(guard__now) + limit ))
  while guard_alive "$pid"; do
    [ "$(guard__now)" -lt "$deadline" ] || { guard__log "wait on pid $pid expired after ${limit}s"; return 124; }
    sleep "$GUARD_POLL"
  done
  return 0
}

# guard_wait_until <timeout_seconds> <command> [args...]
# Returns 0 as soon as the command succeeds, 124 on expiry.
guard_wait_until() {
  local limit="${1:?}"; shift
  local deadline=$(( $(guard__now) + limit ))
  while :; do
    if "$@"; then return 0; fi
    [ "$(guard__now)" -lt "$deadline" ] || { guard__log "wait expired after ${limit}s: $*"; return 124; }
    sleep "$GUARD_POLL"
  done
}

# guard_wait_file <path> <fixed_string> <timeout_seconds> [watch_pid]
# Waits for a string to appear in a file. When watch_pid is given and that process dies first,
# returns 125: the thing being waited for can no longer arrive, so waiting on is pointless.
guard_wait_file() {
  local path="${1:?}" needle="${2:?}" limit="${3:-$GUARD_DEFAULT_TIMEOUT}" watch="${4:-}"
  local deadline=$(( $(guard__now) + limit ))
  while :; do
    if [ -f "$path" ] && grep -aqF -- "$needle" "$path" 2>/dev/null; then return 0; fi
    if [ -n "$watch" ] && ! guard_alive "$watch"; then
      guard__log "the watched process $watch died before '$needle' appeared"
      return 125
    fi
    [ "$(guard__now)" -lt "$deadline" ] || { guard__log "wait for '$needle' expired after ${limit}s"; return 124; }
    sleep "$GUARD_POLL"
  done
}

# guard_pattern_is_self <pattern>
# True when the pattern matches this shell's own command line. Rule 1 of this file: a wait built on
# a process-name pattern must consult this first, or it may wait for itself for ever.
guard_pattern_is_self() {
  local pattern="${1:?}" self
  self=$(tr '\0' ' ' < "/proc/$$/cmdline" 2>/dev/null) || self=""
  case "$self" in *"$pattern"*) return 0 ;; esac
  return 1
}

# --- the input daemon -------------------------------------------------------------------------

# Restriction E of the drive mandate: no ydotool until a mechanism is validated. The refusal lives
# in the code and not only in a document, so a script cannot start one by being run again.
guard_ydotoold_start() {
  if [ "${GUARD_ALLOW_YDOTOOL:-0}" != "1" ]; then
    guard__log "refusing to start ydotoold: global input injection is withdrawn (INC-001, mandate E)"
    return 2
  fi
  guard__require_begun || return 1
  local socket="${1:?guard_ydotoold_start needs a socket path}" pid
  guard_spawn ydotoold - ydotoold --socket-path="$socket" --socket-own="$(id -u):$(id -g)" >/dev/null || return 1
  pid="$GUARD_LAST_PID"
  GUARD_OWNED_YDOTOOLD="$pid"
  GUARD_OWNED_SOCKETS="$GUARD_OWNED_SOCKETS $socket"
  guard_wait_until 10 test -S "$socket" || { guard_kill "$pid"; return 1; }
  printf '%s\n' "$pid"
  return 0
}

guard_ydotoold_stop() {
  [ -n "${GUARD_OWNED_YDOTOOLD:-}" ] || return 0
  guard_kill "$GUARD_OWNED_YDOTOOLD"
  GUARD_OWNED_YDOTOOLD=""
  return 0
}

# --- injection --------------------------------------------------------------------------------

# guard_target_is_verified <game_pid>
# Rule 7. Every one of these must hold before a key may be sent:
#   - the game process is alive;
#   - the focused window belongs to that process.
# The focus check is delegated to GUARD_FOCUS_CMD, which must print the PID owning the focused
# window. Without such a command the destination is unverifiable, so the answer is no.
guard_target_is_verified() {
  local game_pid="${1:?}" focused
  guard_alive "$game_pid" || { guard__log "the game process $game_pid is not alive"; return 1; }
  if [ -z "${GUARD_FOCUS_CMD:-}" ]; then
    guard__log "no GUARD_FOCUS_CMD: the destination of an injection cannot be verified"
    return 1
  fi
  focused=$($GUARD_FOCUS_CMD 2>/dev/null | tr -d ' \n')
  if [ -z "$focused" ]; then
    guard__log "the focus command named no window owner"
    return 1
  fi
  if [ "$focused" != "$game_pid" ]; then
    guard__log "the focused window belongs to $focused, not to the game $game_pid"
    return 1
  fi
  return 0
}

# guard_inject <game_pid> <command> [args...]
# Runs the injection command only when the destination is verified. Refuses otherwise, and refuses
# while the mandate's restriction stands.
guard_inject() {
  local game_pid="${1:?}"; shift
  if [ "${GUARD_ALLOW_YDOTOOL:-0}" != "1" ]; then
    guard__log "refusing to inject: global input injection is withdrawn (INC-001, mandate E)"
    return 2
  fi
  guard_target_is_verified "$game_pid" || return 1
  "$@"
}

# --- cleanup ----------------------------------------------------------------------------------

# guard_cleanup
# Kills every recorded process youngest first, stops the daemon it owns, removes the sockets it
# created, and reports what it could not clean. Returns non-zero when anything is left.
guard_cleanup() {
  [ -n "${GUARD_REGISTRY:-}" ] || return 0
  # Only the shell that opened the registry may close it; a subshell inherits this trap.
  [ "${BASHPID:-$$}" = "${GUARD_OWNER_PID:-}" ] || return 0
  [ -z "${GUARD_CLEANING:-}" ] || return 0
  GUARD_CLEANING=1
  trap - EXIT INT TERM
  local failures=0 pid
  if [ -s "$GUARD_REGISTRY" ]; then
    # Youngest first: a driver started after the game must stop before it.
    for pid in $(awk '{print $2}' "$GUARD_REGISTRY" | tac); do
      guard_kill "$pid" || { guard__log "could not stop pid $pid"; failures=$((failures + 1)); }
    done
  fi
  GUARD_OWNED_YDOTOOLD=""
  local socket
  for socket in ${GUARD_OWNED_SOCKETS:-}; do
    rm -f "$socket"
    [ -e "$socket" ] && { guard__log "socket left behind: $socket"; failures=$((failures + 1)); }
  done
  : > "$GUARD_REGISTRY"
  GUARD_CLEANING=""
  [ "$failures" -eq 0 ] || return 1
  return 0
}

# guard_report_leftovers [shm_glob]
# A separate statement of fact for the end of a session: what of ours is still on the machine.
# Prints one line per finding and returns 1 when there is any.
guard_report_leftovers() {
  local shm_glob="${1:-/dev/shm/xenia_memory_*}" findings=0 pid socket path
  if [ -n "${GUARD_REGISTRY:-}" ] && [ -s "$GUARD_REGISTRY" ]; then
    for pid in $(awk '{print $2}' "$GUARD_REGISTRY"); do
      guard_alive "$pid" && { printf 'LEFTOVER: process %s still alive\n' "$pid"; findings=$((findings + 1)); }
    done
  fi
  for socket in ${GUARD_OWNED_SOCKETS:-}; do
    [ -e "$socket" ] && { printf 'LEFTOVER: socket %s\n' "$socket"; findings=$((findings + 1)); }
  done
  for path in $shm_glob; do
    [ -e "$path" ] || continue
    printf 'LEFTOVER: shared memory object %s\n' "$path"; findings=$((findings + 1))
  done
  [ "$findings" -eq 0 ] || return 1
  printf 'no leftovers\n'
  return 0
}
