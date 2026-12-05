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
GUARD_POLL="${GUARD_POLL:-1}"
GUARD_ASK_TIMEOUT="${GUARD_ASK_TIMEOUT:-10}"

guard__now() { date +%s; }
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
  timeout "$limit" "$@" 2>/dev/null | head -1 | tr -d '\r\n'
  local rc=${PIPESTATUS[0]}
  printf '\n'
  return "$rc"
}

guard_manager_ready() {
  command -v systemd-run >/dev/null 2>&1 || return 1
  command -v systemctl >/dev/null 2>&1 || return 1
  command -v timeout >/dev/null 2>&1 || return 1
  guard__ask 5 systemctl --user is-system-running >/dev/null 2>&1 || return 1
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
  GUARD_STATE_DIR="$dir"
  GUARD_INTENTS="$intents"; GUARD_UNITS="$units"
  GUARD_WATCH="$watch"; GUARD_UNRESOLVED="$unresolved"
  : > "$GUARD_INTENTS"; : > "$GUARD_UNITS"; : > "$GUARD_WATCH"
  rm -f "$GUARD_UNRESOLVED"
  GUARD_OWNER_PID="${BASHPID:-$$}"
  GUARD_SESSION_ID="${GUARD_SESSION_ID:-$GUARD_OWNER_PID-$(guard__now)}"
  GUARD_CLOSED=""
  guard__arm_traps
  return 0
}

guard__arm_traps() {
  trap 'guard_close' EXIT
  trap 'guard__log "interrupted"; guard_close; exit 130' INT
  trap 'guard__log "terminated"; guard_close; exit 143' TERM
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
  command -v "$1" >/dev/null 2>&1 || { guard__log "not a command: $1"; return 1; }
  if ! guard_manager_ready; then
    guard__log "no usable systemd user session: refusing to launch"
    guard__log "  a dedicated cgroup is required and there is no weaker mode to fall back to"
    return 3
  fi
  local unit="wc2010-drive-${GUARD_SESSION_ID}-${label}-$(guard__now)-$RANDOM.scope"
  # Written first, and never removed by a failure path: a recorded intention with no unit is a
  # finding for a person to settle, not something to tidy away.
  printf '%s %s\n' "$label" "$unit" >> "$GUARD_INTENTS"
  local rc=0
  if [ "$log" = "-" ]; then
    systemd-run --user --scope --quiet --collect --unit="$unit" \
      --property=RuntimeMaxSec="$max" -- "$@" </dev/null >/dev/null 2>&1 &
  else
    systemd-run --user --scope --quiet --collect --unit="$unit" \
      --property=RuntimeMaxSec="$max" -- "$@" </dev/null >>"$log" 2>&1 &
  fi
  # Wait, bounded, for systemd to report the scope as existing. Not for a pid: this harness never
  # learns one.
  local deadline=$(( $(guard__now) + 20 )) state
  while :; do
    state=$(guard_scope_state "$unit")
    [ "$state" = "active" ] && break
    if [ "$(guard__now)" -ge "$deadline" ]; then
      guard__log "$label: the scope $unit did not become active (state $state)"
      printf 'launch %s: the scope %s never became active, state %s\n' "$label" "$unit" "$state" \
        >> "$GUARD_UNRESOLVED"
      return 1
    fi
    sleep 0.2
  done
  printf '%s %s\n' "$label" "$unit" >> "$GUARD_UNITS"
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
  printf '%s %s\n' "$label" "$path" >> "$GUARD_WATCH"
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
  guard__ask 20 systemctl --user stop "$unit" >/dev/null 2>&1 || true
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
  local kept="$GUARD_STATE_DIR/guard.units.kept"
  : > "$kept"
  if [ -s "$GUARD_UNITS" ]; then
    while read -r label unit; do
      [ -n "${unit:-}" ] || continue
      state=$(guard_stop "$unit")
      case "$state" in
        stopped) ;;
        active)
          guard__log "scope $unit is still active after a stop"
          printf 'scope %s still ACTIVE after a stop\n' "$unit" >> "$GUARD_UNRESOLVED"
          printf '%s %s\n' "$label" "$unit" >> "$kept"
          failures=$((failures + 1))
          ;;
        *)
          guard__log "scope $unit state could not be established"
          printf 'scope %s state UNKNOWN; its cleanup is not demonstrated\n' "$unit" >> "$GUARD_UNRESOLVED"
          printf '%s %s\n' "$label" "$unit" >> "$kept"
          failures=$((failures + 1))
          ;;
      esac
    done < "$GUARD_UNITS"
  fi
  mv -f "$kept" "$GUARD_UNITS"
  # An intention whose unit was never recorded is settled the same way: stopped is enough to clear
  # it, anything else keeps it.
  if [ -s "$GUARD_INTENTS" ]; then
    local intents_kept="$GUARD_STATE_DIR/guard.intents.kept"
    : > "$intents_kept"
    while read -r label unit; do
      [ -n "${unit:-}" ] || continue
      state=$(guard_stop "$unit")
      if [ "$state" != "stopped" ]; then
        guard__log "an intended scope $unit is $state"
        printf 'intended scope %s is %s\n' "$unit" "$state" >> "$GUARD_UNRESOLVED"
        printf '%s %s\n' "$label" "$unit" >> "$intents_kept"
        failures=$((failures + 1))
      fi
    done < "$GUARD_INTENTS"
    mv -f "$intents_kept" "$GUARD_INTENTS"
  fi
  # Watched resources are never removed, only reported.
  if [ -s "$GUARD_WATCH" ]; then
    local watch_kept="$GUARD_STATE_DIR/guard.watch.kept" path
    : > "$watch_kept"
    while read -r label path; do
      [ -n "${path:-}" ] || continue
      if [ -e "$path" ] || [ -h "$path" ]; then
        guard__log "$path still exists; this harness does not remove it"
        printf '%s still exists and was not removed by this harness\n' "$path" >> "$GUARD_UNRESOLVED"
        printf '%s %s\n' "$label" "$path" >> "$watch_kept"
        failures=$((failures + 1))
      fi
    done < "$GUARD_WATCH"
    mv -f "$watch_kept" "$GUARD_WATCH"
  fi
  GUARD_CLOSING=""
  [ -n "${GUARD_CLOSED:-}" ] || guard__arm_traps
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
