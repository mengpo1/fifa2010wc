# shellcheck shell=bash
#
# The reduced drive harness. Decision D-039.
#
# It does four things: it **creates**, it **records**, it **stops**, and it **observes**. Nothing
# else. The lifecycle of anything it starts belongs to systemd.
#
# What it cannot do, by construction rather than by policy -- there is no code for any of it:
#
#   * send a signal to a process id;
#   * send a signal to a process group;
#   * walk descendants in order to terminate them;
#   * delete a file or a socket;
#   * fall back to a weaker confinement when a cgroup cannot be had.
#
# That list is the whole point. Three independent reviews of the previous harness each found at
# least one path by which it reported a clean machine over a process it had left running, and the
# last defect found had been *created* by the fix for the one before it. The difficulty was not a
# run of clumsiness: proving in a shell that a pid, a process group, a unit and an inode are still
# the ones recorded needs guarantees a script cannot hold. So the proofs are no longer attempted --
# a transient systemd scope holds the subtree, `systemctl stop` ends it, and this file only ever
# asks systemd what is true.
#
# The deadline is carried by systemd too, through RuntimeMaxSec on the scope, so it survives the
# death of whatever script asked for the launch. Measured on this machine: a scope with
# RuntimeMaxSec=3 running `sleep 60` was inactive with an empty cgroup six seconds later.
#
# State on disk, under GUARD_STATE_DIR, one shape per file:
#
#   guard.intents     label unit        the INTENTION to create, written BEFORE creating
#   guard.units       label unit        a scope that was created
#   guard.watch       label path        a resource to observe and never touch
#   guard.unresolved  free text         what could not be established
#
# The intents file is the safety property that matters most. If this shell dies between asking for a
# scope and recording it, the next session still finds the intention, refuses to open, and a person
# can look. Nothing is inferred from silence.
#
# Sourced, not executed:  . tools/harness/drive_guard.sh
#
# Copyright (c) 2026 fifa2010wc project. BSD 3-Clause, see LICENSE.

# How long to wait for a stop to finish before reporting the state as it stands. A scope's own
# TimeoutStopSec is typically 90s; this is the harness's patience, not a second deadline.
GUARD_STOP_WAIT="${GUARD_STOP_WAIT:-100}"
# How long to let the stop request itself take. Separate from the patience above, and bounded,
# because the stop phase counts against the trial's total.
GUARD_STOP_ASK_TIMEOUT="${GUARD_STOP_ASK_TIMEOUT:-20}"
GUARD_POLL="${GUARD_POLL:-1}"
# A deadline above this is almost certainly a mistake, and one below five seconds cannot be a run.
GUARD_MAX_SECONDS_CEILING="${GUARD_MAX_SECONDS_CEILING:-3600}"
# systemd's own stop phase, asked for explicitly. Its default on this machine is 1min 30s, measured,
# which would put a stop outside a five-minute budget on its own. Check (4) of the pre-flight.
GUARD_UNIT_STOP_TIMEOUT="${GUARD_UNIT_STOP_TIMEOUT:-20}"
GUARD_ASK_TIMEOUT="${GUARD_ASK_TIMEOUT:-10}"

guard__now() { date +%s; }

# --- writing to the registry ---------------------------------------------------------------------
#
# Every write is checked. The fourth review found that none of them was: with the state directory
# unwritable -- a full disk, a quota, a read-only filesystem, the wrong owner -- guard_begin returned
# 0, guard_launch returned 0 and printed a unit name, a real scope ran, and the harness reported "no
# leftovers" over it with nothing on disk naming it. That is deterministic, not a race, and it voids
# the one property this architecture rests on.
#
# A failed write sets GUARD_BROKEN. Nothing afterwards may report success: a harness that cannot
# write its registry cannot know what it started.
guard__append() {
  local file="${1:?}" line="${2:?}"
  if ! printf '%s\n' "$line" >> "$file" 2>/dev/null; then
    GUARD_BROKEN="cannot append to $file"
    guard__log "$GUARD_BROKEN"
    return 1
  fi
  # Read back: a write that returns success on a full filesystem is not unheard of.
  if ! grep -qxF "$line" "$file" 2>/dev/null; then
    GUARD_BROKEN="wrote to $file and could not read it back"
    guard__log "$GUARD_BROKEN"
    return 1
  fi
  return 0
}

# guard__replace <from> <to> — moves a rewritten registry file into place, checked.
#
# Check (6) of the pre-flight: guard_close's own writes and replacements were not checked, so a
# failure there lost the very list of what had survived.
guard__replace() {
  local from="${1:?}" to="${2:?}"
  if ! mv -f "$from" "$to" 2>/dev/null; then
    GUARD_BROKEN="cannot replace $to"
    guard__log "$GUARD_BROKEN"
    return 1
  fi
  return 0
}

guard__truncate() {
  local file="${1:?}"
  if ! : > "$file" 2>/dev/null; then
    GUARD_BROKEN="cannot write $file"
    guard__log "$GUARD_BROKEN"
    return 1
  fi
  return 0
}

# guard_broken — true when the registry could not be trusted at some point in this session.
guard_broken() { [ -n "${GUARD_BROKEN:-}" ]; }
guard__log() { printf 'guard: %s\n' "$*" >&2; }

# A label goes into a unit name and a registry column, so it may hold no space and no slash.
guard__label_ok() {
  case "${1:-}" in
    '' | *[!A-Za-z0-9_.-]*) return 1 ;;
    *) return 0 ;;
  esac
}

# --- asking systemd ----------------------------------------------------------------------------

guard__ask() {
  local limit="${1:?}"; shift
  # timeout(1) does the bounding, so this file sends no signal of its own -- not even to its own
  # systemctl client. It returns 124 on expiry, which is what the caller wants to see, and an expiry
  # here means `unknown`: ending a query tells us nothing about systemd's job.
  command -v timeout >/dev/null 2>&1 || return 1
  # -k, or this is not bounded at all: plain timeout sends SIGTERM and then waits for ever, so a
  # client that ignores it holds the wait open. Found by the fourth review.
  timeout -k 2 "$limit" "$@" 2>/dev/null | head -1 | tr -d '\r\n'
  local rc=${PIPESTATUS[0]}
  printf '\n'
  return "$rc"
}

# guard__timespan_seconds <systemd timespan> — prints the number of whole seconds, or nothing.
#
# systemd humanises its times: 9s, 1min, 1min 30s, 3min 30s, 5min -- measured on this machine. So a
# deadline read back cannot be compared to the requested number without parsing it, and the harness
# used to settle for "not empty and not infinity", which cannot tell 5 minutes from 5 seconds.
#
# Anything with a sub-second component, or a token this does not know, prints nothing: an answer
# that cannot be read exactly is not an answer.
guard__timespan_seconds() {
  local span="${1:-}" total=0 token value
  case "$span" in '' | infinity | '[not set]') return 1 ;; esac
  for token in $span; do
    case "$token" in
      *h)   value=${token%h};    case "$value" in ''|*[!0-9]*) return 1 ;; esac; total=$(( total + value * 3600 )) ;;
      *min) value=${token%min};  case "$value" in ''|*[!0-9]*) return 1 ;; esac; total=$(( total + value * 60 )) ;;
      *ms)  return 1 ;;
      *us)  return 1 ;;
      *s)   value=${token%s};    case "$value" in ''|*[!0-9]*) return 1 ;; esac; total=$(( total + value )) ;;
      *)    return 1 ;;
    esac
  done
  printf '%s\n' "$total"
  return 0
}

# guard__unit_is_ours <unit> — true only for a unit this session named.
#
# Check (5) of the pre-flight: a stop may only ever target a unit belonging to this session. Without
# it, a corrupted registry line or a mistaken argument could stop something of the owner's.
guard__unit_is_ours() {
  local unit="${1:-}"
  [ -n "${GUARD_SESSION_ID:-}" ] || return 1
  case "$unit" in
    "wc2010-drive-${GUARD_SESSION_ID}-"*.scope) return 0 ;;
    *) return 1 ;;
  esac
}

# guard_manager_ready — whether this user's manager can be asked to create a scope.
#
# Not `is-system-running`: that is a health report, and it prints `degraded` and exits 1 whenever any
# user unit is in `failed` -- a manager perfectly able to create scopes. The fourth review hit it by
# accident and every launch was refused, while the real-cgroup suite skipped green having run
# nothing. What is wanted is a capability question, so the manager's own version is asked for: a
# non-empty answer means it is there and talking.
guard_manager_ready() {
  command -v systemd-run >/dev/null 2>&1 || return 1
  command -v systemctl >/dev/null 2>&1 || return 1
  command -v timeout >/dev/null 2>&1 || return 1
  local version
  version=$(guard__ask 5 systemctl --user show -p Version --value) || return 1
  case "$version" in '' | '[not set]') return 1 ;; esac
  return 0
}

# guard_scope_state <unit> — prints `active`, `stopped` or `unknown`.
#
# `is-active` is not used: it answers 3 for a unit in state `deactivating`, which is a stop still
# running with live processes inside. The state is read by name, and the cgroup's own task count is
# consulted, so `stopped` means two things at once -- not running, and nothing left in it.
guard_scope_state() {
  local unit="${1:?}" state tasks
  command -v systemctl >/dev/null 2>&1 || { printf 'unknown\n'; return 0; }
  state=$(guard__ask "$GUARD_ASK_TIMEOUT" systemctl --user show -p ActiveState --value "$unit") || {
    printf 'unknown\n'; return 0; }
  case "$state" in
    active | activating | deactivating | reloading | refreshing) printf 'active\n'; return 0 ;;
    inactive | failed) ;;
    *) printf 'unknown\n'; return 0 ;;
  esac
  tasks=$(guard__ask "$GUARD_ASK_TIMEOUT" systemctl --user show -p TasksCurrent --value "$unit") || {
    printf 'unknown\n'; return 0; }
  case "$tasks" in
    '' | '[not set]' | 0) printf 'stopped\n' ;;
    *[!0-9]*)             printf 'unknown\n' ;;
    *)                    printf 'active\n' ;;
  esac
  return 0
}

# --- the session --------------------------------------------------------------------------------

guard_begin() {
  local dir="${1:?guard_begin needs a state directory}"
  mkdir -p "$dir" || return 1
  local intents="$dir/guard.intents" units="$dir/guard.units"
  local watch="$dir/guard.watch" unresolved="$dir/guard.unresolved"
  local stale=0 leftover
  for leftover in "$dir"/guard.*.kept "$dir"/ask.*; do
    [ -e "$leftover" ] && stale=1
  done
  if [ -s "$intents" ] || [ -s "$units" ] || [ -s "$watch" ] || [ -s "$unresolved" ] ||
     [ "$stale" = "1" ]; then
    guard__log "an unresolved registry is in $dir; look at it, then guard_resolve"
    guard__log "  intents: $(wc -l < "$intents" 2>/dev/null || echo 0), units: $(wc -l < "$units" 2>/dev/null || echo 0), watched: $(wc -l < "$watch" 2>/dev/null || echo 0)"
    return 2
  fi
  # Proved writable before anything is promised. A directory that cannot be written makes every
  # record below a fiction, and the harness would then report a clean machine over whatever it
  # started.
  local probe="$dir/.writable.$$"
  if ! printf 'x\n' > "$probe" 2>/dev/null || ! grep -qx x "$probe" 2>/dev/null; then
    rm -f "$probe" 2>/dev/null
    guard__log "the state directory $dir cannot be written; refusing to open a session"
    return 1
  fi
  rm -f "$probe"
  GUARD_STATE_DIR="$dir"
  GUARD_INTENTS="$intents"; GUARD_UNITS="$units"
  GUARD_WATCH="$watch"; GUARD_UNRESOLVED="$unresolved"
  GUARD_BROKEN=""
  guard__truncate "$GUARD_INTENTS" || return 1
  guard__truncate "$GUARD_UNITS" || return 1
  guard__truncate "$GUARD_WATCH" || return 1
  rm -f "$GUARD_UNRESOLVED"
  GUARD_OWNER_PID="${BASHPID:-$$}"
  GUARD_SESSION_ID="${GUARD_SESSION_ID:-$GUARD_OWNER_PID-$(guard__now)}"
  GUARD_CLOSED=""
  guard__arm_traps
  return 0
}

guard__arm_traps() {
  trap 'guard_close' EXIT
  # guard_end and not guard_close: the handler used to close, then `exit` fired the re-armed EXIT
  # trap and closed again, stopping every unit twice and duplicating every finding.
  trap 'guard__log "interrupted"; guard_end; exit 130' INT
  trap 'guard__log "terminated"; guard_end; exit 143' TERM
}

guard__require_begun() {
  if [ -z "${GUARD_INTENTS:-}" ]; then
    guard__log "guard_begin was never called"
    return 1
  fi
  return 0
}

# guard_resolve [dir] — declares a previous session's leftovers dealt with. Deliberately separate
# and deliberately manual: it is the only way past the refusal above, and it should follow looking.
guard_resolve() {
  local dir="${1:-${GUARD_STATE_DIR:-}}"
  [ -n "$dir" ] || { guard__log "guard_resolve needs a state directory"; return 1; }
  rm -f "$dir/guard.intents" "$dir/guard.units" "$dir/guard.watch" "$dir/guard.unresolved"
  rm -f "$dir"/guard.*.kept "$dir"/ask.*
  guard__log "the registry in $dir is declared resolved"
  return 0
}

# --- creating -----------------------------------------------------------------------------------

# guard_launch <label> <log|-> <max_seconds> <command> [args...]
#
# Creates a transient scope and starts the command in it. Prints the unit name.
#
# The intention is written to disk **before** systemd-run is called, because the window between
# asking and knowing is the one window in which this shell can die leaving something behind. A
# previous harness recorded the unit after the fact and that is exactly where a live process in an
# orphaned scope went unrecorded.
#
# max_seconds becomes RuntimeMaxSec on the scope, so systemd ends the run whether or not this script
# is still alive. There is no fallback: with no usable session manager this refuses.
guard_launch() {
  guard__require_begun || return 1
  local label="${1:?guard_launch needs a label}"
  local log="${2:?guard_launch needs a log path, or - to discard}"
  local max="${3:?guard_launch needs a maximum number of seconds}"
  shift 3
  guard__label_ok "$label" || { guard__log "not a usable label: $label"; return 1; }
  case "$max" in '' | *[!0-9]*) guard__log "not a number of seconds: $max"; return 1 ;; esac
  # Measured: RuntimeMaxSec=0 is accepted by systemd and kills the scope at once (exit 143), and a
  # huge value is accepted and means no effective deadline. Both are refused here rather than
  # discovered on the day.
  if [ "$max" -lt 5 ] || [ "$max" -gt "$GUARD_MAX_SECONDS_CEILING" ]; then
    guard__log "a deadline of ${max}s is outside 5..$GUARD_MAX_SECONDS_CEILING; refusing"
    return 1
  fi
  command -v "$1" >/dev/null 2>&1 || { guard__log "not a command: $1"; return 1; }
  if ! guard_manager_ready; then
    guard__log "no usable systemd user session: refusing to launch"
    guard__log "  a dedicated cgroup is required and there is no weaker mode to fall back to"
    return 3
  fi
  local unit="wc2010-drive-${GUARD_SESSION_ID}-${label}-$(guard__now)-$RANDOM.scope"
  # Check (2): the name carries this session, and guard__unit_is_ours is what every stop consults.
  guard__unit_is_ours "$unit" || { guard__log "the unit name is not this session's: $unit"; return 1; }
  # Written first, and never removed by a failure path: a recorded intention with no unit is a
  # finding for a person to settle, not something to tidy away.
  guard__append "$GUARD_INTENTS" "$label $unit" || return 1
  local rc=0
  if [ "$log" = "-" ]; then
    systemd-run --user --scope --quiet --collect --unit="$unit" \
      --property=RuntimeMaxSec="$max" --property=TimeoutStopSec="$GUARD_UNIT_STOP_TIMEOUT" \
      -- "$@" </dev/null >/dev/null 2>&1 &
  else
    systemd-run --user --scope --quiet --collect --unit="$unit" \
      --property=RuntimeMaxSec="$max" --property=TimeoutStopSec="$GUARD_UNIT_STOP_TIMEOUT" \
      -- "$@" </dev/null >>"$log" 2>&1 &
  fi
  # Wait, bounded, for systemd to report the scope as existing. Not for a pid: this harness never
  # learns one.
  local deadline=$(( $(guard__now) + 20 )) state
  while :; do
    state=$(guard_scope_state "$unit")
    [ "$state" = "active" ] && break
    if [ "$(guard__now)" -ge "$deadline" ]; then
      guard__log "$label: the scope $unit did not become active (state $state)"
        guard__append "$GUARD_UNRESOLVED" \
        "launch $label: the scope $unit never became active, state $state" || true
      return 1
    fi
    sleep 0.2
  done
  # The deadline is read back from systemd. The harness could not otherwise tell a deadline in
  # force from one systemd had rejected, and it is the only thing that ends the run if this script
  # dies.
  local in_force in_force_seconds stop_in_force stop_seconds kill_mode send_kill
  in_force=$(guard__ask "$GUARD_ASK_TIMEOUT" systemctl --user show -p RuntimeMaxUSec --value "$unit")
  in_force_seconds=$(guard__timespan_seconds "$in_force") || in_force_seconds=""
  if [ "$in_force_seconds" != "$max" ]; then
    # Check (3): exact, not merely present. "not empty and not infinity" cannot tell five minutes
    # from five seconds.
    guard__log "$label: asked for ${max}s and systemd reports '$in_force' on $unit"
    guard__append "$GUARD_UNRESOLVED" \
      "launch $label: scope $unit carries '$in_force', not the ${max}s asked for" || true
    guard__append "$GUARD_UNITS" "$label $unit" || return 1
    return 1
  fi
  # Check (4): the stop phase is bounded too, and systemd must be willing to kill in the end --
  # otherwise a title that ignores SIGTERM is never ended by anything.
  stop_in_force=$(guard__ask "$GUARD_ASK_TIMEOUT" systemctl --user show -p TimeoutStopUSec --value "$unit")
  stop_seconds=$(guard__timespan_seconds "$stop_in_force") || stop_seconds=""
  kill_mode=$(guard__ask "$GUARD_ASK_TIMEOUT" systemctl --user show -p KillMode --value "$unit")
  send_kill=$(guard__ask "$GUARD_ASK_TIMEOUT" systemctl --user show -p SendSIGKILL --value "$unit")
  if [ "$stop_seconds" != "$GUARD_UNIT_STOP_TIMEOUT" ] || [ "$kill_mode" != "control-group" ] ||
     [ "$send_kill" != "yes" ]; then
    guard__log "$label: stop parameters on $unit are '$stop_in_force', $kill_mode, SIGKILL=$send_kill"
    guard__append "$GUARD_UNRESOLVED" \
      "launch $label: scope $unit stop parameters are not the ones asked for" || true
    guard__append "$GUARD_UNITS" "$label $unit" || return 1
    return 1
  fi
  guard__append "$GUARD_UNITS" "$label $unit" || return 1
  guard__log "$label: $unit, deadline $in_force (${max}s asked), stop within $stop_in_force,"
  guard__log "  mode $kill_mode, final signal sent in the end: $send_kill"
  printf '%s\n' "$unit"
  return 0
}

# guard_watch <label> <path>
# Records a resource to **observe**. This harness never deletes anything: whoever created a socket
# removes it, and all that is asked here is that its absence be checked at the end.
guard_watch() {
  guard__require_begun || return 1
  local label="${1:?}" path="${2:?}"
  guard__label_ok "$label" || { guard__log "not a usable label: $label"; return 1; }
  case "$path" in *[[:space:]]*) guard__log "a watched path may hold no space"; return 1 ;; esac
  guard__append "$GUARD_WATCH" "$label $path" || return 1
  return 0
}

# --- waiting, always bounded --------------------------------------------------------------------

# guard_wait_file <path> <fixed_string> <timeout> [unit]
# Returns 0 on the string, 124 on expiry, 125 when the watched scope has stopped -- what is waited
# for can no longer arrive.
guard_wait_file() {
  local path="${1:?}" needle="${2:?}" limit="${3:?}" unit="${4:-}"
  local deadline=$(( $(guard__now) + limit ))
  while :; do
    if [ -f "$path" ] && grep -aqF -- "$needle" "$path" 2>/dev/null; then
      return 0
    fi
    if [ -n "$unit" ] && [ "$(guard_scope_state "$unit")" = "stopped" ]; then
      guard__log "the scope $unit stopped before '$needle' appeared"
      return 125
    fi
    [ "$(guard__now)" -lt "$deadline" ] || {
      guard__log "wait for '$needle' expired after ${limit}s"; return 124; }
    sleep "$GUARD_POLL"
  done
}

# guard_wait_exists <path> <timeout> [unit]
# Waits for a path to appear. Returns 0 on arrival, 124 on expiry, 125 when the watched scope has
# stopped. It only looks; it creates and removes nothing.
guard_wait_exists() {
  local path="${1:?}" limit="${2:?}" unit="${3:-}"
  local deadline=$(( $(guard__now) + limit ))
  while :; do
    [ -e "$path" ] && return 0
    if [ -n "$unit" ] && [ "$(guard_scope_state "$unit")" = "stopped" ]; then
      guard__log "the scope $unit stopped before $path appeared"
      return 125
    fi
    [ "$(guard__now)" -lt "$deadline" ] || {
      guard__log "wait for $path expired after ${limit}s"; return 124; }
    sleep "$GUARD_POLL"
  done
}

# guard_wait_stopped <unit> <timeout> — waits for a scope to be demonstrably stopped.
guard_wait_stopped() {
  local unit="${1:?}" limit="${2:?}"
  local deadline=$(( $(guard__now) + limit )) state
  while :; do
    state=$(guard_scope_state "$unit")
    [ "$state" = "stopped" ] && return 0
    [ "$(guard__now)" -lt "$deadline" ] || {
      guard__log "the scope $unit was $state after ${limit}s"; return 124; }
    sleep "$GUARD_POLL"
  done
}

# --- stopping -----------------------------------------------------------------------------------

# guard_stop <unit> — asks systemd to stop a scope, waits, and prints the resulting state.
guard_stop() {
  local unit="${1:?}" state
  if ! guard__unit_is_ours "$unit"; then
    guard__log "refusing to stop $unit: it does not belong to this session"
    printf 'unknown\n'
    return 0
  fi
  guard__ask "$GUARD_STOP_ASK_TIMEOUT" systemctl --user stop "$unit" >/dev/null 2>&1 || true
  local deadline=$(( $(guard__now) + GUARD_STOP_WAIT ))
  while :; do
    state=$(guard_scope_state "$unit")
    [ "$state" = "active" ] || break
    [ "$(guard__now)" -lt "$deadline" ] || break
    sleep "$GUARD_POLL"
  done
  printf '%s\n' "$state"
}

# --- observing ----------------------------------------------------------------------------------

# guard_observe — says what of ours is still on the machine. Non-zero when there is anything.
guard_observe() {
  guard__require_begun || return 1
  local findings=0 label unit path state
  if guard_broken; then
    printf 'LEFTOVER: the registry could not be trusted this session (%s)\n' "$GUARD_BROKEN"
    findings=$((findings + 1))
  fi
  # The unresolved file is evidence too, and neither this nor guard_close used to read it: only the
  # next guard_begin did, so a session could end saying "no leftovers" with a finding on disk.
  if [ -s "${GUARD_UNRESOLVED:-/dev/null}" ]; then
    while IFS= read -r line; do
      [ -n "$line" ] || continue
      printf 'LEFTOVER: recorded as unresolved: %s\n' "$line"
      findings=$((findings + 1))
    done < "$GUARD_UNRESOLVED"
  fi
  if [ -s "$GUARD_UNITS" ]; then
    while read -r label unit; do
      [ -n "${unit:-}" ] || continue
      state=$(guard_scope_state "$unit")
      case "$state" in
        active)  printf 'LEFTOVER: scope %s is active (%s)\n' "$unit" "$label"; findings=$((findings + 1)) ;;
        unknown) printf 'LEFTOVER: scope %s state unknown (%s)\n' "$unit" "$label"; findings=$((findings + 1)) ;;
      esac
    done < "$GUARD_UNITS"
  fi
  # An intention with no unit beside it: this shell died between asking and recording, or the launch
  # never took. Either way a person decides, and nothing here guesses.
  if [ -s "$GUARD_INTENTS" ]; then
    while read -r label unit; do
      [ -n "${unit:-}" ] || continue
      grep -qxF "$label $unit" "$GUARD_UNITS" 2>/dev/null && continue
      state=$(guard_scope_state "$unit")
      printf 'LEFTOVER: an intention was recorded for %s (%s) and no unit was; its state is %s\n' \
        "$unit" "$label" "$state"
      findings=$((findings + 1))
    done < "$GUARD_INTENTS"
  fi
  if [ -s "$GUARD_WATCH" ]; then
    while read -r label path; do
      [ -n "${path:-}" ] || continue
      if [ -e "$path" ] || [ -h "$path" ]; then
        # Reported, never removed. Whoever made it owns it.
        printf 'LEFTOVER: %s still exists (%s); this harness does not remove it\n' "$path" "$label"
        findings=$((findings + 1))
      fi
    done < "$GUARD_WATCH"
  fi
  local shm
  for shm in /dev/shm/xenia_memory_*; do
    [ -e "$shm" ] || continue
    printf 'LEFTOVER: shared memory object %s\n' "$shm"
    findings=$((findings + 1))
  done
  [ "$findings" -eq 0 ] || return 1
  printf 'no leftovers\n'
  return 0
}

# --- closing ------------------------------------------------------------------------------------

# guard_close — stops every scope recorded, keeps whatever is not demonstrably stopped, and refuses
# to call the result clean when anything is unknown. Returns non-zero when something is left.
guard_close() {
  [ -n "${GUARD_UNITS:-}" ] || return 0
  [ "${BASHPID:-$$}" = "${GUARD_OWNER_PID:-}" ] || return 0
  [ -z "${GUARD_CLOSING:-}" ] || return 0
  GUARD_CLOSING=1
  local failures=0 label unit state
  if guard_broken; then
    guard__log "the registry could not be trusted this session: $GUARD_BROKEN"
    failures=$((failures + 1))
  fi
  local kept="$GUARD_STATE_DIR/guard.units.kept"
  guard__truncate "$kept" || failures=$((failures + 1))
  if [ -s "$GUARD_UNITS" ]; then
    while read -r label unit rest; do
      if [ -z "${unit:-}" ]; then
        [ -n "${label:-}" ] && {
          guard__append "$kept" "$label unparsable-line" || failures=$((failures + 1))
          guard__append "$GUARD_UNRESOLVED" "a units line could not be parsed: $label" || true
          failures=$((failures + 1))
        }
        continue
      fi
      state=$(guard_stop "$unit")
      case "$state" in
        stopped)
          # Positive evidence: this unit was recorded as created and is now demonstrably stopped, so
          # its intention is settled with it.
          if [ -s "$GUARD_INTENTS" ]; then
            if grep -vxF "$label $unit" "$GUARD_INTENTS" > "$GUARD_INTENTS.tmp" 2>/dev/null ||
               [ -f "$GUARD_INTENTS.tmp" ]; then
              guard__replace "$GUARD_INTENTS.tmp" "$GUARD_INTENTS" || failures=$((failures + 1))
            else
              GUARD_BROKEN="cannot rewrite $GUARD_INTENTS"
              failures=$((failures + 1))
            fi
          fi
          ;;
        active)
          guard__log "scope $unit is still active after a stop"
          guard__append "$GUARD_UNRESOLVED" "scope $unit still ACTIVE after a stop" || failures=$((failures + 1))
          guard__append "$kept" "$label $unit" || failures=$((failures + 1))
          failures=$((failures + 1))
          ;;
        *)
          guard__log "scope $unit state could not be established"
          guard__append "$GUARD_UNRESOLVED" "scope $unit state UNKNOWN; its cleanup is not demonstrated" || failures=$((failures + 1))
          guard__append "$kept" "$label $unit" || failures=$((failures + 1))
          failures=$((failures + 1))
          ;;
      esac
    done < "$GUARD_UNITS"
  fi
  guard__replace "$kept" "$GUARD_UNITS" || failures=$((failures + 1))
  # B3 of the fourth review. An intention is cleared only when its unit line exists *and* that unit
  # is demonstrably stopped. `stopped` on its own cannot tell "gone" from "never created": systemd
  # answers `inactive` with no tasks for a unit that never existed, and systemd-run is backgrounded,
  # so an orphaned client can still create the scope after guard_launch has given up. Clearing on
  # `stopped` alone deleted the only line naming it.
  if [ -s "$GUARD_INTENTS" ]; then
    local intents_kept="$GUARD_STATE_DIR/guard.intents.kept"
    guard__truncate "$intents_kept" || failures=$((failures + 1))
    while read -r label unit rest; do
      [ -n "${unit:-}" ] || {
        # A truncated line is not nothing: it is kept and reported rather than dropped in silence.
        [ -n "${label:-}" ] && {
          guard__append "$intents_kept" "$label unparsable-line" || failures=$((failures + 1))
          guard__append "$GUARD_UNRESOLVED" "an intents line could not be parsed: $label" || true
          failures=$((failures + 1))
        }
        continue
      }
      if grep -qxF "$label $unit" "$GUARD_UNITS" 2>/dev/null; then
        # Its unit line is there, so the units pass above has already settled it.
        continue
      fi
      # No unit line: the scope may never have been created, or may have been created after the
      # launch gave up. Either way this harness has no evidence, so the record stays for a person.
      state=$(guard_scope_state "$unit")
      guard__log "an intended scope $unit has no unit record; its state reads $state"
      guard__append "$GUARD_UNRESOLVED" \
        "intended scope $unit was never recorded as created; state reads $state" || true
      guard__append "$intents_kept" "$label $unit" || failures=$((failures + 1))
      failures=$((failures + 1))
    done < "$GUARD_INTENTS"
    guard__replace "$intents_kept" "$GUARD_INTENTS" || failures=$((failures + 1))
  fi

  # Watched resources are never removed, only reported.
  if [ -s "$GUARD_WATCH" ]; then
    local watch_kept="$GUARD_STATE_DIR/guard.watch.kept" path
    guard__truncate "$watch_kept" || failures=$((failures + 1))
    while read -r label path; do
      [ -n "${path:-}" ] || continue
      if [ -e "$path" ] || [ -h "$path" ]; then
        guard__log "$path still exists; this harness does not remove it"
        guard__append "$GUARD_UNRESOLVED" "$path still exists and was not removed by this harness" || failures=$((failures + 1))
        guard__append "$watch_kept" "$label $path" || failures=$((failures + 1))
        failures=$((failures + 1))
      fi
    done < "$GUARD_WATCH"
    guard__replace "$watch_kept" "$GUARD_WATCH" || failures=$((failures + 1))
  fi
  # The unresolved file is read here too, so a close cannot succeed over a finding already written.
  if [ -s "${GUARD_UNRESOLVED:-/dev/null}" ]; then
    guard__log "findings are recorded in $GUARD_UNRESOLVED"
    failures=$((failures + 1))
  fi
  GUARD_CLOSING=""
  # No trap re-arming here, and that is deliberate. guard_close never disarms anything -- only
  # guard_end does, as its last act -- so a re-arm would be unreachable, and the fourth review's
  # mutation testing proved it: removing it changed nothing any test could see. A line no test can
  # reach is a line that cannot be trusted, so it is gone rather than kept as reassurance.
  [ "$failures" -eq 0 ] || return 1
  return 0
}

# guard_end — closes for good and disarms the traps.
guard_end() {
  guard_close
  local rc=$?
  GUARD_CLOSED=1
  trap - EXIT INT TERM
  return $rc
}

# --- there is no injection ----------------------------------------------------------------------
guard_refuse_injection() {
  guard__log "injection is not part of this harness: see D-038, the private host driver"
  return 2
}
