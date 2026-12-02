#!/usr/bin/env python3
"""Keep a working milestone of the port, reproducible and reversible (D-025, J4-01).

Why. A milestone the owner has validated by looking at the screen is not reproducible from the
repository alone: the generated code comes from a B2 run over the game's own files, and the
configuration that produced it lives in the private folder. Before any further change, the
state that works must be recoverable exactly, and recoverable *back* -- otherwise a regression
costs a milestone.

What a milestone holds, all inside the private folder:
  manifest.json  what identifies the state: the repository commit, the SDK store path, the
                 fingerprint of each SDK patch, of each binary and of the configuration and
                 generated trees, the B2 run it came from, and the owner's note
  binaries/      the host executable and the module library, byte for byte
  project/       the private configuration tree, which the repository does not hold
  generated/     the B2 output the binaries were built from

What it never holds: a file of the game. The game's own data stays where it is, untouched and
unread by this tool (D-007).

Commands: save, list, verify, restore. `verify` says what differs between a milestone and the
live state; `restore` puts the milestone back and says what it wrote.

Only the Python standard library is used. Run it with `python3 -I`.
"""

import argparse
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys

TREES = ("project", "generated")
BINARIES = ("wc2010", "libwc2010_fifadllzf.so")


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def digest_of_tree(root):
    """(digest, file count, bytes) over a tree, by relative path and content."""
    digest = hashlib.sha256()
    count = size = 0
    for folder, dirs, files in os.walk(root):
        dirs.sort()
        for name in sorted(files):
            path = os.path.join(folder, name)
            relative = os.path.relpath(path, root)
            digest.update(relative.encode("utf-8") + b"\0")
            digest.update(sha256_of(path).encode("ascii"))
            count += 1
            try:
                size += os.path.getsize(path)
            except OSError:
                pass
    return digest.hexdigest(), count, size


def git(repo, *args):
    out = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    return out.stdout.strip() if out.returncode == 0 else None


def sdk_path(repo):
    """The SDK store path the dev shell resolves to, or None when nix cannot answer."""
    out = subprocess.run(["nix", "eval", "--raw", f"{repo}#rexglue-sdk.outPath"],
                         capture_output=True, text=True)
    return out.stdout.strip() if out.returncode == 0 and out.stdout.strip() else None


def patch_fingerprints(repo):
    folder = os.path.join(repo, "patches", "rexglue-sdk")
    if not os.path.isdir(folder):
        return {}
    return {name: sha256_of(os.path.join(folder, name))
            for name in sorted(os.listdir(folder)) if name.endswith(".patch")}


def latest_run(private):
    """The newest B2 run folder name, or None."""
    logs = os.path.join(private, "logs")
    if not os.path.isdir(logs):
        return None
    runs = sorted(name for name in os.listdir(logs) if name.startswith("b2-run-"))
    return runs[-1] if runs else None


def live_state(private, repo, build):
    state = {
        "repository_commit": git(repo, "rev-parse", "HEAD"),
        "repository_clean": git(repo, "status", "--porcelain") == "",
        "sdk_store_path": sdk_path(repo),
        "sdk_patches": patch_fingerprints(repo),
        "b2_run": latest_run(private),
        "binaries": {},
        "trees": {},
    }
    for name in BINARIES:
        path = os.path.join(build, name)
        if os.path.exists(path):
            state["binaries"][name] = {"sha256": sha256_of(path),
                                       "bytes": os.path.getsize(path)}
    for name in TREES:
        root = os.path.join(private, name)
        if os.path.isdir(root):
            digest, count, size = digest_of_tree(root)
            state["trees"][name] = {"sha256": digest, "files": count, "bytes": size}
    return state


def save(private, repo, build, name, note, copy=True):
    folder = os.path.join(private, "milestones", name)
    if os.path.exists(folder):
        return [f"a milestone named {name} is already there: pick another name"], 2
    state = live_state(private, repo, build)
    state["name"] = name
    state["note"] = note
    state["saved_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat(
        timespec="seconds")
    os.makedirs(folder)
    lines = [f"milestone {name}"]
    if copy:
        os.makedirs(os.path.join(folder, "binaries"), exist_ok=True)
        for binary in state["binaries"]:
            shutil.copy2(os.path.join(build, binary), os.path.join(folder, "binaries", binary))
        for tree in state["trees"]:
            shutil.copytree(os.path.join(private, tree), os.path.join(folder, tree))
    with open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8") as handle:
        json.dump(state, handle, indent=1, sort_keys=True)
    lines.append(f"  commit {state['repository_commit']}, clean {state['repository_clean']}")
    lines.append(f"  sdk {os.path.basename(state['sdk_store_path'] or '(unknown)')}, "
                 f"{len(state['sdk_patches'])} patches")
    for binary, facts in sorted(state["binaries"].items()):
        lines.append(f"  {binary}: {facts['sha256'][:16]}..., {facts['bytes'] >> 20} MiB")
    for tree, facts in sorted(state["trees"].items()):
        lines.append(f"  {tree}/: {facts['sha256'][:16]}..., {facts['files']} files, "
                     f"{facts['bytes'] >> 20} MiB")
    lines.append(f"  b2 run {state['b2_run']}")
    if note:
        lines.append(f"  note: {note}")
    return lines, 0


def read(private, name):
    path = os.path.join(private, "milestones", name, "manifest.json")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def verify(private, repo, build, name):
    kept = read(private, name)
    if not kept:
        return [f"no milestone named {name}"], 2
    now = live_state(private, repo, build)
    lines, differences = [f"milestone {name} against the live state"], 0
    for field in ("repository_commit", "sdk_store_path", "b2_run"):
        if kept.get(field) != now.get(field):
            differences += 1
            lines.append(f"  {field}: milestone {kept.get(field)}, live {now.get(field)}")
    for group in ("binaries", "trees"):
        for key in sorted(set(kept.get(group, {})) | set(now.get(group, {}))):
            one = (kept.get(group, {}).get(key) or {}).get("sha256")
            other = (now.get(group, {}).get(key) or {}).get("sha256")
            if one != other:
                differences += 1
                lines.append(f"  {group}/{key}: milestone {str(one)[:16]}, live {str(other)[:16]}")
    if kept.get("sdk_patches") != now.get("sdk_patches"):
        changed = [p for p in sorted(set(kept.get("sdk_patches", {})) |
                                     set(now.get("sdk_patches", {})))
                   if kept.get("sdk_patches", {}).get(p) != now.get("sdk_patches", {}).get(p)]
        differences += 1
        lines.append(f"  sdk patches differ: {', '.join(changed)}")
    lines.append("  identical" if not differences else f"  {differences} difference(s)")
    return lines, 0 if not differences else 1


def restore(private, repo, build, name, confirm):
    kept = read(private, name)
    if not kept:
        return [f"no milestone named {name}"], 2
    folder = os.path.join(private, "milestones", name)
    if not confirm:
        return [f"restoring {name} would overwrite the configuration, the generated tree and "
                "the binaries of the private folder", "pass --confirm to do it"], 2
    lines = [f"restoring milestone {name}"]
    for tree in TREES:
        source = os.path.join(folder, tree)
        if not os.path.isdir(source):
            lines.append(f"  {tree}/: not in the milestone, left alone")
            continue
        target = os.path.join(private, tree)
        aside = target + ".before-restore"
        if os.path.exists(aside):
            return lines + [f"  {os.path.basename(aside)} is already there: move it away first"], 2
        if os.path.isdir(target):
            os.rename(target, aside)
        shutil.copytree(source, target)
        lines.append(f"  {tree}/: restored, the previous one kept as "
                     f"{os.path.basename(aside)}")
    for binary in BINARIES:
        source = os.path.join(folder, "binaries", binary)
        if os.path.exists(source):
            shutil.copy2(source, os.path.join(build, binary))
            lines.append(f"  {binary}: restored")
    lines.append(f"  the SDK of this milestone is {kept.get('sdk_store_path')}")
    lines.append("  rebuild nothing: the binaries are the ones that were validated")
    return lines, 0


def main(argv):
    parser = argparse.ArgumentParser(description="Keep a working milestone of the port.")
    parser.add_argument("--private", default=os.environ.get("WC2010_PRIVATE_DIR"),
                        help="the private folder (default: $WC2010_PRIVATE_DIR)")
    parser.add_argument("--repo", default=os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), help="the repository")
    parser.add_argument("--build", help="the host build folder (default: <private>/host/build)")
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("save", help="keep the live state as a milestone")
    one.add_argument("--name", required=True)
    one.add_argument("--note", default="", help="what a human validated, in one line")
    one.add_argument("--no-copy", action="store_true",
                     help="write only the manifest, copy nothing")
    sub.add_parser("list", help="the milestones kept")
    two = sub.add_parser("verify", help="what differs between a milestone and the live state")
    two.add_argument("--name", required=True)
    three = sub.add_parser("restore", help="put a milestone back")
    three.add_argument("--name", required=True)
    three.add_argument("--confirm", action="store_true")
    args = parser.parse_args(argv)

    if not args.private:
        print("no private folder: pass --private or set WC2010_PRIVATE_DIR", file=sys.stderr)
        return 2
    build = args.build or os.path.join(args.private, "host", "build")

    if args.command == "list":
        folder = os.path.join(args.private, "milestones")
        names = sorted(os.listdir(folder)) if os.path.isdir(folder) else []
        for name in names:
            kept = read(args.private, name)
            when = (kept or {}).get("saved_at", "?")
            note = (kept or {}).get("note") or ""
            print(f"{name:28s} {when}  {note}")
        if not names:
            print("no milestone kept")
        return 0

    if args.command == "save":
        lines, code = save(args.private, args.repo, build, args.name, args.note,
                           copy=not args.no_copy)
    elif args.command == "verify":
        lines, code = verify(args.private, args.repo, build, args.name)
    else:
        lines, code = restore(args.private, args.repo, build, args.name, args.confirm)
    for line in lines:
        print(line)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
