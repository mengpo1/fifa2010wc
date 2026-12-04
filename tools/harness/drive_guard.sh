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
  GUARD_OWNED_SCOPES=""
  # A unique name per session, so two guards cannot collide over a scope or a socket.
  GUARD_SESSION_ID="${GUARD_SESSION_ID:-$$-$(guard__now)}"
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

# --- the dedicated cgroup, studied and available -----------------------------------------------
#
# The review asked for robust containment by process group or by a dedicated cgroup, without
# touching any system setting. Both are implemented here, and they are not equivalent.
#
# A process group is portable and needs nothing, but a descendant can leave it by calling setsid.
# A transient systemd scope puts the whole subtree in its own cgroup, and stopping the unit kills
# everything in it whatever it did with its session -- so it closes exactly the residual case of H2.
# `systemd-run --user --scope` needs no privilege and changes no system setting: it is the user's
# own session manager, verified working on this machine.
#
# The process group is the default because it has no dependency, and because the Nix sandbox the
# tests run in has no systemd user session. GUARD_SCOPE=1 asks for the stronger mode; GUARD_SCOPE=0
# forbids it. Either way the exact pid is recorded, so H1 holds in both.
GUARD_SCOPE="${GUARD_SCOPE:-0}"

guard__scope_available() {
  [ "$GUARD_SCOPE" = "1" ] || return 1
  command -v systemd-run >/dev/null 2>&1 || return 1
  command -v systemctl >/dev/null 2>&1 || return 1
  guard__run_bounded 5 systemctl --user is-system-running || true
  return 0
}

# guard__stop_scopes
# Stops every scope this guard created. Returns non-zero if one survives.
guard__stop_scopes() {
  local unit failures=0
  for unit in ${GUARD_OWNED_SCOPES:-}; do
    guard__run_bounded 15 systemctl --user stop "$unit" || true
    if guard__run_bounded 5 systemctl --user is-active --quiet "$unit"; then
      guard__log "scope still active: $unit"
      failures=$((failures + 1))
    fi
  done
  GUARD_OWNED_SCOPES=""
  [ "$failures" -eq 0 ] || return 1
  return 0
}

# guard_spawn <label> <log_path|-> <command> [args...]
# Starts the command in its own process group, records its exact pid, its group and its identity,
# sets GUARD_LAST_PID and prints the pid.
#
# H2 of the independent review: a child that forks twice has its grandchild reparented to init, and
# `pgrep -P` from the original pid can no longer see it. Walking the tree is therefore not enough.
# The command is started through setsid so that it leads its own process group, and the group is
# what gets signalled -- a reparented descendant keeps its group and so is still reached.
#
# setsid alone was not usable, which case 2 of the test suite found: it forks when the caller
# already leads a group, so $! names a process that exits at once while the real child gets another
# pid. The wrapper below reports its own pid and then execs, so the recorded pid is the final
# process AND leads the group. The residual case is a descendant that calls setsid for itself; it
# leaves the group by design and is reported by guard_report_leftovers rather than silently missed.
#
# The log argument is not a convenience either. A child that inherits this shell's standard output
# holds the write end of the pipe a `pid=$(guard_spawn ...)` reads, so the substitution blocks until
# the child exits -- a launcher that hangs for as long as the thing it launched.
#
# Note for callers: in `pid=$(guard_spawn ...)` the function runs in a subshell, so the registry
# file is written but GUARD_LAST_PID is not visible afterwards. Prefer
# `guard_spawn ... >/dev/null; pid=$GUARD_LAST_PID` when that matters.
#
# Registry line: four fields, `label pid pgid identity`. Kept in step with guard__registry_fields.
guard__registry_fields() { printf '4\n'; }

guard_spawn() {
  guard__require_begun || return 1
  local label="${1:?guard_spawn needs a label}"
  local log="${2:?guard_spawn needs a log path, or - to discard}"
  shift 2
  local pidfile="$GUARD_STATE_DIR/spawn.$$.$RANDOM.pid" wrapped=0
  : > "$pidfile"
  local unit=""
  if guard__scope_available; then
    unit="wc2010-drive-${GUARD_SESSION_ID:-$$}-${label}-$RANDOM.scope"
    if [ "$log" = "-" ]; then
      systemd-run --user --scope --quiet --collect --unit="$unit" -- \
        bash -c 'echo $$ > "$1"; shift; exec "$@"' guard "$pidfile" "$@" \
        </dev/null >/dev/null 2>&1 &
    else
      systemd-run --user --scope --quiet --collect --unit="$unit" -- \
        bash -c 'echo $$ > "$1"; shift; exec "$@"' guard "$pidfile" "$@" \
        </dev/null >>"$log" 2>&1 &
    fi
    GUARD_OWNED_SCOPES="${GUARD_OWNED_SCOPES:-} $unit"
    wrapped=1
  elif command -v setsid >/dev/null 2>&1; then
    if [ "$log" = "-" ]; then
      setsid bash -c 'echo $$ > "$1"; shift; exec "$@"' guard "$pidfile" "$@" \
        </dev/null >/dev/null 2>&1 &
    else
      setsid bash -c 'echo $$ > "$1"; shift; exec "$@"' guard "$pidfile" "$@" \
        </dev/null >>"$log" 2>&1 &
    fi
    wrapped=1
  else
    if [ "$log" = "-" ]; then
      "$@" </dev/null >/dev/null 2>&1 &
    else
      "$@" </dev/null >>"$log" 2>&1 &
    fi
    GUARD_LAST_PID=$!
  fi
  if [ "$wrapped" = "1" ]; then
    # The wrapper writes its own pid and then execs, so the pid in the file is the final process.
    # Bounded, then falling back to $! -- which names the launcher, not the target, and is therefore
    # only a last resort. Applies to both wrapped branches: the scope one used to fall through here
    # without setting the pid at all, which the control-flow review of this function found.
    local tries=0
    while [ ! -s "$pidfile" ] && [ "$tries" -lt 50 ]; do sleep 0.1; tries=$((tries + 1)); done
    GUARD_LAST_PID=$(cat "$pidfile" 2>/dev/null || echo "")
    [ -n "$GUARD_LAST_PID" ] || GUARD_LAST_PID=$!
  fi
  rm -f "$pidfile"
  local pgid identity
  pgid=$(ps -o pgid= -p "$GUARD_LAST_PID" 2>/dev/null | tr -d ' ')
  [ -n "$pgid" ] || pgid="$GUARD_LAST_PID"
  identity=$(guard__identity "$GUARD_LAST_PID" 2>/dev/null) || identity="-"
  [ -n "$identity" ] || identity="-"
  printf '%s %s %s %s\n' "$label" "$GUARD_LAST_PID" "$pgid" "$identity" >> "$GUARD_REGISTRY"
  printf '%s\n' "$GUARD_LAST_PID"
  return 0
}

# guard_registered_pids — the PIDs in the order they were started.
guard_registered_pids() {
  guard__require_begun || return 1
  [ -s "$GUARD_REGISTRY" ] || return 0
  awk '{print $2}' "$GUARD_REGISTRY"
}

# H1 of the review: a pid is not an identity. The kernel reuses pids, so a recorded pid can name a
# different process by the time the guard kills it -- and that process may be the owner's. Field 22 of
# /proc/<pid>/stat is the start time in clock ticks since boot; a pid and a start time together are
# unique for the life of the machine. Every entry carries both, and a kill verifies the pair.
guard__identity() {
  local pid="${1:?}" stat
  stat=$(cat "/proc/$pid/stat" 2>/dev/null) || return 1
  # The comm field may contain spaces and parentheses, so count from the last ')'.
  printf '%s\n' "${stat##*) }" | awk '{print $20}'
}

guard_alive() { kill -0 "${1:?}" 2>/dev/null; }

# guard_is_the_same_process <pid> <recorded_identity>
# True only when the pid is alive and is still the process that was recorded.
guard_is_the_same_process() {
  local pid="${1:?}" want="${2:-}" now
  guard_alive "$pid" || return 1
  [ -n "$want" ] || return 0
  now=$(guard__identity "$pid") || return 1
  [ "$now" = "$want" ]
}

# --- killing ----------------------------------------------------------------------------------

# guard__descendants <pid>
# Every descendant of a pid, deepest first. Built on `pgrep -P`, a parent-pid query and not a name
# pattern, so it cannot match the caller the way the wait of INC-001 did. Used as a second net
# behind the process group, for a descendant that left the group by calling setsid.
guard__descendants() {
  local pid="${1:?}" child
  for child in $(pgrep -P "$pid" 2>/dev/null); do
    guard__descendants "$child"
    printf '%s\n' "$child"
  done
}

# guard_members <pgid>
# The processes still in a group. `pgrep -g` is a group query, not a name pattern, so it cannot
# match the caller the way the wait of INC-001 did.
guard_members() {
  local pgid="${1:-}"
  [ -n "$pgid" ] || return 0
  pgrep -g "$pgid" 2>/dev/null
}

# guard_kill <pid> [grace_seconds] [recorded_identity] [recorded_pgid]
# Signals the group and the process, waits out the grace, then kills what is left.
#
# H1: when a recorded identity is given and no longer matches, the pid has been reused and the
# process wearing it is a stranger. The guard refuses to signal it. Returning 0 would be wrong too,
# since nothing was cleaned, so it returns 3 and cleanup reports it as a finding.
#
# H2: the group is swept **whether or not the leader is still alive**. An earlier version returned
# early when the leader was gone, which left behind exactly the case this is meant to catch -- a
# child that forked and exited, leaving a grandchild reparented to init but still in the group. That
# was found by writing the test, not by reading the function.
guard_kill() {
  local pid="${1:?guard_kill needs a pid}" grace="${2:-$GUARD_TERM_GRACE}"
  local want="${3:-}" pgid="${4:-}"
  local victims victim mine
  mine=$(ps -o pgid= -p "$$" 2>/dev/null | tr -d ' ')
  if [ -z "$pgid" ] || [ "$pgid" = "-" ]; then
    pgid=$(ps -o pgid= -p "$pid" 2>/dev/null | tr -d ' ')
  fi
  # Never signal our own group, and never group 0 or 1.
  if [ -n "$pgid" ] && { [ "$pgid" = "$mine" ] || [ "$pgid" -le 1 ] 2>/dev/null; }; then
    pgid=""
  fi
  if guard_alive "$pid"; then
    if [ -n "$want" ] && [ "$want" != "-" ] && ! guard_is_the_same_process "$pid" "$want"; then
      guard__log "pid $pid has been reused by another process; refusing to signal it"
      return 3
    fi
  fi
  victims=$(guard__descendants "$pid")
  [ -n "$pgid" ] && kill -TERM -- "-$pgid" 2>/dev/null
  for victim in $victims; do kill -TERM "$victim" 2>/dev/null; done
  guard_alive "$pid" && kill -TERM "$pid" 2>/dev/null
  local deadline=$(( $(guard__now) + grace ))
  while [ "$(guard__now)" -lt "$deadline" ]; do
    guard_alive "$pid" || { [ -z "$pgid" ] && break; [ -z "$(guard_members "$pgid")" ] && break; }
    sleep 1
  done
  [ -n "$pgid" ] && kill -KILL -- "-$pgid" 2>/dev/null
  for victim in $victims; do kill -KILL "$victim" 2>/dev/null; done
  guard_alive "$pid" && { kill -KILL "$pid" 2>/dev/null; sleep 1; }
  for victim in $(guard__descendants "$pid"); do kill -KILL "$victim" 2>/dev/null; done
  sleep 1
  guard_alive "$pid" && return 1
  [ -n "$pgid" ] && [ -n "$(guard_members "$pgid")" ] && {
    guard__log "process group $pgid still has members"
    return 1
  }
  return 0
}

# --- bounded waits ----------------------------------------------------------------------------
# Every one of these returns 124 on expiry, like timeout(1). None takes a process-name pattern.
#
# H3 of the independent review: a bounded wait whose predicate can block is not bounded. The loop
# only looks at its deadline between calls, so a single hung `grep` on a fifo, or a command waiting
# on a lock, holds the wait open for ever while the code reads as if it could not. Every predicate
# is therefore run through guard__run_bounded, which gives it its own deadline and kills it.

GUARD_PREDICATE_TIMEOUT="${GUARD_PREDICATE_TIMEOUT:-10}"

# guard__run_bounded <limit_seconds> <command> [args...]
# Runs the command with its own deadline. Returns its status, or 124 if it had to be killed.
# Works for a shell function as well as an external command, which timeout(1) cannot do.
guard__run_bounded() {
  local limit="${1:?}"; shift
  ( "$@" ) >/dev/null 2>&1 &
  local probe=$! waited=0
  # Tenths of a second: the deadline here is the predicate's, not the caller's poll interval.
  while kill -0 "$probe" 2>/dev/null; do
    if [ "$waited" -ge $(( limit * 10 )) ]; then
      kill -KILL "$probe" 2>/dev/null
      wait "$probe" 2>/dev/null
      guard__log "a predicate outlived its ${limit}s deadline and was killed: $*"
      return 124
    fi
    sleep 0.1
    waited=$((waited + 1))
  done
  wait "$probe"
}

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
    if guard__run_bounded "$GUARD_PREDICATE_TIMEOUT" "$@"; then return 0; fi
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
    # Bounded too: the path may be a fifo, where grep would never return.
    if [ -f "$path" ] && guard__run_bounded "$GUARD_PREDICATE_TIMEOUT" grep -aqF -- "$needle" "$path"; then
      return 0
    fi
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

# --- injection ------------------------------------------------------------------------------------
#
# There is none, and that is the design (D-038).
#
# H5 of the independent review: GUARD_ALLOW_YDOTOOL was a backdoor -- a document said the mechanism
# was withdrawn while an environment variable could bring it back. The variable, the daemon helpers
# and the focus check are removed rather than defaulted off, so there is no path to re-enable.
#
# H6: the focus check was unfixable in principle. Between reading which window has focus and
# sending a key, the focus can change; the window manager owes no one a lock. Any check of that
# shape is a race, which is the reason O-3 was chosen: a driver inside the game process has the
# game as its destination by construction, with no window involved.
#
# guard_refuse_injection exists so that a script reaching for the old mechanism fails loudly.
guard_refuse_injection() {
  guard__log "injection is not part of this harness: see D-038, the private host driver"
  return 2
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
  local failures=0 line label pid pgid identity rc
  local survivors="$GUARD_STATE_DIR/guard.survivors"
  : > "$survivors"
  if [ -s "$GUARD_REGISTRY" ]; then
    # Youngest first: a driver started after the game must stop before it.
    while read -r label pid pgid identity; do
      [ -n "${pid:-}" ] || continue
      guard_kill "$pid" "$GUARD_TERM_GRACE" "$identity" "$pgid"; rc=$?
      if [ "$rc" -ne 0 ]; then
        # H4: the registry used to be truncated whichever way the kills went, so a survivor was
        # forgotten -- the one case where remembering matters most. Entries that were not cleaned
        # are kept, and a reused pid is kept too so the next report can name it.
        printf '%s %s %s %s rc=%s\n' "$label" "$pid" "$pgid" "$identity" "$rc" >> "$survivors"
        guard__log "could not clean $label pid $pid (rc $rc)"
        failures=$((failures + 1))
      fi
    done < <(tac "$GUARD_REGISTRY")
  fi
  local socket
  for socket in ${GUARD_OWNED_SOCKETS:-}; do
    rm -f "$socket"
    if [ -e "$socket" ]; then
      printf 'socket %s\n' "$socket" >> "$survivors"
      guard__log "socket left behind: $socket"
      failures=$((failures + 1))
    fi
  done
  guard__stop_scopes || failures=$((failures + 1))
  if [ "$failures" -eq 0 ]; then
    : > "$GUARD_REGISTRY"
    rm -f "$survivors"
  else
    # The registry becomes the survivor list, so a later guard_report_leftovers still knows.
    cp -f "$survivors" "$GUARD_REGISTRY" 2>/dev/null || true
  fi
  GUARD_CLEANING=""
  [ "$failures" -eq 0 ] || return 1
  return 0
}

# guard_report_leftovers [shm_glob]
# A separate statement of fact for the end of a session: what of ours is still on the machine.
# Prints one line per finding and returns 1 when there is any.
guard_report_leftovers() {
  local shm_glob="${1:-/dev/shm/xenia_memory_*}" findings=0 socket path unit
  local label pid pgid identity rest
  if [ -n "${GUARD_REGISTRY:-}" ] && [ -s "$GUARD_REGISTRY" ]; then
    while read -r label pid pgid identity rest; do
      [ -n "${pid:-}" ] || continue
      case "$label" in socket) continue ;; esac
      if guard_is_the_same_process "$pid" "$identity"; then
        printf 'LEFTOVER: %s, process %s still alive\n' "$label" "$pid"
        findings=$((findings + 1))
      elif guard_alive "$pid"; then
        # H1 again, from the other side: the pid is taken, but by someone else. Reporting it as
        # ours would send the next reader to kill a stranger.
        printf 'NOTE: pid %s is now another process; %s was not cleaned but is gone\n' "$pid" "$label"
      fi
    done < "$GUARD_REGISTRY"
  fi
  for socket in ${GUARD_OWNED_SOCKETS:-}; do
    [ -e "$socket" ] && { printf 'LEFTOVER: socket %s\n' "$socket"; findings=$((findings + 1)); }
  done
  for unit in ${GUARD_OWNED_SCOPES:-}; do
    if guard__run_bounded 5 systemctl --user is-active --quiet "$unit"; then
      printf 'LEFTOVER: scope %s\n' "$unit"
      findings=$((findings + 1))
    fi
  done
  for path in $shm_glob; do
    [ -e "$path" ] || continue
    printf 'LEFTOVER: shared memory object %s\n' "$path"; findings=$((findings + 1))
  done
  [ "$findings" -eq 0 ] || return 1
  printf 'no leftovers\n'
  return 0
}
