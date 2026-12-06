"""fifa2010wc: the autofix overlay of B2 (D-025), the method of project A's
tools/autofix_codegen.py for ReXGlue v0.11.0.

ReXGlue v0.11.0 writes a REXCPU_FATAL in place of a branch or call whose target is neither an
entry of a function nor a block of the caller, and logs one of six messages (D-024,
tools/address_compare.py BUILDER_FORMATS). Project A, on an older ReXGlue, seeded a function
start at each such target and ran codegen again until it passed. This tool does the same,
in an overlay of the private test configuration:

  seed --run <B2 run folder>   read logs/<run>/codegen.log; give each target to the module
                               whose code range (generated/<out>/*_pch.h) holds it; add a start
                               seed { name = "sub_<address>" } for each target not configured
                               yet to config/autofix/<module>.toml; name that file last in the
                               module's includes of the private manifest
  seed --analysis <B2 run>     the same, from the analysis errors logs/<run>/codegen.log holds
                               (`UnresolvedCall`, a target in no function): a run that fails
                               that way writes nothing, and a start at each target gives it
                               one. A millicode error is refused, never seeded (M-1, D-023)
  seed --build-log <log>       the same, from the diagnostics of a host build (D-025, lot 2)
                               under logs/, in place of a run's log: a `use of undeclared label
                               'loc_<address>'` of clang names a target codegen branched to
                               without emitting its block, and logs no builder message for it
  bound --build-log <log>      for each `undeclared label` of a host build, add an exclusive
                               end = <that address> to the function whose body holds the
                               branch, in config/autofix/<module>.toml, so codegen stops that
                               function before the target and resolves the branch as a call.
                               ReXGlue refuses end with size (src/codegen/config.cpp). The
                               function is the last DEFINE_REX_FUNC above the line of the
                               diagnostic in the generated file: this tool reads that file to
                               find it, and only its address leaves the tool
  pin --address <0x…>          add a start seed at one address, named rather than read from a
                               log, to try a boundary. Repeatable; `forget` undoes it.
                               --end <0x…> gives the entry that exclusive end, for a
                               parent declared over its chunks (D-029, G-6).
                               --parent <0x…> marks them as a discontinuous chunk of that
                               function, which is how ReXGlue names a second entry into one
                               body. --share-registers marks those entries so that the caller syncs
                               its localized registers across the call (ReXGlue keeps CR, CTR
                               and XER in locals): a function carved out of the middle of
                               another one does not see them otherwise, and a wait loop split
                               that way never ends
  forget --address <0x…>       remove one entry of an overlay, by its address, when a seed
                               proves to split a function of the game: the generated code
                               then loops between the halves instead of running the loop the
                               function holds. Repeatable; counted, as every addition is
  normalize                    lower every end of the overlay that spans a configured start,
                               without adding anything: two explicit boundaries that overlap
                               make ReXGlue refuse the manifest (`config Overlapping
                               boundaries`). seed and bound apply it before they write
  status                       the entries of each overlay, and whether the manifest names it
  drop                         remove the overlay includes from the manifest; the files stay

The files of project A are never changed (G-3 and M-1 stay as they are); stage-config --check
and B2's prepare accept the overlay only in that form (private_project.autofix_check). The
manifest is changed under the common lock of M-1. The output holds counts and fixed words: no
address, name or path of the private folder.

Usage: b2_autofix.py --private <WC2010_PRIVATE_DIR> seed (--run <run> |
       --analysis <run> | --build-log <folder>/<file>) [--dry-run]
       b2_autofix.py --private <WC2010_PRIVATE_DIR> bound --build-log <folder>/<file>
       [--dry-run]
"""

import argparse
import bisect
import importlib.util
import os
import re
import sys
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


compare = _load("address_compare")
project = _load("private_project")

ADDRESS = re.compile(r"0x([0-9A-F]{8})")
LABEL_FAMILY = "undeclared label"
LABEL_LINE = re.compile(
    r"^([^\s:]+\.cpp):(\d+):\d+: error: use of undeclared label 'loc_([0-9A-F]{8})'$")
# The function definition the code writer emits (src/codegen/function_graph.cpp:410,549).
DEFINE_REX_FUNC = re.compile(r"^DEFINE_REX_FUNC\(sub_([0-9A-F]{8})\)")
MAX_SOURCE = 16 << 20
LABEL_NEAR = re.compile(r"undeclared label")
ANALYSIS_LINE = re.compile(r"^ {2}0x([0-9A-F]{8}) from 0x([0-9A-F]{8}): (.+)$")
ANALYSIS_NEAR = re.compile(r"in no function|no CallEdge|millicode run")
BUILD_LOG = re.compile(r"[\w.-]+/[\w.-]+\.log")
PCH_DEFINE = re.compile(r"^#define REX_(CODE_BASE|CODE_SIZE) (0x[0-9A-Fa-f]+)ull$", re.M)
INCLUDES_LINE = re.compile(r"^(\s*)includes\s*=\s*(\[.*\])\s*$")
MAX_LOG = 256 << 20
MAX_DEPTH = 32


class Refused(Exception):
    pass


def builder_targets(data):
    """({family: [target, ...]}, skipped) of the six messages of the code builder in a
    codegen.log, each line read strictly (compare.builder_line). A line in another form, or
    near them in no pinned form, is counted in `skipped`, not read (D-025: the checks of B2
    are diagnostics)."""
    found = {family: [] for family in compare.BUILDER_FAMILIES}
    skipped = 0
    for line in data.decode("utf-8", "replace").splitlines():
        try:
            family = compare.builder_line(line)
        except compare.Refused:
            skipped += 1
            continue
        if family is None:
            skipped += bool(compare.BUILDER_NEAR.search(line))
            continue
        text = compare.LOG_FILE_LINE.match(line).group(3)
        found[family].append(int(ADDRESS.search(text).group(1), 16))
    return found, skipped


def analysis_targets(data):
    """({family: [target, ...]}, skipped) of the analysis errors of a codegen.log, each line
    read strictly: the line of the log file sink at the error level of the codegen category,
    the header of AnalysisErrorLog::PrintReport (`  0xTARGET from 0xSITE: `), one of the
    patterns of address_compare (ERRORS) on the rest, and the same two addresses in both. A
    millicode error is refused: its entries belong to M-1 (D-023), not to a start seed."""
    found = {kind: [] for kind, _ in compare.ERRORS}
    skipped = 0
    for line in data.decode("utf-8", "replace").splitlines():
        prefix = compare.LOG_FILE_LINE.match(line)
        header = ANALYSIS_LINE.match(prefix.group(3)) if prefix else None
        if not header or prefix.group(1) != "E" or prefix.group(2) != "codegen":
            skipped += bool(ANALYSIS_NEAR.search(line))
            continue
        target, site, rest = int(header.group(1), 16), int(header.group(2), 16), header.group(3)
        for kind, pattern in compare.ERRORS:
            match = pattern.fullmatch(rest)
            if match and (int(match.group(1), 16), int(match.group(2), 16)) == (target, site):
                if kind == "millicode":
                    raise Refused("an analysis error is a millicode error: M-1 territory")
                found[kind].append(target)
                break
        else:
            skipped += 1
    return found, skipped


def label_targets(data):
    """({LABEL_FAMILY: [target, ...]}, skipped) of the `use of undeclared label` diagnostics of
    a host build log, each line read strictly (LABEL_LINE). A line in another form, or near them
    in no pinned form, is counted in `skipped`, not read, as for the builder messages."""
    sites, skipped = label_sites(data)
    return {LABEL_FAMILY: [target for target, _, _ in sites]}, skipped


def label_sites(data):
    """([(target, file, line), ...], skipped) of the same diagnostics, with where each one is:
    the file clang names and the line in it."""
    sites, skipped = [], 0
    for line in data.decode("utf-8", "replace").splitlines():
        match = LABEL_LINE.match(line)
        if match:
            sites.append((int(match.group(3), 16), match.group(1), int(match.group(2))))
        else:
            skipped += bool(LABEL_NEAR.search(line))
    return sites, skipped


def below_private(private, path):
    """The parts of `path` under the private folder, refusing anything else."""
    root = project.canonical(private)
    full = os.path.normpath(path)
    if not full.startswith(root.rstrip(os.sep) + os.sep):
        raise Refused("a diagnostic names a file outside the private folder")
    parts = os.path.relpath(full, root).split(os.sep)
    if any(part in ("", os.curdir, os.pardir) for part in parts):
        raise Refused("a diagnostic names a file by a path that leaves the private folder")
    return parts


def site_function(private, path, line):
    """(kind, address) of the generated function whose body holds `line` of `path`: the last
    DEFINE_REX_FUNC above it. The generated code is read here and nowhere else; only this
    address leaves the tool (D-025). `kind` is "address" for a default name, "named" for a
    function a configuration names, whose address this tool cannot derive (millicode entries
    among them, M-1 territory), and "none" when no definition stands above the line."""
    data = read_private(private, *below_private(private, path), limit=MAX_SOURCE)
    found = ("none", None)
    for number, text in enumerate(data.decode("utf-8", "replace").splitlines(), 1):
        if number > line:
            break
        if text.startswith("DEFINE_REX_FUNC("):
            match = DEFINE_REX_FUNC.match(text)
            found = ("address", int(match.group(1), 16)) if match else ("named", None)
    return found


def read_private(private, *parts, limit=project.MAX_FILE_READ):
    root_fd = os.open(project.canonical(private), project.DIR_FLAGS)
    try:
        status, data = project.read_below(root_fd, list(parts), limit)
    finally:
        os.close(root_fd)
    if status != "ok":
        raise Refused(f"{'/'.join(parts[:2])}: {status}")
    return data


def manifest_binaries(private):
    """[(label, xex name, binary table)] of the private manifest, in its order."""
    data = read_private(private, project.PROJECT_DIR, project.MANIFEST_NAME)
    try:
        table = tomllib.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError):
        raise Refused("the private manifest is not TOML") from None
    return [(label, os.path.basename(str(b.get("file_path", ""))).lower(), b)
            for label, b in project.binaries(table)], data.decode("utf-8")


def code_range(private, binary):
    """(base, end) of the code of a binary, from the *_pch.h codegen wrote in its output folder."""
    out = os.path.normpath(os.path.join(private, project.PROJECT_DIR,
                                        str(binary.get("out_directory_path", ""))))
    try:
        names = [n for n in os.listdir(out) if n.endswith("_pch.h")]
    except OSError:
        raise Refused("an output folder is not readable") from None
    if len(names) != 1:
        raise Refused("an output folder does not hold one *_pch.h")
    with open(os.path.join(out, names[0]), encoding="utf-8") as f:
        values = dict(PCH_DEFINE.findall(f.read(1 << 20)))
    if set(values) != {"CODE_BASE", "CODE_SIZE"}:
        raise Refused("a *_pch.h has no code range")
    base = int(values["CODE_BASE"], 16)
    return base, base + int(values["CODE_SIZE"], 16)


def configured_entries(private, binary, skip=None):
    """{address: entry} of the [functions] entries of the configuration files a binary consumes,
    its includes followed transitively (relative to the including file), `skip` left out. The
    last file that names an address wins, as ReXGlue assigns them in that order
    (src/codegen/config.cpp, insert_or_assign)."""
    base = os.path.join(private, project.PROJECT_DIR)
    left_out = os.path.normpath(os.path.join(base, skip)) if skip else None
    seen, entries = set(), {}

    def visit(path, depth):
        if depth > MAX_DEPTH or path in seen or path == left_out:
            return
        seen.add(path)
        try:
            with open(path, "rb") as f:
                table = tomllib.loads(f.read(project.MAX_FILE_READ).decode("utf-8"))
        except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
            raise Refused("a configuration file is not readable TOML") from None
        for key, value in (table.get("functions") or {}).items():
            match = re.fullmatch(r"0[xX]([0-9A-Fa-f]{1,8})", key)
            if match:
                entries[int(match.group(1), 16)] = value if isinstance(value, dict) else {}
        for include in table.get("includes", []) or []:
            visit(os.path.normpath(os.path.join(os.path.dirname(path), include)), depth + 1)

    for include in binary.get("includes", []) or []:
        visit(os.path.normpath(os.path.join(base, include)), 1)
    return entries


def configured(private, binary):
    """The addresses of those entries."""
    return set(configured_entries(private, binary))


def overlay_entries(private, xex):
    path = os.path.join(private, project.PROJECT_DIR, project.autofix_include(xex))
    try:
        with open(path, "rb") as f:
            data = f.read(project.MAX_FILE_READ + 1)
    except FileNotFoundError:
        return path, {}
    problems, _ = project.autofix_check(data)
    if problems:
        raise Refused(problems[0])
    return path, dict(tomllib.loads(data.decode("utf-8")).get("functions", {}))


def render_overlay(entries):
    lines = ["# D-025: autofix overlay of the private test configuration, written by",
             "# tools/b2_autofix.py. Not a file of project A; remove its include to undo it.",
             "", "[functions]"]
    def written(value):
        if isinstance(value, bool):
            return "true" if value else "false"
        return f'"{value}"' if isinstance(value, str) else f"0x{value:X}"

    for key in sorted(entries):
        fields = ", ".join(f"{k} = {written(v)}" for k, v in sorted(entries[key].items()))
        lines.append(f"{key} = {{ {fields} }}")
    return "\n".join(lines) + "\n"


def write_atomic(path, text):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    temporary = os.path.join(os.path.dirname(path), f".{os.path.basename(path)}.autofix")
    with open(temporary, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temporary, path)


def set_overlay_includes(text, wanted):
    """The manifest text where the includes line of each binary table ends with its overlay
    include if `wanted[index]`, and lacks it otherwise. Each binary table holds one includes
    line, on one line (as stage-config writes it)."""
    lines = text.split("\n")
    index, current, seen = -1, None, []
    for number, line in enumerate(lines):
        head = line.strip()
        if head.startswith("["):
            current = None
            if head in ("[entrypoint]", "[[modules]]"):
                index += 1
                current = index
            continue
        match = INCLUDES_LINE.match(line)
        if current is None or not match:
            if current is not None and head.startswith("includes"):
                raise Refused("an includes of the manifest is not on one line")
            continue
        values = tomllib.loads("v = " + match.group(2))["v"]
        overlay, keep = wanted[current]
        values = [v for v in values if v != overlay] + ([overlay] if keep else [])
        lines[number] = match.group(1) + "includes = [" + ", ".join(
            '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"' for v in values) + "]"
        seen.append(current)
    if sorted(seen) != list(range(len(wanted))):
        raise Refused("a binary table of the manifest has no includes line, or two")
    return "\n".join(lines)


def with_lock(private, action):
    root_fd = os.open(project.canonical(private), project.DIR_FLAGS)
    lock_fd = None
    try:
        lock_fd = project.open_below(root_fd, [project.PROJECT_DIR, project.CONFIG_DIR],
                                     create=False)
        if not project.m1_lock(lock_fd, exclusive=True):
            raise Refused("the M-1 tool or a prepare of B2 holds the lock")
        return action()
    finally:
        if lock_fd is not None:
            os.close(lock_fd)
        os.close(root_fd)


def run_log(private, run):
    """The bytes of logs/<run>/codegen.log, the run named as a B2 run folder."""
    if not re.fullmatch(r"b2-run-\d{8}T\d{6}Z(?:-\d{1,2})?", run):
        raise Refused("the run is not a B2 run folder name")
    return read_private(private, "logs", run, "codegen.log", limit=MAX_LOG)


def seed_targets(private, run, build_log, analysis=None):
    """({family: [target, ...]}, skipped, what the first line of the output counts) of the one
    source named: the builder messages or the analysis errors of a run's codegen.log, or the
    diagnostics of a host build log under logs/."""
    if sum(source is not None for source in (run, build_log, analysis)) != 1:
        raise Refused("name one source: --run, --analysis or --build-log")
    if run is not None:
        return builder_targets(run_log(private, run)) + ("builder messages",)
    if analysis is not None:
        return analysis_targets(run_log(private, analysis)) + ("analysis errors",)
    return label_targets(read_build_log(private, build_log)) + ("diagnostics",)


def read_build_log(private, build_log):
    """The bytes of a host build log, named <folder>/<file>.log under logs/."""
    if not BUILD_LOG.fullmatch(build_log) or ".." in build_log.split("/"):
        raise Refused("the build log is not <folder>/<file>.log under logs/")
    folder, name = build_log.split("/")
    return read_private(private, "logs", folder, name, limit=MAX_LOG)


def by_module(targets, ranges):
    """([{target, ...} per binary], the lines that count the source) of the targets each
    module's code range holds, one owner or none."""
    found = [set() for _ in ranges]
    lines, outside = [], 0
    for family, values in targets.items():
        lines.append(f"  {family}: {len(values)}")
        for value in values:
            owners = [i for i, (lo, hi) in enumerate(ranges) if lo <= value < hi]
            if len(owners) == 1:
                found[owners[0]].add(value)
            else:
                outside += 1
    return found, lines + [f"targets in no module's code, or in two: {outside}"]


def no_overlap(entries, starts):
    """Lower every end of `entries` that spans a configured start, to the first start above its
    address: a function stops where the next one begins. Two explicit boundaries that overlap
    make ReXGlue refuse the manifest before it reads anything (config.cpp, config Overlapping
    boundaries), and a start seeded inside a function this overlay bounds does exactly that.
    Returns how many were lowered."""
    ordered = sorted(starts)
    lowered = 0
    for key, entry in entries.items():
        end = entry.get("end")
        if end is None:
            continue
        address = int(key, 16)
        # A start the overlay declares a chunk of this very entry is not an overlap: ReXGlue
        # leaves a chunk out of that check on purpose, a chunk being part of its parent
        # (config.cpp, IsChunk). Stepping over those is what lets a parent be declared over
        # the pieces a pointer seed cut out of it (D-029, G-6).
        mine = {int(other, 16) for other, value in entries.items()
                if isinstance(value, dict) and value.get("parent") == address}
        index = bisect.bisect_right(ordered, address)
        while index < len(ordered) and ordered[index] in mine:
            index += 1
        if index < len(ordered) and ordered[index] < end:
            entries[key] = dict(entry, end=ordered[index])
            lowered += 1
    return lowered


def enclosing(starts, target):
    """The configured function start a target falls in: the greatest one below it, or None."""
    index = bisect.bisect_left(starts, target)
    return starts[index - 1] if index else None


def bound(private, build_log, dry_run=False):
    """Stop the function whose body holds each `undeclared label` branch at that target, so
    codegen resolves the branch as a call. The function is the one the generated file names
    above the line of the diagnostic, not the one the target falls in: the two differ as soon
    as the branch reaches past the next function start. The lowest target of a function wins;
    an end already at or below the target is kept, and the case is counted."""
    data = read_build_log(private, build_log)
    sites, skipped = label_sites(data)
    binaries, text = manifest_binaries(private)
    ranges = [code_range(private, b) for _, _, b in binaries]
    lines = [f"diagnostics read: {len(sites)}",
             f"lines near them in another form, not read: {skipped}"]
    wanted = [[] for _ in binaries]
    outside = 0
    for target, path, line in sites:
        owners = [i for i, (lo, hi) in enumerate(ranges) if lo <= target < hi]
        if len(owners) == 1:
            wanted[owners[0]].append((target, path, line))
        else:
            outside += 1
    lines.append(f"targets in no module's code, or in two: {outside}")
    plans = []
    for (label, xex, binary), values in zip(binaries, wanted):
        path, entries = overlay_entries(private, xex)
        include = project.autofix_include(xex)
        consumed = configured_entries(private, binary, skip=include)
        added, kept, missing, refused, backward, named = 0, 0, 0, 0, 0, 0
        for target, source, line in sorted(values):
            kind, site = site_function(private, source, line)
            if kind == "named":
                named += 1
                continue
            if kind == "none":
                missing += 1
                continue
            if target <= site:
                # The branch reaches below its own function: a start, not an end, is the fix.
                backward += 1
                continue
            key = f"0x{site:08X}"
            held = entries.get(key, {})
            if "size" in held or ("end" in held and held["end"] <= target):
                kept += 1
                continue
            # The overlay replaces the whole entry (insert_or_assign), and it may hold only a
            # name of sub_<its address>: anything more in the configuration would be dropped.
            said = consumed.get(site, {})
            if set(said) - {"name"} or said.get("name", f"sub_{site:08X}") != f"sub_{site:08X}":
                refused += 1
                continue
            entries[key] = {"name": f"sub_{site:08X}", "end": target}
            added += 1
        lowered = no_overlap(entries, set(consumed) | {int(k, 16) for k in entries})
        plans.append((path, entries, include, bool(entries)))
        lines.append(f"{label}: {len(values)} diagnostics, {added} bounds added, "
                     f"{kept} already bounded, {missing} with no function above the line, "
                     f"{named} in a function the configuration names, "
                     f"{backward} branching below their own function, "
                     f"{refused} whose configuration says more than a default name, "
                     f"{lowered} ends lowered to the next start, "
                     f"{len(entries)} overlay entries")
    if dry_run:
        return lines + ["dry run: nothing written"]
    with_lock(private, write_plans(private, text, plans))
    return lines + ["overlays written; the manifest names each non-empty one last"]


def write_plans(private, text, plans):
    """The action, under the lock, that writes each overlay and the includes of the manifest."""
    def apply():
        for path, entries, _, keep in plans:
            # An overlay emptied by `forget` is written empty, not left as it was; the
            # manifest then names it no more (keep).
            if keep or os.path.exists(path):
                text_overlay = render_overlay(entries)
                problems, _ = project.autofix_check(text_overlay.encode())
                if problems:
                    raise Refused(problems[0])
                write_atomic(path, text_overlay)
        manifest = os.path.join(private, project.PROJECT_DIR, project.MANIFEST_NAME)
        updated = set_overlay_includes(text, [(include, keep) for _, _, include, keep in plans])
        if updated != text:
            write_atomic(manifest, updated)

    return apply


def seed(private, run=None, build_log=None, dry_run=False, analysis=None):
    targets, skipped, counted = seed_targets(private, run, build_log, analysis)
    binaries, text = manifest_binaries(private)
    ranges = [code_range(private, b) for _, _, b in binaries]
    wanted_by_module, grouping = by_module(targets, ranges)
    lines = [f"{counted} read: {sum(map(len, targets.values()))}",
             f"lines near them in another form, not read: {skipped}"] + grouping
    plans = []
    for (label, xex, binary), wanted in zip(binaries, wanted_by_module):
        path, entries = overlay_entries(private, xex)
        known = configured(private, binary) | {int(k, 16) for k in entries}
        new = sorted(wanted - known)
        for value in new:
            entries[f"0x{value:08X}"] = {"name": f"sub_{value:08X}"}
        lowered = no_overlap(entries, known | set(new))
        plans.append((path, entries, project.autofix_include(xex), bool(entries)))
        lines.append(f"{label}: {len(wanted)} distinct targets, {len(wanted & known)} already "
                     f"configured, {len(new)} seeds added, {lowered} ends lowered to the next "
                     f"start, {len(entries)} overlay entries")
    if dry_run:
        return lines + ["dry run: nothing written"]
    with_lock(private, write_plans(private, text, plans))
    return lines + ["overlays written; the manifest names each non-empty one last"]


def normalize(private, dry_run=False):
    """Apply the invariant to the overlays as they are, adding nothing."""
    binaries, text = manifest_binaries(private)
    lines, plans = [], []
    for label, xex, binary in binaries:
        path, entries = overlay_entries(private, xex)
        include = project.autofix_include(xex)
        consumed = configured_entries(private, binary, skip=include)
        lowered = no_overlap(entries, set(consumed) | {int(k, 16) for k in entries})
        plans.append((path, entries, include, bool(entries)))
        lines.append(f"{label}: {lowered} ends lowered to the next start, "
                     f"{len(entries)} overlay entries")
    if dry_run:
        return lines + ["dry run: nothing written"]
    with_lock(private, write_plans(private, text, plans))
    return lines + ["overlays written; the manifest names each non-empty one last"]


def addresses_of(values):
    """The addresses of the --address options, each written 0xXXXXXXXX."""
    found = set()
    for text in values:
        if not re.fullmatch(r"0[xX][0-9A-Fa-f]{1,8}", text):
            raise Refused("an address is not 0xXXXXXXXX")
        found.add(int(text, 16))
    return found


def pin(private, addresses, dry_run=False, share_registers=False, parent=None,
        end=None):
    """Add a start seed at each named address, in the overlay of the module whose code range
    holds it. The same entry as a seed read from a log, and `forget` undoes it. With
    `share_registers`, the entry also carries that field, on an address already configured
    as well."""
    wanted = addresses_of(addresses)
    owner = next(iter(addresses_of([parent]))) if parent else None
    stop = next(iter(addresses_of([end]))) if end else None
    binaries, text = manifest_binaries(private)
    ranges = [code_range(private, b) for _, _, b in binaries]
    by_binary, outside = [set() for _ in binaries], 0
    for value in sorted(wanted):
        owners = [i for i, (lo, hi) in enumerate(ranges) if lo <= value < hi]
        if len(owners) == 1:
            by_binary[owners[0]].add(value)
        else:
            outside += 1
    lines = [f"addresses read: {len(wanted)}",
             f"in no module's code, or in two: {outside}"]
    plans = []
    for (label, xex, binary), values in zip(binaries, by_binary):
        path, entries = overlay_entries(private, xex)
        include = project.autofix_include(xex)
        consumed = configured_entries(private, binary, skip=include)
        known = set(consumed) | {int(k, 16) for k in entries}
        added, marked = 0, 0
        for value in sorted(values):
            key = f"0x{value:08X}"
            if value not in known:
                entries[key] = {"name": f"sub_{value:08X}"}
                added += 1
            if share_registers or owner is not None or stop is not None:
                entry = dict(entries.get(key) or {"name": f"sub_{value:08X}"})
                if share_registers:
                    entry["share_registers"] = True
                if owner is not None:
                    entry["parent"] = owner
                if stop is not None:
                    entry.pop("size", None)
                    entry["end"] = stop
                entries[key] = entry
                marked += 1
        lowered = no_overlap(entries, known | values)
        plans.append((path, entries, include, bool(entries)))
        lines.append(f"{label}: {len(values)} addresses, {added} seeds added, "
                     f"{len(values) - added} already configured, "
                     f"{marked} marked (sharing registers or a chunk), "
                     f"{lowered} ends lowered to the next start, "
                     f"{len(entries)} overlay entries")
    if dry_run:
        return lines + ["dry run: nothing written"]
    with_lock(private, write_plans(private, text, plans))
    return lines + ["overlays written; the manifest names each non-empty one last"]


def forget(private, addresses, dry_run=False):
    """Remove the named entries from the overlay of each binary that holds them."""
    wanted = addresses_of(addresses)
    binaries, text = manifest_binaries(private)
    lines, plans = [], []
    for label, xex, binary in binaries:
        path, entries = overlay_entries(private, xex)
        include = project.autofix_include(xex)
        removed = 0
        for value in sorted(wanted):
            if entries.pop(f"0x{value:08X}", None) is not None:
                removed += 1
        consumed = configured_entries(private, binary, skip=include)
        lowered = no_overlap(entries, set(consumed) | {int(k, 16) for k in entries})
        plans.append((path, entries, include, bool(entries)))
        lines.append(f"{label}: {removed} entries removed, "
                     f"{lowered} ends lowered to the next start, "
                     f"{len(entries)} overlay entries")
    if dry_run:
        return lines + ["dry run: nothing written"]
    with_lock(private, write_plans(private, text, plans))
    return lines + ["overlays written; the manifest names each non-empty one last"]


def status(private):
    binaries, _ = manifest_binaries(private)
    lines = []
    for label, xex, binary in binaries:
        _, entries = overlay_entries(private, xex)
        named = project.autofix_include(xex) in (binary.get("includes") or [])
        lines.append(f"{label}: {len(entries)} overlay entries, "
                     f"{'named by' if named else 'not named by'} the manifest")
    return lines


def drop(private):
    binaries, text = manifest_binaries(private)
    plan = [(project.autofix_include(xex), False) for _, xex, _ in binaries]

    def apply():
        updated = set_overlay_includes(text, plan)
        if updated != text:
            write_atomic(os.path.join(private, project.PROJECT_DIR, project.MANIFEST_NAME),
                         updated)

    with_lock(private, apply)
    return ["the manifest names no overlay; the overlay files are kept"]


def main(argv):
    parser = argparse.ArgumentParser(prog="b2_autofix", description=__doc__.split("\n")[0])
    parser.add_argument("--private", default=os.environ.get("WC2010_PRIVATE_DIR"),
                        help="the private folder (default: $WC2010_PRIVATE_DIR)")
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("seed", help="seed the targets of a run's builder messages, or of "
                                      "the diagnostics of a host build")
    source = one.add_mutually_exclusive_group(required=True)
    source.add_argument("--run", help="the B2 run folder, under logs/")
    source.add_argument("--analysis", help="the B2 run folder whose analysis errors to seed")
    source.add_argument("--build-log", help="a host build log, <folder>/<file>.log under logs/")
    one.add_argument("--dry-run", action="store_true")
    two = sub.add_parser("bound", help="bound the function of each undeclared label of a "
                                       "host build at that label")
    two.add_argument("--build-log", required=True,
                     help="a host build log, <folder>/<file>.log under logs/")
    two.add_argument("--dry-run", action="store_true")
    five = sub.add_parser("pin", help="add a start seed at one address, by its address")
    five.add_argument("--address", action="append", required=True,
                      help="an address in a module's code (repeatable)")
    five.add_argument("--parent", help="mark the entries as a chunk of that function")
    five.add_argument("--end", help="exclusive end of the entry, for a parent declared over "
                                    "its chunks")
    five.add_argument("--share-registers", action="store_true",
                      help="also mark the entries so the caller syncs its localized registers")
    five.add_argument("--dry-run", action="store_true")
    four = sub.add_parser("forget", help="remove one entry of an overlay, by its address")
    four.add_argument("--address", action="append", required=True,
                      help="an address of an overlay entry (repeatable)")
    four.add_argument("--dry-run", action="store_true")
    three = sub.add_parser("normalize", help="lower every end that spans a configured start")
    three.add_argument("--dry-run", action="store_true")
    sub.add_parser("status", help="the overlays and whether the manifest names them")
    sub.add_parser("drop", help="remove the overlay includes from the manifest")
    args = parser.parse_args(argv)
    if not args.private or not os.path.isabs(args.private):
        print("error: --private or WC2010_PRIVATE_DIR must be an absolute path", file=sys.stderr)
        return 2
    try:
        if args.command == "seed":
            lines = seed(args.private, args.run, args.build_log, args.dry_run, args.analysis)
        elif args.command == "bound":
            lines = bound(args.private, args.build_log, args.dry_run)
        elif args.command == "pin":
            lines = pin(args.private, args.address, args.dry_run, args.share_registers,
                        args.parent, args.end)
        elif args.command == "forget":
            lines = forget(args.private, args.address, args.dry_run)
        elif args.command == "normalize":
            lines = normalize(args.private, args.dry_run)
        elif args.command == "status":
            lines = status(args.private)
        else:
            lines = drop(args.private)
    except (Refused, OSError) as error:
        message = error.strerror if isinstance(error, OSError) else str(error)
        print(f"error: {message}", file=sys.stderr)
        return 1
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
