#!/usr/bin/env python3
"""J2 step B2: the compatibility check (docs/J2_B2_COMPATIBILITY.md).

A first `rexglue codegen` of the two modules extracted at B1, with the configuration of
project A as a test input only, run as a controlled step of the engine of
tools/b1_extract.py (docs/J2_LOCAL_STEP_ENGINE.md). This file is the B2 profile of that
engine: it reuses its checks, sandbox, proof of option B (D-018), store closure (D-019),
preflight and postflight, state, resume, summary and diagnosis, and its tree survey, and
adds only what is proper to B2:

- game/ is an input, read-only in the sandbox; it must still be the tree that PB-1
  validated, and its inventory (content, metadata and identity of every entry) must be
  the same before and after the step;
- the configuration inputs that codegen consumes (the manifest, the configurations it
  includes, transitively, hook sources and templates) are inventoried; all but the
  manifest must lie in project/config/, read-only in the sandbox; the manifest may change
  only by its sdk_version line, and codegen.d must list nothing else;
- the arbitrations of D-021: the only consumed function_table_base is the one derogation
  G-4 allows, and none at all without it (F-a),
  config/default.toml is the kept original less that one line and nothing else (G-3),
  the original is consumed by nothing, the time-out is two hours at most (T-a), the log
  level is info (L-a);
- the sandboxed command is `rexglue --log-level info --log-file <run folder>/codegen.log
  codegen <manifest>`, never with --force;
- C2.1 (0 unresolved call, 0 validation error) is read from that log by the parser of
  tools/address_compare.py (A8-bis), which refuses an empty or truncated log; the
  completeness of the generation (a valid codegen.stamp per module, every output it
  lists present, nothing unlisted) is a separate criterion.

`diagnose --run-folder b2-run-<date>` reads, read only, the codegen outputs a run left and
names the stage where codegen stopped, in fixed categories and counts (issue #32, comment
7244754494, docs/J2_B2_DIAGNOSIS.md). For a millicode-config failure it also finds, read
only, the consumed configuration entries at the address of the reason, and says where
they come from under fixed identifiers (issue #32, comment 7254346243,
docs/J2_B2_MILLICODE.md).

A real run of B2 needs its own mandate. Nothing here reads a game file before the step,
decodes, or writes outside the private folder.
"""

import argparse
import errno
import hashlib
import importlib.util
import json
import os
import posixpath
import re
import stat
import sys
import time
import tomllib

VERSION = 1
HERE = os.path.dirname(os.path.realpath(__file__))
MANIFEST = os.path.join("project", "wc2010_manifest.toml")
CONFIG_DIR = os.path.join("project", "config")
RUN_STEP = "codegen"

# What ReXGlue v0.11.0 reads and writes, from its sources (docs/J2_B2_COMPATIBILITY.md §3,
# §6): include depth (src/codegen/config.cpp:24), hook sources (src/codegen/hook_scan.cpp
# :527), keys that name a file or a folder (src/codegen/config_keys.cpp:25-34), outputs
# (src/codegen/codegen_writer.cpp:306-417, project_recompiler.cpp:575-709).
MAX_INCLUDE_DEPTH = 32
HOOK_SUFFIXES = (".cpp", ".cc", ".h", ".hpp")
MANIFEST_ONLY_KEYS = ("file_path", "out_directory_path", "guest_path", "hook_sources")
STAMP = "codegen.stamp"
BUILD_STAMP = "codegen.build.stamp"
DEPFILE = "codegen.d"
REGISTRY_FILES = ("module_registry.cpp", "dll_targets.cmake")
REQUIRED_OUTPUTS = ("_pch.h", "_funcs.h", "_init.h", "_init.cpp", "_register.cpp")
REQUIRED_NAMES = ("sources.cmake", "codegen.partition.json", "codegen.mmio.json")
NUMBERED_OUTPUTS = (re.compile(r"_funcs\.\d+\.h$"), re.compile(r"_recomp\.\d+\.cpp$"))
# The arbitrations of the owner for B2 (D-021, docs/J2_B2_COMPATIBILITY.md §11):
# F-a, no value of function_table_base imposed: a consumed configuration that sets it, even
# to 0, which does not undo an inherited value (src/codegen/config.cpp:40-41), is a
# conflict to arbitrate, never resolved here; T-a, two hours at most; L-a, the info level.
TABLE_BASE_KEY = "function_table_base"
MAX_TIMEOUT = 7200
LOG_LEVEL = "info"
MIB = 1 << 20
# Anomalies of survey_tree that mean the inventory could not be completed.
UNREADABLE = ("unreadable folder", "unreadable entry", "changed while counted")


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise SystemExit(f"error: cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def inside(path, folder):
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def inventory(engine, root, content=True):
    """The inventory of a tree by the engine's survey (links never followed, every
    anomaly reported): its entries, their SHA-256 as one digest, and its anomalies split
    into the unreadable ones (the inventory is incomplete) and the others (links, special
    files, hard links, other file systems)."""
    survey = engine.survey_tree(root, [], listing=True, content=content)
    entries = survey.get("entries", [])
    digest = hashlib.sha256(json.dumps(entries, separators=(",", ":")).encode()).hexdigest()
    unreadable = [a for a in survey["anomalies"] if a[0] in UNREADABLE]
    others = [a for a in survey["anomalies"] if a[0] not in UNREADABLE]
    return {"survey": survey, "entries": entries, "digest": digest,
            "unreadable": unreadable, "others": others}


def config_inputs(manifest, config_root):
    """The configuration inputs `rexglue codegen` consumes for this manifest, resolved as
    ReXGlue does (src/codegen/config.cpp:428-480, manifest.cpp:68-160,
    project_recompiler.cpp:57-75 and 278-290), but with no link followed:

    - the `includes` of the top level of the manifest (the shared layer) and of each binary
      table, relative to the manifest folder, then those of each included file, relative
      to it, depth first, at most 32 levels, circular includes refused;
    - `template_dir`, wherever it is set, relative to the manifest folder;
    - the hook sources of [project].hook_sources.

    Every input must be a regular file (or folder) inside project/config/, reached with no
    link. Returns (inputs, findings): inputs holds the configuration files in load order,
    those reached from binary tables (the ones codegen.d lists), the hook files, the
    template folders, the deepest level and the counts of entries, function_table_base
    settings included."""
    findings = []
    base = os.path.dirname(os.path.realpath(manifest))
    root = os.path.realpath(config_root)
    inputs = {"configs": [], "binary_configs": [], "shared_configs": [], "hook_files": [],
              "template_dirs": [], "depth": 0, "functions": 0, "crt": 0, "table_base": 0}

    def placed(label, path, folder=False):
        """The real path of an input, or None with a finding."""
        if not os.path.lexists(path):
            findings.append(("test-config-invalid", f"{label}: not found"))
            return None
        real = os.path.realpath(path)
        if real != path:
            findings.append(("config-outside", f"{label}: reached through a link"))
            return None
        if not inside(real, root) or real == root and not folder:
            findings.append(("config-outside", f"{label}: outside {CONFIG_DIR}/"))
            return None
        st = os.lstat(real)
        if folder and not stat.S_ISDIR(st.st_mode) or not folder and (
                not stat.S_ISREG(st.st_mode) or st.st_nlink != 1):
            findings.append(("config-outside", f"{label}: not a regular "
                                               f"{'folder' if folder else 'file'}"))
            return None
        return real

    def count(table):
        functions = table.get("functions", {})
        inputs["functions"] += len(functions) if isinstance(functions, dict) else 0
        inputs["crt"] += sum(1 for key in ("setjmp_address", "longjmp_address")
                             if key in table)
        inputs["table_base"] += TABLE_BASE_KEY in table
        if "template_dir" in table:
            value = table["template_dir"]
            if not isinstance(value, str) or not value:
                findings.append(("test-config-invalid", "template_dir is not a string"))
            else:
                real = placed("template_dir", os.path.normpath(os.path.join(base, value)),
                              folder=True)
                if real and real not in inputs["template_dirs"]:
                    inputs["template_dirs"].append(real)

    def visit(table, folder, depth, chain, layer, label):
        includes = table.get("includes", [])
        if not isinstance(includes, list):
            findings.append(("test-config-invalid", f"{label}: includes is not an array"))
            return
        for index, include in enumerate(includes):
            where = f"{label} includes #{index}"
            if not isinstance(include, str) or not include:
                # ReXGlue skips such an element silently: refused here.
                findings.append(("test-config-invalid", f"{where}: not a path"))
                continue
            if depth + 1 > MAX_INCLUDE_DEPTH:
                findings.append(("test-config-invalid", f"{where}: deeper than "
                                                        f"{MAX_INCLUDE_DEPTH} levels"))
                continue
            real = placed(where, os.path.normpath(os.path.join(folder, include)))
            if real is None:
                continue
            rel = os.path.relpath(real, root)
            if real in chain:
                findings.append(("test-config-invalid", f"{where}: circular include"))
                continue
            try:
                with open(real, "rb") as f:
                    parsed = tomllib.load(f)
            except (OSError, tomllib.TOMLDecodeError) as exc:
                findings.append(("test-config-invalid", f"{rel}: {type(exc).__name__}"))
                continue
            inputs["depth"] = max(inputs["depth"], depth + 1)
            reached = inputs[f"{layer}_configs"]
            if real not in reached:
                reached.append(real)
            if real not in inputs["configs"]:
                inputs["configs"].append(real)
                count(parsed)
                for key in MANIFEST_ONLY_KEYS:
                    if key in parsed:
                        findings.append(("test-config-invalid", f"{rel}: {key} belongs to "
                                                                "the manifest"))
            visit(parsed, os.path.dirname(real), depth + 1, chain + [real], layer, rel)

    with open(manifest, "rb") as f:
        table = tomllib.load(f)
    shared = {k: v for k, v in table.items() if k not in ("project", "entrypoint", "modules")}
    count(shared)
    visit(shared, base, 0, [], "shared", "manifest")
    binaries = [table.get("entrypoint")] + list(table.get("modules", []) or [])
    for index, binary in enumerate(binaries):
        if isinstance(binary, dict):
            count(binary)
            visit(binary, base, 0, [], "binary", f"binary #{index}")
    project = table.get("project", {})
    for index, folder in enumerate(project.get("hook_sources", []) or []):
        if not isinstance(folder, str) or not folder:
            continue  # private_project.check_manifest reports it
        real = placed(f"hook_sources #{index}", os.path.normpath(os.path.join(base, folder)),
                      folder=True)
        if real is None:
            continue
        for top, _, names in os.walk(real, onerror=lambda exc: findings.append(
                ("tree-unreadable", f"hook_sources #{index}: {exc.strerror}"))):
            inputs["hook_files"] += [os.path.join(top, n) for n in sorted(names)
                                     if n.endswith(HOOK_SUFFIXES)]
    return inputs, findings


def read_depfile(path):
    """The inputs of codegen.d (output_stamp.cpp:84-119): `target:` then one escaped
    absolute path per continued line. Returns (target, inputs) or None if unreadable or in
    another format."""
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except (OSError, UnicodeDecodeError):
        return None
    if not text.endswith("\n"):
        return None
    parts = text[:-1].split(" \\\n  ")
    if not parts[0].endswith(":"):
        return None

    def unescape(value):
        out, i = [], 0
        while i < len(value):
            if value[i] == "\\" and i + 1 < len(value) and value[i + 1] in " #":
                out.append(value[i + 1])
                i += 2
            elif value.startswith("$$", i):
                out.append("$")
                i += 2
            else:
                out.append(value[i])
                i += 1
        return "".join(out)

    return unescape(parts[0][:-1]), [os.path.normpath(unescape(p)) for p in parts[1:]]


def read_stamp(path):
    """The outputs listed by a codegen.stamp (output_stamp.cpp:18-46), or None if it is
    missing, not a regular file, or not a stamp of version 1 with a fingerprint and a
    non-empty list of plain names."""
    try:
        st = os.lstat(path)
        if not stat.S_ISREG(st.st_mode):
            return None
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(doc, dict) or doc.get("version") != 1:
        return None
    fingerprint, outputs = doc.get("fingerprint"), doc.get("outputs")
    if not isinstance(fingerprint, str) or not fingerprint or not isinstance(outputs, list):
        return None
    if not outputs or len(set(outputs)) != len(outputs) or not all(
            isinstance(n, str) and n and n not in (".", "..") and os.sep not in n
            for n in outputs):
        return None
    return {"fingerprint": fingerprint, "outputs": outputs}


# --- diagnose: where a codegen run stopped (issue #32, comment 7244754494) -----------------
# Read only, on a run folder the owner keeps. ReXGlue v0.11.0 writes each log line to the
# log file and to stderr (src/rexglue/main.cpp:59-83, ui/ui.cpp:116-120), and the reason
# of a failure to stderr only: "Failed: <reason> (after <seconds>s)", exit status 1
# (main.cpp:146-153, ui/ui.cpp:198-204). The diagnosis names the stage the run reached and
# the stage of the failure from fixed families of messages of those sources. It shows no
# line, path, address, value or hash: only fixed names and counts. It says where the run
# stopped, never why.
STAGES = ("start", "manifest", "inputs", "runtime", "modules", "config-image", "analysis",
          "write", "finish")
DIAGNOSED_CODEGEN = ("codegen.stdout", "codegen.stderr", "codegen.log")
MAX_SCAN = 64 << 20
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
# "2026-11-28 19:50:17.227 E system     t00315 <message>" (main.cpp:74, observed).
LOG_LINE = re.compile(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{3} ([A-Z]) +\S+ +t\d+ (.*)$")
FAILED_LINE = re.compile(r"^Failed: (.*?)(?: \(after \d+(?:\.\d+)?s\))?$")
STATUS_CODE = re.compile(r"\bstatus ([0-9A-Fa-f]{8})\b")
# include/rex/kernel/types/status.h:40-89: names only, the codes are not shown.
STATUS_NAMES = {
    0xC0000001: "UNSUCCESSFUL", 0xC0000002: "NOT_IMPLEMENTED",
    0xC0000003: "INVALID_INFO_CLASS", 0xC0000004: "INFO_LENGTH_MISMATCH",
    0xC0000005: "ACCESS_VIOLATION", 0xC0000008: "INVALID_HANDLE",
    0xC000000D: "INVALID_PARAMETER", 0xC000000F: "NO_SUCH_FILE", 0xC0000011: "END_OF_FILE",
    0xC0000017: "NO_MEMORY", 0xC0000021: "ALREADY_COMMITTED", 0xC0000022: "ACCESS_DENIED",
    0xC0000023: "BUFFER_TOO_SMALL", 0xC0000024: "OBJECT_TYPE_MISMATCH",
    0xC0000033: "OBJECT_NAME_INVALID", 0xC0000034: "OBJECT_NAME_NOT_FOUND",
    0xC0000035: "OBJECT_NAME_COLLISION", 0xC000003A: "OBJECT_PATH_NOT_FOUND",
    0xC0000043: "SHARING_VIOLATION", 0xC0000045: "INVALID_PAGE_PROTECTION",
    0xC000007A: "PROCEDURE_NOT_FOUND", 0xC000009A: "INSUFFICIENT_RESOURCES",
    0xC00000A0: "MEMORY_NOT_ALLOCATED", 0xC00000BA: "FILE_IS_A_DIRECTORY",
    0xC00000BB: "NOT_SUPPORTED", 0xC00000D4: "NOT_SAME_DEVICE",
    0xC0000103: "NOT_A_DIRECTORY", 0xC0000135: "DLL_NOT_FOUND",
    0xC0000139: "ENTRYPOINT_NOT_FOUND", 0xC0000225: "NOT_FOUND",
    0xC0000262: "DRIVER_ORDINAL_NOT_FOUND", 0xC0000263: "DRIVER_ENTRYPOINT_NOT_FOUND",
}
# The reasons a codegen run returns, in the order of the run (reason id, stage, pattern).
# The first that matches wins.
REASONS = tuple((rid, stage, re.compile(pattern)) for rid, stage, pattern in (
    # rexglue/command/codegen_command.cpp:59-66, 96-100, 137-178, 185-196
    ("not-a-manifest", "manifest", r" has no \[project\] section and is not a manifest"),
    ("manifest-load", "manifest", r"^Failed to load manifest$"),
    # codegen/project_recompiler.cpp:224-332
    ("unknown-target", "inputs", r"^Unknown --target value"),
    ("shared-output", "inputs", r"^out_directory_path '.*' is shared by "),
    ("hook-claimed", "inputs", r"already has a \[\[midasm_hook\]\] in the config$"),
    ("entry-not-found", "inputs", r"^Entrypoint XEX not found: "),
    ("game-root", "inputs", r"^\[project\]\.game_root '.*' does not resolve to a directory$"),
    ("entry-outside-root", "inputs", r"^Entrypoint XEX '.*' resolves outside game root"),
    ("no-tool-app", "inputs", r"^the run needs a tool app$"),
    # project_recompiler.cpp:358-365, codegen/tool_runtime.cpp:58-80,
    # kernel/title_state.cpp:186-202, 602-648
    ("runtime-load", "runtime", r"^Failed to load entrypoint XEX: (runtime load failed|another "
                                r"runtime is active|the kernel module is not running|the "
                                r"runtime was not built|the title is already loaded)"),
    ("entry-vfs-not-found", "modules", r"^Failed to load entrypoint XEX: Entrypoint XEX .* was "
                                       r"not found$"),
    ("entry-load", "modules", r"^Failed to load entrypoint XEX: Failed to load XEX \("),
    ("shim-heap", "modules", r"^Failed to load entrypoint XEX: shim heap initialization "
                             r"failed$"),
    ("entry-other", "runtime", r"^Failed to load entrypoint XEX: "),
    # project_recompiler.cpp:376-427
    ("dll-not-found", "modules", r"^DLL XEX not found: "),
    ("dll-outside-root", "modules", r"^DLL '.*' resolves outside game root"),
    ("dll-load", "modules", r"^Failed to load DLL module: "),
    ("filesystem-module", "modules", r"^the file system module is not running$"),
    ("xex-header", "modules", r"^Cannot read the XEX header of "),
    # project_recompiler.cpp:428-456
    ("entries-outside-image", "config-image", r"^Manifest entries are in no binary image: "),
    ("config-after-shared", "config-image", r"^Config invalid after the shared manifest "
                                            r"entries: "),
    # codegen/analyze.cpp:24-77, phase_register.cpp:695-760, phase_validate.cpp:193-200
    ("millicode-config", "analysis", r"^function 0x[0-9A-Fa-f]{8} is millicode, which no "
                                     r"config entry may replace$"),
    ("pdata", "analysis", r"^(Exception DataDirectory not found|Cannot find section "
                          r"containing PDATA|pdata entry )"),
    ("validation", "analysis", r"^Validation failed: \d+ unresolved calls, \d+ millicode "
                               r"errors$"),
    # codegen_writer.cpp:268, 442-492, project_recompiler.cpp:562-703
    ("write-blocked", "write", r"^Code generation blocked: \d+ validation errors"),
    ("write", "write", r"^(Write failed for |Failed to write stamp for |Failed to write |"
                       r"Failed to create output dir |Failed while writing )"),
))
# Families of the error and warning messages, by the stage that writes them.
FAMILIES = tuple((name, re.compile(pattern)) for name, pattern in (
    # codegen/manifest.cpp:68-160, codegen/config.cpp:95-520
    ("manifest", r"^(Failed to parse manifest |Manifest |manifest |config |Failed to parse "
                 r"config file |Missing required field|Invalid function address key|Invalid "
                 r"\[|Function 0x[0-9A-Fa-f]{8}: |Missing '|Empty 'labels'|\[mmio\.)"),
    # kernel/memory.cpp:220-430, 790-1800
    ("runtime", r"^(Unable to reserve|Unable to find a continuous block|MapViews|BaseHeap::|"
                r"PhysicalHeap::|Failed to allocate function table)"),
    # kernel/user_module.cpp:110-180, xex_module.cpp:80-270, module_registry.cpp:200-610
    ("modules", r"(^Unknown module magic|^File .* was not found$|XEX|^Import library |"
                r" is not exported$|^GetProcAddress|^Recompiled module |^ModuleRegistry|"
                r"^Failed to load shared library|^ReX(RegisterModule|GetModuleImage)|"
                r"^InitializeFunctionTable failed|^DllMain|^UnloadUserModule)"),
    # codegen/analyze.cpp:100-130, phase_validate.cpp:50-200
    ("analysis", r"(^Analyze: |^=== ANALYSIS ERRORS ===$|^Analysis failed for |^Total: \d+ "
                 r"errors$|^(UnresolvedCall|Millicode|Unknown) \(\d+\):$| from 0x"
                 r"[0-9A-Fa-f]{8}|^functions 0x|^Validation failed)"),
    # codegen_writer.cpp:442-492, output_stamp.cpp:18-80
    ("write", r"^(Failed to write|Failed to delete stale output|Failed while writing|Ignoring "
              r"malformed codegen stamp|Could not read .* for fingerprinting|Code generation "
              r"blocked)"),
))
FAMILY_NAMES = tuple(name for name, _ in FAMILIES) + ("unclassified",)
FAMILY_STAGE = {"manifest": "manifest", "runtime": "runtime", "modules": "modules",
                "analysis": "analysis", "write": "write"}
# Markers of progress on stderr (main.cpp:143, codegen_command.cpp:109-125, ui/progress.cpp).
MARKERS = tuple((name, re.compile(pattern)) for name, pattern in (
    ("banner", r"^ReXGlue v\S+ Recompilation Toolkit$"),
    ("project-header", r"^  Project:  "),
    ("recompiling", r"^Recompiling \S+$"),
    ("runtime-modules", r"^module '[A-Za-z0-9_]+' loaded from '"),
    ("memory-mapped", r"^Guest memory mapped at virtual base "),
    ("binary-info", r"^\s*Title ID\b"),
    ("module-start", r"^  start  (?!project::)"),
    ("module-done", r"^  done   (?!project phase)"),
    ("project-phase", r"^  start  project::"),
    ("done", r"^Done in \d"),
))
MARKER_NAMES = tuple(name for name, _ in MARKERS)
# "  phase  <module>: <phase>" (ui/progress.cpp:124), once per phase of each module, in the
# order of the run: the modules are analysed one after the other, and a phase that fails
# ends the run (project_recompiler.cpp:536-552, analyze.cpp:24-77).
PHASE_LINE = re.compile(r"^  phase  (.*): (\w+)$")
PHASES = ("Register", "Scan", "Discover", "GapFill", "Merge", "Validate", "Write")


def read_lines(folder, name, raw=None, meta=None):
    """(kind, lines, not_utf8): the lines of one output of `folder` (a RunFolder of the
    engine: a regular file only, never a link, a FIFO, a socket or a folder, never waited
    for), MAX_SCAN bytes at most. kind is absent, unreadable, not-regular, empty, text,
    partial (its last line is cut) or large (longer than what was read). The lines are
    only classified. `raw`, a dict, receives (status, bytes, large) of the read, so that a
    caller analyses the very bytes classified here (PR #39, review 7258486859, R02). `meta`,
    a dict, receives the identity (device, inode, size, mtime_ns) of that read, or None
    (PR #41, review 7281022608, R02)."""
    out = {}
    status, data, large = folder.read(name, MAX_SCAN, out)
    if raw is not None:
        raw[name] = (status, data, large)
    if meta is not None:
        meta[name] = out.get("identity")
    if status != "ok":
        return status, [], 0
    if not data.strip():
        return "empty", [], 0
    kind = "large" if large else "text" if data.endswith(b"\n") else "partial"
    raw = data.split(b"\n")
    if raw[-1] == b"":
        raw.pop()
    lines, not_utf8 = [], 0
    for item in raw:
        try:
            text = item.decode("utf-8")
        except UnicodeDecodeError:
            not_utf8 += 1
            text = item.decode("utf-8", "replace")
        lines.append(ANSI.sub("", text).rstrip("\r"))
    return kind, lines, not_utf8


def family_of(text):
    return next((name for name, pattern in FAMILIES if pattern.search(text)), "unclassified")


# PR #36, review 7245422818 (R02): the stage of the failure is known only from one complete
# Failed line of a complete stderr; anything else is a presumed stage, a hint that is never
# a proof, or unknown. The stage reached is a lower bound from the markers seen: a marker
# that is absent proves nothing on a cut stderr, and nothing is known without stderr.
READABLE = ("text", "partial", "large")
FAILURE_LINES = {"text": "one, complete", "partial": "one, in a cut stderr",
                 "large": "one, in a stderr larger than the scan"}
LATER_STAGES = {"text": "no marker of a later stage on a complete stderr",
                "partial": "not excluded: stderr is cut",
                "large": "not excluded: stderr is larger than the scan"}
PRESUMED_BASES = {
    "failed-line": "the Failed line of an incomplete stderr",
    "stderr": "the last message of a known family on stderr, with no progress after it",
    "log": "the last error of the log, whose order against progress is not known"}
NO_PRESUMPTION = {"certain": "none: the stage is read on a complete Failed line",
                  "progress": "none: each message of a known family is followed by progress",
                  None: "none"}


def codegen_diagnosis(folder, expected_binaries, summary, expected_names=None,
                      exit_code=None, raw=None, meta=None):
    """The categories and counts of the codegen outputs of a run folder (see above).
    `folder` is a RunFolder; `expected_binaries` an int or None; `summary` the pattern of
    the `Codegen summary` line (address_compare). With `expected_names`, the display names
    ReXGlue gives the binaries of the manifest, in its order, and `exit_code`, the
    measure of the validation module by module is made (measure_sequence); without them,
    it is not known. `raw` receives the bytes read, `meta` the identity of each read
    (read_lines)."""
    facts = {"outputs": {}}
    texts = {}
    for name in DIAGNOSED_CODEGEN:
        kind, lines, not_utf8 = read_lines(folder, name, raw, meta)
        facts["outputs"][name] = {"kind": kind, "lines": len(lines), "not_utf8": not_utf8}
        texts[name] = lines
    facts["app_logs"] = sum(1 for n in folder.names() if re.fullmatch(r"rexglue_\d+\.log", n))
    levels, other_format = {}, 0
    errors = dict.fromkeys(FAMILY_NAMES, 0)
    warnings = dict.fromkeys(FAMILY_NAMES, 0)
    last_log_error = None
    failed_targets = []
    summaries = 0
    for line in texts["codegen.log"]:
        match = LOG_LINE.match(line)
        if not match:
            other_format += 1
            continue
        level, message = match.groups()
        levels[level] = levels.get(level, 0) + 1
        if summary.search(message):
            summaries += 1
        if level in ("E", "C"):
            last_log_error = family_of(message)
            errors[last_log_error] += 1
            failed_for = ANALYSIS_FAILED.match(message)
            if failed_for:
                failed_targets.append(failed_for.group(1))
        elif level == "W":
            warnings[family_of(message)] += 1
    markers = dict.fromkeys(MARKER_NAMES, 0)
    phases = dict.fromkeys(PHASES + ("other",), 0)
    stderr_families = dict.fromkeys(FAMILY_NAMES[:-1], 0)
    reasons = []
    last_family, last_family_at, last_progress_at = None, -1, -1
    # S-2: the progress lines in their order, for measure_sequence. Module names are kept
    # in memory only, compared with the expected ones, never shown.
    events = []
    for index, line in enumerate(texts["codegen.stderr"]):
        failed = FAILED_LINE.match(line)
        if failed:
            reasons.append(failed.group(1))
            events.append(("failed",))
            continue
        if line == PROJECT_PHASE_DONE:
            events.append(("project-done",))
            last_progress_at = index
            continue
        phase = PHASE_LINE.match(line)
        marker = None if phase else next((name for name, pattern in MARKERS
                                          if pattern.search(line)), None)
        if phase:
            phases[phase.group(2) if phase.group(2) in PHASES else "other"] += 1
            events.append(("phase", phase.group(1), phase.group(2)))
            last_progress_at = index
            continue
        if marker:
            markers[marker] += 1
            events.append(progress_event(marker, line))
            last_progress_at = index
            continue
        family = family_of(line)
        if family != "unclassified":
            stderr_families[family] += 1
            last_family, last_family_at = family, index
    stderr_kind = facts["outputs"]["codegen.stderr"]["kind"]
    readable = stderr_kind in READABLE
    reason, reason_stage, status = "none", None, None
    if len(reasons) > 1:
        reason = "several"
    elif reasons:
        reason, reason_stage = next(((rid, st) for rid, st, pattern in REASONS
                                     if pattern.search(reasons[0])), ("unknown", None))
        code = STATUS_CODE.search(reasons[0])
        if code:
            status = STATUS_NAMES.get(int(code.group(1), 16), "other")
        address = REASON_ADDRESS.match(reasons[0])
        if address:
            facts["_reason_address"] = int(address.group(1), 16)
        summary_counts = VALIDATION_REASON.match(reasons[0])
        if summary_counts:
            facts["_validation_summary"] = (int(summary_counts.group(1)),
                                            int(summary_counts.group(2)))
    failure_line = ("no readable stderr" if not readable else "several" if len(reasons) > 1
                    else FAILURE_LINES[stderr_kind] if reasons else "none")
    # The three categories: read on one complete Failed line, presumed, or unknown.
    failure, presumed, basis = "unknown", None, None
    if reason_stage and failure_line == "one, complete":
        failure, basis = reason_stage, "certain"
    elif reason_stage:
        presumed, basis = reason_stage, "failed-line"
    elif last_family is not None and last_progress_at > last_family_at:
        basis = "progress"
    elif last_family is not None:
        presumed, basis = FAMILY_STAGE.get(last_family), "stderr"
    elif not readable and last_log_error in FAMILY_STAGE:
        presumed, basis = FAMILY_STAGE[last_log_error], "log"
    reached = "none"
    for name, at in (("banner", "start"), ("project-header", "manifest"),
                     ("recompiling", "inputs"), ("runtime-modules", "runtime"),
                     ("memory-mapped", "runtime"), ("binary-info", "modules")):
        if markers[name]:
            reached = at
    if markers["module-start"] or any(phases[p] for p in PHASES if p != "Write"):
        reached = "analysis"
    if phases["Write"]:
        reached = "write"
    if markers["project-phase"] or markers["done"] or summaries:
        reached = "finish"
    if reached == "none":
        reached = "none seen" if readable else "not known"
    else:
        reached = f"at least {reached}"
    facts.update(log_levels=levels, log_other_format=other_format, log_errors=errors,
                 log_warnings=warnings, stderr_families=stderr_families, markers=markers,
                 phases=phases, failure_lines=len(reasons), reason=reason,
                 reason_stage=reason_stage, status=status, summaries=summaries,
                 failure_line=failure_line,
                 binaries=(markers["binary-info"] if readable else None, expected_binaries),
                 reached=reached,
                 later_stages=LATER_STAGES.get(stderr_kind, "not known: no readable stderr"),
                 failure_stage=failure, presumed_stage=presumed, presumed_basis=basis)
    # S-2: the validation of each module, measured on a complete stderr only, from the
    # sequence of its progress lines (measure_sequence).
    if expected_names is None:
        facts["modules_validated"], facts["stderr_sequence"] = None, "not known"
    elif stderr_kind != "text":
        facts["modules_validated"], facts["stderr_sequence"] = 0, "not known"
    else:
        measured, consistent = measure_sequence(events, list(expected_names), reason,
                                                reason_stage, exit_code)
        facts["modules_validated"] = measured if consistent else 0
        facts["stderr_sequence"] = "consistent" if consistent else "inconsistent"
    # Never shown: they only serve the correlation with the configuration (see below).
    facts["_failed_targets"] = failed_targets
    return facts


PROJECT_PHASE_DONE = "  done   project phase"  # ui/progress.cpp:177
MODULE_START = re.compile(r"^  start  (?!project::)(.+)$")
MODULE_DONE = re.compile(r"^  done   (?!project phase)(.+) \(\d+(?:\.\d+)?s\)$")
ANALYSIS_PHASES = PHASES[:-1]
EARLY_MARKERS = ("banner", "project-header", "recompiling", "runtime-modules",
                 "memory-mapped", "binary-info")
EARLY_STAGES = ("start", "manifest", "inputs", "runtime", "modules", "config-image")


def progress_event(marker, line):
    """One progress line of stderr as an event of measure_sequence."""
    if marker == "module-start":
        return ("start", MODULE_START.match(line).group(1))
    if marker == "module-done":
        done = MODULE_DONE.match(line)
        return ("done", done.group(1)) if done else ("other", marker)
    if marker == "project-phase":
        return ("project",)
    if marker == "done":
        return ("finish",)
    if marker in EARLY_MARKERS:
        return ("early", marker)
    return ("other", marker)


def measure_sequence(events, names, reason, reason_stage, exit_code):
    """(modules measured, consistent): S-2 of docs/J2_B2_C21_STDERR.md, strict (PR #39,
    review 7258486859, R01). On a complete stderr of ReXGlue v0.11.0, not a terminal
    (ui/progress.cpp), the run is, in this order (project_recompiler.cpp:520-720,
    analyze.cpp:24-77, main.cpp:143-153):
    - the lines before the analysis (banner, header, modules loaded, binary information);
    - for each binary of the manifest, in its order, under its display name (the file name
      of its file_path): `start`, then the phases Register to Validate, each once;
    - for each binary again: `start`, the phase Write, `done`; then the project phases,
      each `start project::...` and `done project phase`; then `Done in`;
    - a failure ends the run where it happens, with one Failed line, the last progress
      line, whose reason belongs to the stage it interrupts.
    The validation of a module is known when its Validate line is followed by the start of
    the next module (or of the writing), or when the Failed line right after it is a
    validation failure. Anything else, a name that is not the expected one, a phase out of
    order, missing or twice, a marker of an earlier stage, a reason of another stage, an
    exit status that does not match the Failed line, makes the sequence inconsistent: then
    nothing is measured."""
    n = len(names)
    if not n or len(set(names)) != n:
        return 0, False
    failed = [i for i, event in enumerate(events) if event[0] == "failed"]
    if exit_code not in (0, 1) or len(failed) > 1 or (exit_code == 0) != (not failed):
        return 0, False
    if failed and failed[0] != len(events) - 1:
        return 0, False
    if any(event[0] == "other" for event in events):
        return 0, False
    pos = 0
    while pos < len(events) and events[pos][0] == "early":
        pos += 1
    if any(event[0] == "early" for event in events[pos:]):
        return 0, False
    measured = 0
    for i, name in enumerate(names):
        if pos < len(events) and events[pos][0] == "failed" and i == 0:
            return 0, reason_stage in EARLY_STAGES
        if pos == len(events) or events[pos] != ("start", name):
            return measured, False
        pos += 1
        for phase in ANALYSIS_PHASES:
            if pos < len(events) and events[pos][0] == "failed":
                return measured, reason_stage == "analysis" and reason != "validation"                     and phase != "Register"
            if pos == len(events) or events[pos] != ("phase", name, phase):
                return measured, False
            pos += 1
        if pos == len(events):
            return measured, False
        if events[pos][0] == "failed":
            return (measured + 1, True) if reason == "validation" else (measured, False)
        if events[pos] != ("start", names[i + 1] if i + 1 < n else names[0]):
            return measured, False
        measured += 1
    for name in names:
        if pos < len(events) and events[pos][0] == "failed":
            return measured, reason_stage == "write"
        if events[pos:pos + 2] != [("start", name), ("phase", name, "Write")]:
            return measured, False
        pos += 2
        if pos < len(events) and events[pos][0] == "failed":
            return measured, reason_stage == "write"
        if pos == len(events) or events[pos] != ("done", name):
            return measured, False
        pos += 1
    while events[pos:pos + 1] == [("project",)]:
        pos += 1
        if pos < len(events) and events[pos][0] == "failed":
            return measured, reason_stage == "write"
        if events[pos:pos + 1] != [("project-done",)]:
            return measured, False
        pos += 1
    if events[pos:] == [("failed",)]:
        return measured, reason_stage == "write"
    return measured, events[pos:] == [("finish",)] and exit_code == 0


# --- Issue #32, comment 7261851098: the findings of the second real run, read only ---------
#
# Two sections of diagnose (docs/J2_B2_RUN2_DIAGNOSIS.md), each in two parts: the record of
# the run (the report and the outputs it left), and observations made now. An observation
# made now is never a proof of what happened during the run.
#
# postflight_lines classifies the "file written outside the private folder" findings of the
# postflight (tools/private_guard.py, changed_since). The record: the findings of the
# report, the guard output of the run folder read in full (RunFolder), each line in a known
# form, the same findings, with the same redacted details, as the report, each path once.
# Now: of each path only its metadata, each folder on the way opened as a path (O_PATH)
# and never followed through a link; of the private folder only identities (device,
# inode), walked with descriptors (private_index); no file outside the private folder is
# opened, no name of the private folder is kept. It never says which process wrote a file.
# A global conclusion is given only when the record is consistent and every path is known
# now; any shared identity is signalled whatever else is missing.

WRITTEN_OUTSIDE = "FINDING: file written outside the private folder: "
GUARD_LINE = re.compile(r"(?:note: |FINDING: |OK: |error: ).*|\d+ finding\(s\)")
MAX_PRIVATE_ENTRIES = 2_000_000
MAX_PRIVATE_DEPTH = 128
HOME_AREAS = (((".cache",), "cache"), ((".config",), "config"), ((".local", "share"), "data"),
              ((".local", "state"), "state"))
PLACES = ("home", "mount under home", "tmp", "mount under tmp", "repository",
          "mount elsewhere", "none")
HOME_CATEGORIES = ("cache", "config", "data", "state", "other .local", "other hidden",
                   "visible", "top level")
NOW_STATES = ("regular file", "link", "other type", "gone", "through a link", "unreadable",
              "not absolute")
LOCATIONS = ("private folder by path or identity", "external", "unknown")
WHEN = ("before the marker", "after the marker, before the codegen", "during the codegen",
        "after the codegen, before postflight", "changed again since postflight",
        "in the window, codegen times not known", "not known")
INDEX_PROBLEMS = ("unreadable", "path through a link", "replaced during the walk",
                  "changed during the walk", "another file system", "another mount",
                  "mounts not verifiable", "too deep", "limit reached")


def row(label, text):
    return f"  {label:<30} {text}"


def counts_line(label, counts, order):
    return row(label, ", ".join(f"{k} {counts.get(k, 0)}" for k in order))


def path_metadata(path):
    """(status, st, ancestors): the metadata of `path`, reached component by component from
    /, each folder opened as a path (O_PATH), none followed through a link. status is "ok",
    "gone", "through a link", "unreadable" or "not absolute"; ancestors are the identities
    (device, inode) of the folders on the way."""
    parts = path.split("/")
    if not path.startswith("/") or any(p in ("", ".", "..") for p in parts[1:]) or \
            len(parts) < 2:
        return "not absolute", None, []
    flags = os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        fd = os.open("/", os.O_PATH | os.O_DIRECTORY | os.O_CLOEXEC)
    except OSError:
        return "unreadable", None, []
    ancestors = []
    try:
        st = os.fstat(fd)
        ancestors.append((st.st_dev, st.st_ino))
        for part in parts[1:-1]:
            try:
                child = os.open(part, flags, dir_fd=fd)
            except FileNotFoundError:
                return "gone", None, ancestors
            except OSError as exc:
                if exc.errno not in (errno.ELOOP, errno.ENOTDIR):
                    return "unreadable", None, ancestors
                # Not a folder now: a link, or another entry (the folder is gone).
                try:
                    link = stat.S_ISLNK(os.stat(part, dir_fd=fd,
                                                follow_symlinks=False).st_mode)
                except OSError:
                    link = False
                return ("through a link" if link else "gone"), None, ancestors
            os.close(fd)
            fd = child
            st = os.fstat(fd)
            ancestors.append((st.st_dev, st.st_ino))
        try:
            st = os.stat(parts[-1], dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            return "gone", None, ancestors
        except OSError:
            return "unreadable", None, ancestors
        return "ok", st, ancestors
    finally:
        os.close(fd)


def mount_id(fd):
    """The mount id of an open descriptor, read in /proc/self/fdinfo (Linux), or None when
    it cannot be read. Two folders of one file system on two mounts (a bind mount) share
    their device, not their mount id."""
    try:
        with open(f"/proc/self/fdinfo/{int(fd)}", "rb") as f:
            for line in f.read(4096).split(b"\n"):
                if line.startswith(b"mnt_id:"):
                    return int(line.split()[1])
    except (OSError, ValueError, IndexError):
        return None
    return None


def identity(st):
    return (st.st_dev, st.st_ino)


def open_from_root(path):
    """(fd, chain) or (None, problem): the folder `path` opened from / one component at a
    time, by descriptors: each component is looked at with lstat from its parent, must be a
    folder and not a link, is opened from its parent with O_NOFOLLOW and O_DIRECTORY (the
    folders on the way as paths, O_PATH; the last one for reading) and must be the entry
    seen. `chain` is the identities of / and of every component, to be checked again."""
    parts = path.split("/")
    if not path.startswith("/") or len(parts) < 2 or any(p in ("", ".", "..")
                                                          for p in parts[1:]):
        return None, "unreadable"
    try:
        fd = os.open("/", os.O_PATH | os.O_DIRECTORY | os.O_CLOEXEC)
    except OSError:
        return None, "unreadable"
    try:
        chain = [identity(os.fstat(fd))]
        for index, part in enumerate(parts[1:], 2):
            last = index == len(parts)
            try:
                seen = os.stat(part, dir_fd=fd, follow_symlinks=False)
            except OSError:
                return None, "unreadable"
            if stat.S_ISLNK(seen.st_mode):
                return None, "path through a link"
            if not stat.S_ISDIR(seen.st_mode):
                return None, "unreadable"
            flags = ((os.O_RDONLY | os.O_NONBLOCK) if last else os.O_PATH) | \
                os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
            try:
                child = os.open(part, flags, dir_fd=fd)
            except OSError as exc:
                return None, ("path through a link" if exc.errno in (errno.ELOOP,
                                                                     errno.ENOTDIR)
                              else "unreadable")
            os.close(fd)
            fd = child
            st = os.fstat(fd)
            if identity(st) != identity(seen):
                return None, "replaced during the walk"
            chain.append(identity(st))
        opened, fd = fd, None
        return opened, chain
    finally:
        if fd is not None:
            os.close(fd)


def private_index(private, limit=MAX_PRIVATE_ENTRIES, depth=MAX_PRIVATE_DEPTH):
    """(folders, entries, counts, problems): the identities (device, inode) of the folders
    and of the other entries of the private folder, the numbers of entries examined, of
    folders and of other entries, and what made the walk incomplete, by INDEX_PROBLEMS
    category (empty: complete).

    The private folder is opened from /, component by component, by descriptors
    (open_from_root), and its chain of identities is checked again after the walk: a
    folder on the way replaced, or a link put on the way, makes the index incomplete. Its
    mount (mount_id) is the only one walked: a folder on another file system or on another
    mount, a bind mount of the same file system included, is opened as a path only, never
    listed. Each folder is opened from its parent, never through a link (O_NOFOLLOW,
    O_DIRECTORY), checked to be the entry its parent listed (identity and mount), listed one
    entry at a time (scandir), then checked unchanged (same identity, same modification and
    change times) and still at its place. Every entry examined counts towards `limit`,
    refused ones included; `depth` bounds the nesting. Only metadata is read: no file is
    opened, no name is kept. The walk is not atomic: a change between two of its reads is
    seen only when it changes the identity, the mount or the times of a folder; anything
    else is outside what it can tell."""
    folders, entries = set(), set()
    counts = {"examined": 0, "folders": 0, "other entries": 0}
    problems = {}
    reading = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    probing = os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC

    def problem(kind):
        problems[kind] = problems.get(kind, 0) + 1

    def times(st):
        return (st.st_mtime_ns, st.st_ctime_ns)

    def walk(fd, st, level, mount):
        """Walks the open folder `fd`; False when the limit is reached."""
        folders.add(identity(st))
        counts["folders"] += 1
        try:
            listing = os.scandir(fd)
        except OSError:
            problem("unreadable")
            return True
        with listing:
            for item in listing:
                if counts["examined"] >= limit:
                    problem("limit reached")
                    return False
                counts["examined"] += 1
                name = item.name
                try:
                    entry = os.stat(name, dir_fd=fd, follow_symlinks=False)
                except FileNotFoundError:
                    problem("changed during the walk")
                    continue
                except OSError:
                    problem("unreadable")
                    continue
                if not stat.S_ISDIR(entry.st_mode):
                    entries.add(identity(entry))
                    counts["other entries"] += 1
                    continue
                if entry.st_dev != st.st_dev:
                    folders.add(identity(entry))
                    counts["folders"] += 1
                    problem("another file system")
                    continue
                if level >= depth:
                    problem("too deep")
                    continue
                # Its mount, read on a path descriptor: a folder of another mount is never
                # opened for reading.
                try:
                    probe = os.open(name, probing, dir_fd=fd)
                except OSError as exc:
                    problem("replaced during the walk" if exc.errno in (errno.ELOOP,
                                                                         errno.ENOTDIR)
                            else "unreadable")
                    continue
                try:
                    same = identity(os.fstat(probe)) == identity(entry)
                    child_mount = mount_id(probe)
                finally:
                    os.close(probe)
                if not same:
                    problem("replaced during the walk")
                    continue
                if child_mount is None:
                    problem("mounts not verifiable")
                    continue
                if child_mount != mount:
                    folders.add(identity(entry))
                    counts["folders"] += 1
                    problem("another mount")
                    continue
                try:
                    child = os.open(name, reading, dir_fd=fd)
                except OSError as exc:
                    problem("replaced during the walk" if exc.errno in (errno.ELOOP,
                                                                         errno.ENOTDIR)
                            else "unreadable")
                    continue
                try:
                    opened = os.fstat(child)
                    if identity(opened) != identity(entry) or mount_id(child) != mount:
                        problem("replaced during the walk")
                        continue
                    if not walk(child, opened, level + 1, mount):
                        return False
                    if times(os.fstat(child)) != times(opened):
                        problem("changed during the walk")
                finally:
                    os.close(child)
                try:
                    if identity(os.stat(name, dir_fd=fd, follow_symlinks=False)) != \
                            identity(entry):
                        problem("replaced during the walk")
                except OSError:
                    problem("changed during the walk")
        return True

    fd, chain = open_from_root(private)
    if fd is None:
        return folders, entries, counts, {chain: 1}
    try:
        st = os.fstat(fd)
        mount = mount_id(fd)
        if mount is None:
            return folders, entries, counts, {"mounts not verifiable": 1}
        counts["examined"] = 1
        walk(fd, st, 0, mount)
        if times(os.fstat(fd)) != times(st):
            problem("changed during the walk")
    finally:
        os.close(fd)
    # The private folder must still be where it was, reached by the same folders.
    again, chain_again = open_from_root(private)
    if again is None or chain_again != chain:
        problem("replaced during the walk")
    if again is not None:
        try:
            if mount_id(again) != mount:
                problem("replaced during the walk")
        finally:
            os.close(again)
    return folders, entries, counts, problems


def under(path, top):
    top = top.rstrip("/") or "/"
    return path == top or path.startswith(top + "/") or top == "/"


def place_of(path, home, tmp, repo, mounts):
    """The watched place of a path, by the longest place that holds it."""
    candidates = [(home, "home"), (tmp, "tmp")] + ([(repo, "repository")] if repo else []) \
        + [(m, "mount") for m in mounts]
    found = [(len(top), top, kind) for top, kind in candidates if top and under(path, top)]
    if not found:
        return "none", None
    _, top, kind = max(found)
    if kind != "mount":
        return kind, top
    if under(top, home):
        return "mount under home", top
    if under(top, tmp):
        return "mount under tmp", top
    return "mount elsewhere", top


def home_category(path, home):
    parts = os.path.relpath(path, home).split(os.sep)
    if len(parts) == 1:
        return "top level"
    for prefix, name in HOME_AREAS:
        if tuple(parts[:len(prefix)]) == prefix:
            return name
    if parts[0] == ".local":
        return "other .local"
    return "other hidden" if parts[0].startswith(".") else "visible"


def postflight_record(ctx, folder, item):
    """The record of the postflight: (lines, paths, reasons, written). `paths` is None when
    the report holds no written-outside finding (`written`, their number, is then 0), or
    when the guard output cannot be read in full; `reasons` lists, in fixed words, what
    forbids a global conclusion."""
    findings = item.get("findings") if isinstance(item, dict) else None
    findings = [f for f in findings if isinstance(f, dict)] if isinstance(findings,
                                                                          list) else []
    codes = {}
    for f in findings:
        code = f.get("code")
        code = code if code in ("guard-written-outside", "guard-incomplete",
                                "guard-error") else "other"
        codes[code] = codes.get(code, 0) + 1
    written = [f.get("detail") for f in findings if f.get("code") == "guard-written-outside"]
    lines = [counts_line("findings in the report", codes, ("guard-written-outside",
                                                           "guard-incomplete", "guard-error",
                                                           "other"))]
    reasons = []
    if codes.get("guard-incomplete") or codes.get("guard-error"):
        reasons.append("the postflight check was incomplete")
    if not written:
        return lines, None, reasons, 0
    output = item.get("output") if isinstance(item.get("output"), str) else "postflight.txt"
    try:
        status, data, large = folder.read(output, MAX_SCAN)
    except ValueError:
        status, data, large = "invalid name", b"", False
    if status != "ok" or large:
        lines.append(row("guard output", status if status != "ok" else "larger than the scan"))
        return lines, None, reasons + ["the guard output is not readable in full"], len(written)
    # Split as guard_step split it for the report: a name with a line break makes a line in
    # no known form.
    text = data.decode("utf-8", "surrogateescape")
    out_lines = text.splitlines()
    unknown = [line for line in out_lines if not GUARD_LINE.fullmatch(line)]
    finding_lines = [line for line in out_lines if line.startswith("FINDING: ")]
    total = [line for line in out_lines if re.fullmatch(r"\d+ finding\(s\)", line)]
    total_ok = (len(total) == 1 and int(total[0].split()[0]) == len(finding_lines))
    lines.append(row("guard output", f"lines {len(out_lines)}, in no known form "
                                     f"{len(unknown)}, finding lines {len(finding_lines)}, "
                                     f"their count {'matches' if total_ok else 'differs'}"))
    if unknown:
        reasons.append("lines of the guard output in no known form")
    if not total_ok:
        reasons.append("the finding count of the guard output differs")
    paths = [line[len(WRITTEN_OUTSIDE):] for line in finding_lines
             if line.startswith(WRITTEN_OUTSIDE)]
    redact = getattr(ctx, "redact", None)
    shown = sorted(redact(line[len("FINDING: "):]) for line in finding_lines
                   if line.startswith(WRITTEN_OUTSIDE)) if redact else None
    if shown is None:
        same = "not known"
    elif shown == sorted(d if isinstance(d, str) else "" for d in written):
        same = "the same details as the report"
    else:
        expected, found = {}, {}
        for d in written:
            expected[d] = expected.get(d, 0) + 1
        for d in shown:
            found[d] = found.get(d, 0) + 1
        differ = sum(abs(found.get(k, 0) - expected.get(k, 0)) for k in set(found) | set(
            expected))
        same = f"NOT the same details as the report ({differ} differ)"
    lines.append(row("correspondence", f"written-outside lines {len(paths)}, in the report "
                                       f"{len(written)}; {same}"))
    if same != "the same details as the report":
        reasons.append("the output and the report differ")
    distinct = set(paths)
    lines.append(row("distinct paths", f"{len(distinct)} (repeated {len(paths) - len(distinct)})"))
    if len(distinct) != len(paths):
        reasons.append("repeated paths")
    return lines, sorted(distinct), reasons, len(written)


def postflight_lines(ctx, folder, state, steps, run_step=RUN_STEP):
    """The classification of the written-outside findings of a run (see above)."""
    lines = ["postflight findings: read only; no path, name, value or hash is shown; the "
             "record of the run, then the state now, which proves nothing of the past"]
    item = steps.get("postflight") if isinstance(steps.get("postflight"), dict) else {}
    record, paths, reasons, written = postflight_record(ctx, folder, item)
    lines.append("postflight record (the run):")
    lines += record
    if not written:
        return lines + ["postflight: no written-outside finding in the report"
                        + "".join(f"; {reason}" for reason in reasons)]
    if paths is None:
        return lines + ["postflight: no classification and no global conclusion: "
                        + "; ".join(reasons)]
    # The window: the marker, the codegen (its end, the last write of its outputs, less its
    # duration in the report) and the guard output. Only their modification times.
    output = item.get("output") if isinstance(item.get("output"), str) else "postflight.txt"
    times = {}
    for name, key in (("b2.marker", "marker"), (output, "postflight")):
        meta = {}
        if folder.read(name, 1, meta)[0] == "ok" and meta.get("identity"):
            times[key] = meta["identity"][3]
    run_item = steps.get(run_step) if isinstance(steps.get(run_step), dict) else {}
    seconds = run_item.get("seconds")
    ends = []
    for name in ("codegen.stdout", "codegen.stderr", "codegen.log"):
        meta = {}
        if folder.read(name, 1, meta)[0] == "ok" and meta.get("identity"):
            ends.append(meta["identity"][3])
    if ends and isinstance(seconds, (int, float)) and not isinstance(seconds, bool):
        # The duration in the report is rounded to 0.1 s.
        times["codegen end"] = max(ends)
        times["codegen start"] = times["codegen end"] - int((seconds + 1) * 1e9)
    folders, entries, index_counts, problems = private_index(ctx.private)
    home, tmp = ctx.home, ctx.tmp_watch
    mounts = [m for m in state.get("watch", []) if isinstance(m, str)]
    places, home_cats, now, owners, when, locations = {}, {}, {}, {}, {}, {}
    mounts_seen = set()
    relation = {"same identity as a private entry": 0, "under an alias of the private folder": 0}
    identities, hard_links, user, suspect, unresolved = {}, 0, os.getuid(), 0, 0
    for path in paths:
        place, top = place_of(path, home, tmp, getattr(ctx, "repo", None), mounts)
        places[place] = places.get(place, 0) + 1
        if place.startswith("mount"):
            mounts_seen.add(top)
        if place in ("home", "mount under home"):
            cat = home_category(path, home)
            home_cats[cat] = home_cats.get(cat, 0) + 1
        status, st, ancestors = path_metadata(path)
        kind = status if status != "ok" else (
            "regular file" if stat.S_ISREG(st.st_mode) else
            "link" if stat.S_ISLNK(st.st_mode) else "other type")
        now[kind] = now.get(kind, 0) + 1
        alias = any(a in folders for a in ancestors[1:])
        same = status == "ok" and ((st.st_dev, st.st_ino) in entries or
                                   (st.st_dev, st.st_ino) in folders)
        relation["under an alias of the private folder"] += alias
        relation["same identity as a private entry"] += same
        suspect += alias or same
        if alias or same or under(path, ctx.private):
            location = "private folder by path or identity"
        elif status == "ok" and place != "none":
            location = "external"
        else:
            location = "unknown"
            unresolved += 1
        locations[location] = locations.get(location, 0) + 1
        if status != "ok":
            when["not known"] = when.get("not known", 0) + 1
            continue
        ident = (st.st_dev, st.st_ino)
        identities[ident] = identities.get(ident, 0) + 1
        if st.st_nlink > 1 and not stat.S_ISDIR(st.st_mode):
            hard_links += 1
        owner = "the user" if st.st_uid == user else "root" if st.st_uid == 0 else "another"
        owners[owner] = owners.get(owner, 0) + 1
        changed = max(st.st_mtime_ns, st.st_ctime_ns)
        if "marker" not in times:
            slot = "not known"
        elif changed <= times["marker"]:
            slot = "before the marker"
        elif "postflight" in times and changed > times["postflight"]:
            slot = "changed again since postflight"
        elif "codegen start" not in times:
            slot = "in the window, codegen times not known"
        elif changed < times["codegen start"]:
            slot = "after the marker, before the codegen"
        elif changed <= times["codegen end"]:
            slot = "during the codegen"
        else:
            slot = "after the codegen, before postflight"
        when[slot] = when.get(slot, 0) + 1
    lines.append("postflight state now (metadata read today, not at the run):")
    lines.append(counts_line("location now", locations, LOCATIONS))
    lines.append(counts_line("where", places, PLACES)
                 + f" (in {len(mounts_seen)} of {len(mounts)} watched mounts)")
    if home_cats:
        lines.append(counts_line("under home", home_cats, HOME_CATEGORIES))
    lines.append(counts_line("now", now, NOW_STATES) + f"; with several links {hard_links}")
    lines.append(counts_line("owner now", owners, ("the user", "root", "another")))
    lines.append(counts_line("last change seen now", when, WHEN))
    shared = sum(1 for n in identities.values() if n > 1)
    lines.append(row("identities now", f"distinct {len(identities)}, shared by several "
                                       f"paths {shared}"))
    lines.append(row("private index", f"examined {index_counts['examined']}, folders "
                                      f"{index_counts['folders']}, other entries "
                                      f"{index_counts['other entries']}; "
                     + ("complete" if not problems else "INCOMPLETE: " + ", ".join(
                         f"{k} {problems[k]}" for k in INDEX_PROBLEMS if k in problems))))
    lines.append(counts_line("relation now", relation, list(relation)))
    if problems:
        reasons.append("the private folder was not read in full")
    if unresolved:
        reasons.append(f"{unresolved} paths not known now")
    inside = locations.get("private folder by path or identity", 0)
    if inside:
        reasons.append(f"{inside} paths in the private folder by path or identity now")
    if suspect:
        # Signalled whatever else is missing: a shared identity, now.
        lines.append(f"postflight: ATTENTION, {suspect} findings share an identity or a folder "
                     "with the private folder now: keep the run folder, the private folder "
                     "and these files as they are; delete, move or open nothing; start no run; "
                     "share these counts")
    # A global conclusion needs every path external now, whatever the reasons above say.
    if suspect or reasons or locations.get("external", 0) != len(paths):
        if not reasons and not suspect:
            reasons.append("not every path is external now")
        lines.append("postflight: no global conclusion: "
                     + "; ".join(reasons + (["a shared identity"] if suspect else [])))
    else:
        lines.append(f"postflight: now, the {len(paths)} paths of a consistent record are "
                     "outside the private folder and share no identity with it; this is the "
                     "state now: it proves neither what was written during the run nor by "
                     "whom, nor that no copy was made")
    return lines


# --- codegen-log-refused: why parse_log refused the log, read only ---------------------------
#
# The record: the refusals of the report (their category, from their text). Now: the log
# read once, bounded, through RunFolder, counted by fixed category, and parsed again by
# parse_log with the arguments of the c21 step. A refusal is reproduced only when there is
# one in the report, the log was not modified after the report, and the parser gives now
# the very same refusal; the run kept no fingerprint of the log, so even then it is the
# log read now, not a proof of the one read at the run. Counts of a log that is too large,
# not UTF-8 or cut are partial: they confirm nothing and exclude nothing.

REFUSAL_REASONS = (
    ("size", r"larger than the scan"),
    ("encoding", r"not UTF-8"),
    ("empty", r"the log is empty"),
    ("format: a line about an entry in no known format", r"diagnostic in an unknown format"),
    ("format: a [functions] key refused by ReXGlue", r"refused a \[functions\] key"),
    ("summary: the last line is cut", r"the last line is cut"),
    ("summary: no Codegen summary after an exit status 0", r"no 'Codegen summary' line"),
    ("summary: two Codegen summary lines", r"two 'Codegen summary' lines"),
    ("summary: a failure summary after an exit status 0",
     r"a 'Validation failed' summary after an exit status 0"),
    ("inconsistency: two failure summaries", r"two different failure summaries"),
    ("inconsistency: the summaries of the log and stderr differ",
     r"the log and stderr give different failure summaries"),
    ("inconsistency: errors without a failure summary",
     r"errors without the 'Validation failed' summary"),
    ("inconsistency: the counts of the summary and the errors differ", r"the summary counts"),
    ("format: a message of the code builder in an unexpected form",
     r"a message of the code builder in an unexpected form"),
    ("format: a line near a message of the code builder",
     r"a line near a message of the code builder"),
    ("inconsistency: messages of the code builder with a failed validation",
     r"messages of the code builder with a failed validation"),
    ("read", r"^codegen\.log: (absent|unreadable|not-regular)$|cannot read"),
)
# Lines of the code builder of ReXGlue v0.11.0, written to the log only (main.cpp:72 turns
# the console off) while the code is written, after a validation that passed; codegen still
# returns 0. At an ERROR line the builder writes a REXCPU_FATAL call in the generated code;
# at the WARN line on b, a call to the target (builder/context.cpp:340-393,
# builder/control_flow.cpp:64,94). parse_log does not know them: " from 0x" makes them
# suspect, in no known format.
BUILDER_LINES = tuple((name, re.compile(pattern)) for name, pattern in (
    ("unresolved function, no call target", r"Unresolved function 0x[0-9A-Fa-f]{8} from "
                                            r"0x[0-9A-Fa-f]{8} \(no CallTarget in "
                                            r"FunctionNode\)$"),
    ("unresolved function", r"Unresolved function 0x[0-9A-Fa-f]{8} from 0x[0-9A-Fa-f]{8}$"),
    ("unresolved conditional branch, no call target",
     r"Unresolved conditional branch to 0x[0-9A-Fa-f]{8} from 0x[0-9A-Fa-f]{8} "
     r"\(no CallTarget\)$"),
    ("unresolved conditional branch", r"Unresolved conditional branch to 0x[0-9A-Fa-f]{8} "
                                      r"from 0x[0-9A-Fa-f]{8}$"),
    ("unresolved b", r"Unresolved b target 0x[0-9A-Fa-f]{8} from 0x[0-9A-Fa-f]{8}$"),
    ("unresolved bl", r"Unresolved bl target 0x[0-9A-Fa-f]{8} from 0x[0-9A-Fa-f]{8}$"),
))
BUILDER_NAMES = tuple(name for name, _ in BUILDER_LINES)
REFUSED_AT = re.compile(r"^codegen\.log:(\d+): ")


def refusal_reason(detail):
    """The fixed category of a refusal of parse_log or of the c21 step, from its text."""
    for name, pattern in REFUSAL_REASONS:
        if re.search(pattern, detail):
            return name
    return "other"


def line_family(line, compare):
    """The fixed family of one log line, in the order parse_log reads it."""
    line = line.rstrip()
    if compare.FAILED_RUN.search(line):
        return "a failure summary"
    if compare.INVALID_KEY.search(line):
        return "a [functions] key refused by ReXGlue"
    if any(p.search(line) for _, p in compare.ERRORS):
        return "a known error"
    if any(p.search(line) for _, p in compare.DIAGNOSTICS):
        return "a known diagnostic"
    if compare.SUSPECT.search(line):
        family = next((n for n, p in BUILDER_LINES if p.search(line)), None)
        return f"builder: {family}" if family else "a line about an entry in no known format"
    return "another line"


def log_lines_count(data, compare):
    """The lines of a codegen log by fixed category, in the order parse_log reads them.
    Counts only."""
    counts = {"lines": 0, "not UTF-8": 0, "other format": 0, "E": 0, "W": 0, "I": 0,
              "other level": 0, "unresolved calls": 0, "millicode": 0, "failure summaries": 0,
              "Codegen summary": 0, "refused keys": 0, "known diagnostics": 0,
              "no known format": 0}
    builder = dict.fromkeys(BUILDER_NAMES + ("other",), 0)
    raw = data.split(b"\n")
    if raw and raw[-1] == b"":
        raw.pop()
    for item in raw:
        counts["lines"] += 1
        try:
            line = item.decode("utf-8")
        except UnicodeDecodeError:
            counts["not UTF-8"] += 1
            line = item.decode("utf-8", "replace")
        line = line.rstrip()
        match = LOG_LINE.match(line)
        if match:
            level = match.group(1)
            counts[level if level in ("E", "W", "I") else "other level"] += 1
        else:
            counts["other format"] += 1
        if compare.CODEGEN_SUMMARY.search(line):
            counts["Codegen summary"] += 1
        family = line_family(line, compare)
        if family == "a failure summary":
            counts["failure summaries"] += 1
        elif family == "a [functions] key refused by ReXGlue":
            counts["refused keys"] += 1
        elif family == "a known error":
            kind = next(k for k, p in compare.ERRORS if p.search(line))
            counts["unresolved calls" if kind == "unresolved_call" else "millicode"] += 1
        elif family == "a known diagnostic":
            counts["known diagnostics"] += 1
        elif family != "another line":
            counts["no known format"] += 1
            builder[family[len("builder: "):] if family.startswith("builder: ")
                    else "other"] += 1
    return counts, builder


def log_refusal_lines(folder, state, steps, compare, facts):
    """Why the log of a run was refused for C2.1 (codegen-log-refused), read only (see
    above). `facts` is the diagnosis of the run's stderr (codegen_diagnosis), which gives the
    stderr summary c21 used. No line, address, name or value is shown."""
    item = steps.get("c21")
    findings = item.get("findings") if isinstance(item, dict) else None
    refused = [f for f in findings if isinstance(f, dict) and f.get("code") ==
               "codegen-log-refused"] if isinstance(findings, list) else []
    lines = ["c21 log refusal: read only; no line, address, name or value is shown; the "
             "record of the run, then the log read now"]
    if not refused:
        return lines + ["c21 log refusal: none in the report"]
    details = [f.get("detail") if isinstance(f.get("detail"), str) else "" for f in refused]
    categories = sorted({refusal_reason(d) for d in details})
    lines.append("c21 log refusal record (the run):")
    lines.append(row("refusals in the report", f"{len(refused)}; category "
                     + ", ".join(categories)))
    lines.append(row("fingerprint of the log", "none was kept at the run"))
    out, report_meta = {}, {}
    status, data, large = folder.read("codegen.log", MAX_SCAN, out)
    folder.read("report.json", 1, report_meta)
    lines.append("c21 log refusal now (the log read today):")
    if status != "ok":
        lines.append(row("log now", status))
        return lines + ["c21 log refusal: not reproduced, the log is not readable now; no "
                        "cause is concluded; C2.1 stays not measured (D-023)"]
    if out.get("identity") and report_meta.get("identity"):
        changed = out["identity"][3] > report_meta["identity"][3]
        since = "yes" if changed else "no (by its modification time)"
    else:
        changed, since = True, "not known"
    partial = [reason for reason, cut in (("larger than the scan", large),
                                          ("last line cut", not data.endswith(b"\n")))
               if cut]
    counts, builder = log_lines_count(data, compare)
    if counts["not UTF-8"]:
        partial.append("not UTF-8")
    lines.append(row("log now", f"lines {counts['lines']}, "
                                f"{'complete' if not partial else 'PARTIAL: ' + ', '.join(partial)}"
                                f"; changed after the report {since}"))
    # parse_log again, with the arguments of the c21 step: its global checks first (UTF-8,
    # empty, last line, Codegen summary), then its lines, then the summaries.
    completed = state.get("codegen_status") == 0
    summary = (facts.get("_validation_summary")
               if facts.get("failure_line") == "one, complete" else None)
    if large:
        current = "codegen.log: larger than the scan"
    else:
        try:
            compare.parse_log("codegen.log", completed=completed, stderr_summary=summary,
                              data=data)
            current = None
        except compare.Refused as exc:
            current = str(exc)
    lines.append(row("parser now", refusal_reason(current) if current is not None
                     else "accepts the log"))
    if len(refused) != 1:
        concordance = "not established: several refusals in the report"
    elif changed:
        concordance = "not established: the log may have changed after the report"
    elif current != details[0]:
        concordance = "NOT the refusal of the report"
    else:
        concordance = "the same refusal as the report"
    lines.append(row("concordance", concordance))
    family = None
    if concordance == "the same refusal as the report":
        match = REFUSED_AT.match(current)
        if match:
            text = data.decode("utf-8").split("\n")
            number = int(match.group(1))
            family = line_family(text[number - 1], compare) if 0 < number <= len(
                text) else None
            lines.append(row("refused line now", family or "not found"))
    state_word = "complete" if not partial else "partial"
    lines.append(row(f"lines by level ({state_word})",
                     f"E {counts['E']}, W {counts['W']}, I {counts['I']}, other level "
                     f"{counts['other level']}, other format {counts['other format']}"))
    lines.append(row(f"known lines ({state_word})",
                     f"unresolved calls {counts['unresolved calls']}, millicode "
                     f"{counts['millicode']}, failure summaries {counts['failure summaries']}, "
                     f"Codegen summary {counts['Codegen summary']}, refused keys "
                     f"{counts['refused keys']}, known diagnostics "
                     f"{counts['known diagnostics']}"))
    lines.append(row(f"no known format ({state_word})", f"{counts['no known format']}: "
                     + ", ".join(f"builder {k} {v}" if k != "other" else f"other {v}"
                                 for k, v in builder.items())))
    built = sum(v for k, v in builder.items() if k != "other")
    if concordance != "the same refusal as the report":
        lines.append(f"c21 log refusal: not reproduced ({concordance}); the category of the "
                     f"report stays {', '.join(categories)}; no cause is concluded; C2.1 "
                     "stays not measured (D-023)")
    elif family and family.startswith("builder: "):
        lines.append(f"c21 log refusal: reproduced on the log read now: the refusal of the "
                     f"report, at the same line, a line of the code builder about an "
                     f"unresolved target ({family[len('builder: '):]}); the log holds {built} "
                     "such lines; the log was not fingerprinted at the run; C2.1 stays not "
                     "measured (D-023); to count such lines is a change of the rule, for "
                     "arbitration")
    else:
        lines.append(f"c21 log refusal: reproduced on the log read now: the refusal of the "
                     f"report ({', '.join(categories)}); the log was not fingerprinted at the "
                     "run; C2.1 stays not measured (D-023)")
    if partial:
        lines.append(f"c21 log refusal: the counts are partial ({', '.join(partial)}): they "
                     "neither confirm C2.1 nor exclude another diagnosis")
    return lines


def builder_fact(family, at_least=False):
    """The fact name of a family of builder messages (D-024): builder_unresolved_b..., or,
    for a count that is only a minimum, builder_at_least_unresolved_b..."""
    return (("builder_at_least_" if at_least else "builder_")
            + re.sub(r"[^a-z]+", "_", family).strip("_"))


def builder_minimum(seen):
    """The facts of builder messages seen without a measure: their total and the families
    seen, as minimums; nothing when none was seen (never a zero by family)."""
    if not seen:
        return {}
    return {"builder_messages_at_least": sum(seen.values()),
            **{builder_fact(f, True): n for f, n in seen.items()}}


def builder_summary_lines(c21, compare):
    """D-024: the messages of the code builder, apart from the measure of the validation.
    Counted every one, by family and with its pinned level; each blocks C2.1. Complete only
    when the run wrote every module (builder_measured); otherwise a lower bound, never a
    zero shown as a measure."""
    builder = c21.get("builder") or {}
    total = sum(builder.values())
    label = "messages of the code builder (D-024, each one blocks C2.1)"
    if c21.get("builder_measured"):
        families = ", ".join(f"{family} ({level}) {builder.get(family, 0)}"
                             for family, level, _ in compare.BUILDER_FORMATS)
        return [f"  {label}: expected 0, found {total}: {'match' if total == 0 else 'DIFFERS'}",
                f"    by family: {families}"]
    if total:
        # Not measured: only the families seen, as minimums; no zero is shown.
        seen = ", ".join(f"{family} ({level}) {builder[family]}"
                         for family, level, _ in compare.BUILDER_FORMATS
                         if builder.get(family))
        return [f"  {label}: expected 0, found at least {total}: DIFFERS",
                f"    by family, at least: {seen}"]
    return [f"  {label}: not measured"]


# --- Issue #32, comment 7278576962: the E and W lines of a codegen log, by fixed family ----
#
# log_families_lines classifies, read only, every E and W line of the log of a run:
# - lines of the codegen category, by the message of the sources of ReXGlue v0.11.0 that
#   wrote them, grouped by the phase of codegen; the six messages of D-024 first, by the
#   strict recognition of address_compare;
# - lines of the other categories of the SDK, by category;
# - the rest: no family, or not a line of the log file sink.
# For the messages of the code builder that name a target and a site, it also counts the
# distinct targets, sites and pairs, kept in memory only. Counts and fixed names only.

EW_FAMILIES = (
    # (phase, family, message): the text of the line after its prefix, from the sources.
    ("configuration", "configuration message", r"config .+"),
    # config.cpp:102,110,196,512,515
    ("configuration", "manifest message", r"manifest .+"),  # manifest.cpp:86
    ("configuration", "invalid function key", r"Invalid function address key: .+"),
    ("configuration", "invalid function entry",
     r"Invalid \[functions\] entry at 0x[0-9A-F]{8}: .+|Function 0x[0-9A-F]{8}: .+"),
    ("configuration", "other configuration table",
     r"(Invalid|Missing|Empty) .*\[\[(invalid_instructions|switch_tables|midasm_hook)\]\].*"
     r"|\[mmio\.\S+\] .+|Missing required field: file_path"),
    ("registration", "exception frame size",
     r"SEH function 0x[0-9A-F]{8}: (PrologLength=0, cannot determine frame size|could not "
     r"determine frame size from prolog)"),  # phase_register.cpp:104,793
    ("registration", "import", r"Invalid import format \(missing @\): .+|Cannot resolve "
                               r"ordinal \d+ from .+"),  # phase_register.cpp:628,657
    ("registration", "virtual table scanner", r"VTableScanner: \.rdata section not found"),
    ("analysis", "configured entry", r"functions 0x[0-9A-F]{8} (is not a function entry point|"
                                     r"outranked by \S+|size 0x[0-9A-F]+ split by \S+ entry "
                                     r"point 0x[0-9A-F]{8})"),  # phase_validate.cpp:57-78
    ("analysis", "function outside the code",
     r"Analyze: (function 0x[0-9A-F]{8} not in any code region|no blocks found for function "
     r"0x[0-9A-F]{8})"),  # phase_discover.cpp:78,94
    ("analysis", "function without blocks", r"Function 0x[0-9A-F]{8} has no blocks, generating "
                                            r"stub"),  # function_graph.cpp:398
    ("analysis", "block without data", r"Block 0x[0-9A-F]{8} in function 0x[0-9A-F]{8} has no "
                                       r"mapped data, skipping"),  # function_graph.cpp:590
    ("analysis", "instruction not decoded", r"Unable to decode instruction [0-9A-F]+ at "
                                            r"[0-9A-F]+|Unrecognized instruction at "
                                            r"0x[0-9A-F]+: \S+"),  # function_graph.cpp:646,671
    ("analysis", "runs off its end", r"0x[0-9A-F]{8} runs off its end into 0x[0-9A-F]{8}, "
                                     r"which is not a function"),  # function_graph.cpp:736
    ("analysis", "manual jump table to an entry",
     r"discoverBlocks: manual jump table at bctr 0x[0-9A-F]{8} has target 0x[0-9A-F]{8} that "
     r"is registered as a known function entry; dropping it"),  # function_scanner.cpp:680
    ("analysis", "register block not routed",
     r"0x[0-9A-F]{8} reaches the register block at 0x[0-9A-F]{8} through an instruction "
     r"codegen cannot route, it stays a plain access"),  # function_graph.cpp:530
    ("validation", "validation report",
     r"Analyze: found \d+ errors|=== ANALYSIS ERRORS ===|\S.* \(\d+\):|  0x[0-9A-F]{8}"
     r"( from 0x[0-9A-F]{8})?: .+|Total: \d+ errors"),  # phase_validate.cpp:195, analyze.cpp
    ("validation", "continued by --force", r"Analysis errors for '.+' \(continuing due to "
                                           r"--force\): .+"),  # project_recompiler.cpp:546
    ("construction", "jump table target unresolved",
     r"Jump target 0x[0-9A-F]{8} (unresolved|classified as function but not in graph) at "
     r"bctr 0x[0-9A-F]{8}"),  # builder/control_flow.cpp:159,170
    ("construction", "instruction not implemented", r"Unimplemented: \S+ at 0x[0-9A-F]{8}"),
    # instruction_dispatch.cpp:572
    ("construction", "branch outside the function", r"\S+ at [0-9A-F]+ branches outside "
                                                    r"function to [0-9A-F]+"),
    # builder/control_flow.cpp:30
    ("writer", "shim without function", r"\[shim\] .+ at 0x[0-9A-F]{8} has no function, "
                                        r"skipped"),  # codegen_writer.cpp:294
    ("writer", "function larger than a file", r"Function 0x[0-9A-F]{8} is \d+ bytes, exceeds "
                                              r"max_file_size_bytes \(\d+\)"),
    # codegen_writer.cpp:355
    ("writer", "write or delete failed", r"Failed to write .+|Failed to delete stale output .+"),
    # codegen_writer.cpp:457,483
    ("writer", "stamp, partition or template",
     r"Ignoring malformed (partition sidecar|codegen stamp): .+|Could not read .+ for "
     r"fingerprinting|Override (directory does not exist|file does not match a known template "
     r"ID): .+"),  # output_partition.cpp:42, output_stamp.cpp:25,78, template_registry.cpp
)
EW_PATTERNS = tuple((phase, family, re.compile(message))
                    for phase, family, message in EW_FAMILIES)
EW_PHASES = ("configuration", "registration", "analysis", "validation",
             "construction (D-024)", "construction", "writer")
# The levels of the logger, by their letter (log_sink.cpp:93-95).
LOG_LEVELS = ("T", "V", "D", "I", "W", "E", "C")
SDK_CATEGORIES = ("rexglue", "codegen", "core", "system", "kernel", "xam", "title", "cpu",
                  "filesystem", "apu", "gpu", "hid", "ui", "console")
PAIR_FAMILIES = ("jump table target unresolved",)
TWO_ADDRESSES = re.compile(r"0x([0-9A-F]{8})\D+0x([0-9A-F]{8})")


def log_families(data, compare):
    """The lines of a log by fixed family (see above): (counts, partial, incomplete).
    `partial` says why the bytes are not the whole log; `incomplete`, why some lines could
    not be classified (PR #42, review 7281023637, R01): a line in no form of the sink, a
    level that is not one of the logger, an empty log."""
    counts = {"E": 0, "W": 0, "C": 0, "other levels": 0, "other format": 0,
              "unknown level": 0, "families": {}, "categories": {},
              "no family": {"E": 0, "W": 0}, "pairs": {}}
    partial, incomplete = [], []
    if not data.endswith(b"\n"):
        partial.append("last line cut")
    raw = data.split(b"\n")
    if raw and raw[-1] == b"":
        raw.pop()
    if not raw or not data.strip():
        incomplete.append("empty log")
    for item in raw:
        try:
            line = item.decode("utf-8").rstrip()
        except UnicodeDecodeError:
            if "not UTF-8" not in partial:
                partial.append("not UTF-8")
            line = item.decode("utf-8", "replace").rstrip()
        match = compare.LOG_FILE_LINE.fullmatch(line)
        if not match:
            counts["other format"] += 1
            continue
        level, category, text = match.groups()
        if level not in LOG_LEVELS:
            counts["unknown level"] += 1
            continue
        if level == "C":
            counts["C"] += 1
            continue
        if level not in ("E", "W"):
            counts["other levels"] += 1
            continue
        counts[level] += 1
        if category != "codegen":
            name = category if category in SDK_CATEGORIES else "another category"
            per = counts["categories"].setdefault(name, {"E": 0, "W": 0})
            per[level] += 1
            continue
        strict = False
        try:
            family = compare.builder_line(line)
            phase, strict = ("construction (D-024)", True) if family else (None, False)
        except compare.Refused:
            family, phase = "a builder message in an unexpected form", "construction (D-024)"
        if not family and compare.BUILDER_NEAR.search(line) and not compare.FAILED_RUN.search(
                line):
            # Refused by C2.1 under D-024 (PR #41, review 7281022608, R01).
            family, phase = "a line near a builder message", "construction (D-024)"
        if not family:
            found = next(((p, f) for p, f, pattern in EW_PATTERNS if pattern.fullmatch(text)),
                         None)
            if not found:
                counts["no family"][level] += 1
                continue
            phase, family = found
            strict = family in PAIR_FAMILIES
        per = counts["families"].setdefault((phase, family), {"E": 0, "W": 0})
        per[level] += 1
        if strict:
            # Only the lines of a strict family give address values: the target first,
            # then the site, as integers (R02). An unexpected form or a near line gives none.
            pair = TWO_ADDRESSES.search(text)
            if pair:
                counts["pairs"].setdefault(family, set()).add(
                    (int(pair.group(1), 16), int(pair.group(2), 16)))
    if counts["other format"]:
        incomplete.append("lines in no form of the log")
    if counts["unknown level"]:
        incomplete.append("lines of an unknown level")
    return counts, partial, incomplete


def log_families_lines(compare, read):
    """The section of diagnose, on `read`: (status, bytes, larger than the scan) of the log,
    the very read the measure under D-024 used (R03). Counts and fixed names only."""
    lines = ["log E and W lines: read only; the bytes of the log read for the measure under "
             "D-024; an observation made now, not the record of the run; by the families of "
             "the sources of ReXGlue v0.11.0; no line, address, name or value is shown"]
    status, data, large = read
    if status != "ok" or data is None:
        return lines + [row("log", status)]
    counts, partial, incomplete = log_families(data, compare)
    if large:
        partial.insert(0, "larger than the scan")
    codegen = sum(v["E"] + v["W"] for v in counts["families"].values()) + sum(
        counts["no family"].values())
    others = sum(v["E"] + v["W"] for v in counts["categories"].values())
    state = ("complete" if not partial and not incomplete else
             "INCOMPLETE: " + ", ".join(partial + incomplete))
    lines.append(row("E and W lines", f"E {counts['E']}, W {counts['W']}; codegen {codegen}, "
                                      f"other categories {others}; {state}"))
    lines.append(row("other lines", f"critical {counts['C']}, other levels "
                                    f"{counts['other levels']}, unknown level "
                                    f"{counts['unknown level']}, in no form of the log "
                                    f"{counts['other format']}"))
    for phase in EW_PHASES:
        found = [(f, v) for (p, f), v in counts["families"].items() if p == phase]
        order = ([f for f, _, _ in compare.BUILDER_FORMATS] +
                 ["a builder message in an unexpected form", "a line near a builder message"]
                 if phase == "construction (D-024)" else
                 [f for p, f, _ in EW_FAMILIES if p == phase])
        found.sort(key=lambda fv: order.index(fv[0]))
        lines.append(row(phase, ", ".join(f"{f} E {v['E']} W {v['W']}" for f, v in found)
                         or "none"))
    lines.append(row("codegen, no family", f"E {counts['no family']['E']}, "
                                           f"W {counts['no family']['W']}"))
    lines.append(row("other categories", ", ".join(
        f"{c} E {v['E']} W {v['W']}" for c, v in sorted(counts["categories"].items()))
        or "none"))
    pairs = counts["pairs"]
    if pairs:
        # Address values, not sites or targets: the module of a value is not known (R02).
        targets = {t for found in pairs.values() for t, _ in found}
        sites = {s for found in pairs.values() for _, s in found}
        lines.append(row("address values, strict", f"target values {len(targets)}, site "
                                                   f"values {len(sites)}, pairs of values "
                                                   f"{len(set().union(*pairs.values()))}; "
                                                   "modules not known"))
        lines.append(row("pairs of values by family", ", ".join(
            f"{f} {len(p)}" for f, p in sorted(pairs.items()))))
        both = pairs.get("unresolved b", set()) & pairs.get(
            "unresolved function, no call target", set())
        lines.append(row("pairs in b and no call target",
                         f"{len(both)} of {len(pairs.get('unresolved b', ()))} pairs of b; "
                         "common values, neither an order nor a cause"))
    if partial or incomplete:
        lines.append("log E and W lines: the classification is incomplete; it classifies "
                     "nothing for certain")
    return lines


# --- The decision of the c21 step, one function for the step and for its replay -------------
#
# c21_decision gives the facts and the findings of the c21 step from what the step reads:
# the exit status, the validation of each module known on stderr, and the outcome of
# parse_log. The step of this tool uses it with kind "under D-024"; measure_now_lines
# replays it on a kept run, with the kind of the record, and compares every fact and every
# finding of the record with it (PR #41, review 7281927408, point 1). "before D-024" is
# the c21 step of PR #39 (D-023), as it decided, kept only to replay its records.
#
# Under D-024, a count is a measure only when its measure is complete (point 2): the counts
# of the validation only when the validation of every module is proved, those of the
# builder only when every module was written; otherwise only the values seen, as
# minimums, and never a zero.

VALIDATION_COUNTS = ("unresolved_calls", "millicode_errors", "config_errors",
                     "entry_diagnostics", "validation_failed")
VALIDATION_MINIMUMS = ("unresolved_calls_at_least", "millicode_errors_at_least",
                       "config_errors_at_least")


def c21_decision(kind, status, expected, validated, sequence, outcome):
    """(facts, findings, view): the decision of the c21 step. `outcome` is ("refused",
    detail, builder messages seen) or ("parsed", diagnostics, errors, failed, builder);
    `view` is what the summary shows, None for a refused log."""
    modules = validated if typed(validated, int) else 0
    validation = bool(expected) and modules == expected and sequence == "consistent"
    if outcome[0] == "refused":
        _, detail, seen = outcome
        seen = {f: n for f, n in seen.items() if n}
        if kind == "before D-024":
            facts = {"modules_measured": modules, "c21_measured": False, "c21_met": False}
        else:
            facts = {"modules_measured": modules, "validation_measured": validation,
                     "builder_measured": False, **builder_minimum(seen),
                     "c21_measured": False, "c21_met": False}
        return facts, [("codegen-log-refused", detail)], None
    _, diagnostics, errors, failed, builder = outcome
    unresolved = sum(1 for k, _, _ in errors if k == "unresolved_call")
    millicode = sum(1 for k, _, _ in errors if k == "millicode")
    kinds = [k for found in diagnostics.values() for k in found]
    config_errors = kinds.count("config_error")
    counts = {"unresolved_calls": unresolved, "millicode_errors": millicode,
              "config_errors": config_errors, "entry_diagnostics": len(kinds) - config_errors,
              "validation_failed": bool(failed)}
    messages = sum(builder.values())
    if kind == "before D-024":
        measured = validation
        builder_measured = False
        found = bool(failed or unresolved or millicode or config_errors)
        met = measured and status == 0 and not found
        facts = {"modules_measured": modules, "c21_measured": measured}
        if modules or found:
            facts.update(counts)
        facts["c21_met"] = met
    else:
        # The messages of the code builder are complete only for a run that wrote every
        # module: a measured validation and an exit status 0.
        builder_measured = validation and status == 0
        measured = validation and builder_measured
        found = bool(failed or unresolved or millicode or config_errors or messages)
        met = measured and not found
        facts = {"modules_measured": modules, "validation_measured": validation}
        if validation:
            facts.update(counts)
        else:
            facts.update({f"{key}_at_least": value for key, value in
                          (("unresolved_calls", unresolved), ("millicode_errors", millicode),
                           ("config_errors", config_errors)) if value})
            if failed:
                facts["validation_failed"] = True
        facts["builder_measured"] = builder_measured
        if builder_measured:
            facts.update(builder_messages=messages,
                         **{builder_fact(f): n for f, n in builder.items()})
        else:
            facts.update(builder_minimum({f: n for f, n in builder.items() if n}))
        facts.update(c21_measured=measured, c21_met=met)
    if met:
        findings = []
    elif found or measured:
        findings = [("c21-not-met", "see the local report")]
    else:
        findings = [("c21-not-measured", f"{modules} of {expected} modules")]
    view = {"status": status, "unresolved": unresolved, "millicode": millicode,
            "config_errors": config_errors, "diagnostics": len(kinds) - config_errors,
            "met": met, "measured": measured, "validation_measured": validation,
            "modules": modules, "expected": expected, "builder": dict(builder),
            "builder_measured": builder_measured}
    return facts, findings, view


# --- D-024: C2.1 measured now on a kept run, read only --------------------------------------
#
# measure_now_lines measures C2.1 under D-024 on the outputs a run left, without rewriting
# its report and without running anything. It is an observation made now, never the
# record of the run: the report keeps what the run decided. It measures only when the
# outputs read now are, as far as can be checked, those the run decided on
# (PR #41, review 7281022608, R02):
# - the log and stderr are those of the reads of the diagnosis of stderr (the same bytes,
#   and their identities), read in full and not modified after the report; the report is
#   read once, bounded; none of the three changes while they are read;
# - the record of c21 is well typed and consistent; it is told apart: before D-024, or
#   under D-024;
# - the diagnosis of stderr made now gives the facts the report kept (codegen-reason, and
#   the modules measured by c21);
# - the parser of the run (parse_log, with or without D-024 as the record says) gives now
#   the very decision the report kept: the same refusal, word for word, or the same counts;
#   an absent count is never read as a zero.
# Otherwise C2.1 stays not measured now, and the reasons are listed. No fingerprint of the
# log or of stderr was kept by the run: even then, this is the log read now. Only fixed
# words and numbers are shown; nothing of the record is copied into the output.

REASON_FACTS = ("codegen_reason", "codegen_stage", "failure_line", "stderr_sequence")
C21_CODES = ("codegen-log-refused", "c21-not-met", "c21-not-measured")


def typed(value, kind):
    if kind is bool:
        return isinstance(value, bool)
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def record_types(compare):
    """The facts a c21 step may hold, with their types."""
    types = {"modules_measured": int, "validation_measured": bool, "unresolved_calls": int,
             "millicode_errors": int, "config_errors": int, "entry_diagnostics": int,
             "validation_failed": bool, "unresolved_calls_at_least": int,
             "millicode_errors_at_least": int, "config_errors_at_least": int,
             "builder_measured": bool, "builder_messages": int,
             "builder_messages_at_least": int, "c21_measured": bool, "c21_met": bool}
    for family in compare.BUILDER_FAMILIES:
        types[builder_fact(family)] = int
        types[builder_fact(family, True)] = int
    return types


def check_record(item, compare):
    """(kind, problem): the record of the c21 step, typed and consistent with the profile
    of its kind (PR #41, review 7281927408, point 1). kind is "before D-024" or "under
    D-024"; problem is None, "invalid" or "contradictory". Its decision is then made again
    from the outputs by c21_decision and compared, fact by fact (measure_now_lines)."""
    facts, findings = item.get("facts"), item.get("findings")
    if not isinstance(facts, dict) or not isinstance(findings, list):
        return None, "invalid"
    types = record_types(compare)
    if any(key not in types or not typed(value, types[key]) for key, value in facts.items()):
        return None, "invalid"
    if any(key not in facts for key in ("modules_measured", "c21_measured", "c21_met")):
        return None, "invalid"
    if not all(isinstance(f, dict) and f.get("code") in C21_CODES and
               isinstance(f.get("detail"), str) for f in findings):
        return None, "invalid"
    families = [builder_fact(f) for f in compare.BUILDER_FAMILIES]
    minimums = [builder_fact(f, True) for f in compare.BUILDER_FAMILIES]
    d024 = "builder_measured" in facts
    kind = "under D-024" if d024 else "before D-024"
    codes = [f["code"] for f in findings]
    refused = codes == ["codegen-log-refused"]
    present = [k for k in VALIDATION_COUNTS if k in facts]
    positive = (any(facts.get(k, 0) for k in ("unresolved_calls", "millicode_errors",
                                              "config_errors", *VALIDATION_MINIMUMS))
                or facts.get("validation_failed") is True
                or any(facts.get(k, 0) for k in ("builder_messages",
                                                 "builder_messages_at_least")))
    problems = [
        # One finding, unless C2.1 is met; a refusal alone.
        len(findings) != (0 if facts["c21_met"] else 1),
        "codegen-log-refused" in codes and not refused,
        # Met: measured, and nothing found.
        facts["c21_met"] and (not facts["c21_measured"] or positive),
        # Refused: nothing measured, no count of the validation.
        refused and (facts["c21_measured"] or bool(present) or any(
            k in facts for k in VALIDATION_MINIMUMS)),
        # The counts of the validation come whole or not at all.
        bool(present) and len(present) != len(VALIDATION_COUNTS),
        # Not met although nothing was found and nothing measured; not measured although
        # measured.
        codes == ["c21-not-met"] and not (facts["c21_measured"] or positive),
        codes == ["c21-not-measured"] and (facts["c21_measured"] or positive),
    ]
    if not d024:
        problems += [
            any(k in facts for k in ("validation_measured", "builder_messages",
                                     "builder_messages_at_least", *VALIDATION_MINIMUMS,
                                     *families, *minimums)),
            # c21 of PR #39 leaves the counts out only when no module was measured and
            # nothing was found.
            not refused and not present and facts["modules_measured"] != 0,
            facts["c21_measured"] and not present,
        ]
    else:
        validation = facts.get("validation_measured")
        problems += [
            validation is None,
            # The counts of the validation are a measure only when it is measured;
            # otherwise only minimums, and never a zero.
            validation is True and not refused and len(present) != len(VALIDATION_COUNTS),
            validation is True and any(k in facts for k in VALIDATION_MINIMUMS),
            validation is not True and any(k in facts for k in VALIDATION_COUNTS
                                           if k != "validation_failed"),
            validation is not True and facts.get("validation_failed") is False,
            any(facts.get(k) == 0 for k in VALIDATION_MINIMUMS),
            # The messages of the builder: whole when measured, minimums otherwise.
            facts["builder_measured"] and (
                any(k not in facts for k in ("builder_messages", *families))
                or any(k in facts for k in ("builder_messages_at_least", *minimums))
                or facts["builder_messages"] != sum(facts[k] for k in families)),
            not facts["builder_measured"] and (
                any(k in facts for k in ("builder_messages", *families))
                or any(facts.get(k) == 0 for k in ("builder_messages_at_least", *minimums))
                or sum(facts.get(k, 0) for k in minimums) != facts.get(
                    "builder_messages_at_least", 0)),
            facts["builder_measured"] and validation is not True,
            facts["c21_measured"] != (facts["builder_measured"] and validation is True),
        ]
    return kind, ("contradictory" if any(problems) else None)


def builder_words(compare, counts, measured):
    """The messages of the builder: every family when measured, else only those seen."""
    total = sum(counts.values())
    if measured:
        return f"{total}: " + ", ".join(f"{family} ({level}) {counts.get(family, 0)}"
                                        for family, level, _ in compare.BUILDER_FORMATS)
    if not total:
        return "none seen; not measured"
    return f"seen, at least {total}: " + ", ".join(
        f"{family} ({level}) {counts[family]}"
        for family, level, _ in compare.BUILDER_FORMATS if counts.get(family))


def measure_now_lines(folder, state, compare, engine, facts, raw, meta):
    """C2.1 under D-024, measured now on the run folder (see above). `facts` is
    codegen_diagnosis made now with the expected names and the exit status of the run;
    `raw` and `meta` are the bytes and the identities of its reads."""
    lines = ["C2.1 under D-024, measured now: read only; the report is not rewritten; an "
             "observation made now, not the record of the run"]
    reasons = []
    # The report, read once, bounded.
    report_meta = {}
    status_read, data, large = folder.read("report.json", MAX_SCAN, report_meta)
    steps = None
    if status_read == "ok" and not large:
        try:
            steps = engine.report_steps(json.loads(data.decode("utf-8")))
        except (UnicodeDecodeError, ValueError):
            steps = None
    if steps is None:
        reasons.append("the report is not readable in full or not valid")
        steps = {}
    item = steps.get("c21") if isinstance(steps.get("c21"), dict) else None
    kind, problem, refused = None, None, []
    if item is None:
        reasons.append("the report has no c21 step")
        shown = "no c21 step"
    else:
        kind, problem = check_record(item, compare)
        if problem:
            reasons.append(f"the record of c21 is {problem}")
            shown = problem
        else:
            record = item["facts"]
            refused = [f["detail"] for f in item["findings"]
                       if f["code"] == "codegen-log-refused"]
            shown = (f"log refused, category {refusal_reason(refused[0])}, {kind}" if refused
                     else f"{'measured' if record['c21_measured'] else 'not measured'}, "
                          f"{'met' if record['c21_met'] else 'not met'}, {kind}")
    lines.append(row("record of the run", shown))
    lines.append(row("fingerprints", "none was kept at the run"))
    status = state.get("codegen_status")
    if not typed(status, int):
        reasons.append("the exit status of the run is not known")
    # The log and stderr: the bytes and identities of the reads of the diagnosis.
    log = None
    for name in ("codegen.log", "codegen.stderr"):
        read, content, too_large = raw.get(name, ("absent", None, False))
        identity = meta.get(name)
        if read != "ok" or too_large or identity is None:
            reasons.append(f"{name} is not readable in full now")
        elif not report_meta.get("identity"):
            reasons.append("the times of the report are not known")
        elif identity[3] > report_meta["identity"][3]:
            reasons.append(f"{name} was modified after the report")
        if name == "codegen.log" and read == "ok" and not too_large:
            log = content
    # stderr, diagnosed now as c21 did, against the facts the report kept.
    completed = status == 0
    summary = (facts.get("_validation_summary")
               if facts.get("failure_line") == "one, complete" else None)
    reason_item = steps.get("codegen-reason") if isinstance(steps.get("codegen-reason"),
                                                            dict) else {}
    kept = reason_item.get("facts") if isinstance(reason_item.get("facts"), dict) else {}
    now = {"codegen_reason": facts.get("reason"), "codegen_stage": facts.get("failure_stage"),
           "failure_line": facts.get("failure_line"),
           "stderr_sequence": facts.get("stderr_sequence")}
    if any(k not in kept or kept[k] != now[k] for k in REASON_FACTS):
        reasons.append("the diagnosis of stderr now differs from the report")
    validated = facts.get("modules_validated")
    validated = validated if typed(validated, int) else None
    if item is not None and not problem and item["facts"]["modules_measured"] != (
            validated or 0):
        reasons.append("the modules validated now differ from the report")
    binaries = state.get("binaries")
    expected = len(binaries) if isinstance(binaries, list) and binaries else None
    validation = (bool(expected) and validated == expected and
                  facts.get("stderr_sequence") == "consistent")
    sequence = now["stderr_sequence"]
    sequence = sequence if sequence in ("consistent", "inconsistent") else "not known"
    shown_validated = validated if validated is not None else "not known"
    lines.append(row("validation now", f"modules {shown_validated} of {expected or '?'}, "
                                       f"stderr sequence {sequence}"))
    # The exit status of the report and of the state are the same.
    run_item = steps.get(RUN_STEP) if isinstance(steps.get(RUN_STEP), dict) else {}
    if run_item.get("exit_code") != status or not typed(status, int):
        reasons.append("the exit status of the report is not that of the state")
    # The decision of the run, made again by its own parser and its own rules, then
    # compared fact by fact and finding by finding (review 7281927408, point 1).
    if log is not None and item is not None and not problem:
        replay = {} if kind == "under D-024" else None
        try:
            outcome = ("parsed",) + compare.parse_log(
                "codegen.log", completed=completed, stderr_summary=summary, data=log,
                builder=replay) + (replay or {},)
        except compare.Refused as exc:
            outcome = ("refused", str(exc), replay or {})
        again, findings_again, _ = c21_decision(kind, status, expected, validated,
                                                facts.get("stderr_sequence"), outcome)
        kept_findings = [(f["code"], f["detail"]) for f in item["findings"]]
        if again != item["facts"] or findings_again != kept_findings:
            reasons.append("the decision of the report is not given again by its own "
                           "rules")
    if not validation:
        reasons.append("the validation of every module is not proved now")
    if not completed:
        reasons.append("the run did not return 0")
    # Under D-024, now.
    builder, counts = {}, None
    if log is not None:
        try:
            diagnostics, errors, failed = compare.parse_log(
                "codegen.log", completed=completed, stderr_summary=summary, data=log,
                builder=builder)
            kinds = [k for found in diagnostics.values() for k in found]
            counts = {"unresolved calls": sum(1 for k, _, _ in errors if k == "unresolved_call"),
                      "millicode errors": sum(1 for k, _, _ in errors if k == "millicode"),
                      "configuration errors": kinds.count("config_error"),
                      "failure summary": "yes" if failed else "no"}
        except compare.Refused as exc:
            reasons.append(f"the log is refused under D-024 ({refusal_reason(str(exc))})")
    # Nothing may have changed while it was read.
    for name, identity in (("codegen.log", meta.get("codegen.log")),
                           ("codegen.stderr", meta.get("codegen.stderr")),
                           ("report.json", report_meta.get("identity"))):
        again = {}
        if identity is not None and (folder.read(name, 1, again)[0] != "ok" or
                                     again.get("identity") != identity):
            reasons.append(f"{name} changed while it was read")
    measured = not reasons
    if counts is not None and measured:
        lines.append(row("validation errors now", ", ".join(f"{k} {v}"
                                                            for k, v in counts.items())))
    elif counts is not None:
        # Not measured: what was seen, as minimums, and never a zero (point 2).
        seen = [f"{k} {v}" for k, v in counts.items() if k != "failure summary" and v]
        if counts["failure summary"] == "yes":
            seen.append("a failure summary")
        lines.append(row("validation errors seen now", "at least: " + ", ".join(seen)
                         if seen else "none seen; not measured"))
    if log is not None:
        lines.append(row("builder messages now", builder_words(compare, builder, measured)))
    total = sum(builder.values())
    if not measured:
        seen = f"; messages of the code builder seen now, at least {total}" if total else ""
        return lines + ["C2.1 under D-024: not measured now: " + "; ".join(reasons) + seen]
    found = (counts["unresolved calls"] or counts["millicode errors"] or
             counts["configuration errors"] or counts["failure summary"] == "yes" or total)
    verdict = ("met" if not found else
               f"not met ({total} messages of the code builder, each one blocking)" if total
               else "not met (errors of the validation)")
    return lines + [f"C2.1 under D-024: measured now on the kept run: {verdict}; the report "
                    "keeps its own decision; PB-2 is not crossed by this"]


def diagnosis_lines(facts, exit_code):
    """The lines of a codegen diagnosis: fixed names and counts only."""
    def counts(table):
        return ", ".join(f"{k} {v}" for k, v in table.items())
    if exit_code is None:
        shown_exit = "absent"
    elif isinstance(exit_code, int) and not isinstance(exit_code, bool) \
            and -255 <= exit_code <= 255:
        shown_exit = exit_code
    else:
        shown_exit = "invalid"
    seen, expected = facts["binaries"]
    if seen is None:
        binaries = f"not known, {expected} expected" if expected else "not known"
    else:
        binaries = f"{seen} of {expected}" if expected else f"{seen}, expected not known"
    if facts["presumed_stage"]:
        presumed = (f"{facts['presumed_stage']}, from {PRESUMED_BASES[facts['presumed_basis']]}"
                    "; a hint, not a proof")
    else:
        presumed = NO_PRESUMPTION.get(facts["presumed_basis"], "none")
    if facts["failure_stage"] != "unknown":
        stage = f"{facts['failure_stage']} (from the Failed line)"
    elif facts["presumed_stage"]:
        stage = f"unknown (presumed {facts['presumed_stage']}: a hint, not a proof)"
    else:
        stage = "unknown"
    lines = ["codegen outputs: fixed categories and counts; no line, path, address, value or "
             "hash is shown",
             f"  {'codegen exit status':<24} {shown_exit}"]
    for name in DIAGNOSED_CODEGEN:
        out = facts["outputs"][name]
        lines.append(f"  {name:<24} {out['kind']}, lines {out['lines']}, not UTF-8 "
                     f"{out['not_utf8']}")
    levels = facts["log_levels"]
    lines += [
        f"  {'app log files':<24} {facts['app_logs']}",
        f"  {'log levels':<24} " + (", ".join(f"{k} {levels[k]}" for k in sorted(levels))
                                    or "none") + f", other format {facts['log_other_format']}",
        f"  {'log errors by family':<24} {counts(facts['log_errors'])}",
        f"  {'log warnings by family':<24} {counts(facts['log_warnings'])}",
        f"  {'stderr lines by family':<24} {counts(facts['stderr_families'])}",
        f"  {'stderr markers':<24} {counts(facts['markers'])}",
        f"  {'analysis phases':<24} {counts(facts['phases'])}",
        f"  {'failure lines':<24} {facts['failure_lines']}",
        f"  {'failure line':<24} {facts['failure_line']}",
        f"  {'failure reason':<24} {facts['reason']}"
        + (f" (stage {facts['reason_stage']})" if facts["reason_stage"] else "")
        + (f", status {facts['status']}" if facts["status"] else ""),
        f"  {'codegen summary lines':<24} {facts['summaries']}",
        f"  {'binaries loaded':<24} {binaries}",
        f"  {'stage reached':<24} {facts['reached']}",
        f"  {'later stages':<24} {facts['later_stages']}",
        f"  {'stage of the failure':<24} {facts['failure_stage']}",
        f"  {'presumed stage':<24} {presumed}",
        f"codegen diagnosis: stage {stage}, reason {facts['reason']}; the cause is not known "
        "from these outputs",
    ]
    return lines


# --- diagnose: the consumed configuration entries a reason names (issue #32, comment
# 7254346243) ---------------------------------------------------------------------------
# ReXGlue v0.11.0 fails with "function 0x<address> is millicode, which no config entry may
# replace" (src/codegen/phase_register.cpp:698-704) when a [functions] entry of the module
# under analysis has the address of a millicode helper entry it detected
# (phase_register.cpp:524-576, 682-692). The address is read on that reason, internally,
# and looked for among the [functions] keys that codegen consumes, layer by layer, as
# ReXGlue loads them (config.cpp:221-263, 425-486, 534-547, 560-600; manifest.cpp:53-150).
# Only fixed identifiers and counts are shown: never the address, a key, a name, a path,
# a value or a hash. Every file is read through the engine's ReadOnlyTree (no link, only
# regular files, never waited for, bounded).
LOCATED_REASONS = ("millicode-config",)
# The values codegen_diagnosis gives, for the summary of run (S-1): identifiers only.
REASON_IDS = tuple(rid for rid, _, _ in REASONS) + ("none", "several", "unknown")
FAILURE_LINE_VALUES = ("no readable stderr", "several", "none") + tuple(FAILURE_LINES.values())
REASON_ADDRESS = re.compile(r"^function 0x([0-9A-Fa-f]{8}) is millicode, which no config "
                            r"entry may replace$")
# project_recompiler.cpp:549 (REXCG_FAIL, logged at the error level before the return).
ANALYSIS_FAILED = re.compile(r"^Analysis failed for '([^']*)'$")
# The reason of a failed validation, phase_validate.cpp:197-200: its counts are those of
# the summary the log lacks (S-3).
VALIDATION_REASON = re.compile(r"^Validation failed: (\d+) unresolved calls, (\d+) "
                               r"millicode errors$")
# The marker under which project A's tools/autofix_codegen.py appends its seeds (a public
# file of project A, read, never run).
AUTOFIX_MARKER = "# --- autofix ---"
# The fields of a [functions] entry (config.cpp:239-243).
FUNCTION_FIELDS = ("name", "size", "end", "parent", "share_registers")
MAX_CONFIG_READ = 64 << 20
# std::stoul(key, nullptr, 16) after an optional 0x (config.cpp:27-37).
STOUL_HEX = re.compile(r"[ \t\n\v\f\r]*([+-]?)(?:0[xX])?([0-9A-Fa-f]+)")
CANONICAL_KEY = re.compile(r"0[xX][0-9A-Fa-f]{8}")
KEY_LINE = re.compile(r"""^\s*["']?([0-9A-Za-z_+-]+)["']?\s*=""")


def parse_hex_key(key):
    """The address ReXGlue reads from a [functions] key, or None when it refuses it."""
    body = key[2:] if key[:2] in ("0x", "0X") else key
    match = STOUL_HEX.match(body)
    if not match:
        return None
    value = int(match.group(2), 16)
    if value > 0xFFFFFFFFFFFFFFFF:
        return None  # std::out_of_range, caught: the key is refused
    if match.group(1) == "-":
        value = -value & 0xFFFFFFFFFFFFFFFF
    return value & 0xFFFFFFFF


def target_name(file_path):
    """DeriveTargetNameFromFilePath (project_recompiler.cpp:50-56)."""
    stem = posixpath.splitext(posixpath.basename(str(file_path).replace("\\", "/")))[0]
    return stem.replace(".", "_").replace(" ", "_")


def read_toml(tree, path, read=None):
    """(status, table, text) of a TOML file of `tree`: status is "ok", a read status of
    the engine, "large" or "invalid". With `read`, a list, the file read is appended as
    (path, identity, sha256 of the very bytes parsed), for inputs_since_run."""
    out = {}
    status, data, more = tree.read(path, MAX_CONFIG_READ, out)
    if status != "ok":
        return status, None, None
    if more:
        return "large", None, None
    if read is not None:
        read.append((path, out.get("identity"), hashlib.sha256(data).hexdigest()))
    try:
        text = data.decode("utf-8")
        return "ok", tomllib.loads(text), text
    except (UnicodeDecodeError, tomllib.TOMLDecodeError, RecursionError, ValueError):
        return "invalid", None, None


def key_positions(text):
    """For each key spelled at the start of a line, the index of its first line, and the
    index of the autofix marker line, or None."""
    positions, marker = {}, None
    for index, line in enumerate(text.split("\n")):
        if marker is None and line.strip() == AUTOFIX_MARKER:
            marker = index
            continue
        match = KEY_LINE.match(line)
        if match:
            positions.setdefault(match.group(1), index)
    return positions, marker


def consumed_layers(tree, manifest, read=None):
    """The configuration codegen consumes, as ReXGlue loads it: (layers, refused, status).
    Each file read, the manifest included, is appended to `read` (read_toml).
    layers["shared"] and layers[i], for binary i (0 the entrypoint, then the modules), list
    in load order (includes first, depth first, then the table itself) the tuples
    (provenance, depth, table, text, path). The provenance is "manifest table", "binary
    table" or "include k", "include k.j"... by position, the only one shown; the path,
    relative to project/, stays internal (the M-1 tool, tools/b2_m1.py, needs it). refused
    counts the includes not read, by fixed category."""
    status, top, text = read_toml(tree, manifest, read)
    if status != "ok":
        return None, {}, status
    refused = {}

    def refuse(kind):
        refused[kind] = refused.get(kind, 0) + 1

    def collect(table, folder, prov, depth, chain, out, own, own_text, own_path):
        includes = table.get("includes", [])
        if not isinstance(includes, list):
            refuse("includes-not-an-array")
            includes = []
        for index, include in enumerate(includes, 1):
            label = f"{prov}.{index}" if prov.startswith("include") else f"include {index}"
            if not isinstance(include, str) or not include or include.startswith("/"):
                refuse("not-a-relative-path")
                continue
            if depth + 1 > MAX_INCLUDE_DEPTH:
                refuse("too-deep")
                continue
            rel = posixpath.normpath(posixpath.join(folder, include))
            if rel == ".." or rel.startswith("../") or not rel.startswith("config/"):
                refuse("outside-config")
                continue
            if rel in chain:
                refuse("circular")
                continue
            got, parsed, parsed_text = read_toml(tree, rel, read)
            if got != "ok":
                refuse(got)
                continue
            collect(parsed, posixpath.dirname(rel), label, depth + 1, chain + [rel], out,
                    label, parsed_text, rel)
        out.append((own, depth, table, own_text, own_path))

    layers = {"shared": []}
    shared = {k: v for k, v in top.items() if k not in ("project", "entrypoint", "modules")}
    collect(shared, "", "manifest table", 0, [manifest], layers["shared"], "manifest table",
            text, manifest)
    modules = top.get("modules", [])
    binaries = [top.get("entrypoint")] + (modules if isinstance(modules, list) else [])
    targets = []
    for index, binary in enumerate(binaries):
        layers[index] = []
        if isinstance(binary, dict):
            collect(binary, "", "binary table", 0, [manifest], layers[index], "binary table",
                    text, manifest)
            targets.append(target_name(binary.get("file_path", "")))
        else:
            refuse("binary-not-a-table")
            targets.append(None)
    layers["targets"] = targets
    return layers, refused, "ok"


def u32_or_zero(value):
    """toml++'s value_or(0u) for a field of an entry: an integer in range, else 0."""
    if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 0xFFFFFFFF:
        return value
    return 0


def entries_at(layer, address):
    """The entries of a layer at `address`, each as fixed categories, in load order, and
    the counts of the layer. An entry that codegen refuses while loading (a key it cannot
    read, a value that is not a table, both size and end, an end not above the address:
    config.cpp:221-253) is counted as refused, never as an entry."""
    found, counts = [], {"entries": 0, "autofix": 0, "named": 0, "sized": 0,
                         "non-canonical": 0, "refused-keys": 0}
    by_prov = {}
    for prov, depth, table, text, path in layer:
        functions = table.get("functions") if isinstance(table, dict) else None
        if not isinstance(functions, dict):
            continue
        positions, marker = key_positions(text or "")
        for key, value in functions.items():
            parsed = parse_hex_key(key)
            entry = value if isinstance(value, dict) else None
            size, end = (u32_or_zero(entry.get("size")), u32_or_zero(entry.get("end"))) \
                if entry is not None else (0, 0)
            if parsed is None or entry is None or size and end or end and end <= parsed:
                counts["refused-keys"] += 1
                continue
            counts["entries"] += 1
            by_prov[prov] = by_prov.get(prov, 0) + 1
            line = positions.get(key)
            after = marker is not None and line is not None and line > marker
            counts["autofix"] += after
            name = entry.get("name")
            own_name = isinstance(name, str) and name.upper() == f"SUB_{parsed:08X}"
            counts["named"] += own_name
            counts["sized"] += bool(size or end or u32_or_zero(entry.get("parent")))
            counts["non-canonical"] += not CANONICAL_KEY.fullmatch(key)
            if parsed != address:
                continue
            if not isinstance(name, str):
                form = "no name" if name is None else "a name that is not a string"
            else:
                form = "a name of the form sub_<its address>" if own_name else "another name"
            fields = [k for k in FUNCTION_FIELDS if k in entry]
            others = sum(1 for k in entry if k not in FUNCTION_FIELDS)
            place = ("no autofix marker in its file" if marker is None else
                     "position not known" if line is None else
                     "after the autofix marker" if after else "before the autofix marker")
            found.append({
                "prov": prov, "depth": depth,
                "fields": ", ".join(fields) or "none",
                "other_keys": others, "form": form, "place": place,
                "key": "canonical key" if CANONICAL_KEY.fullmatch(key) else
                       "non-canonical key",
                # Never shown: the M-1 tool needs the file and the key it removes.
                "_path": path, "_key": key})
    return found, counts, by_prov


def failing_binary(facts, targets):
    """(index or None, basis) of the module whose analysis failed: from the log line of
    REXCG_FAIL, and from the phases on stderr (the modules are analysed in order, the
    entrypoint first, and the first failure stops the run: project_recompiler.cpp:531-552;
    a failure in Register follows one Validate per module analysed before it)."""
    named = [i for i, t in enumerate(targets) if t is not None and
             t in facts.get("_failed_targets", [])]
    from_log = named[0] if len(named) == 1 and len(set(facts["_failed_targets"])) == 1 \
        else None
    phases, markers = facts["phases"], facts["markers"]
    from_phases = None
    if facts["outputs"]["codegen.stderr"]["kind"] == "text" and \
            phases["Register"] == phases["Validate"] + 1 == markers["module-start"]:
        from_phases = phases["Validate"]
    if from_log is not None and from_phases is not None:
        return (from_log, "the log line and the phase counts, which agree") \
            if from_log == from_phases else (None, "the log line and the phase counts "
                                                   "disagree")
    if from_log is not None:
        return from_log, "the log line alone"
    if from_phases is not None:
        return from_phases, "the phase counts alone (presumed)"
    if len(named) > 1 or len(set(facts["_failed_targets"])) > 1:
        return None, "not known: several log lines or binaries match"
    if facts["_failed_targets"]:
        return None, "not known: the log line names no binary of the manifest"
    return None, "not known: no log line names it, and the phase counts do not tell"


def config_identity(engine, tree):
    """(status, digest, entries by path) of project/config/, surveyed through the folder
    opened from `tree` itself (ReadOnlyTree.open_folder: no link followed), so that the
    inventory and the reads see the same tree. status is "ok", "not readable" or
    "special": an unreadable or special entry, a link, a hard link."""
    fd = tree.open_folder("config")
    if fd is None:
        return "not readable", None, {}
    try:
        survey = engine.survey_tree(fd, [], listing=True, content=True)
    finally:
        os.close(fd)
    if survey["anomalies"]:
        return "special", None, {}
    entries = survey.get("entries", [])
    digest = hashlib.sha256(json.dumps(entries, separators=(",", ":")).encode()).hexdigest()
    return "ok", digest, {entry[0]: entry for entry in entries}


def inputs_since_run(state, before, after, read, manifest):
    """Whether the bytes the correlation parsed are those the run consumed: the manifest
    parsed has the digest the run recorded; project/config/ surveyed before and after the
    reads has the run's digest both times; and every configuration file read is, by its
    device, inode, size, modification time and content, the entry of that survey. One of
    fixed phrases; never a digest."""
    digest, manifest_sha = state.get("config_digest"), state.get("manifest_sha256")
    if not (isinstance(digest, str) and isinstance(manifest_sha, str)):
        return "not known: the run recorded no digest"
    if before[0] != "ok" or after[0] != "ok":
        status = before[0] if before[0] != "ok" else after[0]
        return ("not known: project config is not readable" if status == "not readable"
                else "not known: project config holds an unreadable or special entry")
    parsed = {path: (identity, sha) for path, identity, sha in read}
    if manifest not in parsed:
        return "not known: the manifest was not read"
    if parsed[manifest][1] != manifest_sha or before[1] != digest:
        return "changed since the run"
    if after[1] != before[1]:
        return "changed while read"
    for path, (identity, sha) in parsed.items():
        if path == manifest:
            continue
        entry = before[2].get(path[len("config/"):]) if path.startswith("config/") else None
        if entry is None or entry[1] != "file" or identity is None or \
                (entry[6], entry[7], entry[3], entry[4]) != tuple(identity) or \
                entry[8] != sha:
            return "not known: a file read is not the one surveyed"
    return "unchanged (manifest, inventory and files read)"


def binary_label(index):
    return "entrypoint" if index == 0 else f"module {index}"


ESTABLISHED_BASIS = "the log line and the phase counts, which agree"


def correlate(facts, located, since_run):
    """The correlation of a millicode-config reason with the consumed configuration, as a
    structure: what the files read now hold at the address of the reason, and whether the
    correlation with the run is established (PR #37, review 7255116476): every include
    read, the bytes parsed shown to be the run's, the Failed line complete, the failing
    binary given by the log line and the phase counts alike, and no shared entry alone.
    `status` is "no address", "manifest" (not readable: see `manifest_status`) or "ok".
    Shared by diagnose (locate_lines) and the M-1 tool (tools/b2_m1.py)."""
    result = {"address": facts.get("_reason_address"), "since_run": since_run}
    if result["address"] is None:
        return dict(result, status="no address")
    layers, refused, status = located
    if layers is None:
        return dict(result, status="manifest", manifest_status=status)
    targets = layers["targets"]
    index, basis = failing_binary(facts, targets)
    known = index is not None and index < len(targets)
    binaries = []
    for i in range(len(targets)):
        found, counts, by_prov = entries_at(layers[i], result["address"])
        binaries.append({"found": found, "counts": counts, "by_prov": by_prov})
    shared, shared_counts, _ = entries_at(layers["shared"], result["address"])
    mine = binaries[index]["found"] if known else []
    missing = []
    if refused:
        missing.append("includes not read")
    if not since_run.startswith("unchanged"):
        missing.append("configuration " + ("changed since the run"
                                           if since_run.startswith("changed") else
                                           "not shown to be the run's"))
    if facts["failure_line"] != "one, complete":
        missing.append("the Failed line is incomplete")
    if not known:
        missing.append("the failing binary is not known")
    elif basis != ESTABLISHED_BASIS:
        missing.append("the failing binary rests on one basis only")
    if shared and not mine:
        missing.append("a shared entry, merged only inside the module image, is not checked")
    return dict(result, status="ok", layers=layers, refused=refused, index=index,
                basis=basis, known=known, binaries=binaries, shared=shared,
                shared_counts=shared_counts, mine=mine,
                total=sum(len(b["found"]) for b in binaries), missing=missing,
                established=not missing)


def locate_lines(facts, located, since_run):
    """The lines of the correlation of a millicode-config reason with the consumed
    configuration (correlate): fixed identifiers and counts only. What the files read now
    hold is always told; that an entry is the one, or the one in effect, only when the
    correlation with the run is established."""
    lines = ["config correlation: read only; no address, key, name, path, value or hash "
             "is shown"]
    result = correlate(facts, located, since_run)
    if result["status"] == "no address":
        return lines + [f"  {'address of the reason':<24} not read",
                        "correlation: not established, the reason holds no address"]
    address = result["address"]
    lines.append(f"  {'address of the reason':<24} read, "
                 f"{'aligned' if address % 4 == 0 else 'not aligned'}"
                 + ("" if facts["failure_line"] == "one, complete" else
                    f", from a Failed line {facts['failure_line'][5:]}"))
    lines.append(f"  {'configuration since run':<24} {since_run}")
    if result["status"] == "manifest":
        return lines + [f"  {'manifest':<24} {result['manifest_status']}",
                        "correlation: not established, the manifest is not readable"]
    index, known, refused = result["index"], result["known"], result["refused"]
    lines.append(f"  {'failing binary':<24} "
                 + (f"{binary_label(index)}, from {result['basis']}" if known
                    else result["basis"]))
    if refused:
        lines.append(f"  {'includes not read':<24} "
                     + ", ".join(f"{k} {v}" for k, v in sorted(refused.items())))
    for i, binary in enumerate(result["binaries"]):
        counts, by_prov = binary["counts"], binary["by_prov"]
        lines.append(f"  {binary_label(i) + ' entries':<24} {counts['entries']} consumed; "
                     f"by provenance "
                     + (", ".join(f"{p} {n}" for p, n in by_prov.items()) or "none")
                     + f"; after an autofix marker {counts['autofix']}; named sub_<its "
                     f"address> {counts['named']}; with size, end or parent "
                     f"{counts['sized']}; non-canonical keys {counts['non-canonical']}; "
                     f"refused keys {counts['refused-keys']}")
    shared = result["shared"]
    lines.append(f"  {'shared entries':<24} {result['shared_counts']['entries']} consumed, "
                 "merged into a module only when inside its image")
    lines.append(f"  {'at the address':<24} "
                 + ", ".join(f"{binary_label(i)} {len(b['found'])}"
                             for i, b in enumerate(result["binaries"]))
                 + f", shared {len(shared)}")
    shown = 0
    for i, binary in enumerate(result["binaries"]):
        for entry in binary["found"]:
            shown += 1
            lines.append(f"  {'entry ' + str(shown):<24} {binary_label(i)}, {entry['prov']}"
                         f" (depth {entry['depth']}), fields {entry['fields']}, other keys "
                         f"{entry['other_keys']}, {entry['form']}, {entry['place']}, "
                         f"{entry['key']}")
    for entry in shared:
        shown += 1
        lines.append(f"  {'entry ' + str(shown):<24} shared, {entry['prov']} (depth "
                     f"{entry['depth']}), fields {entry['fields']}, other keys "
                     f"{entry['other_keys']}, {entry['form']}, {entry['place']}, "
                     f"{entry['key']}")
    mine, missing, total = result["mine"], result["missing"], result["total"]
    lines.append(f"  {'correlation with run':<24} "
                 + ("established" if not missing else "not established: "
                    + ", ".join(missing)))
    if missing:
        seen = len(mine) if known else total
        whose = binary_label(index) if known else "the binaries"
        verdict = (f"not established; in the files read now, {seen} "
                   f"{'entry' if seen == 1 else 'entries'} of {whose} and {len(shared)} "
                   "shared are at the address of the reason; no conclusion on which entry "
                   "the run consumed or which one was in effect")
    elif len(mine) == 1:
        verdict = (f"one consumed entry of {binary_label(index)} is at the address of the "
                   f"reason, in its {mine[0]['prov']}")
    elif len(mine) > 1:
        verdict = (f"{len(mine)} consumed entries of {binary_label(index)} are at the "
                   f"address of the reason; the last one loaded, in its {mine[-1]['prov']}, "
                   "is in effect")
    else:
        verdict = ("no consumed entry is at the address of the reason: the reading differs "
                   "from codegen's")
    if not missing and mine and shared:
        verdict += "; the shared one is not merged over it (the module keeps its own entry)"
    others = total - len(mine)
    if not missing and others:
        verdict += (f"; {others} {'entry' if others == 1 else 'entries'} of another "
                    f"binary {'is' if others == 1 else 'are'} at it too")
    return lines + [f"correlation: {verdict}. Other entries at millicode addresses, if "
                    "any, are not known from these outputs"]


def make_profile(engine, compare, project):
    """The B2 profile, built on the loaded engine and tools."""

    # Names, codes and facts of B2, in the allowlists of the engine's summary.
    engine.STEP_NAMES = engine.STEP_NAMES + (
        "game-tree", "project", "test-config", "resources", "game-before",
        "before-codegen", RUN_STEP,
        "game-after", "config-after", "manifest-after", "generated", "outputs",
        "codegen-inputs", "codegen-reason", "c21")
    engine.FINDING_CODES.update({
        "game-tree-differs": "game/ is not the tree validated at PB-1 (counts, anomalies or "
                             "module hashes)",
        "game-changed": "the inventory of game/ (content, metadata or identity of an "
                        "entry) changed during the step",
        "tree-unreadable": "an entry of game/, project/config/ or generated/ could not be "
                           "read or changed while read: the inventory is incomplete",
        "manifest-invalid": "the private manifest fails the checks of private_project",
        "manifest-changed": "the manifest changed otherwise than by its sdk_version line",
        "project-unexpected-entry": "project/ holds something else than the manifest and "
                                    "config/",
        "config-outside": "a configuration input lies outside project/config/, is reached "
                          "through a link, or is not a regular file",
        "config-changed": "the inventory of project/config/ changed between prepare and "
                          "the step, or during the step",
        "codegen-input-unexpected": "codegen.d lists an input outside the inventory of B2",
        "config-inventory-differs": "a configuration of the inventory is missing from "
                                    "codegen.d: ReXGlue did not consume what B2 checked",
        "generated-not-empty": "an output folder of the manifest is missing or not empty",
        "generated-anomaly": "a link, a special file, a hard link or a file outside the "
                             "output folders in generated/",
        "generation-incomplete": "codegen returned 0, but generated/ could not be read "
                                 "whole, or an output folder lacks a valid codegen.stamp, "
                                 "a listed output, an expected kind of output, or the "
                                 "files of the entry module, or the log summary disagrees "
                                 "with the stamps",
        "generated-unlisted": "an output folder holds a file that no codegen.stamp lists",
        "test-config-absent": "the private copy consumes no configuration file: the test "
                              "input of project A is missing",
        "table-base-conflict": "a consumed configuration sets function_table_base: option "
                               "F-a (D-021) imposes none; a separate arbitration is needed "
                               "before B2, nothing is changed here",
        "timeout-above-t-a": "--timeout is above the two hours of option T-a (D-021), or "
                             "not positive",
        "g3-original-missing": "config/original/default.toml, the pinned original kept for "
                               "the derogation G-3 (D-021), is missing or not a regular file",
        "g3-derogation-invalid": "config/default.toml is not the kept original less its one "
                                 "function_table_base line (G-3), or is not consumed",
        "g3-original-consumed": "an include reaches config/original/: the kept original "
                                "must stay out of the consumed inputs (G-3)",
        "m1-derogation-invalid": "M-1 (D-022) does not match its proof: the journal, the run "
                                 "and the include of the mandate, the kept original, the "
                                 "line of the reason; or a removal outside the tool",
        "m1-more-than-one": "more than one file has lost a line: M-1 removes one entry, any "
                            "other removal needs a new arbitration (D-022)",
        "m1-interrupted": "an application or a restoration of M-1 was interrupted, or its "
                          "state is not known: restore first (docs/J2_B2_M1.md)",
        "m1-busy": "the M-1 tool runs: prepare checks again once it ends",
        "autofix-invalid": "an autofix overlay (D-025) is not named for its binary or holds "
                           "something other than [functions] entries of name, size, end and "
                           "parent",
        "test-config-invalid": "an included configuration is missing, unreadable, not "
                               "TOML, circular, too deep, or sets a key of the manifest",
        "app-config-present": "app/rexglue.toml exists: ReXGlue would read it",
        "xexp-present": "a .xexp file lies next to a module: ReXGlue would apply it",
        "codegen-not-started": "bubblewrap did not start the code generation",
        "codegen-timeout": "the code generation was stopped after the time-out",
        "codegen-crashed": "the code generation was killed by a signal",
        "codegen-failed": "the code generation exited with an error",
        "codegen-log-refused": "the codegen log is empty, truncated, or in an unknown "
                               "format (address_compare refused it)",
        "c21-not-met": "C2.1 is not met: an unresolved call, a millicode error or a "
                       "configuration error",
        "c21-not-measured": "C2.1 is not measured: the validation of every module is not "
                            "known from a complete stderr (docs/J2_B2_C21_STDERR.md)",
        "codegen-stderr-inconsistent": "stderr does not follow the sequence of the SDK "
                                       "(modules, phases, Failed line, exit status): "
                                       "nothing is measured from it",
    })
    engine.EXTRACTION_GATES.update(("test-config-absent", "table-base-conflict",
                                    "timeout-above-t-a", "g3-original-missing",
                                    "g3-derogation-invalid", "g3-original-consumed",
                                    "m1-derogation-invalid", "m1-more-than-one",
                                    "m1-interrupted", "m1-busy", "autofix-invalid"))
    engine.PROBE_CHECK_NAMES.update(("write-denied-game", "write-denied-project-config",
                                     "writable-generated", "writable-project",
                                     "shm-private"))
    _int, _bool = engine._int, engine._bool
    engine.SUMMARY_FACTS.update({
        "game-tree": {"game_files": _int, "game_directories": _int, "game_anomalies": _int,
                      "game_modules_match": _bool},
        "project": {"manifest_findings": _int, "output_folders": _int,
                    "output_folders_empty": _bool, "project_entries_ok": _bool},
        "test-config": {"config_files": _int, "binary_config_files": _int,
                        "shared_config_files": _int, "config_tree_files": _int,
                        "config_unused_files": _int, "include_depth": _int,
                        "hook_files": _int, "template_dirs": _int,
                        "function_entries": _int, "crt_entries": _int,
                        "table_base_settings": _int, "timeout_seconds": _int,
                        "g3_original_present": _bool, "g3_derogation_ok": _bool,
                        "table_base_state": engine._enum("removed", "set", "unknown"),
                        "m1_removals": _int,
                        "m1_state": engine._enum("not applied", "applied", "restored",
                                                 "interrupted", "invalid", "busy",
                                                 "not known"),
                        "m1_derogation_ok": _bool,
                        "autofix_files": _int, "autofix_entries": _int},
        "resources": {"memory_total_mib": _int, "memory_available_mib": _int,
                      "swap_total_mib": _int, "disk_free_mib": _int,
                      "shm_default_limit_mib": _int},
        "game-before": {"game_files": _int, "game_modules_match": _bool,
                        "game_entries_hashed": _int},
        RUN_STEP: {"signal": engine.SIGNAL_NUMBER},
        "game-after": {"game_unchanged": _bool, "game_modules_match": _bool,
                       "game_unreadable": _int},
        "config-after": {"config_unchanged": _bool, "project_entries_ok": _bool},
        "manifest-after": {"manifest_rewritten": _bool, "only_sdk_version_changed": _bool},
        "generated": {"generated_files": _int, "generated_anomalies": _int,
                      "generated_unreadable": _int},
        "outputs": {"modules_expected": _int, "modules_with_valid_stamp": _int,
                    "listed_outputs": _int, "missing_outputs": _int,
                    "modules_with_every_kind": _int, "unlisted_files": _int,
                    "entry_files_ok": _bool, "log_summary_matches": _bool,
                    "generation_complete": _bool},
        "codegen-inputs": {"depfile_found": _bool, "depfile_inputs": _int,
                           "unexpected_inputs": _int, "configs_not_in_depfile": _int},
        "codegen-reason": {"codegen_reason": engine._enum(*REASON_IDS),
                           "codegen_stage": engine._enum(*STAGES, "unknown"),
                           "failure_line": engine._enum(*FAILURE_LINE_VALUES),
                           "stderr_sequence": engine._enum("consistent", "inconsistent",
                                                           "not known")},
        "c21": {"modules_measured": _int, "validation_measured": _bool,
                "unresolved_calls": _int, "millicode_errors": _int, "config_errors": _int,
                "entry_diagnostics": _int, "validation_failed": _bool,
                "unresolved_calls_at_least": _int, "millicode_errors_at_least": _int,
                "config_errors_at_least": _int,
                "builder_measured": _bool, "builder_messages": _int,
                **{builder_fact(f): _int for f in compare.BUILDER_FAMILIES},
                "builder_messages_at_least": _int,
                **{builder_fact(f, True): _int for f in compare.BUILDER_FAMILIES},
                "c21_measured": _bool, "c21_met": _bool},
    })

    class B2Profile(engine.Profile):
        name = "b2"
        title = "B2"
        tool = "b2_codegen"
        version = VERSION
        run_step = RUN_STEP
        description = ("J2 step B2: compatibility check, a first rexglue codegen of the "
                       "modules extracted at B1, on the user's machine "
                       "(docs/J2_B2_COMPATIBILITY.md).")
        # project/ stays writable: ReXGlue rewrites the manifest through a temporary file
        # in its folder, then a rename (manifest.cpp:204-261). Its configuration inputs, in
        # project/config/, are bound read-only again over it.
        writable = ("generated", "project", "app", "tmp")
        read_only = ("game", CONFIG_DIR)
        components = engine.PRIVATE_COMPONENTS + ("generated", "project", CONFIG_DIR)
        required = ("game", "logs", "generated", "project", CONFIG_DIR)
        decision = ("this tool does not declare PB-2; the orchestrator, then the owner, "
                    "decide. A success does not prove the identity of the code.")
        file = os.path.realpath(__file__)

        def probe_checks(self):
            """The checks of B1, with game/ and project/config/ write-denied, generated/
            and project/ writable, and a private /dev/shm for the guest memory."""
            return super().probe_checks() + ("shm-private",)

        def manifest(self, ctx):
            return os.path.join(ctx.private, MANIFEST)

        def config_root(self, ctx):
            return os.path.join(ctx.private, CONFIG_DIR)

        def g3_state(self, ctx, inputs):
            """Derogations G-3 (D-021) and G-4, checked at each prepare by the same function
            as stage-config (private_project.table_base_state): the kept original is a regular
            file, consumed by nothing, and config/default.toml, consumed, is exactly that
            original less its one top-level function_table_base line (G-3, state `removed`),
            or that line set to the value this project pins (G-4, state `set`)."""
            root = os.path.realpath(self.config_root(ctx))
            original = os.path.join(root, project.G3_ORIGINAL)
            staged = os.path.join(root, project.G3_FILE)
            findings, present, ok, state = [], False, False, None
            try:
                st = os.lstat(original)
                present = stat.S_ISREG(st.st_mode) and st.st_nlink == 1
            except OSError:
                pass
            if not present:
                findings.append(("g3-original-missing", project.G3_ORIGINAL))
            else:
                try:
                    with open(original, "rb") as f:
                        kept = f.read()
                    with open(staged, "rb") as f:
                        copy = f.read()
                    state, problems = project.table_base_state(kept, copy)
                except OSError as exc:
                    state, problems = None, [f"{project.G3_FILE}: {exc.strerror}"]
                consumed = (inputs or {}).get("configs", [])
                if consumed and staged not in consumed:  # none: test-config-absent says it
                    problems.append(f"{project.G3_FILE} is not consumed")
                ok = not problems
                findings += [("g3-derogation-invalid", text) for text in problems]
            folder = os.path.dirname(original)
            if any(inside(path, folder) for path in (inputs or {}).get("configs", [])):
                findings.append(("g3-original-consumed", "an include"))
            return {"g3_original_present": present, "g3_derogation_ok": ok,
                    "table_base_state": state or "unknown"}, findings

        def autofix_state(self, ctx, inputs):
            """The autofix overlays (D-025): in each binary table of the manifest, an include
            of config/autofix/ is that binary's overlay (private_project.autofix_include),
            named last; each overlay codegen consumes holds only [functions] entries of name,
            size, end and parent (private_project.autofix_check). Only counts reach the
            summary."""
            facts = {"autofix_files": 0, "autofix_entries": 0}
            findings = []
            prefix = f"{project.CONFIG_DIR}/{project.AUTOFIX_DIR}/"
            try:
                with open(self.manifest(ctx), "rb") as f:
                    table = tomllib.loads(f.read(project.MAX_FILE_READ).decode("utf-8"))
            except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
                return facts, findings  # the project step reports the manifest
            for _, binary in project.binaries(table):
                values = binary.get("includes", [])
                if not isinstance(values, list):
                    continue
                xex = os.path.basename(str(binary.get("file_path", "")))
                for index, value in enumerate(values):
                    if isinstance(value, str) and posixpath.normpath(value).startswith(prefix):
                        if value != project.autofix_include(xex) or index != len(values) - 1:
                            findings.append(("autofix-invalid", "an overlay not named last, "
                                                                "or for another binary"))
            folder = os.path.join(os.path.realpath(self.config_root(ctx)), project.AUTOFIX_DIR)
            for path in (inputs or {}).get("configs", []):
                if not inside(path, folder):
                    continue
                facts["autofix_files"] += 1
                try:
                    with open(path, "rb") as f:
                        data = f.read(project.MAX_FILE_READ + 1)
                except OSError as exc:
                    findings.append(("autofix-invalid", f"an overlay is not readable "
                                                        f"({exc.strerror})"))
                    continue
                problems, entries = project.autofix_check(data)
                facts["autofix_entries"] += entries
                findings += [("autofix-invalid", problem) for problem in problems]
            return facts, findings

        def m1_state(self, ctx, inputs):
            """Derogation M-1 (D-022), checked at each prepare against its proof by the same
            function as the M-1 tool and `stage-config --check` (private_project.m1_verify,
            PR #38, review 7258486404): the journal of the application, the run, module and
            include of the mandate, the file the private manifest names there, its kept
            original, and the address of the complete Failed line of that run. That the
            original is the file of project A at the pinned commit is checked by the tool
            and by `stage-config --check`, which read the clone; prepare checks it is the
            one the journal names. Under the common lock, shared: while the M-1 tool runs,
            prepare refuses. The details are fixed texts: no path, address or value."""
            facts = {"m1_removals": 0, "m1_state": "not known", "m1_derogation_ok": False}
            try:
                root_fd = os.open(os.path.realpath(ctx.private), os.O_RDONLY | os.O_DIRECTORY
                                  | os.O_NOFOLLOW | os.O_CLOEXEC)
            except OSError:
                return facts, [("m1-derogation-invalid", "the private folder is not readable")]
            lock_fd = None
            try:
                try:
                    lock_fd = project.open_below(root_fd, CONFIG_DIR.split(os.sep),
                                                 create=False)
                except OSError:
                    return facts, [("m1-derogation-invalid", "config/ is not readable")]
                if not project.m1_lock(lock_fd, exclusive=False):
                    return dict(facts, m1_state="busy"), [("m1-busy", "the M-1 tool runs")]
                verify = project.m1_verify(root_fd)
            finally:
                if lock_fd is not None:
                    os.close(lock_fd)
                os.close(root_fd)
            state = verify["state"]
            findings = []
            if state == "interrupted":
                findings.append(("m1-interrupted", "restore first (docs/J2_B2_M1.md)"))
            elif any("more than one application" in p for p in verify["problems"]):
                findings.append(("m1-more-than-one", "a new arbitration is needed"))
            elif state == "invalid":
                findings.append(("m1-derogation-invalid", f"{len(verify['problems'])} "
                                                          "problems"))
            return {"m1_removals": verify["removals"], "m1_state": state,
                    "m1_derogation_ok": state in ("not applied", "applied", "restored")
                    and not verify["problems"]}, findings

        def resources(self, ctx):
            """Option T-a: the memory and the free disk of the private folder, in MiB,
            before the step. The sandbox's /dev/shm, where the guest memory goes, is a
            tmpfs of the default size, half the memory (measured, §11.3). Only numbers;
            no need is claimed."""
            facts = {}
            try:
                with open(ctx.args.meminfo, encoding="ascii") as f:
                    info = {line.split(":")[0]: int(line.split()[1]) for line in f
                            if line.split()[1:2] and line.split()[1].isdigit()}
                facts.update(memory_total_mib=info.get("MemTotal", 0) // 1024,
                             memory_available_mib=info.get("MemAvailable", 0) // 1024,
                             swap_total_mib=info.get("SwapTotal", 0) // 1024,
                             shm_default_limit_mib=info.get("MemTotal", 0) // 2048)
            except (OSError, ValueError, IndexError):
                pass
            try:
                st = os.statvfs(ctx.private)
                facts["disk_free_mib"] = st.f_bavail * st.f_frsize // MIB
            except OSError:
                pass
            return facts

        # --- inventories ----------------------------------------------------------------

        def game_figures(self, ctx, content=False):
            """The tree of game/ against the reference of PB-1: counts, no anomaly, module
            hashes. With `content`, also the inventory of every entry."""
            reference = ctx.reference
            survey = engine.survey_tree(ctx.game, list(reference["modules"]),
                                        listing=content, content=content)
            modules_match = all(
                survey["modules"].get(name, {}).get("sha256") == sha
                for name, sha in reference["modules"].items())
            facts = {"game_files": survey["files"], "game_directories": survey["directories"],
                     "game_anomalies": len(survey["anomalies"]),
                     "game_modules_match": modules_match}
            met = (survey["files"] == reference["files"] and
                   survey["directories"] == reference["directories"] and
                   not survey["anomalies"] and modules_match)
            return survey, facts, met

        def project_entries_ok(self, ctx):
            """project/ holds the manifest, a regular file, and config/, nothing else."""
            folder = os.path.join(ctx.private, "project")
            try:
                names = set(os.listdir(folder))
                st = os.lstat(self.manifest(ctx))
            except OSError:
                return False
            return (names == {os.path.basename(MANIFEST), "config"} and
                    stat.S_ISREG(st.st_mode) and st.st_nlink == 1)

        def config_state(self, ctx):
            """The inventory of project/config/ and the configuration inputs: (inputs,
            inventory, findings)."""
            tree = inventory(engine, self.config_root(ctx))
            findings = [("tree-unreadable", f"{CONFIG_DIR}/: {kind}")
                        for kind, _ in tree["unreadable"]]
            findings += [("config-outside", f"{CONFIG_DIR}/: {kind}")
                         for kind, _ in tree["others"]]
            try:
                inputs, found = config_inputs(self.manifest(ctx), self.config_root(ctx))
            except (OSError, tomllib.TOMLDecodeError) as exc:
                inputs, found = None, [("manifest-invalid", type(exc).__name__)]
            return inputs, tree, findings + found

        # --- prepare --------------------------------------------------------------------

        def prepare_inputs(self, ctx, steps):
            findings, facts = [], {}
            for rel in self.components:
                engine.check_component(ctx, rel, findings, required=rel in self.required)
            steps.add("folders", "ok", facts=facts, findings=findings)

            survey, facts, met = self.game_figures(ctx)
            findings = [] if met else [("game-tree-differs", "game/ is not the PB-1 tree")]
            for xex in ctx.reference["modules"]:
                stem = os.path.splitext(xex)[0]
                if os.path.lexists(os.path.join(ctx.game, stem + ".xexp")):
                    findings.append(("xexp-present", f"{stem}.xexp next to {xex}"))
            steps.add("game-tree", "ok", facts=facts, findings=findings)

            findings, facts = [], {}
            manifest = self.manifest(ctx)
            found, resolved = project.check_manifest(manifest, ctx.private)
            findings += [("manifest-invalid", text) for text in found]
            outputs = [path for label, path in resolved.items()
                       if label.endswith(".out_directory_path")]
            facts["manifest_findings"] = len(found)
            facts["output_folders"] = len(outputs)
            empty = True
            for out in outputs:
                try:
                    if os.path.islink(out) or not os.path.isdir(out) or os.listdir(out):
                        empty = False
                except OSError:
                    empty = False
            if not empty or not outputs:
                findings.append(("generated-not-empty", "an output folder is missing, not a "
                                                        "folder, or not empty"))
            facts["output_folders_empty"] = empty and bool(outputs)
            facts["project_entries_ok"] = self.project_entries_ok(ctx)
            if not facts["project_entries_ok"]:
                findings.append(("project-unexpected-entry", "project/"))
            if os.path.lexists(os.path.join(ctx.private, "app", "rexglue.toml")):
                findings.append(("app-config-present", "app/rexglue.toml"))
            steps.add("project", "ok", facts=facts, findings=findings)
            # The binaries in manifest order (entry first, as ReXGlue writes them), their
            # modules and output folders, relative to the private folder.
            self._binaries = []
            for label in [label for label in resolved if label.endswith(".file_path")]:
                head = label[:-len(".file_path")]
                out = resolved.get(f"{head}.out_directory_path")
                if out:
                    self._binaries.append({
                        "label": head, "entry": head == "[entrypoint]",
                        "module": os.path.relpath(resolved[label], ctx.private),
                        "out": os.path.relpath(out, ctx.private)})

        def prepare_last(self, ctx, steps):
            """The test input of project A: the configuration inputs codegen will consume,
            and the inventory of project/config/. Only counts reach the summary; the
            addresses, paths and hashes stay local."""
            facts = {"config_files": 0, "binary_config_files": 0, "shared_config_files": 0,
                     "config_tree_files": 0, "config_unused_files": 0, "include_depth": 0,
                     "hook_files": 0, "template_dirs": 0, "function_entries": 0,
                     "crt_entries": 0, "table_base_settings": 0,
                     "timeout_seconds": ctx.args.timeout}
            inputs, tree, findings = self.config_state(ctx)
            files = [e[0] for e in tree["entries"] if e[1] == "file"]
            facts["config_tree_files"] = len(files)
            if inputs:
                root = os.path.realpath(self.config_root(ctx))
                used = {os.path.relpath(p, root) for p in inputs["configs"] +
                        inputs["hook_files"]}
                for folder in inputs["template_dirs"]:
                    used.update(f for f in files
                                if inside(os.path.join(root, f), folder))
                facts.update(config_files=len(inputs["configs"]),
                             binary_config_files=len(inputs["binary_configs"]),
                             shared_config_files=len(inputs["shared_configs"]),
                             config_unused_files=len(set(files) - used),
                             include_depth=inputs["depth"],
                             hook_files=len(inputs["hook_files"]),
                             template_dirs=len(inputs["template_dirs"]),
                             function_entries=inputs["functions"],
                             crt_entries=inputs["crt"],
                             table_base_settings=inputs["table_base"])
            if not facts["config_files"]:
                findings.append(("test-config-absent", "no configuration file consumed"))
            g3_facts, g3_findings = self.g3_state(ctx, inputs)
            allowed = 1 if g3_facts["table_base_state"] == "set" else 0
            if facts["table_base_settings"] != allowed:
                findings.append(("table-base-conflict", f"{facts['table_base_settings']} "
                                                        f"consumed tables, {allowed} allowed"))
            if not 0 < ctx.args.timeout <= MAX_TIMEOUT:
                findings.append(("timeout-above-t-a", f"{ctx.args.timeout} s"))
            facts.update(g3_facts)
            findings += g3_findings
            m1_facts, m1_findings = self.m1_state(ctx, inputs)
            facts.update(m1_facts)
            findings += m1_findings
            autofix_facts, autofix_findings = self.autofix_state(ctx, inputs)
            facts.update(autofix_facts)
            findings += autofix_findings
            steps.add("test-config", "ok", facts=facts, findings=findings)
            steps.add("resources", "ok", facts=self.resources(ctx),
                      notes=["recorded before the step; the needs of a real generation "
                             "are unknown (docs/J2_B2_COMPATIBILITY.md §11.3)"])
            try:
                manifest_sha = file_sha256(self.manifest(ctx))
            except OSError:
                manifest_sha = None
            private = os.path.realpath(ctx.private)
            return {"manifest_sha256": manifest_sha, "config_digest": tree["digest"],
                    "binary_configs": [os.path.relpath(p, private) for p in
                                       (inputs or {}).get("binary_configs", [])],
                    "binaries": getattr(self, "_binaries", []),
                    "outputs": [os.path.join(ctx.private, b["out"])
                                for b in getattr(self, "_binaries", [])]}

        # --- around the marker ----------------------------------------------------------

        def before_marker(self, ctx, steps, state, extract):
            """game/ before the step: the PB-1 figures again, and the inventory of every
            entry, its content hashed."""
            if not extract:
                return
            started = time.monotonic()
            survey, facts, met = self.game_figures(ctx, content=True)
            entries = survey["entries"]
            state["game_before"] = {
                "digest": hashlib.sha256(json.dumps(entries, separators=(",", ":"))
                                         .encode()).hexdigest(),
                "files": survey["files"]}
            with open(self.manifest(ctx), encoding="utf-8") as f:
                state["manifest_before"] = f.read()
            findings = [] if met else [("game-tree-differs", "before the step")]
            steps.add("game-before", "ok",
                      facts={"game_files": facts["game_files"],
                             "game_modules_match": facts["game_modules_match"],
                             "game_entries_hashed": sum(1 for e in entries
                                                        if e[1] == "file" and e[8])},
                      findings=findings, duration=time.monotonic() - started)

        def before_run(self, ctx, findings, state):
            """Right before codegen: the output folders are still empty, the manifest and
            the inventory of project/config/ are the ones checked by prepare."""
            for out in state.get("outputs", []):
                try:
                    if os.path.islink(out) or not os.path.isdir(out) or os.listdir(out):
                        findings.append(("generated-not-empty", "before the step"))
                        break
                except OSError:
                    findings.append(("generated-not-empty", "before the step"))
                    break
            try:
                if file_sha256(self.manifest(ctx)) != state.get("manifest_sha256"):
                    findings.append(("manifest-changed", "between prepare and the step"))
            except OSError:
                findings.append(("manifest-changed", "unreadable before the step"))
            tree = inventory(engine, self.config_root(ctx))
            if tree["unreadable"]:
                findings.append(("tree-unreadable", f"{CONFIG_DIR}/ before the step"))
            if tree["digest"] != state.get("config_digest"):
                findings.append(("config-changed", "between prepare and the step"))
            if not self.project_entries_ok(ctx):
                findings.append(("project-unexpected-entry", "before the step"))

        def run(self, ctx, steps, run_dir, env, state):
            """`rexglue codegen` in the sandbox, from the project folder, with its log in
            the run folder. Never --force: validation errors must stop it."""
            manifest = self.manifest(ctx)
            rexglue = os.path.join(ctx.sdk, "bin", "rexglue")
            command = [rexglue, "--log-level", LOG_LEVEL, "--log-file",
                       os.path.join(run_dir, "codegen.log"), RUN_STEP, manifest]
            started = time.monotonic()
            final, facts, findings = engine.supervise(
                ctx, run_dir, command, env, state, RUN_STEP, "codegen",
                chdir=os.path.dirname(manifest))
            state.update(phase="extracted", codegen_status=final)
            engine.write_state(run_dir, state)
            return steps.add(RUN_STEP, "ok", exit_code=final, facts=facts, findings=findings,
                             output="codegen.stdout, codegen.stderr, codegen.log",
                             duration=time.monotonic() - started)

        # --- after ----------------------------------------------------------------------

        def after_controls(self, ctx, steps, run_dir, state, results):
            seen = {}

            def game_after():
                survey, facts, met = self.game_figures(ctx, content=True)
                digest = hashlib.sha256(json.dumps(survey["entries"], separators=(",", ":"))
                                        .encode()).hexdigest()
                unreadable = [a for a in survey["anomalies"] if a[0] in UNREADABLE]
                unchanged = digest == state["game_before"]["digest"] and met
                results["game_unchanged"] = unchanged
                findings = [("tree-unreadable", "game/ after the step")] if unreadable else []
                if not unchanged:
                    findings.append(("game-changed", "after the step"))
                steps.add("game-after", "ok", facts={"game_unchanged": unchanged,
                                                     "game_modules_match":
                                                     facts["game_modules_match"],
                                                     "game_unreadable": len(unreadable)},
                          findings=findings)
                return True

            def config_after():
                tree = inventory(engine, self.config_root(ctx))
                unchanged = (tree["digest"] == state.get("config_digest") and
                             not tree["unreadable"])
                entries_ok = self.project_entries_ok(ctx)
                results["config_unchanged"] = unchanged and entries_ok
                findings = [("tree-unreadable", f"{CONFIG_DIR}/ after the step")] \
                    if tree["unreadable"] else []
                if tree["digest"] != state.get("config_digest"):
                    findings.append(("config-changed", "after the step"))
                if not entries_ok:
                    findings.append(("project-unexpected-entry", "after the step"))
                steps.add("config-after", "ok", facts={"config_unchanged": unchanged,
                                                       "project_entries_ok": entries_ok},
                          findings=findings)
                return True

            def manifest_after():
                with open(self.manifest(ctx), encoding="utf-8") as f:
                    after = f.read()
                before = state["manifest_before"]
                old, new = before.splitlines(), after.splitlines()
                changed = [i for i in range(max(len(old), len(new)))
                           if (old[i] if i < len(old) else None) !=
                           (new[i] if i < len(new) else None)]
                only_version = len(old) == len(new) and all(
                    new[i].strip().startswith("sdk_version") and
                    old[i].strip().startswith("sdk_version") for i in changed)
                results["manifest_ok"] = only_version
                steps.add("manifest-after", "ok",
                          facts={"manifest_rewritten": bool(changed),
                                 "only_sdk_version_changed": only_version},
                          findings=[] if only_version else [("manifest-changed",
                                                             "after the step")])
                return True

            def generated():
                root = os.path.join(ctx.private, "generated")
                tree = inventory(engine, root, content=False)
                outs = [b["out"][len("generated") + 1:] for b in state.get("binaries", [])]
                files, anomalies = {}, len(tree["others"])
                for path, kind, *_ in tree["entries"]:
                    if path == ".":
                        continue
                    owner = next((o for o in outs if inside(path, o)), None)
                    if kind == "dir":
                        if owner is None and not any(inside(o, path) for o in outs):
                            anomalies += 1
                        elif owner is not None and path != owner:
                            files.setdefault(owner, []).append(path[len(owner) + 1:] + "/")
                    elif owner is None:
                        anomalies += 1
                    else:
                        files.setdefault(owner, []).append(path[len(owner) + 1:])
                seen["files"] = files
                # An inventory that is incomplete, or holds an anomaly, proves no
                # completeness.
                seen["clean"] = not tree["unreadable"] and not anomalies
                count = sum(len(v) for v in files.values())
                results["generated"] = {"files": count}
                findings = [("tree-unreadable", "generated/")] if tree["unreadable"] else []
                if anomalies:
                    findings.append(("generated-anomaly", f"{anomalies} entries"))
                steps.add("generated", "ok",
                          facts={"generated_files": count, "generated_anomalies": anomalies,
                                 "generated_unreadable": len(tree["unreadable"])},
                          findings=findings)
                return True

            cache = {}

            def run_outputs():
                """The outputs of codegen in the run folder, read once, through RunFolder:
                the diagnosis of stderr and the log (codegen_diagnosis), with the expected
                display names of the binaries, the file names of their modules, and the
                exit status; and the very bytes read, for the log summary and C2.1."""
                if "facts" not in cache:
                    binaries = state.get("binaries")
                    binaries = binaries if isinstance(binaries, list) else []
                    modules = [b.get("module") for b in binaries if isinstance(b, dict)]
                    names = ([os.path.basename(m) for m in modules]
                             if modules and all(isinstance(m, str) and m for m in modules)
                             and len(modules) == len(binaries) else None)
                    raw = {}
                    try:
                        with engine.RunFolder(run_dir) as folder:
                            facts = codegen_diagnosis(
                                folder, len(binaries) or None, compare.CODEGEN_SUMMARY,
                                expected_names=names,
                                exit_code=state.get("codegen_status"), raw=raw)
                    except OSError:
                        # Not readable: nothing is known, and C2.1 is not measured.
                        facts = {"reason": "none", "failure_stage": "unknown",
                                 "failure_line": "no readable stderr",
                                 "modules_validated": None, "stderr_sequence": "not known"}
                        raw = {}
                    cache.update(facts=facts, raw=raw)
                return cache["facts"], cache["raw"]

            def outputs():
                """The completeness of the generation, apart from C2.1: generated/ was
                read whole, with no anomaly; what each codegen.stamp lists must be there,
                of every expected kind, and nothing else; the entry folder holds codegen.d,
                codegen.build.stamp (one fingerprint per module, in order) and, with
                modules, the module registry; the log summary counts what the stamps
                list."""
                status = state.get("codegen_status")
                binaries = state.get("binaries", [])
                files = seen.get("files", {})
                facts = {"modules_expected": len(binaries), "modules_with_valid_stamp": 0,
                         "listed_outputs": 0, "missing_outputs": 0,
                         "modules_with_every_kind": 0, "unlisted_files": 0,
                         "entry_files_ok": False, "log_summary_matches": False}
                fingerprints = []
                for binary in binaries:
                    owner = binary["out"][len("generated") + 1:]
                    present = set(files.get(owner, []))
                    stamp = read_stamp(os.path.join(ctx.private, binary["out"], STAMP))
                    allowed = {STAMP}
                    if binary["entry"]:
                        allowed |= {DEPFILE, BUILD_STAMP}
                        if len(binaries) > 1:
                            allowed |= set(REGISTRY_FILES)
                    if stamp:
                        facts["modules_with_valid_stamp"] += 1
                        fingerprints.append(stamp["fingerprint"])
                        listed = stamp["outputs"]
                        facts["listed_outputs"] += len(listed)
                        facts["missing_outputs"] += sum(1 for n in listed if n not in present)
                        kinds = (all(any(n.endswith(s) for n in listed)
                                     for s in REQUIRED_OUTPUTS) and
                                 all(n in listed for n in REQUIRED_NAMES) and
                                 all(any(p.search(n) for n in listed)
                                     for p in NUMBERED_OUTPUTS))
                        facts["modules_with_every_kind"] += kinds
                        allowed |= set(listed)
                    facts["unlisted_files"] += len(present - allowed)
                entry = next((b for b in binaries if b["entry"]), None)
                if entry and len(fingerprints) == len(binaries):
                    folder = os.path.join(ctx.private, entry["out"])
                    try:
                        with open(os.path.join(folder, BUILD_STAMP), encoding="utf-8") as f:
                            build = f.read()
                        registry = all(os.path.isfile(os.path.join(folder, n)) and
                                       not os.path.islink(os.path.join(folder, n))
                                       for n in (REGISTRY_FILES if len(binaries) > 1 else ()))
                        facts["entry_files_ok"] = (
                            build == "".join(fp + "\n" for fp in fingerprints) and
                            registry and os.path.isfile(os.path.join(folder, DEPFILE)))
                    except (OSError, UnicodeDecodeError):
                        pass
                _, raw = run_outputs()
                read_status, data, large = raw.get("codegen.log", ("absent", None, False))
                try:
                    counts = (compare.codegen_summary(data.decode("utf-8", "replace"))
                              if read_status == "ok" and data is not None and not large
                              else None)
                except compare.Refused:
                    counts = None
                if counts:
                    written, unchanged, deleted, up_to_date = counts
                    extra = len(REGISTRY_FILES) if len(binaries) > 1 else 0
                    facts["log_summary_matches"] = (
                        written + unchanged == facts["listed_outputs"] + extra and
                        unchanged == 0 and deleted == 0 and up_to_date == 0)
                complete = (bool(binaries) and seen.get("clean", False) and
                            facts["modules_with_valid_stamp"] == len(binaries) and
                            facts["missing_outputs"] == 0 and
                            facts["modules_with_every_kind"] == len(binaries) and
                            facts["entry_files_ok"] and facts["log_summary_matches"])
                facts["generation_complete"] = complete
                results["outputs"] = {"expected": len(binaries),
                                      "stamps": facts["modules_with_valid_stamp"],
                                      "complete": complete,
                                      "unlisted": facts["unlisted_files"]}
                findings = []
                if status == 0 and not complete:
                    findings.append(("generation-incomplete", "see the local report"))
                if facts["unlisted_files"]:
                    findings.append(("generated-unlisted", f"{facts['unlisted_files']} "
                                                           "files"))
                steps.add("outputs", "ok", facts=facts, findings=findings)
                return True

            def codegen_inputs():
                """What ReXGlue says it consumed (codegen.d): nothing outside the modules,
                the manifest and project/config/, and every configuration of the
                inventory reached from a binary table (shared ones are not listed by
                ReXGlue, project_recompiler.cpp:57-75)."""
                status = state.get("codegen_status")
                binaries = state.get("binaries", [])
                entry = next((b for b in binaries if b["entry"]), None)
                facts = {"depfile_found": False, "depfile_inputs": 0, "unexpected_inputs": 0,
                         "configs_not_in_depfile": 0}
                findings = []
                parsed = read_depfile(os.path.join(ctx.private, entry["out"], DEPFILE)) \
                    if entry else None
                if parsed:
                    _, listed = parsed
                    listed = {os.path.realpath(p) for p in listed}
                    allowed = {os.path.realpath(self.manifest(ctx))} | {
                        os.path.realpath(os.path.join(ctx.private, b["module"]))
                        for b in binaries}
                    root = os.path.realpath(self.config_root(ctx))
                    unexpected = [p for p in listed if p not in allowed and
                                  not inside(p, root)]
                    missing = [c for c in state.get("binary_configs", [])
                               if os.path.realpath(os.path.join(ctx.private, c))
                               not in listed]
                    facts.update(depfile_found=True, depfile_inputs=len(listed),
                                 unexpected_inputs=len(unexpected),
                                 configs_not_in_depfile=len(missing))
                    if unexpected:
                        findings.append(("codegen-input-unexpected", f"{len(unexpected)}"))
                    if missing:
                        findings.append(("config-inventory-differs", f"{len(missing)}"))
                elif status == 0:
                    findings.append(("generation-incomplete", "codegen.d is missing or "
                                                              "unreadable"))
                steps.add("codegen-inputs", "ok", facts=facts, findings=findings)
                return True

            def codegen_reason():
                """S-1 (docs/J2_B2_C21_STDERR.md): the reason of the run, read on stderr by
                the classifier of diagnose, through RunFolder (regular files only, bounded,
                never waited for). Fixed identifiers only, never the text. With it, the
                consistency of stderr with the sequence of the SDK (measure_sequence)."""
                facts, _ = run_outputs()
                results["codegen"] = {
                    "reason": facts["reason"], "stage": facts["failure_stage"],
                    "failure_line": facts["failure_line"],
                    "validated": facts["modules_validated"],
                    "sequence": facts["stderr_sequence"],
                    "expected": len(state.get("binaries") or []) or None,
                    "summary": (facts.get("_validation_summary")
                                if facts["failure_line"] == "one, complete" else None)}
                findings = []
                if facts["stderr_sequence"] == "inconsistent":
                    findings.append(("codegen-stderr-inconsistent", "see the local report"))
                steps.add("codegen-reason", "ok",
                          facts={"codegen_reason": facts["reason"],
                                 "codegen_stage": facts["failure_stage"],
                                 "failure_line": facts["failure_line"],
                                 "stderr_sequence": facts["stderr_sequence"]},
                          findings=findings)
                return True

            def c21():
                """C2.1 (docs/J2_B2_COMPATIBILITY.md §6.1). S-2: it is measured only when
                the validation of every module is known from a complete stderr whose
                sequence is that of the SDK; counts without that measure are never shown as
                zeros. S-3: the counts of the `Validation failed` summary of stderr stand
                for the one the log lacks. The log is the one read for the diagnosis, by
                RunFolder, bounded: the very bytes the measure and S-3 use (R02)."""
                status = state.get("codegen_status")
                outcome = results.get("codegen") or {}
                _, raw = run_outputs()
                read_status, data, large = raw.get("codegen.log", ("absent", None, False))
                # D-024: the six messages of the code builder, counted by family.
                builder = {}
                try:
                    if read_status != "ok" or data is None:
                        raise compare.Refused(f"codegen.log: {read_status}")
                    if large:
                        raise compare.Refused("codegen.log: larger than the scan")
                    parsed = ("parsed",) + compare.parse_log(
                        "codegen.log", completed=status == 0,
                        stderr_summary=outcome.get("summary"), data=data,
                        builder=builder) + (builder,)
                except compare.Refused as exc:
                    # The log is not valid; the messages of the builder read before the
                    # refusal stay, as a minimum (PR #41, review 7281022608, R03).
                    parsed = ("refused", str(exc), builder)
                facts, findings, view = c21_decision(
                    "under D-024", status, outcome.get("expected"), outcome.get("validated"),
                    outcome.get("sequence"), parsed)
                results["c21"] = view
                if view is None:
                    results["c21_builder_seen"] = {f: n for f, n in builder.items() if n}
                steps.add("c21", "finding" if view is None else "ok", facts=facts,
                          findings=findings)
                return True

            controls = []
            if state.get("command") == "run" and state.get("game_before"):
                controls += [("game-after", game_after), ("config-after", config_after),
                             ("manifest-after", manifest_after)]
                if state.get("phase_reached_extraction"):
                    controls += [("generated", generated), ("outputs", outputs),
                                 ("codegen-inputs", codegen_inputs),
                                 ("codegen-reason", codegen_reason), ("c21", c21)]
            return controls

        def result(self, results):
            return results or None

        def diagnose_lines(self, ctx, folder, state, steps):
            """Where a codegen run stopped, read only: see codegen_diagnosis."""
            if not folder.name.startswith("b2-run-"):
                return ["codegen outputs: none in a rehearsal folder"]
            binaries = state.get("binaries")
            expected = len(binaries) if isinstance(binaries, list) and binaries else None
            facts = codegen_diagnosis(folder, expected, compare.CODEGEN_SUMMARY)
            lines = diagnosis_lines(facts, (steps.get(RUN_STEP) or {}).get("exit_code"))
            lines += self.correlation_lines(ctx, folder, state, facts)
            # Issue #32, comment 7261851098: the findings of postflight and the refusal of
            # the log, read only.
            lines += (postflight_lines(ctx, folder, state, steps)
                      + log_refusal_lines(folder, state, steps, compare, facts))
            # D-024 (comment 7278605328): C2.1 measured now, with the expected names and the
            # exit status, as c21 measured it.
            listed = binaries if isinstance(binaries, list) else []
            modules = [b.get("module") for b in listed if isinstance(b, dict)]
            names = ([os.path.basename(m) for m in modules]
                     if modules and all(isinstance(m, str) and m for m in modules)
                     and len(modules) == len(listed) else None)
            raw, meta = {}, {}
            now = codegen_diagnosis(folder, expected, compare.CODEGEN_SUMMARY,
                                    expected_names=names,
                                    exit_code=state.get("codegen_status"), raw=raw, meta=meta)
            lines += measure_now_lines(folder, state, compare, engine, now, raw, meta)
            # Comment 7278576962: the E and W lines by family, and the distinct targets and
            # sites of the builder, read only.
            return lines + log_families_lines(compare, raw.get("codegen.log",
                                                                ("absent", None, False)))

        def correlation_lines(self, ctx, folder, state, facts):
            if facts["reason"] not in LOCATED_REASONS:
                return [f"config correlation: not applicable to the reason {facts['reason']}"]
            try:
                tree = engine.ReadOnlyTree(os.path.join(ctx.private, "project"))
            except OSError:
                return ["config correlation: not established, the project folder is not "
                        "readable"]
            manifest, read = os.path.basename(MANIFEST), []
            with tree:
                # The same tree is surveyed before and after the reads, and every file read
                # is checked against that survey (inputs_since_run).
                before = config_identity(engine, tree)
                located = consumed_layers(tree, manifest, read)
                after = config_identity(engine, tree)
            if located[0] is None:
                since = f"not known: the manifest is {located[2]}"
            else:
                since = inputs_since_run(state, before, after, read, manifest)
            return locate_lines(facts, located, since)

        def summary_lines(self, ctx, figures):
            results = figures
            if not results:
                return []
            source = ("PB-1 tree, J0 reference" if ctx.reference is engine.J0_REFERENCE
                      else "--reference test file")
            lines = [f"B2 figures (game/ against the {source}; C2.1, docs/ROADMAP.md §4):"]

            def mark(ok):
                return "match" if ok else "DIFFERS"

            if "game_unchanged" in results:
                lines.append("  game/ unchanged (content, metadata and identity of every "
                             f"entry; PB-1 figures): {mark(results['game_unchanged'])}")
            if "config_unchanged" in results:
                lines.append("  configuration inputs unchanged (project/config/, project/): "
                             f"{mark(results['config_unchanged'])}")
            if "manifest_ok" in results:
                lines.append("  manifest changed only by its sdk_version line: "
                             f"{mark(results['manifest_ok'])}")
            reason = results.get("codegen")
            if reason:
                lines.append(f"  codegen reason (stderr): {reason['reason']}, stage "
                             f"{reason['stage']}, Failed line {reason['failure_line']}")
            c21 = results.get("c21")
            if c21 is None and "c21" in results:
                lines.append("  C2.1: the log was refused, not measured")
                seen = results.get("c21_builder_seen") or {}
                if seen:
                    lines.append(f"  messages of the code builder read before the refusal "
                                 f"(D-024): at least {sum(seen.values())}: DIFFERS")
                    lines.append("    by family, at least: " + ", ".join(
                        f"{family} ({level}) {seen[family]}"
                        for family, level, _ in compare.BUILDER_FORMATS if family in seen))
            elif c21:
                status = c21["status"] if engine._int(c21["status"]) else "none"
                lines.append(f"  codegen exit status: expected 0, found {status}: "
                             f"{mark(c21['status'] == 0)}")
                expected = c21["expected"] if engine._int(c21["expected"]) else "?"
                lines.append(f"  validation measured (D-023, every module known from a "
                             f"complete stderr): "
                             f"{'yes' if c21['validation_measured'] else 'no'}, "
                             f"{c21['modules']} of {expected} modules")
                for label, key in (("unresolved calls", "unresolved"),
                                   ("millicode errors", "millicode"),
                                   ("configuration errors", "config_errors")):
                    if c21["validation_measured"]:
                        lines.append(f"  {label}: expected 0, found {c21[key]}: "
                                     f"{mark(c21[key] == 0)}")
                    elif c21[key]:
                        lines.append(f"  {label}: expected 0, found at least {c21[key]} "
                                     f"in {c21['modules']} of {expected} modules: DIFFERS")
                    else:
                        lines.append(f"  {label}: not measured"
                                     + (f" (0 in {c21['modules']} of {expected} modules)"
                                        if c21["modules"] else ""))
                if c21["validation_measured"]:
                    lines.append(f"  diagnostics on configured entries: {c21['diagnostics']}"
                                 " (not errors; levels by address_compare)")
                else:
                    lines.append("  diagnostics on configured entries: not measured")
                lines += builder_summary_lines(c21, compare)
                lines.append("  C2.1 measured (the validation, D-023, and every message of the "
                             f"code builder, D-024): {'yes' if c21['measured'] else 'no'}")
                lines.append(f"  C2.1 met: {'yes' if c21['met'] else 'no'}")
            out = results.get("outputs")
            if out:
                lines.append(f"  output folders with a valid codegen.stamp: expected "
                             f"{out['expected']}, found {out['stamps']}: "
                             f"{mark(out['stamps'] == out['expected'])}")
                lines.append(f"  files listed by no codegen.stamp: expected 0, found "
                             f"{out['unlisted']}: {mark(out['unlisted'] == 0)}")
                lines.append("  generation complete (every listed output, every kind, the "
                             f"entry files, the log summary): "
                             f"{'yes' if out['complete'] else 'no'}")
            if out is not None or "c21" in results:
                done = bool(c21 and c21["met"] and out and out["complete"] and
                            not out["unlisted"])
                lines.append("  B2 result for PB-2 (C2.1 met and generation complete): "
                             f"{'yes' if done else 'no'}")
            return lines

    return B2Profile()


def main(argv):
    if argv[:1] in (["_probe"], ["_crash"]):
        raise SystemExit("error: the probes run in the engine, not here")
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--engine", default=os.path.join(HERE, "b1_extract.py"))
    pre.add_argument("--address-compare", default=os.path.join(HERE, "address_compare.py"))
    pre.add_argument("--private-project", default=os.path.join(HERE, "private_project.py"))
    known, rest = pre.parse_known_args(argv)
    engine = load_module(known.engine, "b1_extract")
    compare = load_module(known.address_compare, "address_compare")
    project = load_module(known.private_project, "private_project")
    profile = make_profile(engine, compare, project)

    def add_arguments(parser):
        parser.add_argument("--meminfo", default="/proc/meminfo",
                            help="memory of the machine, recorded by prepare (T-a)")
    return engine.main(rest, profile=profile, add_arguments=add_arguments)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
