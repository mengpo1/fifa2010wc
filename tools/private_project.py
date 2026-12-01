#!/usr/bin/env python3
"""Sets up and checks the ReXGlue codegen project in the private folder (J2 step A5).

Commands:
  template  checks the manifest template of the repository as it would be installed in
            <private folder>/project/: the rules of `check`, plus the pinned SDK version and
            only the keys a template may hold, so no address of the game (CP-7).
  init      copies the template into $WC2010_PRIVATE_DIR/project/ and creates the output
            folders it names. A manifest already there is never overwritten.
  check     checks the manifest of the private folder: every host path is relative and
            resolves inside the private folder, both XEX files lie under game_root, and
            every output folder is a dedicated folder under generated/, shared with no
            other binary. Keys added in phase B (addresses) are allowed here.
  stage-config
            copies the test configuration of B2 (option C-a, D-021) from a local clone of
            project A into <private folder>/project/config/, and names it in the includes
            of the private manifest: at the pinned commit, the files project A's manifest
            includes for each binary, and their includes, transitively, without its C++
            fixes. Only git objects of that commit are read (no working tree, no hook).
            A file is copied byte for byte and never overwritten, with one exception, the
            derogation G-3 to C-a (D-021): config/default.toml is the pinned file without
            its one top-level function_table_base line, so that option F-a holds; the
            pinned original is kept intact in config/original/default.toml, which nothing
            includes. Any other case (no such line, several, another form, another file
            that sets the key) is refused.

It reads no XEX and runs no ReXGlue command. Only `init` and `stage-config` write, in two
phases:

1. Checks, with no write: the private folder passes CP-1 (private_guard check-dir); the
   template file is read once, and that parsed content passes the template rules and the
   rules of `check` as installed under project/; project/, the manifest and every existing
   folder on the way to an output folder are real folders and files, not symbolic links.
   Any finding stops init before it writes anything. Phase 2 writes the bytes read here.
2. Writes, anchored to the private folder: every folder below its root is opened with
   O_NOFOLLOW from the descriptor of its parent, folders are created relative to that
   descriptor, and the manifest is created with O_CREAT | O_EXCL | O_NOFOLLOW. A link put
   in place between the two phases makes the open fail, and init stops: it cannot write
   through a link below the root of the private folder.

The root itself is resolved once, by its real path; CP-1 checks that it belongs to the
user and is closed to group and others. A link put in place below the root while init
runs makes it stop half way. Not covered: a process of the same user that renames, while
init runs, a real folder init has already opened to a place outside the private folder;
a descriptor does not pin where its folder is.

Exit status: 0 when nothing is found, 1 when something is found, 2 on bad usage.
"""

import argparse
import importlib.util
import json
import os
import posixpath
import re
import stat
import subprocess
import sys
import tomllib

SDK_VERSION = "0.11.0"
PROJECT_DIR = "project"
MANIFEST_NAME = "wc2010_manifest.toml"
GENERATED_DIR = "generated"
HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_TEMPLATE = os.path.join(os.path.dirname(HERE), "config", "private-template",
                                MANIFEST_NAME)
DEFAULT_GUARD = os.path.join(HERE, "private_guard.py")
# Root of the virtual private folder in which `template` places the template. Paths are
# only computed under it, never looked up.
VIRTUAL_PRIVATE = "/fifa2010wc-virtual-private-folder"

# Keys a template may hold. Anything else (function starts, pointers, setjmp, hooks,
# function_table_base, analysis tables) belongs to the private copy only.
TEMPLATE_PROJECT_KEYS = {"name", "sdk_version", "game_root", "hook_sources"}
TEMPLATE_BINARY_KEYS = {"file_path", "out_directory_path", "includes"}
TEMPLATE_MODULE_KEYS = TEMPLATE_BINARY_KEYS | {"guest_path"}
TEMPLATE_TOP_KEYS = {"project", "entrypoint", "modules"}

PROJECT_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

# Option C-a of B2 (D-021, docs/J2_B2_COMPATIBILITY.md §11.1): project A
# (CalinGraphics/fifa-world-cup-2010-recompiled) at the commit of the audit
# (docs/audit/EXISTING_PROJECTS.md). Its manifest is at pc/ and includes config/... for each
# binary: the same relative paths work from project/ of the private folder.
PROJECT_A_COMMIT = "498d18ae09175d4991b24b633a9a5f2e0e1cc73e"
PROJECT_A_MANIFEST = "pc/fifawc10_manifest.toml"
PROJECT_A_CONFIG = "pc/config"
CONFIG_DIR = "config"
MAX_INCLUDE_DEPTH = 32  # ReXGlue v0.11.0, src/codegen/config.cpp:24
# Option F-a: no value of function_table_base is imposed. A 0 does not undo an inherited
# value (MergeScalar, src/codegen/config.cpp:40-41): any occurrence is a conflict.
TABLE_BASE_KEY = "function_table_base"
# Derogation G-3 to C-a (D-021): the only change to the pinned configuration. The test copy
# of default.toml lacks its one top-level function_table_base line; the original is kept,
# intact, where no include reaches it.
G3_FILE = "default.toml"
G3_ORIGINAL = "original/default.toml"
G3_LINE = re.compile(rb"^function_table_base[ \t]*=[ \t]*(0[xX][0-9A-Fa-f]+|[0-9]+)[ \t]*$")


def g3_derive(data):
    """Derogation G-3: the test copy of the pinned default.toml, that is its bytes without
    the one line that sets function_table_base at the top level, and nothing else. Refused:
    no such line, the key named more than once (ambiguous), a line of another form, or a
    removal that changes the parsed table otherwise than by that key. Returns (copy, line
    number, problems)."""
    lines = data.splitlines(keepends=True)
    hits = [i for i, line in enumerate(lines) if TABLE_BASE_KEY.encode() in line]
    if not hits:
        return None, None, [f"G-3: {G3_FILE} names no {TABLE_BASE_KEY}: it is not the file "
                            "the derogation was decided on"]
    if len(hits) > 1:
        return None, None, [f"G-3: {G3_FILE} names {TABLE_BASE_KEY} {len(hits)} times: "
                            "ambiguous"]
    index = hits[0]
    if not G3_LINE.match(lines[index].rstrip(b"\r\n")):
        return None, None, [f"G-3: line {index + 1} of {G3_FILE} is not a plain "
                            f"`{TABLE_BASE_KEY} = <integer>` line"]
    copy = b"".join(lines[:index] + lines[index + 1:])
    try:
        original = tomllib.loads(data.decode("utf-8"))
        derived = tomllib.loads(copy.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        return None, None, [f"G-3: {G3_FILE} is not TOML ({type(error).__name__})"]
    expected = {k: v for k, v in original.items() if k != TABLE_BASE_KEY}
    if TABLE_BASE_KEY not in original or derived != expected:
        return None, None, [f"G-3: removing line {index + 1} of {G3_FILE} changes more than "
                            f"its top-level {TABLE_BASE_KEY}"]
    return copy, index + 1, []


# Derogation G-4 to C-a, after G-3 (D-021) and M-1 (D-022). The dispatch table of a module
# sits at image_base + image_size unless function_table_base moves it (SDK patch 0001), and
# the table of default.xex then runs into the image of fifadllzf.xex: measured at the first
# start, table 0x821F0000-0x82430CF8 against image 0x82300000-0x83B50000. Step 2 of
# docs/J2_A3_FUNCTION_TABLE.md section 7 settles the value once the code sizes are known
# (c_def 0x11067C, c_dll 0x1288DD4): the value below is the one that holds whatever they are,
# past the greatest end the table of fifadllzf.xex can have. The inherited value of project A
# is never taken, which is what option F-a protects; the original stays intact in
# config/original/, where no include reaches it. The test copy has exactly two allowed forms:
# the line removed (G-3, for B2) or the line set to this value (G-4, to run the game).
TABLE_BASE_J3 = 0x86C10000


def g4_derive(data):
    """Derogation G-4: the pinned default.toml with the value of its one function_table_base
    line set to TABLE_BASE_J3, and nothing else. The refusals of g3_derive hold, and the
    parsed table must differ from the original by that value alone. Returns (copy, line
    number, problems)."""
    _, number, problems = g3_derive(data)
    if problems:
        return None, None, [text.replace("G-3:", "G-4:") for text in problems]
    lines = data.splitlines(keepends=True)
    index = number - 1
    ending = b""
    for candidate in (b"\r\n", b"\n"):
        if lines[index].endswith(candidate):
            ending = candidate
            break
    written = f"{TABLE_BASE_KEY} = 0x{TABLE_BASE_J3:X}".encode() + ending
    copy = b"".join(lines[:index] + [written] + lines[index + 1:])
    try:
        original = tomllib.loads(data.decode("utf-8"))
        derived = tomllib.loads(copy.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        return None, None, [f"G-4: {G3_FILE} is not TOML ({type(error).__name__})"]
    expected = dict(original)
    expected[TABLE_BASE_KEY] = TABLE_BASE_J3
    if derived != expected:
        return None, None, [f"G-4: setting line {number} of {G3_FILE} changes more than the "
                            f"value of its top-level {TABLE_BASE_KEY}"]
    return copy, number, []


def table_base_state(original, staged):
    """(state, problems) of a staged default.toml against the kept original: "removed" when it
    is the G-3 form, "set" when it is the G-4 form, None with the problems otherwise."""
    copy, _, problems = g3_derive(original)
    if problems:
        return None, problems
    if staged == copy:
        return "removed", []
    g4, _, problems = g4_derive(original)
    if problems:
        return None, problems
    if staged == g4:
        return "set", []
    return None, [f"G-3/G-4: {CONFIG_DIR}/{G3_FILE} is neither the original less its "
                  f"{TABLE_BASE_KEY} line nor that line set to the pinned value"]


def g3_check(original, staged):
    """The problems of a staged default.toml against the kept original: it must be exactly
    g3_derive(original) (G-3) or g4_derive(original) (G-4), byte for byte."""
    return table_base_state(original, staged)[1]


def table_base(private, apply_g4):
    """Write the test copy of default.toml in the G-4 form (`apply_g4`) or back in the G-3
    form, from the kept original, under the lock M-1 takes. Counts and fixed words only."""
    root_fd = os.open(canonical(private), DIR_FLAGS)
    lock_fd = None
    try:
        lock_fd = open_below(root_fd, [PROJECT_DIR, CONFIG_DIR], create=False)
        if not m1_lock(lock_fd, exclusive=True):
            return ["table-base: the M-1 tool or a prepare of B2 holds the lock"], []
        status, original = read_below(root_fd, [PROJECT_DIR, CONFIG_DIR] +
                                      G3_ORIGINAL.split("/"))
        if status != "ok":
            return [f"table-base: {CONFIG_DIR}/{G3_ORIGINAL}: {status}"], []
        copy, _, problems = (g4_derive(original) if apply_g4 else g3_derive(original))
        if problems:
            return problems, []
        staged = os.path.join(canonical(private), PROJECT_DIR, CONFIG_DIR, G3_FILE)
        temporary = os.path.join(os.path.dirname(staged), f".{G3_FILE}.table-base")
        with open(temporary, "wb") as out:
            out.write(copy)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temporary, staged)
        state, problems = table_base_state(original, copy)
        if problems:
            return problems, []
        return [], [f"the test copy of {G3_FILE} is the original with its {TABLE_BASE_KEY} "
                    f"{state}" + (f", at 0x{TABLE_BASE_J3:X}" if state == "set" else "")]
    finally:
        if lock_fd is not None:
            os.close(lock_fd)
        os.close(root_fd)


# Derogation M-1 to C-a (D-022): after G-3, the only other change to the pinned
# configuration. The test copy of the one file the established correlation names lacks the
# one whole line of the [functions] entry ReXGlue v0.11.0 refused (millicode-config); the
# original is kept, intact, in config/original/, where no include reaches it. One removal,
# decided once: any other needs a new arbitration.
#
# PR #38, review 7258486404 (R01): the removal is bound to the proof of the run the owner
# authorised, kept in the private folder and checked at each use: the parameters of the
# mandate below, the address read on the one complete Failed line of that run (never
# written in the repository), the include of that module in the private manifest, the
# journal of the application (logs/m1-<UTC time>/journal.json) and the pinned original.
M1_DECISION = "D-022"
M1_RUN = "b2-run-20261128T194208Z"  # issue #32, comments 7257143970 and 7257220285
M1_MODULE, M1_INCLUDE = 1, 3
M1_ORIGINALS = "original"
M1_TEMPORARY = ".m1"
M1_JOURNAL = "journal.json"
M1_JOURNAL_DIR = re.compile(r"^m1-\d{8}T\d{6}Z(?:-\d{1,2})?$")
M1_LINE = re.compile(rb'^(0[xX]([0-9A-Fa-f]{8}))[ \t]*=[ \t]*\{[ \t]*name[ \t]*=[ \t]*'
                     rb'"sub_([0-9A-Fa-f]{8})"[ \t]*\}[ \t]*(?:#[^\r\n]*)?$')
KEY_TOKEN = re.compile(rb"""^[ \t]*["']?([0-9A-Za-z_+-]+)["']?[ \t]*=""")
# The Failed line of ReXGlue v0.11.0 (main.cpp:146-153) and the millicode-config reason
# (phase_register.cpp:698-704): the same patterns as tools/b2_codegen.py, which the tests
# compare.
M1_FAILED = re.compile(r"^Failed: (.*?)(?: \(after \d+(?:\.\d+)?s\))?$")
M1_REASON = re.compile(r"^function 0x([0-9A-Fa-f]{8}) is millicode, which no config entry "
                       r"may replace$")
M1_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
# D-025: the autofix overlay. One file per binary, config/autofix/<XEX name without .xex>.toml,
# named last in that binary's includes, after those of project A (a later file overrides).
# It holds only a [functions] table of entries ReXGlue v0.11.0 reads (src/codegen/config.cpp:
# 221-262): a start seed { name = "sub_<address>" }, a bound (size or end), or a chunk
# (parent). The files of project A stay as they are; removing the include and the file
# undoes it all.
AUTOFIX_DIR = "autofix"
AUTOFIX_KEY = re.compile(r"^0x[0-9A-F]{8}$")
AUTOFIX_FIELDS = {"name", "size", "end", "parent", "share_registers"}
MAX_AUTOFIX_ENTRIES = 200000
MAX_FILE_READ = 64 << 20
MAX_JOURNAL_READ = 1 << 20
# Phases of a journal. The last three end an attempt; any other is an interrupted one.
M1_ENDED = ("applied", "rolled back", "restored")
M1_PHASES = ("started", "interrupted", "restore started", "restore stopped") + M1_ENDED


def identity_of(st):
    return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns)


def read_regular(dir_fd, name, limit=MAX_FILE_READ):
    """(status, bytes, identity) of the regular file `name` of the folder `dir_fd`, read
    without following a link and without waiting on a FIFO (R03 of review 7258486404):
    lstat, then open and fstat (a regular file, the same device and inode, one link, at most
    `limit` bytes), then a bounded read, then fstat and lstat again (the same identity, the
    same change time, as many bytes as its size). status is "ok", "absent", "not a regular
    file", "large", "changed" or "unreadable"; identity is (device, inode, size, mtime)."""
    try:
        before = os.stat(name, dir_fd=dir_fd, follow_symlinks=False)
    except FileNotFoundError:
        return "absent", None, None
    except OSError:
        return "unreadable", None, None
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
        return "not a regular file", None, None
    if before.st_size > limit:
        return "large", None, None
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY |
                     getattr(os, "O_CLOEXEC", 0), dir_fd=dir_fd)
    except FileNotFoundError:
        return "changed", None, None
    except OSError:
        return "unreadable", None, None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or \
                (st.st_dev, st.st_ino) != (before.st_dev, before.st_ino):
            return "changed", None, None
        chunks, total = [], 0
        while total <= limit:
            chunk = os.read(fd, min(1 << 20, limit + 1 - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
        if total > limit:
            return "large", None, None
        data = b"".join(chunks)
        after = os.fstat(fd)
    except OSError:
        return "unreadable", None, None
    finally:
        os.close(fd)
    if identity_of(after) != identity_of(st) or after.st_ctime_ns != st.st_ctime_ns or \
            len(data) != st.st_size:
        return "changed", None, None
    try:
        again = os.stat(name, dir_fd=dir_fd, follow_symlinks=False)
    except OSError:
        return "changed", None, None
    if identity_of(again) != identity_of(st):
        return "changed", None, None
    return "ok", data, identity_of(st)


def read_below(root_fd, parts, limit=MAX_FILE_READ, out=None):
    """(status, bytes) of the regular file root/parts..., each folder opened without
    following a link (open_below), the file read by read_regular; `out`, a dict, receives
    its identity. status is "ok", "absent", "not a regular file", "large", "changed" or
    "unreadable"."""
    try:
        folder = open_below(root_fd, parts[:-1], create=False)
    except FileNotFoundError:
        return "absent", None
    except OSError:
        return "not a regular file", None
    try:
        status, data, ident = read_regular(folder, parts[-1], limit)
    finally:
        os.close(folder)
    if out is not None:
        out["identity"] = ident
    return status, data


def files_below(root_fd, parts, unreadable):
    """The relative paths of the regular files below root/parts..., links and special
    files included as found (they are refused by the callers), or None when the folder is
    absent. A folder that cannot be opened or listed is appended to `unreadable` ("" for
    the folder itself), never left out in silence: the caller makes it a finding."""
    try:
        top = open_below(root_fd, parts, create=False)
    except FileNotFoundError:
        return None
    except OSError:
        unreadable.append("")
        return []
    found, stack = [], [(top, "")]
    try:
        while stack:
            fd, rel = stack.pop()
            try:
                names = sorted(os.listdir(fd))
            except OSError:
                unreadable.append(rel)
                names = []
            try:
                for name in names:
                    path = f"{rel}/{name}" if rel else name
                    try:
                        st = os.stat(name, dir_fd=fd, follow_symlinks=False)
                        if stat.S_ISDIR(st.st_mode):
                            stack.append((os.open(name, DIR_FLAGS, dir_fd=fd), path))
                            continue
                    except OSError:
                        unreadable.append(path)
                        continue
                    found.append(path)
            finally:
                os.close(fd)
    finally:
        for fd, _ in stack:
            os.close(fd)
    return sorted(found)


def m1_removed_line(original, staged):
    """The index of the one whole line of `original` that `staged` lacks, or None when
    `staged` is not `original` less exactly one whole line."""
    lines, kept = original.splitlines(keepends=True), staged.splitlines(keepends=True)
    if len(lines) != len(kept) + 1:
        return None
    index = next((i for i, (a, b) in enumerate(zip(lines, kept)) if a != b), len(kept))
    return index if lines[:index] + lines[index + 1:] == kept else None


def m1_check(original, staged, name="the file"):
    """The problems of a staged file against its kept original under M-1, and what was
    removed: (problems, info). The staged file must be the original less one whole line,
    a canonical seed `0x<address> = { name = "sub_<address>" }` (a trailing comment
    allowed), the same address twice; the parsed table must be the original's less that
    one [functions] entry, whose value was its name only; no other canonical key of the
    original names that address. info holds the line number, the key and the address:
    private, never shown."""
    index = m1_removed_line(original, staged)
    if index is None:
        return [f"M-1: {name} is not the original less one whole line"], None
    line = original.splitlines(keepends=True)[index].rstrip(b"\r\n")
    match = M1_LINE.match(line)
    if not match or match.group(2).upper() != match.group(3).upper():
        return [f"M-1: the line removed from {name} is not one canonical seed of a "
                "[functions] entry with its name only"], None
    key, address = match.group(1).decode(), int(match.group(2), 16)
    try:
        before = tomllib.loads(original.decode("utf-8"))
        after = tomllib.loads(staged.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        return [f"M-1: {name} is not TOML ({type(error).__name__})"], None
    functions = before.get("functions")
    if not isinstance(functions, dict) or \
            functions.get(key) != {"name": f"sub_{match.group(3).decode()}"}:
        return [f"M-1: the line removed from {name} is not an entry of its [functions] "
                "table with its name only"], None
    same = [k for k in functions if k != key and re.fullmatch(r"0[xX][0-9A-Fa-f]{8}", k)
            and int(k[2:], 16) == address]
    if same:
        return [f"M-1: another key of {name} names the same address: ambiguous"], None
    expected = dict(before, functions={k: v for k, v in functions.items() if k != key})
    if after != expected:
        return [f"M-1: removing the line from {name} changes more than that entry"], None
    return [], {"line": index + 1, "key": key, "address": address}


def m1_derive(original, key, name="the file"):
    """The M-1 copy of `original`: its bytes less the one whole line that spells `key`
    at its start, checked by m1_check. Returns (copy, info, problems)."""
    lines = original.splitlines(keepends=True)
    hits = [i for i, line in enumerate(lines)
            if (match := KEY_TOKEN.match(line)) and match.group(1) == key.encode()]
    if len(hits) != 1:
        return None, None, [f"M-1: {name} spells the key of the entry on {len(hits)} lines, "
                            "not one"]
    copy = b"".join(lines[:hits[0]] + lines[hits[0] + 1:])
    problems, info = m1_check(original, copy, name)
    return (None, None, problems) if problems else (copy, info, [])


def m1_lock(fd, exclusive):
    """The common lock of M-1 (R03 of review 7258486404): an advisory flock on the folder
    project/config/, exclusive while the M-1 tool checks and writes, shared while prepare
    and stage-config --check read. Returns False when another holder has it: the caller
    refuses rather than waits. Processes that do not take it are not stopped; the writes
    of M-1 then rely on the checks of identity and content around the exchange."""
    import fcntl
    try:
        fcntl.flock(fd, (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB)
        return True
    except BlockingIOError:
        return False


def m1_reason_address(root_fd):
    """(status, address) of the reason of the run of the mandate (M1_RUN): the one complete
    Failed line of its codegen.stderr, a millicode-config reason. Read with read_regular,
    bounded; stderr must end with a new line. The address is never shown or written."""
    status, data = read_below(root_fd, ["logs", M1_RUN, "codegen.stderr"])
    if status != "ok":
        return f"stderr of the run {status}", None
    if not data.endswith(b"\n"):
        return "stderr of the run cut", None
    lines = [M1_ANSI.sub("", line.decode("utf-8", "replace")).rstrip("\r")
             for line in data.split(b"\n")[:-1]]
    failed = [m.group(1) for m in (M1_FAILED.match(line) for line in lines) if m]
    if len(failed) != 1:
        return f"{len(failed)} Failed lines in the run, not one", None
    match = M1_REASON.match(failed[0])
    if not match:
        return "the reason of the run is not millicode-config", None
    return "ok", int(match.group(1), 16)


def m1_target(root_fd):
    """(status, rel): the file of include M1_INCLUDE of module M1_MODULE in the private
    manifest, relative to config/: the one file M-1 may change."""
    status, data = read_below(root_fd, [PROJECT_DIR, MANIFEST_NAME])
    if status != "ok":
        return f"the private manifest is {status}", None
    try:
        table = tomllib.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError):
        return "the private manifest is not TOML", None
    tables = [binary for _, binary in binaries(table)]
    if M1_MODULE >= len(tables):
        return f"the private manifest has no module {M1_MODULE}", None
    includes = tables[M1_MODULE].get("includes", [])
    if not isinstance(includes, list) or len(includes) < M1_INCLUDE or \
            not isinstance(includes[M1_INCLUDE - 1], str):
        return f"module {M1_MODULE} has no include {M1_INCLUDE}", None
    path = posixpath.normpath(includes[M1_INCLUDE - 1])
    if not path.startswith(CONFIG_DIR + "/") or path.count("/") < 1 or ".." in path.split("/"):
        return "the include is not a file of config/", None
    rel = path[len(CONFIG_DIR) + 1:]
    if rel == G3_FILE or rel.split("/")[0] == M1_ORIGINALS:
        return "the include is not a file M-1 may change", None
    return "ok", rel


def m1_journals(root_fd):
    """The journals of M-1 in logs/, by folder name: (name, record or None, status). A
    folder without a readable, valid journal has the record None."""
    try:
        logs_fd = open_below(root_fd, ["logs"], create=False)
    except OSError:
        return None
    found = []
    try:
        for name in sorted(os.listdir(logs_fd)):
            if not name.startswith("m1-"):
                continue
            if not M1_JOURNAL_DIR.fullmatch(name):
                found.append((name, None, "not a journal folder name"))
                continue
            status, data = read_below(logs_fd, [name, M1_JOURNAL], MAX_JOURNAL_READ)
            if status != "ok":
                found.append((name, None, f"journal {status}"))
                continue
            try:
                record = json.loads(data.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                found.append((name, None, "journal not JSON"))
                continue
            found.append((name, record, "ok") if isinstance(record, dict)
                         else (name, None, "journal not an object"))
    except OSError:
        return None
    finally:
        os.close(logs_fd)
    return found


def m1_record_ok(record, rel, commit=None):
    """Whether a journal is one of D-022, for the parameters of the mandate and the file
    they name. `commit`, when known (the tool, stage-config --check, which read the clone),
    must be the one the journal names; prepare, without the clone, checks its form."""
    named = record.get("project_a_commit") if isinstance(record, dict) else None
    return (isinstance(record, dict) and record.get("tool") == "b2_m1" and
            record.get("decision") == M1_DECISION and record.get("run_folder") == M1_RUN and
            record.get("module") == M1_MODULE and record.get("include") == M1_INCLUDE and
            isinstance(named, str) and re.fullmatch(r"[0-9a-f]{40}", named) is not None and
            (commit is None or named == commit) and
            record.get("phase") in M1_PHASES and rel is not None and
            record.get("file") == f"{PROJECT_DIR}/{CONFIG_DIR}/{rel}")


def m1_sha256(data):
    import hashlib
    return hashlib.sha256(data).hexdigest()


def m1_verify(root_fd, blobs=None, commit=None):
    """The state of M-1 in the private folder `root_fd`, checked against its proof, read
    only (R01 of review 7258486404). The same function serves the M-1 tool, every prepare
    of B2 and stage-config --check; `blobs`, the files of project A at the pinned commit
    (stage-config --check, the tool), adds the comparison of the kept original with its
    pinned file. Returns a dict:
    - state: "not applied", "applied", "restored", "interrupted" or "invalid";
    - problems: fixed texts, without a path of the private folder, an address or a value;
    - removals: the kept originals but the one of G-3;
    - rel, applied, unresolved, restored, ever: what the tool needs.
    "applied" needs every element of the proof: one journal of D-022 in phase applied, for
    the run, module and include of the mandate and the file the private manifest names
    there; the kept original of that file, whose digest the journal holds (and which is the
    pinned file); the file, whose digest the journal holds, that original less one whole
    seed line (m1_check), the line the journal names; and the address of that line, the one
    the complete Failed line of the run gives. Any other removal, even of a unique seed, a
    removal without its journal, a second application (after a restoration too), an
    interrupted attempt and any doubt are refused."""
    result = {"state": "invalid", "problems": [], "removals": 0, "rel": None,
              "applied": None, "unresolved": [], "restored": [], "ever": 0}
    problems = result["problems"]
    unreadable = []
    originals = files_below(root_fd, [PROJECT_DIR, CONFIG_DIR, M1_ORIGINALS], unreadable) or []
    kept = [rel for rel in originals if rel != G3_FILE]
    result["removals"] = len(kept)
    temporary = [rel for rel in files_below(root_fd, [PROJECT_DIR, CONFIG_DIR], unreadable) or []
                 if posixpath.basename(rel).startswith(".") and rel.endswith(M1_TEMPORARY)]
    journals = m1_journals(root_fd)
    if unreadable or journals is None:
        problems.append("M-1: a folder of the configuration or of the logs is not readable: "
                        "the state of M-1 is not known")
        return result
    status, rel = m1_target(root_fd)
    result["rel"] = rel
    if not kept and not temporary and not journals:
        result["state"] = "not applied"
        return result
    if rel is None:
        problems.append(f"M-1: {status}")
        return result
    applied, restored, unresolved, resolved = [], [], [], set()
    for name, record, journal_status in journals:
        if record is None:
            unresolved.append(name)
        elif not m1_record_ok(record, rel, commit):
            problems.append("M-1: a journal is not one of D-022 for the run, module and "
                            "include of the mandate")
        elif record["phase"] == "applied":
            applied.append((name, record))
        elif record["phase"] == "restored":
            restored.append((name, record))
            refs = record.get("restores")
            resolved.update(refs if isinstance(refs, list) else [])
        elif record["phase"] != "rolled back":
            unresolved.append(name)
    if problems:
        return result
    # A restoration resolves the journals it names, and those they name in turn (a
    # restoration that stopped names the application it was restoring).
    records = {name: record for name, record, _ in journals if isinstance(record, dict)}
    pending = list(resolved)
    while pending:
        refs = (records.get(pending.pop()) or {}).get("restores")
        for ref in refs if isinstance(refs, list) else []:
            if isinstance(ref, str) and ref not in resolved:
                resolved.add(ref)
                pending.append(ref)
    result["ever"] = len(applied) + len(restored)
    result["restored"] = [name for name, _ in restored]
    result["unresolved"] = [name for name in unresolved if name not in resolved]
    active = [(name, record) for name, record in applied if name not in resolved]
    if len(active) == 1:
        result["applied"] = active[0][0]
    if result["unresolved"] or temporary:
        result["state"] = "interrupted"
        problems.append("M-1: an application or a restoration was interrupted, or its state "
                        "is not known: run the M-1 tool with --restore")
        return result
    if len(applied) > 1:
        problems.append("M-1: more than one application: any removal after the first needs "
                        "a new arbitration (D-022)")
        return result
    if not active:
        if kept:
            problems.append("M-1: a kept original without the application of the mandate: "
                            "a removal outside the tool or after a restoration is refused")
            return result
        result["state"] = "restored" if restored else "not applied"
        return result
    name, record = active[0]
    if kept != [rel]:
        problems.append("M-1: the kept originals are not the one of the file of the mandate")
        return result
    parts = [PROJECT_DIR, CONFIG_DIR]
    status, original = read_below(root_fd, parts + [M1_ORIGINALS] + rel.split("/"))
    found, staged = read_below(root_fd, parts + rel.split("/"))
    if status != "ok" or found != "ok":
        problems.append(f"M-1: the kept original is {status}, the file is {found}")
        return result
    if m1_sha256(original) != record.get("original_sha256") or \
            (blobs is not None and blobs.get(rel) != original):
        problems.append("M-1: the kept original is not the pinned file the journal names")
    if m1_sha256(staged) != record.get("copy_sha256"):
        problems.append("M-1: the file is not the copy the journal names")
    line_problems, info = m1_check(original, staged, "the file")
    problems += line_problems
    if info is not None:
        reason, address = m1_reason_address(root_fd)
        if info["line"] != record.get("line"):
            problems.append("M-1: the line removed is not the one the journal names")
        if address is None:
            problems.append(f"M-1: the proof of the run is not readable: {reason}")
        elif info["address"] != address:
            problems.append("M-1: the line removed is not the entry of the reason of the run")
    if not problems:
        result["state"] = "applied"
    return result


def canonical(path):
    """Real path when it exists, so that links are followed; normalised path otherwise."""
    return os.path.realpath(path)


def inside(path, folder):
    """Path comparison only: both must already be resolved."""
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def within(path, folder):
    return inside(canonical(path), canonical(folder))


def load_manifest(path):
    """Returns (table, findings)."""
    try:
        with open(path, "rb") as handle:
            return tomllib.load(handle), []
    except OSError as error:
        return None, [f"cannot read the manifest {path}: {error.strerror}"]
    except tomllib.TOMLDecodeError as error:
        return None, [f"the manifest {path} is not valid TOML: {error}"]


def load_template(path):
    try:
        with open(path, "rb") as handle:
            data = handle.read()
        return data, tomllib.loads(data.decode("utf-8")), []
    except OSError as error:
        return None, None, [f"cannot read the template {path}: {error.strerror}"]
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        return None, None, [f"the template {path} is not valid TOML: {error}"]


def host_path_findings(label, value):
    """A host path of the manifest must be a relative POSIX string; returns its findings."""
    if not isinstance(value, str) or not value:
        return [f"{label} must be a non empty string"]
    if os.path.isabs(value) or value.startswith("~") or re.match(r"^[A-Za-z]:", value) \
            or "\\" in value:
        return [f"{label} is not a relative POSIX path: {value}"]
    return []


def binaries(table):
    """Yields (label, binary table) for the entrypoint and each module."""
    entry = table.get("entrypoint")
    if isinstance(entry, dict):
        yield "[entrypoint]", entry
    modules = table.get("modules", [])
    if isinstance(modules, list):
        for index, module in enumerate(modules):
            if isinstance(module, dict):
                yield f"[[modules]] #{index}", module


def check_table(table, base, private, resolve_path=canonical):
    """The path rules of `check` on a parsed manifest whose folder is base.

    resolve_path turns base + relative value into a resolved path: the real path for a
    manifest on disk, a plain normalised path for the template placed in the virtual
    private folder. Returns (findings, resolved paths by label).
    """
    findings = []
    resolved = {}
    private = resolve_path(private)

    def resolve(label, value):
        problems = host_path_findings(label, value)
        if problems:
            findings.extend(problems)
            return None
        path = resolve_path(os.path.join(base, value))
        resolved[label] = path
        if not inside(path, private):
            findings.append(f"{label} resolves outside the private folder: {path}")
            return None
        return path

    project = table.get("project")
    if not isinstance(project, dict):
        return findings + ["missing [project] table"], resolved
    name = project.get("name")
    if not isinstance(name, str) or not PROJECT_NAME.match(name):
        findings.append(f"[project].name must be an identifier (letters, digits, _): {name!r}")
    game_root = None
    if "game_root" not in project:
        findings.append("[project].game_root is missing: the private layout names it")
    else:
        game_root = resolve("[project].game_root", project["game_root"])
    hook_sources = project.get("hook_sources", [])
    if not isinstance(hook_sources, list):
        findings.append("[project].hook_sources must be an array")
    else:
        for index, folder in enumerate(hook_sources):
            resolve(f"[project].hook_sources #{index}", folder)

    if not isinstance(table.get("entrypoint"), dict):
        findings.append("missing [entrypoint] table")
    if "modules" in table and not isinstance(table["modules"], list):
        findings.append("modules must be an array of tables ([[modules]])")

    generated = os.path.join(private, GENERATED_DIR)
    outputs = []
    guest_paths = set()
    for label, binary in binaries(table):
        xex = resolve(f"{label}.file_path", binary.get("file_path"))
        if xex and game_root and (xex == game_root or not inside(xex, game_root)):
            findings.append(f"{label}.file_path is not under game_root: ReXGlue refuses it")
        out = resolve(f"{label}.out_directory_path", binary.get("out_directory_path"))
        if out:
            if not inside(out, generated) or out == generated:
                findings.append(f"{label}.out_directory_path must be a folder inside "
                                f"{GENERATED_DIR}/, one per binary: {out}")
            if game_root and (inside(out, game_root) or inside(game_root, out)):
                findings.append(f"{label}.out_directory_path overlaps game_root")
            outputs.append((label, out))
        includes = binary.get("includes", [])
        if not isinstance(includes, list):
            findings.append(f"{label}.includes must be an array")
        else:
            for index, include in enumerate(includes):
                resolve(f"{label}.includes #{index}", include)
        if label.startswith("[[modules]]"):
            guest = binary.get("guest_path")
            if not isinstance(guest, str) or not guest:
                findings.append(f"{label}.guest_path is missing")
            elif normalize_guest_path(guest) in guest_paths:
                findings.append(f"{label}.guest_path is used twice: {guest}")
            else:
                guest_paths.add(normalize_guest_path(guest))
    for index, (label, out) in enumerate(outputs):
        for other_label, other in outputs[index + 1:]:
            if inside(out, other) or inside(other, out):
                findings.append(f"{label} and {other_label} share an output folder: codegen "
                                "deletes the outputs it did not write")
    return findings, resolved


def link_findings(private, relative_parts, label):
    """Every existing component below the private root must be a real folder (the last one
    may be a file): no symbolic link. Stops at the first missing component."""
    findings = []
    path = canonical(private)
    for index, part in enumerate(relative_parts):
        path = os.path.join(path, part)
        try:
            mode = os.lstat(path).st_mode
        except FileNotFoundError:
            break
        except OSError as error:
            findings.append(f"{label}: cannot inspect {path}: {error.strerror}")
            break
        last = index == len(relative_parts) - 1
        if stat.S_ISLNK(mode):
            findings.append(f"{label}: {path} is a symbolic link; init and check follow none")
            break
        if not last and not stat.S_ISDIR(mode):
            findings.append(f"{label}: {path} is not a folder")
            break
    return findings


def output_parts(private, project_base, value):
    """The components of an output folder below the private root, or None if it leaves it."""
    target = os.path.normpath(os.path.join(project_base, value))
    rel = os.path.relpath(target, canonical(private))
    parts = rel.split(os.sep)
    if rel == os.curdir or parts[0] == os.pardir:
        return None
    return parts


def check_manifest(manifest_path, private):
    """The rules of `check` on the manifest file. Returns (findings, resolved)."""
    findings = []
    path = os.path.abspath(manifest_path)
    for candidate in (path, os.path.dirname(path)):
        if os.path.islink(candidate):
            findings.append(f"manifest: {candidate} is a symbolic link; init and check "
                            "follow none")
    if findings:
        return findings, {}
    table, load = load_manifest(manifest_path)
    if table is None:
        return load, {}
    base = os.path.dirname(os.path.abspath(manifest_path))
    found, resolved = check_table(table, base, private)
    return found, resolved


def check_template(template_path, sdk_version=SDK_VERSION):
    """Reads the template file once and checks it (the `template` command)."""
    _, table, findings = load_template(template_path)
    if table is None:
        return findings
    return check_template_table(table, sdk_version)


def check_template_table(table, sdk_version=SDK_VERSION):
    """The template, already parsed, as installed in <private folder>/project/: the rules of
    `check` in a virtual private folder, plus the template only rules (keys, SDK)."""
    findings = []
    base = os.path.join(VIRTUAL_PRIVATE, PROJECT_DIR)
    found, _ = check_table(table, base, VIRTUAL_PRIVATE, resolve_path=os.path.normpath)
    findings += [finding.replace(VIRTUAL_PRIVATE, "<private folder>") for finding in found]
    for key in table:
        if key not in TEMPLATE_TOP_KEYS:
            findings.append(f"the template holds [{key}]: game data belongs to the private "
                            "copy only (CP-7)")
    project = table.get("project", {})
    if isinstance(project, dict):
        for key in project:
            if key not in TEMPLATE_PROJECT_KEYS:
                findings.append(f"the template holds [project].{key}: not a template key")
        if project.get("sdk_version") != sdk_version:
            findings.append(f"[project].sdk_version is {project.get('sdk_version')!r}, the "
                            f"pinned SDK is {sdk_version!r}")
    for label, binary in binaries(table):
        keys = TEMPLATE_MODULE_KEYS if label.startswith("[[modules]]") else TEMPLATE_BINARY_KEYS
        for key in binary:
            if key not in keys:
                findings.append(f"the template holds {label}.{key}: game data belongs to the "
                                "private copy only (CP-7)")
        for key in ("file_path", "out_directory_path"):
            value = binary.get(key)
            if isinstance(value, str) and not value.startswith("../"):
                findings.append(f"{label}.{key} must point out of project/ into the private "
                                f"folder: {value}")
    return findings


def normalize_guest_path(path):
    """Port of rex::string::NormalizeGuestPath (src/base/path.cpp:254-270): separators to
    `/`, a prefix up to `:/` removed (`game:/`, `d:/`), `.` and `..` resolved, leading `/`
    removed, lower case. Used to compare guest paths only."""
    text = path.replace("\\", "/")
    colon = text.find(":")
    if colon != -1 and text[colon + 1:colon + 2] == "/":
        text = text[colon + 2:]
    parts = []
    for part in text.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            if parts:
                parts.pop()
            continue
        parts.append(part)
    return "/".join(parts).lower()


def load_guard(guard_path):
    spec = importlib.util.spec_from_file_location("private_guard", guard_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)


def open_below(root_fd, parts, create):
    """Opens the folder root/parts[0]/.../parts[-1] without following any link, creating the
    missing folders (mode 0700) relative to their parent's descriptor when create is set.
    Returns a descriptor; raises OSError (ELOOP for a link, ENOTDIR, ...) otherwise."""
    fd = os.dup(root_fd)
    try:
        for part in parts:
            try:
                child = os.open(part, DIR_FLAGS, dir_fd=fd)
            except FileNotFoundError:
                if not create:
                    raise
                os.mkdir(part, 0o700, dir_fd=fd)
                child = os.open(part, DIR_FLAGS, dir_fd=fd)
            os.close(fd)
            fd = child
        return fd
    except BaseException:
        os.close(fd)
        raise


def init(private, template, guard_path, repo=None, git="git", before_writes=None):
    """Returns (findings, notes). before_writes, for tests only, runs between the two
    phases."""
    # Phase 1: checks, no write.
    guard = load_guard(guard_path)
    findings = [f"CP-1: {finding}" for finding in guard.check_dir(private, repo=repo, git=git)]
    if findings:
        return findings + ["nothing was written: fix the private folder first "
                           "(private_guard check-dir)"], []
    # The template is read once: the bytes written in phase 2 are the bytes parsed here, and
    # every rule (keys, SDK version, paths) is checked on this same parsed table.
    data, table, load = load_template(template)
    if table is None:
        return [f"template: {finding}" for finding in load] + ["nothing was written"], []
    findings += [f"template: {finding}" for finding in check_template_table(table)]
    real_private = canonical(private)
    project_base = os.path.join(real_private, PROJECT_DIR)
    # Links first: with a link in place, the paths below would resolve through it.
    findings += link_findings(real_private, [PROJECT_DIR, MANIFEST_NAME], "manifest")
    outputs = []
    for label, binary in binaries(table):
        value = binary.get("out_directory_path")
        parts = output_parts(real_private, project_base, value) if isinstance(value, str) \
            else None
        if parts is None:
            continue
        findings += link_findings(real_private, parts, f"{label}.out_directory_path")
        outputs.append((label, parts))
    if not findings:
        installed, _ = check_table(table, project_base, real_private)
        findings += [f"template, installed: {finding}" for finding in installed]
    if findings:
        return findings + ["nothing was written"], []
    if before_writes:
        before_writes()

    # Phase 2: writes, anchored to the root of the private folder.
    notes = []
    manifest = os.path.join(project_base, MANIFEST_NAME)
    try:
        root_fd = os.open(real_private, DIR_FLAGS)
    except OSError as error:
        return [f"cannot open the private folder {real_private}: {error.strerror}"], notes
    try:
        try:
            project_fd = open_below(root_fd, [PROJECT_DIR], create=True)
        except OSError as error:
            return [f"{project_base} changed during init ({error.strerror}): stopped before "
                    "writing the manifest"], notes
        try:
            fd = os.open(MANIFEST_NAME, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
                         | getattr(os, "O_CLOEXEC", 0), 0o600, dir_fd=project_fd)
        except FileExistsError:
            notes.append(f"{manifest} already exists: left as it is")
        except OSError as error:
            return [f"cannot create {manifest} ({error.strerror}): stopped"], notes
        else:
            with os.fdopen(fd, "wb") as target:
                target.write(data)
            notes.append(f"wrote {manifest}")
        finally:
            os.close(project_fd)
        for label, parts in outputs:
            out = os.path.join(real_private, *parts)
            existed = os.path.lexists(out)
            try:
                os.close(open_below(root_fd, parts, create=True))
            except OSError as error:
                return [f"{label}: {out} changed during init ({error.strerror}): stopped"], notes
            if not existed:
                notes.append(f"created {out}")
    finally:
        os.close(root_fd)
    check, _ = check_manifest(manifest, private)
    return check, notes


class StageError(Exception):
    pass


def git_objects(git, source):
    """A reader of the git objects of a local clone: plumbing commands only, which run no
    hook and do not touch the working tree; system and global settings ignored."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT="0")

    def run(*args):
        try:
            result = subprocess.run([git, "-C", source, "-c", "core.fsmonitor=false",
                                     "-c", "core.hooksPath=" + os.devnull, *args],
                                    capture_output=True, env=env, timeout=120)
        except (OSError, subprocess.TimeoutExpired) as error:
            raise StageError(f"git {args[0]}: {error}") from None
        if result.returncode != 0:
            text = result.stderr.decode("utf-8", "replace").strip().splitlines()
            raise StageError(f"git {args[0]}: {text[0] if text else result.returncode}")
        return result.stdout
    return run


def project_a_inputs(git, source, commit):
    """At `commit` of a local clone of project A: the files its manifest includes for each
    binary, and their includes, transitively (relative to the including file, at most 32
    levels, no loop), each a regular file (mode 100644) under pc/config/. Returns (files,
    includes, findings, notes): files maps a path relative to pc/config/ to its bytes;
    includes maps the XEX name of each binary to its includes, as project A writes them."""
    run = git_objects(git, source)
    findings, notes, files, includes = [], [], {}, {}
    try:
        resolved = run("rev-parse", "--verify", "--end-of-options",
                       commit + "^{commit}").decode().strip()
    except StageError as error:
        return {}, {}, [f"project A: commit {commit} not found in {source} ({error})"], []
    if resolved != commit:
        return {}, {}, [f"project A: {commit} resolves to {resolved}: give the full commit "
                        "id of option C-a"], []

    def blob(path):
        listed = run("ls-tree", "-z", "--full-tree", commit, "--", path)
        if not listed:
            raise StageError(f"{path} is not in commit {commit}")
        meta = listed.rstrip(b"\0").split(b"\t", 1)[0].decode().split()
        if meta[0] != "100644" or meta[1] != "blob":
            raise StageError(f"{path} has mode {meta[0]}: not a regular file")
        return run("cat-file", "blob", meta[2])

    def parse(path, data):
        try:
            return tomllib.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
            raise StageError(f"{path}: not TOML ({type(error).__name__})") from None

    def visit(path, depth, chain):
        if depth > MAX_INCLUDE_DEPTH:
            raise StageError(f"{path}: includes deeper than {MAX_INCLUDE_DEPTH} levels")
        if not path.startswith(PROJECT_A_CONFIG + "/"):
            raise StageError(f"{path}: outside {PROJECT_A_CONFIG}/, not part of option C-a")
        if path in chain:
            raise StageError(f"{path}: circular include")
        rel = posixpath.relpath(path, PROJECT_A_CONFIG)
        data = files.get(rel)
        if data is None:
            data = files[rel] = blob(path)
        table = parse(path, data)
        for include in names(table, path):
            visit(posixpath.normpath(posixpath.join(posixpath.dirname(path), include)),
                  depth + 1, chain + [path])

    def names(table, label):
        value = table.get("includes", [])
        if not isinstance(value, list) or not all(isinstance(v, str) and v and
                                                  not v.startswith("/") for v in value):
            raise StageError(f"{label}: includes is not a list of relative paths")
        return value

    try:
        manifest = parse(PROJECT_A_MANIFEST, blob(PROJECT_A_MANIFEST))
        if "includes" in manifest:
            raise StageError(f"{PROJECT_A_MANIFEST}: includes at the top level, not covered "
                             "by option C-a")
        if manifest.get("project", {}).get("hook_sources"):
            notes.append("project A names hook sources: not staged (option C-a, without "
                         "its C++ fixes)")
        binaries = [manifest.get("entrypoint")] + list(manifest.get("modules", []) or [])
        for index, binary in enumerate(binaries):
            if not isinstance(binary, dict):
                continue
            label = f"{PROJECT_A_MANIFEST} binary #{index}"
            xex = posixpath.basename(str(binary.get("file_path", ""))).lower()
            includes[xex] = names(binary, label)
            for include in includes[xex]:
                visit(posixpath.normpath(posixpath.join(posixpath.dirname(
                    PROJECT_A_MANIFEST), include)), 1, [])
    except StageError as error:
        return {}, {}, [f"project A: {error}"], notes
    return files, includes, findings, notes


def set_includes(text, plan):
    """The manifest text with `includes = []` replaced, in the table of each binary, by
    the includes of `plan` (one list per binary, in manifest order), or None if a binary
    table does not hold exactly one `includes = []` line."""
    lines = text.split("\n")
    tables, current = [], None
    for index, line in enumerate(lines):
        head = line.strip()
        if head.startswith("["):
            current = len(tables) if head in ("[entrypoint]", "[[modules]]") else None
            if current is not None:
                tables.append([])
        elif current is not None and head.replace(" ", "") == "includes=[]":
            tables[current].append(index)
    if len(tables) != len(plan) or any(len(found) != 1 for found in tables):
        return None
    for found, values in zip(tables, plan):
        lines[found[0]] = "includes = [" + ", ".join(
            '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
            for value in values) + "]"
    return "\n".join(lines)


def stage_config(private, source, guard_path, repo=None, git="git",
                 commit=PROJECT_A_COMMIT):
    """Option C-a (D-021): copies the test configuration of project A into project/config/
    and names it in the private manifest. Two phases, as init. Returns (findings, notes)."""
    guard = load_guard(guard_path)
    findings = [f"CP-1: {finding}" for finding in guard.check_dir(private, repo=repo, git=git)]
    if findings:
        return findings + ["nothing was written: fix the private folder first"], []
    real_private = canonical(private)
    manifest = os.path.join(real_private, PROJECT_DIR, MANIFEST_NAME)
    findings += link_findings(real_private, [PROJECT_DIR, MANIFEST_NAME], "manifest")
    if findings:
        return findings + ["nothing was written"], []
    try:
        with open(manifest, "rb") as handle:
            data = handle.read()
        text = data.decode("utf-8")
        table = tomllib.loads(text)
    except FileNotFoundError:
        return [f"{manifest} is missing: run init first", "nothing was written"], []
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        return [f"{manifest}: {type(error).__name__}", "nothing was written"], []
    files, includes, found, notes = project_a_inputs(git, source, commit)
    findings += found
    plan = []
    for label, binary in binaries(table):
        xex = os.path.basename(str(binary.get("file_path", ""))).lower()
        if binary.get("includes", []) != []:
            findings.append(f"{label}.includes is already set: stage-config writes only "
                            "into a copy with no include")
        if xex not in includes:
            findings.append(f"{label}: project A has no binary for {xex or 'this file'}")
        plan.append(includes.get(xex, []))
    staged = None if findings else set_includes(text, plan)
    if not findings and staged is None:
        findings.append(f"{manifest}: each binary table must hold one `includes = []` line")
    for rel in files:
        parts = [PROJECT_DIR, CONFIG_DIR] + rel.split("/")
        findings += link_findings(real_private, parts, f"{CONFIG_DIR}/{rel}")
        if os.path.lexists(os.path.join(real_private, *parts)):
            findings.append(f"{PROJECT_DIR}/{CONFIG_DIR}/{rel} exists: never overwritten")
    if not findings:
        # G-3: the one derogation; any other value of the key would still be inherited.
        if G3_FILE not in files:
            findings.append(f"G-3: project A includes no {G3_FILE}")
        else:
            copy, line, problems = g3_derive(files[G3_FILE])
            findings += problems
        for rel, content in files.items():
            if rel != G3_FILE and TABLE_BASE_KEY in tomllib.loads(content.decode("utf-8")):
                findings.append(f"{CONFIG_DIR}/{rel} sets {TABLE_BASE_KEY}: another inherited "
                                "value, not covered by G-3")
        parts = [PROJECT_DIR, CONFIG_DIR] + G3_ORIGINAL.split("/")
        findings += link_findings(real_private, parts, f"{CONFIG_DIR}/{G3_ORIGINAL}")
        if os.path.lexists(os.path.join(real_private, *parts)):
            findings.append(f"{PROJECT_DIR}/{CONFIG_DIR}/{G3_ORIGINAL} exists: never "
                            "overwritten")
    if findings:
        return findings + ["nothing was written"], notes
    writes = dict(files)
    writes[G3_ORIGINAL] = files[G3_FILE]
    writes[G3_FILE] = copy

    root_fd = os.open(real_private, DIR_FLAGS)
    try:
        for rel, content in writes.items():
            *folders, name = rel.split("/")
            folder_fd = open_below(root_fd, [PROJECT_DIR, CONFIG_DIR] + folders, create=True)
            try:
                fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW |
                             getattr(os, "O_CLOEXEC", 0), 0o600, dir_fd=folder_fd)
                with os.fdopen(fd, "wb") as target:
                    target.write(content)
            except OSError as error:
                return [f"{CONFIG_DIR}/{rel}: {error.strerror}: stopped"], notes
            finally:
                os.close(folder_fd)
        project_fd = open_below(root_fd, [PROJECT_DIR], create=False)
        temporary = "." + MANIFEST_NAME + ".stage"
        try:
            fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW |
                         getattr(os, "O_CLOEXEC", 0), 0o600, dir_fd=project_fd)
            with os.fdopen(fd, "wb") as target:
                target.write(staged.encode("utf-8"))
            os.rename(temporary, MANIFEST_NAME, src_dir_fd=project_fd, dst_dir_fd=project_fd)
        except OSError as error:
            return [f"{manifest}: {error.strerror}: stopped"], notes
        finally:
            os.close(project_fd)
    finally:
        os.close(root_fd)
    notes.append(f"project A at {commit}: {len(files)} files copied into "
                 f"{PROJECT_DIR}/{CONFIG_DIR}/, unmodified but one")
    notes.append(f"G-3: {CONFIG_DIR}/{G3_FILE} is the pinned file without its line {line} "
                 f"({TABLE_BASE_KEY}); the original is kept in {CONFIG_DIR}/{G3_ORIGINAL}, "
                 "included by nothing")
    for label, values in zip([label for label, _ in binaries(table)], plan):
        notes.append(f"{label}.includes = {values}")
    check, _ = check_manifest(manifest, private)
    return check, notes


def stage_check(private, source, guard_path, repo=None, git="git", commit=PROJECT_A_COMMIT):
    """`stage-config --check`: the staged configuration against the pinned commit, read
    only, under the common lock of M-1, shared (staged_findings). Returns (findings, notes,
    m1): m1 counts the M-1 removals found and verified. Messages name public paths of
    project A only, never a key, an address or a value."""
    guard = load_guard(guard_path)
    findings = [f"CP-1: {finding}" for finding in guard.check_dir(private, repo=repo, git=git)]
    if findings:
        return findings, [], 0
    files, includes, found, notes = project_a_inputs(git, source, commit)
    if found:
        return found, notes, 0
    root_fd = os.open(canonical(private), DIR_FLAGS)
    lock_fd = None
    try:
        try:
            lock_fd = open_below(root_fd, [PROJECT_DIR, CONFIG_DIR], create=False)
        except OSError:
            return [f"{CONFIG_DIR}/ is not readable"], notes, 0
        if not m1_lock(lock_fd, exclusive=False):
            return ["M-1: the M-1 tool is running: check again once it ends"], notes, 0
        findings, m1, verify = staged_findings(root_fd, files, includes, commit)
    finally:
        if lock_fd is not None:
            os.close(lock_fd)
        os.close(root_fd)
    notes.append(f"project A at {commit}: {len(files)} files checked against the private "
                 f"copy; G-3 derived; M-1 state {verify['state'] if verify else 'not checked'};"
                 f" M-1 removals verified: {m1}")
    return findings, notes, m1


def staged_findings(root_fd, files, includes, commit):
    """The checks of stage-config --check on the private folder `root_fd`, the caller holding
    the common lock: every file C-a copied must be the blob of the commit, except two
    derogations: config/default.toml is its original less the function_table_base line
    (G-3), and the file of M-1, once applied, whose state m1_verify checks against its proof
    (the journal, the run of the mandate, the private manifest), its kept original compared
    with the blob. The private manifest must name the includes of project A;
    config/original/ holds nothing else. Returns (findings, m1, verify)."""
    findings = []
    status, data = read_below(root_fd, [PROJECT_DIR, MANIFEST_NAME])
    if status != "ok":
        return [f"{PROJECT_DIR}/{MANIFEST_NAME}: {status}"], 0, None
    try:
        table = tomllib.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        return [f"{PROJECT_DIR}/{MANIFEST_NAME}: {type(error).__name__}"], 0, None
    for label, binary in binaries(table):
        xex = os.path.basename(str(binary.get("file_path", ""))).lower()
        if xex not in includes:
            findings.append(f"{label} is not a binary of project A at {commit}")
            continue
        problems, _ = autofix_findings(root_fd, xex, binary.get("includes", []),
                                       includes[xex])
        findings += [f"{label}.includes: {problem} (project A at {commit})"
                     for problem in problems]
    verify = m1_verify(root_fd, blobs=files, commit=commit)
    findings += verify["problems"]
    applied = verify["state"] == "applied"
    unreadable = []
    originals = files_below(root_fd, [PROJECT_DIR, CONFIG_DIR, M1_ORIGINALS], unreadable) or []
    expected_originals = {G3_FILE} | ({verify["rel"]} if applied else set())
    for rel, blob in sorted(files.items()):
        where = f"{CONFIG_DIR}/{rel}"
        status, staged = read_below(root_fd, [PROJECT_DIR, CONFIG_DIR] + rel.split("/"))
        if status != "ok":
            findings.append(f"{where}: {status}")
            continue
        if rel == G3_FILE:
            status, original = read_below(root_fd, [PROJECT_DIR, CONFIG_DIR, M1_ORIGINALS,
                                                    G3_FILE])
            if status != "ok":
                findings.append(f"{CONFIG_DIR}/{G3_ORIGINAL}: {status}")
            elif original != blob:
                findings.append(f"{CONFIG_DIR}/{G3_ORIGINAL} is not the file of project A at "
                                f"{commit}")
            else:
                findings += g3_check(blob, staged)
        elif applied and rel == verify["rel"]:
            continue  # checked by m1_verify, against the blob
        elif staged != blob:
            findings.append(f"{where} is not the file of project A at {commit}")
    for rel in originals:
        if rel not in expected_originals:
            findings.append(f"{CONFIG_DIR}/{M1_ORIGINALS}/{rel}: not the original of a file "
                            "of option C-a, or a removal outside M-1")
    if unreadable:
        findings.append(f"{CONFIG_DIR}/: {len(unreadable)} entries not readable; the "
                        "derogations cannot be checked")
    return findings, (1 if applied and not findings else 0), verify


def autofix_include(xex):
    """The include of the autofix overlay of the binary `xex` (D-025), relative to project/."""
    stem = xex[:-len(".xex")] if xex.lower().endswith(".xex") else xex
    return f"{CONFIG_DIR}/{AUTOFIX_DIR}/{stem.lower()}.toml"


def autofix_check(data):
    """(problems, entries) of an autofix overlay (D-025): only a [functions] table whose keys are
    upper-case 0xXXXXXXXX addresses and whose values hold only name (sub_<that address>),
    size or end (positive integers, not both, end above the address), parent (an address)
    and share_registers (a boolean: the caller syncs its localized registers across the
    call, which a function carved out of the middle of another one needs, since ReXGlue
    keeps CR, CTR and XER in locals). Problems are fixed texts: no address or value."""
    try:
        table = tomllib.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        return [f"autofix overlay: not TOML ({type(error).__name__})"], 0
    if set(table) - {"functions"}:
        return ["autofix overlay: a key outside [functions]"], 0
    functions = table.get("functions", {})
    if not isinstance(functions, dict):
        return ["autofix overlay: [functions] is not a table"], 0
    problems = set()
    for key, value in functions.items():
        if not AUTOFIX_KEY.match(key):
            problems.add("autofix overlay: a key is not an upper-case 0xXXXXXXXX address")
            continue
        address = int(key, 16)
        if not isinstance(value, dict) or not value or set(value) - AUTOFIX_FIELDS:
            problems.add("autofix overlay: an entry is not a table of name, size, end, "
                         "parent, share_registers")
            continue
        if "name" in value and value["name"] != f"sub_{key[2:]}":
            problems.add("autofix overlay: a name is not sub_<its address>")
        for field in ("size", "end", "parent"):
            if field in value and (not isinstance(value[field], int)
                                   or isinstance(value[field], bool)
                                   or not 0 < value[field] <= 0xFFFFFFFF):
                problems.add(f"autofix overlay: a {field} is not a positive 32-bit integer")
        if "share_registers" in value and not isinstance(value["share_registers"], bool):
            problems.add("autofix overlay: a share_registers is not a boolean")
        if "size" in value and "end" in value:
            problems.add("autofix overlay: an entry has both size and end")
        if isinstance(value.get("end"), int) and value["end"] <= address:
            problems.add("autofix overlay: an end is not above its address")
    if len(functions) > MAX_AUTOFIX_ENTRIES:
        problems.add(f"autofix overlay: more than {MAX_AUTOFIX_ENTRIES} entries")
    return sorted(problems), len(functions)


def autofix_findings(root_fd, xex, includes, expected):
    """(findings, entries): the includes of one binary of the private manifest against those
    of project A, `expected`. They are equal, or the same followed by the binary's autofix
    overlay (D-025), which must pass autofix_check."""
    overlay = autofix_include(xex)
    if includes == expected:
        return [], 0
    if not isinstance(includes, list) or includes != list(expected) + [overlay]:
        return ["includes are neither those of project A nor those followed by the autofix "
                "overlay of the binary"], 0
    status, data = read_below(root_fd, [PROJECT_DIR] + overlay.split("/"))
    if status != "ok":
        return [f"the autofix overlay is {status}"], 0
    return autofix_check(data)


def report(findings, notes=(), ok_message="nothing found"):
    for note in notes:
        print(f"note: {note}")
    for finding in findings:
        print(f"FOUND: {finding}")
    if findings:
        print(f"{len(findings)} finding(s)")
        return 1
    print(f"OK: {ok_message}")
    return 0


def main(argv):
    parser = argparse.ArgumentParser(prog="private_project", description=__doc__.split("\n")[0])
    parser.add_argument("--private-dir", default=os.environ.get("WC2010_PRIVATE_DIR"),
                        help="the private folder (default: $WC2010_PRIVATE_DIR)")
    parser.add_argument("--template", default=DEFAULT_TEMPLATE, help="the manifest template")
    parser.add_argument("--guard", default=DEFAULT_GUARD, help="path of private_guard.py")
    parser.add_argument("--repo", default=None, help="the repository, refused as private folder")
    parser.add_argument("--git", default="git", help="the git command")
    sub = parser.add_subparsers(dest="command", required=True)
    tpl = sub.add_parser("template", help="check the template of the repository")
    tpl.add_argument("--sdk-version", default=SDK_VERSION)
    sub.add_parser("init", help="copy the template into the private folder")
    stg = sub.add_parser("stage-config", help="copy the test configuration of project A "
                                              "(option C-a, D-021) into project/config/")
    stg.add_argument("--source", required=True, help="a local clone of project A")
    stg.add_argument("--commit", default=PROJECT_A_COMMIT,
                     help="the full commit id (default: that of option C-a)")
    stg.add_argument("--check", action="store_true",
                     help="check the staged copy against the commit and write nothing: G-3 "
                          "and M-1 (D-022) are the only differences allowed")
    tbl = sub.add_parser("table-base", help="derogation G-4: set the function_table_base of "
                                            "the test copy to the pinned value, or undo it")
    one = tbl.add_mutually_exclusive_group(required=True)
    one.add_argument("--set", action="store_true", help="write the G-4 form")
    one.add_argument("--restore", action="store_true", help="write the G-3 form back")
    chk = sub.add_parser("check", help="check the manifest of the private folder")
    chk.add_argument("--manifest", default=None,
                     help=f"default: <private folder>/{PROJECT_DIR}/{MANIFEST_NAME}")
    args = parser.parse_args(argv)

    if args.command == "template":
        return report(check_template(args.template, args.sdk_version),
                      ok_message="the template holds relative paths and no game data")
    if not args.private_dir:
        print("error: WC2010_PRIVATE_DIR is not set and --private-dir is not given")
        return 2
    if not os.path.isabs(args.private_dir):
        print(f"error: the private folder is not an absolute path: {args.private_dir}")
        return 2
    if args.command == "init":
        findings, notes = init(args.private_dir, args.template, args.guard, repo=args.repo,
                               git=args.git)
        return report(findings, notes, ok_message="the project is ready in the private folder")
    if args.command == "stage-config" and args.check:
        findings, notes, _ = stage_check(args.private_dir, args.source, args.guard,
                                         repo=args.repo, git=args.git, commit=args.commit)
        return report(findings, notes, ok_message="the staged configuration is that of "
                                                  "the pinned commit, but for G-3 and M-1")
    if args.command == "stage-config":
        findings, notes = stage_config(args.private_dir, args.source, args.guard,
                                       repo=args.repo, git=args.git, commit=args.commit)
        return report(findings, notes, ok_message="the test configuration is staged")
    if args.command == "table-base":
        findings, notes = table_base(args.private_dir, args.set)
        return report(findings, notes, ok_message="the test copy carries the form asked for")
    manifest = args.manifest or os.path.join(args.private_dir, PROJECT_DIR, MANIFEST_NAME)
    findings, resolved = check_manifest(manifest, args.private_dir)
    notes = [f"{label} -> {path}" for label, path in resolved.items()]
    return report(findings, notes, ok_message="every path resolves inside the private folder")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
