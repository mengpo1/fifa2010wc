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
  status                       the entries of each overlay, and whether the manifest names it
  drop                         remove the overlay includes from the manifest; the files stay

The files of project A are never changed (G-3 and M-1 stay as they are); stage-config --check
and B2's prepare accept the overlay only in that form (private_project.autofix_check). The
manifest is changed under the common lock of M-1. The output holds counts and fixed words: no
address, name or path of the private folder.

Usage: b2_autofix.py --private <WC2010_PRIVATE_DIR> seed --run <run> [--dry-run]
"""

import argparse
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


def configured(private, binary):
    """The addresses of the [functions] entries of the configuration files a binary consumes,
    its includes followed transitively (relative to the including file)."""
    base = os.path.join(private, project.PROJECT_DIR)
    seen, addresses = set(), set()

    def visit(path, depth):
        if depth > MAX_DEPTH or path in seen:
            return
        seen.add(path)
        try:
            with open(path, "rb") as f:
                table = tomllib.loads(f.read(project.MAX_FILE_READ).decode("utf-8"))
        except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
            raise Refused("a configuration file is not readable TOML") from None
        for key in (table.get("functions") or {}):
            match = re.fullmatch(r"0[xX]([0-9A-Fa-f]{1,8})", key)
            if match:
                addresses.add(int(match.group(1), 16))
        for include in table.get("includes", []) or []:
            visit(os.path.normpath(os.path.join(os.path.dirname(path), include)), depth + 1)

    for include in binary.get("includes", []) or []:
        visit(os.path.normpath(os.path.join(base, include)), 1)
    return addresses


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
    for key in sorted(entries):
        fields = ", ".join(f'{k} = "{v}"' if isinstance(v, str) else f"{k} = 0x{v:X}"
                           for k, v in sorted(entries[key].items()))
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


def seed(private, run, dry_run=False):
    if not re.fullmatch(r"b2-run-\d{8}T\d{6}Z(?:-\d{1,2})?", run):
        raise Refused("the run is not a B2 run folder name")
    targets, skipped = builder_targets(read_private(private, "logs", run, "codegen.log",
                                                    limit=MAX_LOG))
    binaries, text = manifest_binaries(private)
    ranges = [code_range(private, b) for _, _, b in binaries]
    lines = [f"builder messages read: {sum(map(len, targets.values()))}",
             f"lines near them in another form, not read: {skipped}"]
    by_module = [set() for _ in binaries]
    outside = 0
    for family, values in targets.items():
        lines.append(f"  {family}: {len(values)}")
        for value in values:
            owners = [i for i, (lo, hi) in enumerate(ranges) if lo <= value < hi]
            if len(owners) == 1:
                by_module[owners[0]].add(value)
            else:
                outside += 1
    lines.append(f"targets in no module's code, or in two: {outside}")
    plans = []
    for (label, xex, binary), wanted in zip(binaries, by_module):
        path, entries = overlay_entries(private, xex)
        known = configured(private, binary) | {int(k, 16) for k in entries}
        new = sorted(wanted - known)
        for value in new:
            entries[f"0x{value:08X}"] = {"name": f"sub_{value:08X}"}
        plans.append((path, entries, project.autofix_include(xex), bool(entries)))
        lines.append(f"{label}: {len(wanted)} distinct targets, {len(wanted & known)} already "
                     f"configured, {len(new)} seeds added, {len(entries)} overlay entries")
    if dry_run:
        return lines + ["dry run: nothing written"]

    def apply():
        for path, entries, _, keep in plans:
            if keep:
                text_overlay = render_overlay(entries)
                problems, _ = project.autofix_check(text_overlay.encode())
                if problems:
                    raise Refused(problems[0])
                write_atomic(path, text_overlay)
        manifest = os.path.join(private, project.PROJECT_DIR, project.MANIFEST_NAME)
        updated = set_overlay_includes(text, [(include, keep) for _, _, include, keep in plans])
        if updated != text:
            write_atomic(manifest, updated)

    with_lock(private, apply)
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
    one = sub.add_parser("seed", help="seed the targets of a run's builder messages")
    one.add_argument("--run", required=True, help="the B2 run folder, under logs/")
    one.add_argument("--dry-run", action="store_true")
    sub.add_parser("status", help="the overlays and whether the manifest names them")
    sub.add_parser("drop", help="remove the overlay includes from the manifest")
    args = parser.parse_args(argv)
    if not args.private or not os.path.isabs(args.private):
        print("error: --private or WC2010_PRIVATE_DIR must be an absolute path", file=sys.stderr)
        return 2
    try:
        if args.command == "seed":
            lines = seed(args.private, args.run, args.dry_run)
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
