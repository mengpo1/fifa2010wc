# shellcheck shell=bash
#
# Process lifecycle guard for the automated drive harness.
#
# Written after incident INC-001 (docs/INCIDENTS.md) and reworked after two independent reviews.
# Decisions D-037 and D-038.
#
# The contract, each clause with the function that keeps it and the case that proves it:
#
#   1. No wait may detect its own process. Waits take an exact pid, a file or a command; none takes
#      a process-name pattern. guard_pattern_is_self exists for the one case where a pattern is
#      unavoidable.
#   2. Every process started here is recorded with its exact pid, its group and its identity.
#      guard_spawn, in files/guard.procs.
#   3. Every wait has a deadline and returns 124 on expiry, as timeout(1) does.
#   4. Children are reaped on a normal return, on an error and on an interruption. The traps are
#      re-armed after a cleanup, because a session with more than one phase used to lose them.
#   5. A dedicated cgroup is the required mode. GUARD_SCOPE=require fails loudly when the scope
#      cannot be created; it never falls back silently to a process group.
#   6. Sockets and cgroup units are recorded on disk, not in a shell variable, so a command
#      substitution or a dead shell cannot lose them.
#   7. There is no injection. See the section at the end for why, and why no check could fix it.
#   8. A session refuses to open while an unresolved registry from a previous one exists.
#
# State on disk, under GUARD_STATE_DIR, one shape per file so nothing is ever mis-parsed:
#
#   guard.procs       proc label pid pgid identity     one line per process, five fields
#   guard.sockets     label path                       one line per socket, two fields
#   guard.scopes      label unit                       one line per cgroup scope, two fields
#   guard.unresolved  free text                        what a cleanup could not finish
#
# Sourced, not executed:  . tools/harness/drive_guard.sh
#
# Copyright (c) 2026 fifa2010wc project. BSD 3-Clause, see LICENSE.

GUARD_TERM_GRACE="${GUARD_TERM_GRACE:-5}"
GUARD_DEFAULT_TIMEOUT="${GUARD_DEFAULT_TIMEOUT:-300}"
GUARD_POLL="${GUARD_POLL:-1}"
GUARD_PREDICATE_TIMEOUT="${GUARD_PREDICATE_TIMEOUT:-10}"

# Clause 5. `require` is the mode for the owner's machine: a dedicated cgroup, or a loud failure.
# `off` is for the test sandbox, which has no systemd user session, and must be asked for by name.
GUARD_SCOPE="${GUARD_SCOPE:-require}"

# The field counts, so a case can check that what is documented is what is written. Reserve H7:
# the shapes used to differ between what guard_spawn wrote and what cleanup wrote back.
guard__procs_fields() { printf '5\n'; }
guard__sockets_fields() { printf '2\n'; }
guard__scopes_fields() { printf '2\n'; }

guard__now() { date +%s; }
guard__log() { printf 'guard: %s\n' "$*" >&2; }

# A label goes into a unit name and a registry column, so it may not carry a space or a slash.
guard__label_ok() {
  case "${1:-}" in
    '' | *[!A-Za-z0-9_.-]*) return 1 ;;
    *) return 0 ;;
  esac
}

# --- identity -----------------------------------------------------------------------------------
#
# Clause 2, and reserves H8 and H9. A pid is not an identity: the kernel reuses pids, so a recorded
# pid can name a different process by the time the guard signals it -- and that process may be the
# owner's. Field 22 of /proc/<pid>/stat is the start time in clock ticks since boot; a pid and a
# start time together are unique for the life of the machine.
#
# When the start time cannot be read, the identity is the word `unknown`, and `unknown` means the
# guard refuses to signal: an earlier version wrote `-` there and then skipped the identity check
# for such entries, which reopened the very hazard the check exists to close.

guard__identity() {
  local pid="${1:?}" stat
  stat=$(cat "/proc/$pid/stat" 2>/dev/null) || return 1
  # The comm field may contain spaces and parentheses, so count from the last ')'.
  printf '%s\n' "${stat##*) }" | awk '{print $20}'
}

guard_alive() { kill -0 "${1:?}" 2>/dev/null; }

# guard_is_the_same_process <pid> <recorded_identity>
# True only when the pid is alive and is still the process that was recorded. An identity of
# `unknown` is never the same process, by design.
guard_is_the_same_process() {
  local pid="${1:?}" want="${2:-}" now
  [ -n "$want" ] && [ "$want" != "unknown" ] || return 1
  guard_alive "$pid" || return 1
  now=$(guard__identity "$pid") || return 1
  [ "$now" = "$want" ]
}

# --- the session --------------------------------------------------------------------------------

# guard_begin <state_dir>
# Opens the registry and installs the traps. Clause 8: refuses while an unresolved registry exists,
# because opening over one would forget processes that are still alive.
guard_begin() {
  GUARD_STATE_DIR="${1:?guard_begin needs a state directory}"
  mkdir -p "$GUARD_STATE_DIR" || return 1
  GUARD_PROCS="$GUARD_STATE_DIR/guard.procs"
  GUARD_SOCKETS="$GUARD_STATE_DIR/guard.sockets"
  GUARD_SCOPES="$GUARD_STATE_DIR/guard.scopes"
  GUARD_UNRESOLVED="$GUARD_STATE_DIR/guard.unresolved"
  if [ -s "$GUARD_PROCS" ] || [ -s "$GUARD_SOCKETS" ] || [ -s "$GUARD_SCOPES" ] ||
     [ -s "$GUARD_UNRESOLVED" ]; then
    guard__log "an unresolved registry is in $GUARD_STATE_DIR; inspect it, then guard_resolve"
    guard__log "  processes: $(wc -l < "$GUARD_PROCS" 2>/dev/null || echo 0), sockets: $(wc -l < "$GUARD_SOCKETS" 2>/dev/null || echo 0), scopes: $(wc -l < "$GUARD_SCOPES" 2>/dev/null || echo 0)"
    return 2
  fi
  : > "$GUARD_PROCS"; : > "$GUARD_SOCKETS"; : > "$GUARD_SCOPES"
  rm -f "$GUARD_UNRESOLVED"
  # BASHPID and not $$: inside a subshell $$ still holds the parent's pid, so a cleanup guarded on
  # $$ would also run when a command substitution ends -- and would kill the process that
  # substitution had just started.
  GUARD_OWNER_PID="${BASHPID:-$$}"
  GUARD_SESSION_ID="${GUARD_SESSION_ID:-$GUARD_OWNER_PID-$(guard__now)}"
  GUARD_CLOSED=""
  guard__arm_traps
  return 0
}

guard__arm_traps() {
  # Clause 4. Re-armable: a cleanup between two phases used to leave the session with no handler at
  # all, so the second phase's children outlived it -- INC-001 through the API written to stop it.
  trap 'guard_cleanup' EXIT
  trap 'guard__log "interrupted"; guard_cleanup; exit 130' INT
  trap 'guard__log "terminated"; guard_cleanup; exit 143' TERM
}

guard__require_begun() {
  if [ -z "${GUARD_PROCS:-}" ]; then
    guard__log "guard_begin was never called"
    return 1
  fi
  return 0
}

# guard_resolve
# Declares a previous session's leftovers dealt with. Deliberately a separate, explicit step: it is
# the only way past clause 8, and it should be taken after looking, not reflexively.
guard_resolve() {
  local dir="${1:-${GUARD_STATE_DIR:-}}"
  [ -n "$dir" ] || { guard__log "guard_resolve needs a state directory"; return 1; }
  rm -f "$dir/guard.procs" "$dir/guard.sockets" "$dir/guard.scopes" "$dir/guard.unresolved"
  guard__log "the registry in $dir is declared resolved"
  return 0
}

# guard_end
# Closes the session: cleans up and disarms the traps for good.
guard_end() {
  guard_cleanup
  local rc=$?
  GUARD_CLOSED=1
  trap - EXIT INT TERM
  return $rc
}

# --- the dedicated cgroup -----------------------------------------------------------------------
#
# A process group is portable and needs nothing, but a descendant can leave it by calling setsid,
# and once its leader is dead the guard cannot prove the group is still the one it created -- a pgid
# is recycled like a pid. A transient systemd scope puts the whole subtree in its own cgroup, and
# stopping the unit kills everything in it whatever it did with its session. `systemd-run --user`
# needs no privilege and changes no system setting.
#
# Reserve H14: the scope is required, and a scope that cannot be created is a failure, never a
# silent downgrade. The availability test is now acted upon; an earlier version computed it and
# threw the result away, so the scope branch was taken even with no user session, systemd-run
# failed, and the registry recorded the dead launcher.

guard__scope_wanted() { [ "$GUARD_SCOPE" = "require" ]; }

guard__scope_available() {
  command -v systemd-run >/dev/null 2>&1 || return 1
  command -v systemctl >/dev/null 2>&1 || return 1
  guard__run_bounded 5 systemctl --user is-system-running >/dev/null 2>&1 || return 1
  return 0
}

guard__record_scope() {
  printf '%s %s\n' "$1" "$2" >> "$GUARD_SCOPES"
}

# guard__stop_scopes — stops every scope this session created. Non-zero if one survives.
guard__stop_scopes() {
  [ -s "${GUARD_SCOPES:-/dev/null}" ] || return 0
  local label unit failures=0
  while read -r label unit; do
    [ -n "${unit:-}" ] || continue
    guard__run_bounded 15 systemctl --user stop "$unit" >/dev/null 2>&1 || true
    if guard__run_bounded 5 systemctl --user is-active --quiet "$unit"; then
      guard__log "scope still active: $unit"
      printf 'scope %s still active\n' "$unit" >> "$GUARD_UNRESOLVED"
      failures=$((failures + 1))
    fi
  done < "$GUARD_SCOPES"
  [ "$failures" -eq 0 ] && : > "$GUARD_SCOPES"
  [ "$failures" -eq 0 ] || return 1
  return 0
}

# --- sockets ------------------------------------------------------------------------------------

# guard_register_socket <label> <path>
# Clause 6. Without this the rule about sockets was vacuous: nothing ever wrote the list that
# cleanup read, so the private drive's socket -- the one artefact this harness adds to the
# filesystem -- was tracked by nothing.
guard_register_socket() {
  guard__require_begun || return 1
  local label="${1:?}" path="${2:?}"
  guard__label_ok "$label" || { guard__log "not a usable label: $label"; return 1; }
  printf '%s %s\n' "$label" "$path" >> "$GUARD_SOCKETS"
  return 0
}

# --- spawning -----------------------------------------------------------------------------------

# guard_spawn <label> <log_path|-> <command> [args...]
# Starts the command in its own container, records it, sets GUARD_LAST_PID and prints the pid.
#
# The command is checked for existence first, and the wrapper reports a failed exec, because an
# earlier version returned success whichever way the exec went: the pid file is written before the
# exec, so a missing binary still produced a registered pid and a caller could not tell "started"
# from "never ran". That is the defect the incident record ascribes to a test.
#
# The log argument is not a convenience. A child inheriting this shell's standard output holds the
# write end of the pipe a `pid=$(guard_spawn ...)` reads, so the substitution blocks until the child
# exits -- a launcher that hangs for as long as the thing it launched.
guard_spawn() {
  guard__require_begun || return 1
  local label="${1:?guard_spawn needs a label}"
  local log="${2:?guard_spawn needs a log path, or - to discard}"
  shift 2
  guard__label_ok "$label" || { guard__log "not a usable label: $label"; return 1; }
  command -v "$1" >/dev/null 2>&1 || {
    guard__log "not a command: $1"
    return 1
  }
  local work pidfile failfile
  work=$(mktemp -d "$GUARD_STATE_DIR/spawn.XXXXXX") || return 1
  pidfile="$work/pid"; failfile="$work/exec_failed"
  local unit="" wrapped=0
  # The wrapper writes its own pid and then execs, so the recorded pid is the final process and, in
  # the fallback mode, leads its group. The `|| echo` after exec runs only when exec failed, exec
  # having replaced the process otherwise.
  #
  # It is a file and not a `bash -c` string because systemd-run puts the command line through
  # systemd's own expansion, where `$$` means a literal dollar sign: the pid file then contained
  # "$" and the registry recorded "$" as a pid. Found by the real cgroup confinement test.
  local wrapper="$work/wrapper.sh"
  cat > "$wrapper" <<'WRAPPER'
printf '%s\n' "$$" > "$1"
fail="$2"
shift 2
exec "$@" || printf '%s\n' "$?" > "$fail"
WRAPPER
  if guard__scope_wanted; then
    if ! guard__scope_available; then
      guard__log "a dedicated cgroup is required and no user session manager answers;"
      guard__log "  refusing to fall back to a process group (set GUARD_SCOPE=off to ask for that)"
      rm -rf "$work"
      return 3
    fi
    unit="wc2010-drive-${GUARD_SESSION_ID}-${label}-$$.scope"
    if [ "$log" = "-" ]; then
      systemd-run --user --scope --quiet --collect --unit="$unit" -- \
        bash "$wrapper" "$pidfile" "$failfile" "$@" </dev/null >/dev/null 2>&1 &
    else
      systemd-run --user --scope --quiet --collect --unit="$unit" -- \
        bash "$wrapper" "$pidfile" "$failfile" "$@" </dev/null >>"$log" 2>&1 &
    fi
    guard__record_scope "$label" "$unit"
    wrapped=1
  elif command -v setsid >/dev/null 2>&1; then
    if [ "$log" = "-" ]; then
      setsid bash "$wrapper" "$pidfile" "$failfile" "$@" </dev/null >/dev/null 2>&1 &
    else
      setsid bash "$wrapper" "$pidfile" "$failfile" "$@" </dev/null >>"$log" 2>&1 &
    fi
    wrapped=1
  else
    guard__log "no setsid: the child shares this process group, so a descendant may escape cleanup"
    if [ "$log" = "-" ]; then
      "$@" </dev/null >/dev/null 2>&1 &
    else
      "$@" </dev/null >>"$log" 2>&1 &
    fi
    GUARD_LAST_PID=$!
  fi
  if [ "$wrapped" = "1" ]; then
    local tries=0
    while [ ! -s "$pidfile" ] && [ "$tries" -lt 50 ]; do sleep 0.1; tries=$((tries + 1)); done
    GUARD_LAST_PID=$(cat "$pidfile" 2>/dev/null || echo "")
    if [ -z "$GUARD_LAST_PID" ]; then
      guard__log "$label never reported a pid; treating the spawn as failed"
      [ -n "$unit" ] && guard__run_bounded 10 systemctl --user stop "$unit" >/dev/null 2>&1
      rm -rf "$work"
      return 1
    fi
  fi
  local pgid identity
  identity=$(guard__identity "$GUARD_LAST_PID" 2>/dev/null) || identity="unknown"
  [ -n "$identity" ] || identity="unknown"
  if [ "$wrapped" = "1" ]; then
    # setsid made the wrapper a session and group leader before it exec'd, so the group id IS the
    # pid, by construction. Asking ps instead lost it for any short-lived process -- the group was
    # recorded as `unknown` precisely when a reparented descendant most needed reaching.
    pgid="$GUARD_LAST_PID"
  else
    pgid="unknown"
  fi
  case "$GUARD_LAST_PID" in
    '' | *[!0-9]*)
      guard__log "$label reported '$GUARD_LAST_PID' instead of a pid; treating the spawn as failed"
      [ -n "$unit" ] && guard__run_bounded 10 systemctl --user stop "$unit" >/dev/null 2>&1
      rm -rf "$work"
      return 1
      ;;
  esac
  printf 'proc %s %s %s %s\n' "$label" "$GUARD_LAST_PID" "$pgid" "$identity" >> "$GUARD_PROCS"
  # A failed exec is visible for a moment; look for it before reporting success.
  local waited=0
  while [ "$waited" -lt 5 ] && [ ! -s "$failfile" ] && ! guard_alive "$GUARD_LAST_PID"; do
    sleep 0.1; waited=$((waited + 1))
  done
  if [ -s "$failfile" ]; then
    guard__log "$label could not be executed (status $(cat "$failfile"))"
    rm -rf "$work"
    return 1
  fi
  rm -rf "$work"
  printf '%s\n' "$GUARD_LAST_PID"
  return 0
}

guard_registered_pids() {
  guard__require_begun || return 1
  [ -s "$GUARD_PROCS" ] || return 0
  awk '{print $3}' "$GUARD_PROCS"
}

# --- killing ------------------------------------------------------------------------------------

# guard_members <pgid> — the processes still in a group. A group query, not a name pattern.
guard_members() {
  local pgid="${1:-}"
  case "$pgid" in '' | unknown) return 0 ;; esac
  pgrep -g "$pgid" 2>/dev/null
}

guard__descendants() {
  local pid="${1:?}" child
  for child in $(pgrep -P "$pid" 2>/dev/null); do
    guard__descendants "$child"
    printf '%s\n' "$child"
  done
}

# guard_kill <pid> [grace] [identity] [pgid]
#
# Reserves H8 and H9. The identity must be known and must match, or nothing is signalled: the pid
# may have been recycled by one of the owner's processes. And a process group is only signalled
# while its leader is alive and verified -- a pgid whose leader is gone cannot be proved to be the
# group this guard created, and group-killing it could reach a stranger's whole session. That
# residual case is the reason the dedicated cgroup is the required mode: stopping a unit needs no
# such proof.
guard_kill() {
  local pid="${1:?guard_kill needs a pid}" grace="${2:-$GUARD_TERM_GRACE}"
  local want="${3:-}" pgid="${4:-}"
  case "$pid" in '' | *[!0-9]*) guard__log "not a pid: $pid"; return 4 ;; esac
  guard_alive "$pid" || return 0
  if ! guard_is_the_same_process "$pid" "$want"; then
    if [ "$want" = "unknown" ] || [ -z "$want" ]; then
      guard__log "pid $pid has no recorded identity; refusing to signal it"
    else
      guard__log "pid $pid has been reused by another process; refusing to signal it"
    fi
    return 3
  fi
  # The group is ours only while its leader is this very process.
  local group_is_ours=0
  if [ -n "$pgid" ] && [ "$pgid" != "unknown" ] && [ "$pgid" = "$pid" ]; then
    group_is_ours=1
  fi
  local victims victim
  victims=$(guard__descendants "$pid")
  [ "$group_is_ours" = 1 ] && kill -TERM -- "-$pgid" 2>/dev/null
  for victim in $victims; do kill -TERM "$victim" 2>/dev/null; done
  kill -TERM "$pid" 2>/dev/null
  local deadline=$(( $(guard__now) + grace ))
  while guard_alive "$pid" && [ "$(guard__now)" -lt "$deadline" ]; do sleep 1; done
  [ "$group_is_ours" = 1 ] && kill -KILL -- "-$pgid" 2>/dev/null
  for victim in $victims; do kill -KILL "$victim" 2>/dev/null; done
  guard_alive "$pid" && { kill -KILL "$pid" 2>/dev/null; sleep 1; }
  # A second sweep: a child started between the two passes would otherwise survive its parent.
  for victim in $(guard__descendants "$pid"); do kill -KILL "$victim" 2>/dev/null; done
  if [ "$group_is_ours" = 1 ]; then
    sleep 1
    kill -KILL -- "-$pgid" 2>/dev/null
  fi
  guard_alive "$pid" && return 1
  if [ "$group_is_ours" = 1 ] && [ -n "$(guard_members "$pgid")" ]; then
    guard__log "process group $pgid still has members"
    return 1
  fi
  return 0
}

# --- bounded waits ------------------------------------------------------------------------------
#
# Clause 3. Every one returns 124 on expiry. Reserve H3: a bounded wait whose predicate can block is
# not bounded, so every predicate runs under its own deadline. Reserve H10: the predicate runs in
# its own process group and the group is killed, because killing only the subshell orphaned whatever
# the predicate had forked -- unregistered, and reported by nothing.

# guard__run_bounded <limit_seconds> <command> [args...]
#
# A subshell, not `setsid bash -c exec`: the predicate may be a shell function, which a fresh bash
# cannot see. An earlier version exec'd it in a new session, so a function predicate failed
# instantly instead of blocking -- and the case meant to prove that a blocking predicate is killed
# passed for the wrong reason. Reserve H10 is kept all the same by walking the subshell's
# descendants and killing them deepest first.
guard__run_bounded() {
  local limit="${1:?}"; shift
  ( "$@" ) >/dev/null 2>&1 &
  local probe=$! waited=0 victim
  while kill -0 "$probe" 2>/dev/null; do
    if [ "$waited" -ge $(( limit * 10 )) ]; then
      for victim in $(guard__descendants "$probe"); do kill -KILL "$victim" 2>/dev/null; done
      kill -KILL "$probe" 2>/dev/null
      wait "$probe" 2>/dev/null
      # A second sweep: a descendant started between the walk and the kill would survive otherwise.
      for victim in $(guard__descendants "$probe"); do kill -KILL "$victim" 2>/dev/null; done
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
    [ "$(guard__now)" -lt "$deadline" ] || {
      guard__log "wait on pid $pid expired after ${limit}s"; return 124; }
    sleep "$GUARD_POLL"
  done
  return 0
}

# guard_wait_until <timeout_seconds> <command> [args...]
# The predicate's own deadline is capped by the time left, so the effective bound is the one asked
# for rather than the sum of the two.
guard_wait_until() {
  local limit="${1:?}"; shift
  local deadline=$(( $(guard__now) + limit ))
  while :; do
    local left=$(( deadline - $(guard__now) ))
    [ "$left" -gt 0 ] || { guard__log "wait expired after ${limit}s: $*"; return 124; }
    local cap="$GUARD_PREDICATE_TIMEOUT"
    [ "$cap" -le "$left" ] || cap="$left"
    if guard__run_bounded "$cap" "$@"; then return 0; fi
    [ "$(guard__now)" -lt "$deadline" ] || { guard__log "wait expired after ${limit}s: $*"; return 124; }
    sleep "$GUARD_POLL"
  done
}

# guard_wait_file <path> <fixed_string> <timeout> [watch_pid]
# Returns 125 when the watched process dies first: what is being waited for can no longer arrive.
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
    [ "$(guard__now)" -lt "$deadline" ] || {
      guard__log "wait for '$needle' expired after ${limit}s"; return 124; }
    sleep "$GUARD_POLL"
  done
}

# guard_pattern_is_self <pattern>
# True when the pattern matches this shell's own command line. Clause 1: a wait built on a
# process-name pattern must consult this first, or it may wait for itself for ever -- which is
# exactly what two shells of INC-001 did for eight hours.
guard_pattern_is_self() {
  local pattern="${1:?}" self
  self=$(tr '\0' ' ' < "/proc/$$/cmdline" 2>/dev/null) || self=""
  case "$self" in *"$pattern"*) return 0 ;; esac
  return 1
}

# --- injection ----------------------------------------------------------------------------------
#
# There is none, and that is the design (D-038).
#
# An environment variable used to be able to bring the old mechanism back, which made the written
# withdrawal worth nothing; the variable, the daemon helpers and the focus check are removed rather
# than defaulted off. And the focus check could not have been repaired: between reading which window
# has focus and sending a key, the focus can change, and no window manager owes anyone a lock. That
# is why driving goes through a driver inside the game process, which has the game as its
# destination by construction.
guard_refuse_injection() {
  guard__log "injection is not part of this harness: see D-038, the private host driver"
  return 2
}

# --- cleanup ------------------------------------------------------------------------------------

# guard_cleanup
# Kills every recorded process youngest first, stops the scopes, removes the sockets it was given,
# and keeps whatever it could not finish. Returns non-zero when anything is left.
#
# Reserve H12: the registry is not truncated when a kill fails. Entries that were not cleaned stay,
# with their reason in guard.unresolved, and clause 8 then refuses to open the next session over
# them.
guard_cleanup() {
  [ -n "${GUARD_PROCS:-}" ] || return 0
  # Only the shell that opened the registry may close it; a subshell inherits this trap.
  [ "${BASHPID:-$$}" = "${GUARD_OWNER_PID:-}" ] || return 0
  [ -z "${GUARD_CLEANING:-}" ] || return 0
  GUARD_CLEANING=1
  local failures=0 kind label pid pgid identity rc
  local kept="$GUARD_STATE_DIR/guard.procs.kept"
  : > "$kept"
  if [ -s "$GUARD_PROCS" ]; then
    # Youngest first: a driver started after the game must stop before it.
    while read -r kind label pid pgid identity; do
      [ "$kind" = "proc" ] || continue
      [ -n "${pid:-}" ] || continue
      guard_kill "$pid" "$GUARD_TERM_GRACE" "$identity" "$pgid"; rc=$?
      if [ "$rc" -ne 0 ]; then
        printf '%s %s %s %s %s\n' "$kind" "$label" "$pid" "$pgid" "$identity" >> "$kept"
        printf 'process %s pid %s not cleaned, rc %s\n' "$label" "$pid" "$rc" >> "$GUARD_UNRESOLVED"
        guard__log "could not clean $label pid $pid (rc $rc)"
        failures=$((failures + 1))
      fi
    done < <(tac "$GUARD_PROCS")
  fi
  mv -f "$kept" "$GUARD_PROCS"
  if [ -s "$GUARD_SOCKETS" ]; then
    local socket_kept="$GUARD_STATE_DIR/guard.sockets.kept"
    : > "$socket_kept"
    while read -r label path; do
      [ -n "${path:-}" ] || continue
      rm -f "$path"
      if [ -e "$path" ]; then
        printf '%s %s\n' "$label" "$path" >> "$socket_kept"
        printf 'socket %s left behind\n' "$path" >> "$GUARD_UNRESOLVED"
        guard__log "socket left behind: $path"
        failures=$((failures + 1))
      fi
    done < "$GUARD_SOCKETS"
    mv -f "$socket_kept" "$GUARD_SOCKETS"
  fi
  guard__stop_scopes || failures=$((failures + 1))
  GUARD_CLEANING=""
  # Clause 4: re-armed, unless the session is being closed for good by guard_end.
  [ -n "${GUARD_CLOSED:-}" ] || guard__arm_traps
  [ "$failures" -eq 0 ] || return 1
  return 0
}

# guard_report_leftovers [shm_glob]
# A statement of fact for the end of a session: what of ours is still on the machine. Prints one
# line per finding and returns 1 when there is any.
guard_report_leftovers() {
  local shm_glob="${1:-/dev/shm/xenia_memory_*}" findings=0
  local kind label pid pgid identity path unit
  if [ -n "${GUARD_PROCS:-}" ] && [ -s "$GUARD_PROCS" ]; then
    while read -r kind label pid pgid identity; do
      [ "$kind" = "proc" ] || continue
      [ -n "${pid:-}" ] || continue
      if guard_is_the_same_process "$pid" "$identity"; then
        printf 'LEFTOVER: %s, process %s still alive\n' "$label" "$pid"
        findings=$((findings + 1))
      elif guard_alive "$pid"; then
        # The pid is taken, but the identity says not by us. Reporting it as ours would send the
        # next reader to kill a stranger; claiming it is gone would be an assertion on no evidence,
        # so the group is consulted before saying anything of the sort.
        if [ -n "$(guard_members "$pgid")" ]; then
          printf 'LEFTOVER: %s, pid %s is another process but group %s still has members\n' \
            "$label" "$pid" "$pgid"
          findings=$((findings + 1))
        else
          printf 'NOTE: %s pid %s is now another process, and its group is empty\n' "$label" "$pid"
        fi
      elif [ -n "$(guard_members "$pgid")" ]; then
        printf 'LEFTOVER: %s, process %s is gone but group %s still has members\n' \
          "$label" "$pid" "$pgid"
        findings=$((findings + 1))
      fi
    done < "$GUARD_PROCS"
  fi
  if [ -n "${GUARD_SOCKETS:-}" ] && [ -s "$GUARD_SOCKETS" ]; then
    while read -r label path; do
      [ -n "${path:-}" ] || continue
      [ -e "$path" ] && { printf 'LEFTOVER: socket %s (%s)\n' "$path" "$label"; findings=$((findings + 1)); }
    done < "$GUARD_SOCKETS"
  fi
  if [ -n "${GUARD_SCOPES:-}" ] && [ -s "$GUARD_SCOPES" ]; then
    while read -r label unit; do
      [ -n "${unit:-}" ] || continue
      if guard__run_bounded 5 systemctl --user is-active --quiet "$unit"; then
        printf 'LEFTOVER: scope %s (%s)\n' "$unit" "$label"
        findings=$((findings + 1))
      fi
    done < "$GUARD_SCOPES"
  fi
  for path in $shm_glob; do
    [ -e "$path" ] || continue
    printf 'LEFTOVER: shared memory object %s\n' "$path"; findings=$((findings + 1))
  done
  [ "$findings" -eq 0 ] || return 1
  printf 'no leftovers\n'
  return 0
}
