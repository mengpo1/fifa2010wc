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
#   guard.procs       proc label pid pgid identity unit   one line per process, six fields
#   guard.sockets     label path dev ino                   one line per socket, four fields
#   guard.scopes      label unit                           one line per cgroup scope, two fields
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
guard__procs_fields() { printf '6\n'; }
guard__sockets_fields() { printf '4\n'; }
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
  local pid="${1:?}" line rest
  # No fork: `cat` and `awk` would each need one, and under fork exhaustion -- the state a runaway
  # title creates -- this returned nothing for a process that was very much alive, which the two
  # bounded waits then read as "already gone". Found by the third review.
  { read -r line < "/proc/$pid/stat"; } 2>/dev/null || return 1
  # The comm field may contain spaces and parentheses, so count from the last ')'.
  rest=${line##*) }
  local -a fields=($rest)
  # Field 22 of stat is field 20 of the remainder, the start time in clock ticks since boot.
  [ "${#fields[@]}" -ge 20 ] || return 1
  printf '%s\n' "${fields[19]}"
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
  # Validated into locals and assigned only on success: assigning first meant a refused second call
  # repointed an already-open session's registry at the directory it had just rejected, so that
  # session's entries became unreachable. Found by the third review.
  local dir="${1:?guard_begin needs a state directory}"
  mkdir -p "$dir" || return 1
  local procs="$dir/guard.procs" sockets="$dir/guard.sockets"
  local scopes="$dir/guard.scopes" unresolved="$dir/guard.unresolved"
  # The half-written files of an interrupted cleanup count too: a cleanup killed between truncating
  # its `.kept` file and moving it into place leaves them behind, and a session opening cleanly over
  # them would forget whatever they hold.
  local stale_kept=0 leftover
  for leftover in "$dir"/guard.*.kept "$dir"/spawn.* "$dir"/capture.*; do
    [ -e "$leftover" ] && stale_kept=1
  done
  if [ -s "$procs" ] || [ -s "$sockets" ] || [ -s "$scopes" ] || [ -s "$unresolved" ] ||
     [ "$stale_kept" = "1" ]; then
    guard__log "an unresolved registry is in $dir; inspect it, then guard_resolve"
    guard__log "  processes: $(wc -l < "$procs" 2>/dev/null || echo 0), sockets: $(wc -l < "$sockets" 2>/dev/null || echo 0), scopes: $(wc -l < "$scopes" 2>/dev/null || echo 0)"
    return 2
  fi
  GUARD_STATE_DIR="$dir"
  GUARD_PROCS="$procs"; GUARD_SOCKETS="$sockets"
  GUARD_SCOPES="$scopes"; GUARD_UNRESOLVED="$unresolved"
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
  rm -f "$dir"/guard.*.kept
  rm -rf "$dir"/spawn.*
  rm -f "$dir"/capture.*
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

# How long to wait for a stop to actually finish. A scope's own TimeoutStopSec is typically 90s;
# this is the guard's patience, after which the state is reported as it stands rather than guessed.
GUARD_SCOPE_STOP_WAIT="${GUARD_SCOPE_STOP_WAIT:-45}"

# guard__capture_bounded <limit> <command> [args...]
# Like guard__run_bounded but keeps the command's first line of output. Needed because a state has
# to be read, not merely tested, and a test that cannot read a state cannot tell `deactivating` from
# `inactive`.
guard__capture_bounded() {
  local limit="${1:?}"; shift
  local out
  out=$(mktemp "${GUARD_STATE_DIR:-${TMPDIR:-/tmp}}/capture.XXXXXX") || return 1
  ( "$@" >"$out" 2>/dev/null ) &
  local probe=$! waited=0
  while kill -0 "$probe" 2>/dev/null; do
    if [ "$waited" -ge $(( limit * 10 )) ]; then
      local probe_identity
      probe_identity=$(guard__identity "$probe" 2>/dev/null) || probe_identity=""
      guard__signal_descendants "$probe" KILL "$probe_identity"
      # No identity readable means no /proc entry, which means the process is already gone -- so the
      # wait below returns at once and there is nothing to signal. Killing on an unreadable identity
      # would be killing a pid that may since have been recycled, which is the whole hazard.
      [ -n "$probe_identity" ] && { guard__signal "$probe" "$probe_identity" KILL || true; }
      wait "$probe" 2>/dev/null
      guard__signal_descendants "$probe" KILL "$probe_identity"
      rm -f "$out"
      # 124 on expiry, as clause 3 of this file's contract says every wait does.
      return 124
    fi
    sleep 0.1
    waited=$((waited + 1))
  done
  wait "$probe"
  local rc=$?
  head -1 "$out" | tr -d '\r\n'
  printf '\n'
  rm -f "$out"
  return $rc
}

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

# guard__scope_state <unit> — prints `active`, `stopped` or `unknown`.
#
# Reserve H12 asked that the cgroup registry not be erased after a failed stop. Not erasing it is
# half the answer; the other half is that `not active` and `cannot tell` are different facts.
#
# And a third fact had to be separated out, found by the targeted review of R2: `is-active` returns
# **3 for a unit in state `deactivating`** -- a scope whose stop is still running, with live
# processes in its cgroup. Reading 3 as stopped therefore declared a scope clean while it still held
# a process that had not answered SIGTERM. That is the exact failure R2 exists to prevent, and it
# was reproduced end to end: cleanup returned 0, the registry was emptied, "no leftovers" was
# printed, and the escapee was still running.
#
# So `is-active` is not consulted at all any more. `show -p ActiveState` gives the state by name,
# which distinguishes `deactivating`, and `TasksCurrent` counts what is still inside the cgroup.
# `stopped` now means two things together: the unit is not running **and** nothing remains in it.
guard__scope_state() {
  local unit="${1:?}" state tasks
  command -v systemctl >/dev/null 2>&1 || { printf 'unknown\n'; return 0; }
  state=$(guard__capture_bounded 5 systemctl --user show -p ActiveState --value "$unit") || {
    printf 'unknown\n'; return 0; }
  case "$state" in
    active | activating | deactivating | reloading | refreshing)
      printf 'active\n'; return 0 ;;
    inactive | failed)
      ;;
    *)
      # An empty or unrecognised answer is not an answer.
      printf 'unknown\n'; return 0 ;;
  esac
  # Inactive is necessary and not sufficient: ask what is still in the cgroup.
  tasks=$(guard__capture_bounded 5 systemctl --user show -p TasksCurrent --value "$unit") || {
    printf 'unknown\n'; return 0; }
  case "$tasks" in
    '' | '[not set]' | 0) printf 'stopped\n' ;;
    *[!0-9]*)             printf 'unknown\n' ;;
    *)                    printf 'active\n' ;;
  esac
  return 0
}

# guard__stop_scope <unit>
# Asks for a stop and then **waits for it to finish**, bounded. The earlier version sampled the
# state once after a 15-second bound on the systemctl client, while a scope's TimeoutStopSec on this
# machine is a minute and a half: killing the client does not cancel systemd's job, it only blinds
# the guard.
guard__stop_scope() {
  local unit="${1:?}" state
  guard__run_bounded 15 systemctl --user stop "$unit" >/dev/null 2>&1 || true
  local deadline=$(( $(guard__now) + GUARD_SCOPE_STOP_WAIT ))
  while :; do
    state=$(guard__scope_state "$unit")
    [ "$state" = "active" ] || break
    [ "$(guard__now)" -lt "$deadline" ] || break
    sleep 1
  done
  printf '%s\n' "$state"
}

# guard__stop_scopes
# Keeps every entry whose cleanup is not demonstrated, and says which of the two reasons applies.
guard__stop_scopes() {
  [ -s "${GUARD_SCOPES:-/dev/null}" ] || return 0
  local label unit state failures=0
  local kept="$GUARD_STATE_DIR/guard.scopes.kept"
  : > "$kept"
  while read -r label unit; do
    [ -n "${unit:-}" ] || continue
    state=$(guard__stop_scope "$unit")
    case "$state" in
      stopped) ;;
      active)
        guard__log "scope still active: $unit"
        printf 'scope %s still ACTIVE after a stop\n' "$unit" >> "$GUARD_UNRESOLVED"
        printf '%s %s\n' "$label" "$unit" >> "$kept"
        failures=$((failures + 1))
        ;;
      *)
        guard__log "scope state could not be established: $unit"
        printf 'scope %s state UNKNOWN, cleanup not demonstrated\n' "$unit" >> "$GUARD_UNRESOLVED"
        printf '%s %s\n' "$label" "$unit" >> "$kept"
        failures=$((failures + 1))
        ;;
    esac
  done < "$GUARD_SCOPES"
  mv -f "$kept" "$GUARD_SCOPES"
  [ "$failures" -eq 0 ] || return 1
  return 0
}

# --- sockets ------------------------------------------------------------------------------------

# guard_register_socket <label> <path>
#
# Reserve R3: the harness may not delete a file or a socket whose ownership and identity it cannot
# establish. So the inode is recorded here, at a moment when the socket exists and is known to be
# ours, and cleanup compares before removing. A path that is not a socket, or does not exist, is
# **refused** rather than registered: registering it would be registering an intention to delete
# something unidentified.
guard_register_socket() {
  guard__require_begun || return 1
  local label="${1:?}" path="${2:?}" ident
  guard__label_ok "$label" || { guard__log "not a usable label: $label"; return 1; }
  case "$path" in *[[:space:]]*) guard__log "a socket path may not contain a space"; return 1 ;; esac
  # A symlink is refused rather than followed. `-S` and `stat -c` both follow links, so an earlier
  # version registered the **target's** inode while cleanup removed only the link: it reported
  # success and the real socket survived. The private drive refuses a symlink on its side (HID-03);
  # the Bash harness was claimed to do the same and did not.
  if [ -h "$path" ]; then
    guard__log "not registering $path: it is a symbolic link"
    return 1
  fi
  if [ ! -S "$path" ]; then
    guard__log "not registering $path: it is not a socket this guard can identify"
    return 1
  fi
  ident=$(stat -c '%d %i' "$path" 2>/dev/null) || {
    guard__log "not registering $path: its identity cannot be read"
    return 1
  }
  printf '%s %s %s\n' "$label" "$path" "$ident" >> "$GUARD_SOCKETS"
  return 0
}

# guard__owns_socket <path> <dev> <ino>
# True only when the path still holds the very socket that was registered.
guard__owns_socket() {
  local path="${1:?}" dev="${2:-}" ino="${3:-}" now
  # A link that has appeared since registration is not what was registered.
  [ -h "$path" ] && return 1
  [ -S "$path" ] || return 1
  now=$(stat -c '%d %i' "$path" 2>/dev/null) || return 1
  [ "$now" = "$dev $ino" ]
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
  # A test hook, and the only one in this file: the lost-pid path cannot be reached otherwise
  # without filling a disk, and it is the path whose silence the third review reproduced.
  [ "${GUARD_SPAWN_LOSE_PID:-0}" = "1" ] && pidfile="$work/unwritable/pid"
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
    # Unique per spawn without depending on a variable surviving a command substitution. The
    # counter I used for this increments inside the `pid=$(guard_spawn ...)` subshell and is lost,
    # so two same-label spawns both got "-1-" and uniqueness rested on a 15-bit $RANDOM alone. The
    # work directory's mktemp suffix is already unique and already on disk, so it is used instead.
    local tag
    tag=$(basename "$work")
    unit="wc2010-drive-${GUARD_SESSION_ID}-${label}-${tag#spawn.}.scope"
    if [ "$log" = "-" ]; then
      systemd-run --user --scope --quiet --collect --unit="$unit" -- \
        bash "$wrapper" "$pidfile" "$failfile" "$@" </dev/null >/dev/null 2>&1 &
    else
      systemd-run --user --scope --quiet --collect --unit="$unit" -- \
        bash "$wrapper" "$pidfile" "$failfile" "$@" </dev/null >>"$log" 2>&1 &
    fi
    # Recorded here, at launch, and not after the pid report. Moving it later -- to answer M5, which
    # objected to recording a unit that may never have been created -- opened a worse hole: the
    # "never reported a pid" path then recorded nothing anywhere, so a live process in an orphaned
    # scope ended with "no leftovers" and an empty registry. The third review reproduced it.
    #
    # M5's real defect was *stopping* a unit by name, and unique names fixed that. A unit that was
    # never created reads `stopped` and is dropped by guard__stop_scopes with no harm, so recording
    # early costs nothing and recording late costs the one guarantee R2 is about.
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
      # Nothing is stopped here on a bounded whim: the scope is already in guard.scopes, and
      # guard__stop_scopes judges it at cleanup with the full patience of GUARD_SCOPE_STOP_WAIT.
      # The earlier 10-second stop was both shorter than systemd's 90-second TimeoutStopSec and had
      # its result discarded.
      if [ -n "$unit" ]; then
        printf 'spawn %s reported no pid; its scope %s is unaccounted for\n' "$label" "$unit" \
          >> "$GUARD_UNRESOLVED"
      fi
      # The work directory stays, so clause 8 refuses the next session over it. Removing it was the
      # other half of the same hole.
      return 1
    fi
  fi
  local pgid identity
  identity=$(guard__identity "$GUARD_LAST_PID" 2>/dev/null) || identity="unknown"
  [ -n "$identity" ] || identity="unknown"
  # The group is only claimed where this guard actually created one. setsid makes the wrapper a
  # session and group leader before it execs, so there the group id IS the pid by construction --
  # asking ps instead lost it for any short-lived process. The cgroup branch uses no setsid at all,
  # so there is no group of ours to claim: writing the pid there, as an earlier version did, made
  # guard__signal_group's `pgid == leader` test pass on a value the guard had invented, and every
  # group signal in that mode aimed at a group id that did not exist. In cgroup mode the scope is
  # the mechanism, and the group is honestly unknown.
  if [ "$wrapped" = "1" ] && [ -z "$unit" ]; then
    pgid="$GUARD_LAST_PID"
  else
    pgid="unknown"
  fi
  case "$GUARD_LAST_PID" in
    '' | *[!0-9]*)
      guard__log "$label reported '$GUARD_LAST_PID' instead of a pid; treating the spawn as failed"
      if [ -n "$unit" ]; then
        printf 'spawn %s reported a bad pid; its scope %s is unaccounted for\n' "$label" "$unit" \
          >> "$GUARD_UNRESOLVED"
      fi
      return 1
      ;;
  esac
  printf 'proc %s %s %s %s %s\n' "$label" "$GUARD_LAST_PID" "$pgid" "$identity" \
    "${unit:--}" >> "$GUARD_PROCS"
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

# --- signalling, one way only (R1) --------------------------------------------------------------
#
# Reserve H8 says the pid identity was not verified before **each** signal, and it was not: the
# check sat once at the entry of guard_kill, which then sent up to seven signals. A pid can be
# recycled between the TERM and the KILL, and the KILL would then land on a stranger.
#
# Reserve H9 says the group identity was not verified after its leader died, and it was not:
# `pgid == pid` proves this guard created the group, not that the leader is still the process that
# led it. A pgid is recycled like a pid.
#
# So every signal in this file goes through one of these two functions, and both re-verify. A case
# checks that no other kill remains.

# guard__signal <pid> <identity> <signal>
guard__signal() {
  local pid="${1:?}" want="${2:-}" sig="${3:?}"
  guard_is_the_same_process "$pid" "$want" || return 3
  kill -"$sig" "$pid" 2>/dev/null
  return 0
}

# guard__signal_group <pgid> <leader_pid> <leader_identity> <signal>
# The group is signalled only while its leader is alive and is still the recorded process. Once the
# leader is gone the group cannot be proved to be ours, and a group signal reaches every member --
# which, if the pgid has been recycled, means someone else's whole session.
guard__signal_group() {
  local pgid="${1:-}" leader="${2:?}" want="${3:-}" sig="${4:?}"
  case "$pgid" in '' | unknown | *[!0-9]*) return 3 ;; esac
  [ "$pgid" = "$leader" ] || return 3
  guard_is_the_same_process "$leader" "$want" || return 3
  kill -"$sig" -- "-$pgid" 2>/dev/null
  return 0
}

# guard_members <pgid> — the processes still in a group. A group query, not a name pattern.
guard_members() {
  local pgid="${1:-}"
  case "$pgid" in '' | unknown) return 0 ;; esac
  if ! command -v pgrep >/dev/null 2>&1; then
    # In the no-scope mode this is the only group detection there is, so its absence must be loud:
    # silence here would make the verdict's group check pass for want of an answer.
    guard__log "pgrep is missing: group membership cannot be established"
    printf 'unknown\n'
    return 0
  fi
  pgrep -g "$pgid" 2>/dev/null
}

guard__descendants() {
  local pid="${1:?}" child
  for child in $(pgrep -P "$pid" 2>/dev/null); do
    guard__descendants "$child"
    printf '%s\n' "$child"
  done
}

# guard__signal_descendants <pid> <signal>
# R1 reaches here too. A descendant is discovered by pgrep and signalled a moment later, and in that
# moment its pid can be recycled, so its identity is read at discovery and re-checked at the signal.
# Deepest first, so a child is signalled before the parent that could reap or respawn it.
# guard__signal_descendants <pid> <signal> <root_identity>
#
# The root identity is required. Without it this walked whatever happened to be a child of that pid
# **now**, and the third review demonstrated it killing the child of a tree the guard held no entry
# for: the recorded process is reparented to init, so its pid leaves /proc within a couple of
# hundred milliseconds of the kill, and every post-mortem sweep then ran on a pid the guard no
# longer owned. Each child's own identity was checked, so this was never H8 -- it was signalling
# subtrees that were never proved to be ours, in the very recycling window used to justify removing
# the last direct kill.
guard__signal_descendants() {
  local pid="${1:?}" sig="${2:?}" root="${3:-}" child identity
  guard_is_the_same_process "$pid" "$root" || return 0
  for child in $(guard__descendants "$pid"); do
    identity=$(guard__identity "$child" 2>/dev/null) || continue
    [ -n "$identity" ] || continue
    guard__signal "$child" "$identity" "$sig" || true
  done
}

# guard__kill_verdict <pid> <pgid> <unit> <scope_unresolved>
#
# The **one** place that decides whether something was cleaned. guard_kill used to have five exits
# and three of them checked nothing: the second review reproduced two of those, each ending with
# "no leftovers" printed over a live process. A single verdict cannot be skipped by a branch.
#
# Returns 0 only when all of these hold: the process is gone, the group this guard created has no
# members, and any scope whose stop was not demonstrated is now demonstrably stopped.
guard__kill_verdict() {
  local pid="${1:?}" pgid="${2:-}" unit="${3:--}" scope_unresolved="${4:-0}"
  if guard_alive "$pid"; then
    return 1
  fi
  # A group this guard created, still inhabited. H9 forbids signalling it once its leader is dead --
  # a pgid is recycled like a pid -- so the answer is a report, not a signal and not silence.
  if [ -n "$pgid" ] && [ "$pgid" != "unknown" ] && [ "$pgid" = "$pid" ] &&
     [ -n "$(guard_members "$pgid")" ]; then
    guard__log "pid $pid is gone but group $pgid still has members; a dead leader's group cannot"
    guard__log "  be signalled safely, so this is reported rather than cleaned"
    return 2
  fi
  if [ "$scope_unresolved" = "1" ] && [ -n "$unit" ] && [ "$unit" != "-" ]; then
    if [ "$(guard__scope_state "$unit")" != "stopped" ]; then
      guard__log "scope $unit is not demonstrably stopped, whatever became of pid $pid"
      return 1
    fi
  fi
  return 0
}

# guard_kill <pid> [grace] [identity] [pgid] [scope_unit]
#
# R1: in cgroup mode the owned scope is stopped instead of signalling pids and groups. Stopping a
# unit needs no proof that a pid or a pgid is still the one recorded, which is exactly the proof
# reserves H8 and H9 showed was missing. Signals are the fallback, and then every one is verified.
#
# Every path ends at guard__kill_verdict. The only early return is the refusal to signal a pid whose
# identity does not match, and that refusal is itself a finding.
guard_kill() {
  local pid="${1:?guard_kill needs a pid}" grace="${2:-$GUARD_TERM_GRACE}"
  local want="${3:-}" pgid="${4:-}" unit="${5:--}" scope_unresolved=0 state
  case "$pid" in '' | *[!0-9]*) guard__log "not a pid: $pid"; return 4 ;; esac

  # The scope first, when there is one. A stop that is not demonstrated is remembered, so the
  # verdict can re-read it at the end rather than taking this moment's answer as final.
  if [ -n "$unit" ] && [ "$unit" != "-" ]; then
    state=$(guard__stop_scope "$unit")
    if [ "$state" != "stopped" ]; then
      guard__log "scope $unit is $state after a stop; signalling the recorded process too"
      scope_unresolved=1
    fi
  fi

  if guard_alive "$pid"; then
    if ! guard_is_the_same_process "$pid" "$want"; then
      if [ "$want" = "unknown" ] || [ -z "$want" ]; then
        guard__log "pid $pid has no recorded identity; refusing to signal it"
      else
        guard__log "pid $pid has been reused by another process; refusing to signal it"
      fi
      return 3
    fi
    guard__signal_group "$pgid" "$pid" "$want" TERM || true
    guard__signal_descendants "$pid" TERM "$want"
    guard__signal "$pid" "$want" TERM || true
    local deadline=$(( $(guard__now) + grace ))
    while guard_alive "$pid" && [ "$(guard__now)" -lt "$deadline" ]; do sleep 1; done
    # Every one of these re-verifies: the pid may have been recycled since the TERM.
    guard__signal_group "$pgid" "$pid" "$want" KILL || true
    guard__signal_descendants "$pid" KILL "$want"
    guard__signal "$pid" "$want" KILL || true
    sleep 1
    # A second sweep: a child started between the walk and the kill would survive otherwise.
    guard__signal_descendants "$pid" KILL "$want"
  fi

  guard__kill_verdict "$pid" "$pgid" "$unit" "$scope_unresolved"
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
      # The root is identity-checked like everything else. The earlier justification for not doing
      # so -- that a waited-for child's pid cannot be recycled -- is false in bash: background
      # children are reaped in the SIGCHLD handler, so the kernel frees the pid at reap time and not
      # at `wait` time. The review disproved it directly.
      local probe_identity
      probe_identity=$(guard__identity "$probe" 2>/dev/null) || probe_identity=""
      guard__signal_descendants "$probe" KILL "$probe_identity"
      if [ -n "$probe_identity" ]; then
        guard__signal "$probe" "$probe_identity" KILL || true
      fi
      wait "$probe" 2>/dev/null
      guard__signal_descendants "$probe" KILL "$probe_identity"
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
  # `unit` belongs in this list: without it the read loop below assigned the caller's global, and
  # the loop's final failing read then cleared it. Found by the targeted review, same omission class
  # as the five-variable read in the suite's own leak detector.
  local failures=0 kind label pid pgid identity unit rc
  local kept="$GUARD_STATE_DIR/guard.procs.kept"
  : > "$kept"
  if [ -s "$GUARD_PROCS" ]; then
    # Youngest first: a driver started after the game must stop before it.
    while read -r kind label pid pgid identity unit; do
      [ "$kind" = "proc" ] || continue
      [ -n "${pid:-}" ] || continue
      guard_kill "$pid" "$GUARD_TERM_GRACE" "$identity" "$pgid" "${unit:--}"; rc=$?
      if [ "$rc" -ne 0 ]; then
        printf '%s %s %s %s %s %s\n' "$kind" "$label" "$pid" "$pgid" "$identity" "${unit:--}" >> "$kept"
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
    while read -r label path dev ino; do
      [ -n "${path:-}" ] || continue
      # R3: only the very socket that was registered is removed. A path now holding something else,
      # or whose identity cannot be read, is left alone and reported -- deleting it would be
      # deleting a file this harness cannot prove is its own.
      if ! guard__owns_socket "$path" "$dev" "$ino"; then
        # `-h` as well as `-e`: a dangling symlink is not there by `-e`, so the entry used to be
        # dropped with no finding while the path stayed occupied by a foreign link.
        if [ -e "$path" ] || [ -h "$path" ]; then
          printf '%s %s %s %s\n' "$label" "$path" "$dev" "$ino" >> "$socket_kept"
          printf 'socket %s is no longer the registered inode; left untouched\n' "$path" \
            >> "$GUARD_UNRESOLVED"
          guard__log "refusing to remove $path: it is not the socket that was registered"
          failures=$((failures + 1))
        fi
        continue
      fi
      rm -f "$path"
      if [ -e "$path" ]; then
        printf '%s %s %s %s\n' "$label" "$path" "$dev" "$ino" >> "$socket_kept"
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
    while read -r kind label pid pgid identity unit; do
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
    while read -r label path dev ino; do
      [ -n "${path:-}" ] || continue
      if guard__owns_socket "$path" "$dev" "$ino"; then
        printf 'LEFTOVER: socket %s (%s)\n' "$path" "$label"
        findings=$((findings + 1))
      elif [ -e "$path" ] || [ -h "$path" ]; then
        # A finding, not a remark. The cleanup keeps this entry because it could not finish, and a
        # report that called it a remark disagreed with the cleanup that produced it -- and clause 8
        # will block the next session on it either way.
        printf 'LEFTOVER: %s, the path %s is occupied by something that is not the registered socket\n' \
          "$label" "$path"
        findings=$((findings + 1))
      fi
    done < "$GUARD_SOCKETS"
  fi
  if [ -n "${GUARD_SCOPES:-}" ] && [ -s "$GUARD_SCOPES" ]; then
    while read -r label unit; do
      [ -n "${unit:-}" ] || continue
      case "$(guard__scope_state "$unit")" in
        active)  printf 'LEFTOVER: scope %s is active (%s)\n' "$unit" "$label"; findings=$((findings + 1)) ;;
        unknown) printf 'LEFTOVER: scope %s state unknown (%s)\n' "$unit" "$label"; findings=$((findings + 1)) ;;
      esac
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
