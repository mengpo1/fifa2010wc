#!/usr/bin/env python3
"""J2 step B2: the derogation M-1 to option C-a (D-022), read only unless told otherwise.

The owner chose M-1 (issue #32, comment 7257220285) once diagnose had established, on the
run folder of the first real B2 run, that one consumed [functions] entry of the second
module, in a pointer list of project A, sits at the address of a millicode helper that
ReXGlue v0.11.0 forbids a configuration entry to replace (docs/J2_B2_MILLICODE.md). M-1
removes from the private test copy that one whole line, and nothing else, after keeping
the original, intact, in config/original/, where no include reaches it, as G-3 does for
function_table_base (D-021).

Its own command, distinct from the commands of the step (prepare, rehearse, run, resume,
diagnose):
- by default, it checks everything and writes nothing;
- with --apply, the same checks, then the removal, as a transaction: the original kept,
  the copy written next to the file, the file checked again, then replaced at once; any
  failure undoes what was written; a journal in logs/m1-<UTC time>/, private;
- with --restore, the original put back, and every trace kept in a journal folder.

What is checked: the run folder gives one complete Failed line millicode-config; the
correlation with the run is established on the very bytes the run consumed; the one entry
at its address is in the module and the include the owner names, a canonical seed with its
name only; the private copy is that of project A at the pinned commit, but for G-3 (and,
once applied, M-1); the file loses one whole line and its table that entry only. Every file
is read through the engine (ReadOnlyTree, RunFolder: no link, regular files only, never
waited for, bounded) and the clone of project A through its git objects only. The output
names fixed categories and counts (CP-5): never an address, a key, a name, a path, a value
or a hash. Any removal after this one needs a new arbitration: nothing loops.
"""

import argparse
import hashlib
import importlib.util
import json
import os
import stat
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
VERSION = 1
DECISION = "D-022"
JOURNAL = "journal.json"
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
# Test points only (tools/test_b2_m1.py), hidden from --help: a failure to undo, a kill to
# leave a partial state, or a change of the file between the checks and the replacement.
HOOKS = ("fail-original", "fail-temporary", "fail-rename", "kill-after-original",
         "kill-after-temporary", "kill-after-rename", "modify-before-rename",
         "fail-restore-move")
SEED_FORM = "a name of the form sub_<its address>"


class Stop(Exception):
    """A refusal or a failure, in fixed words."""


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise SystemExit(f"error: cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def utc():
    return time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())


class M1:
    def __init__(self, args, engine, compare, project, b2):
        self.args, self.engine, self.compare, self.project, self.b2 = (
            args, engine, compare, project, b2)
        self.private = os.path.realpath(args.private_dir)
        self.logs = os.path.join(self.private, "logs")
        self.manifest = os.path.basename(b2.MANIFEST)
        self.refusals, self.lines, self.unreadable = [], [], 0

    # --- what the tree and the run hold ------------------------------------------------

    def hook(self, name):
        if self.args.test_hook == name:
            if name.startswith("kill"):
                os._exit(137)
            if name == "modify-before-rename":
                with open(os.path.join(self.private, "project", self.plan["path"]), "ab") as f:
                    f.write(b"\n")
                return
            raise OSError(f"test point {name}")

    def refuse(self, text):
        self.refusals.append(text)

    def assess(self):
        """Every check, without writing: the lines to show, the refusals, the state of the
        tree (not applied, applied, interrupted, other), and the plan of an application."""
        a = self.args
        self.state, self.plan, self.facts = "not known", None, {}
        guard = self.project.load_guard(a.guard)
        found = guard.check_dir(self.private, repo=a.repo, git=a.git)
        if found:
            self.refuse(f"the private folder fails CP-1 ({len(found)} findings)")
            return
        name = a.run_folder
        try:
            folder = self.engine.RunFolder(os.path.join(self.logs, name))
        except OSError:
            self.refuse("the run folder is not readable")
            return
        with folder:
            status, state = folder.json(self.engine.STATE_FILE)
            state = state if isinstance(state, dict) else {}
            binaries = state.get("binaries")
            expected = len(binaries) if isinstance(binaries, list) and binaries else None
            facts = self.facts = self.b2.codegen_diagnosis(folder, expected,
                                                           self.compare.CODEGEN_SUMMARY)
        self.lines.append(f"  {'run folder':<24} reason {facts['reason']}, Failed line "
                          f"{facts['failure_line']}")
        if facts["reason"] != "millicode-config":
            self.refuse("the reason of the run is not millicode-config")
        if facts["failure_line"] != "one, complete":
            self.refuse("the Failed line is not one complete line")
        if facts.get("_reason_address") is None:
            self.refuse("the reason holds no address")
        if self.refusals:
            return
        try:
            tree = self.engine.ReadOnlyTree(os.path.join(self.private, "project"))
        except OSError:
            self.refuse("the project folder is not readable")
            return
        with tree:
            self.read_tree(tree, state)

    def read_tree(self, tree, state):
        a, b2, project = self.args, self.b2, self.project
        read = []
        before = b2.config_identity(self.engine, tree)
        located = b2.consumed_layers(tree, self.manifest, read)
        after = b2.config_identity(self.engine, tree)
        since = (f"not known: the manifest is {located[2]}" if located[0] is None else
                 b2.inputs_since_run(state, before, after, read, self.manifest))
        result = b2.correlate(self.facts, located, since)
        self.lines.append(f"  {'configuration since run':<24} {since}")
        if result["status"] != "ok":
            self.refuse("the manifest is not readable")
            return
        # The file the owner names: include K of module N, at depth 1.
        layers = result["layers"]
        if a.module not in range(len(layers["targets"])):
            self.refuse(f"the manifest has no module {a.module}")
            return
        files = [path for prov, depth, _, _, path in layers[a.module]
                 if prov == f"include {a.include}" and depth == 1]
        if len(files) != 1:
            self.refuse(f"module {a.module} has no include {a.include}")
            return
        path = files[0]
        rel = path[len("config/"):] if path.startswith("config/") else None
        if rel is None or rel == project.G3_FILE:
            self.refuse("the include is not a file M-1 may change")
            return
        # The state of the tree: originals kept, temporary files left.
        originals = self.list_below(tree, "config/" + project.M1_ORIGINALS)
        kept = [o for o in originals if o != project.G3_FILE]
        temporary = [o for o in self.list_below(tree, "config")
                     if os.path.basename(o).startswith(".") and
                     o.endswith(project.M1_TEMPORARY)]
        if self.unreadable:
            self.refuse("a folder of the configuration is not readable or not a folder: "
                        "the state of M-1 is not known")
            return
        pa, includes, problems, _ = project.project_a_inputs(a.git, a.source, a.commit)
        if problems:
            self.refuse("project A: the pinned commit is not readable in the clone")
            self.lines.append(f"  {'project A':<24} not readable")
            return
        blob = pa.get(rel)
        if blob is None:
            self.refuse("the include is not a file of option C-a")
            return
        out = {}
        status, staged, more = tree.read(path, b2.MAX_CONFIG_READ, out)
        if status != "ok" or more:
            self.refuse(f"the file is {status if status != 'ok' else 'large'}")
            return
        self.plan = {"path": path, "rel": rel, "blob": blob, "staged": staged,
                     "identity": out.get("identity"), "temporary": temporary, "kept": kept}
        if temporary or kept and kept != [rel]:
            self.state = "interrupted" if temporary or kept == [rel] else "other"
        elif kept == [rel]:
            original = self.read_kept(tree, rel)
            self.plan["original"] = original
            self.state = ("interrupted" if original is not None and staged == original
                          else "applied")
        else:
            self.state = "not applied"
        check, _, m1 = project.stage_check(self.private, a.source, a.guard, repo=a.repo,
                                           git=a.git, commit=a.commit)
        if self.state == "not applied":
            self.assess_not_applied(result, staged, read, blob, check)
        elif self.state == "applied":
            self.assess_applied(blob, staged, check, m1)
        else:
            self.lines.append(f"  {'state':<24} {self.state} (temporary files "
                              f"{len(temporary)}, kept originals {len(kept)})")
            self.refuse("M-1 was interrupted or another file lost a line: restore first"
                        if self.state == "interrupted" else
                        "another kept original is not this M-1: a new arbitration is "
                        "needed")

    def list_below(self, tree, path):
        """The files below a folder of the tree; a folder that cannot be read is a
        refusal, since the state of M-1 is then not known."""
        fd = tree.open_folder(path)
        if fd is None:
            # Absent, or there but not a folder that opens without a link: only the first
            # is an empty listing.
            try:
                os.lstat(os.path.join(self.private, "project", path))
            except FileNotFoundError:
                return []
            except OSError:
                pass
            self.unreadable += 1
            return []
        unreadable = []
        try:
            found = self.project.files_below(fd, [], unreadable) or []
        finally:
            os.close(fd)
        if unreadable:
            self.unreadable += len(unreadable)
        return found

    def read_kept(self, tree, rel):
        status, data, more = tree.read(f"config/{self.project.M1_ORIGINALS}/{rel}",
                                       self.b2.MAX_CONFIG_READ)
        return data if status == "ok" and not more else None

    def assess_not_applied(self, result, staged, read, blob, check):
        a, b2 = self.args, self.b2
        mine = result["mine"]
        self.lines.append(f"  {'correlation with run':<24} "
                          + ("established" if result["established"] else
                             "not established: " + ", ".join(result["missing"])))
        if not result["established"]:
            self.refuse("the correlation with the run is not established")
        entries = [e for b in result["binaries"] for e in b["found"]] + result["shared"]
        if len(entries) != 1:
            self.lines.append(f"  {'entry':<24} {len(entries)} at the address")
            self.refuse("not exactly one consumed entry is at the address of the reason")
            return
        entry = entries[0]
        where = (b2.binary_label(result["index"]) if mine else "shared")
        self.lines.append(f"  {'entry':<24} {where}, {entry['prov']} (depth "
                          f"{entry['depth']}), fields {entry['fields']}, other keys "
                          f"{entry['other_keys']}, {entry['form']}, {entry['key']}")
        expected = (mine and result["index"] == a.module and
                    entry["prov"] == f"include {a.include}" and entry["depth"] == 1 and
                    entry["_path"] == self.plan["path"])
        self.lines.append(f"  {'expected':<24} module {a.module}, include {a.include}: "
                          + ("matches" if expected else "differs"))
        if not expected:
            self.refuse("the entry is not in the module and the include named")
        if (entry["fields"], entry["other_keys"], entry["form"], entry["key"]) != \
                ("name", 0, SEED_FORM, "canonical key"):
            self.refuse("the entry is not a canonical seed with its name only")
        digests = {path: sha for path, _, sha in read}
        identities = {path: identity for path, identity, _ in read}
        if digests.get(self.plan["path"]) != sha256(staged) or \
                identities.get(self.plan["path"]) != self.plan["identity"]:
            self.refuse("the file changed while it was read")
        self.lines.append(f"  {'project A':<24} "
                          + ("pinned commit read; private copy as pinned but for G-3" if not
                             check else f"not as pinned: {len(check)} findings"))
        if check:
            self.refuse("the private copy is not that of the pinned commit, but for G-3")
        if staged != blob:
            self.refuse("the file is not that of project A at the pinned commit")
        copy, info, problems = self.project.m1_derive(blob, entry["_key"])
        if problems or info["address"] != self.facts["_reason_address"]:
            self.lines.append(f"  {'line':<24} refused")
            self.refuse("the line of the entry is not one canonical seed of [functions] "
                        "that its removal alone takes out")
        else:
            self.lines.append(f"  {'line':<24} one whole seed line of [functions]; the table "
                              "loses that entry only")
            self.plan.update(copy=copy, info=info)
        self.lines.append(f"  {'state':<24} not applied")

    def assess_applied(self, blob, staged, check, m1):
        original = self.plan.get("original")
        self.lines.append(f"  {'correlation with run':<24} not applicable: the file has "
                          "lost its line (applied)")
        self.lines.append(f"  {'project A':<24} "
                          + (f"pinned commit read; private copy as pinned but for G-3 and "
                             f"M-1 ({m1})" if not check else
                             f"not as pinned: {len(check)} findings"))
        if check or m1 != 1:
            self.refuse("the private copy is not that of the pinned commit, but for G-3 and "
                        "one M-1")
        if original != blob:
            self.refuse("the kept original is not the file of project A at the pinned commit")
            return
        problems, info = self.project.m1_check(original, staged)
        if problems or info["address"] != self.facts["_reason_address"]:
            self.refuse("the line removed is not the one of the reason")
        self.lines.append(f"  {'state':<24} applied")

    # --- writing ------------------------------------------------------------------------

    def write_new(self, dir_fd, name, data):
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW |
                     os.O_CLOEXEC, 0o600, dir_fd=dir_fd)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())

    def journal(self, jfd, record):
        record["updated"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        temporary = "." + JOURNAL + ".tmp"
        try:
            os.unlink(temporary, dir_fd=jfd)
        except FileNotFoundError:
            pass
        self.write_new(jfd, temporary, json.dumps(record, indent=1).encode())
        os.rename(temporary, JOURNAL, src_dir_fd=jfd, dst_dir_fd=jfd)
        os.fsync(jfd)

    def open_journal(self, phase):
        """A new private journal folder, logs/m1-<UTC time>/, with its first record."""
        logs_fd = os.open(self.logs, DIR_FLAGS)
        try:
            stamp = "m1-" + utc()
            for name in [stamp] + [f"{stamp}-{n}" for n in range(2, 100)]:
                try:
                    os.mkdir(name, 0o700, dir_fd=logs_fd)
                    break
                except FileExistsError:
                    continue
            else:
                raise Stop("too many journals in one second: try again")
            jfd = os.open(name, DIR_FLAGS, dir_fd=logs_fd)
        finally:
            os.close(logs_fd)
        record = {"tool": "b2_m1", "version": VERSION, "decision": DECISION,
                  "phase": phase, "started": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                           time.gmtime()),
                  "run_folder": self.args.run_folder, "module": self.args.module,
                  "include": self.args.include, "file": "project/" + self.plan["path"],
                  "project_a_commit": self.args.commit,
                  "original_sha256": sha256(self.plan["blob"]), "steps": []}
        self.journal(jfd, record)
        return name, jfd, record

    def still_the_file(self, folder_fd, name, expected):
        """The file is still, by identity and content, the one the checks read."""
        st = os.stat(name, dir_fd=folder_fd, follow_symlinks=False)
        if not stat.S_ISREG(st.st_mode) or \
                (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns) != self.plan["identity"]:
            return False
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                     dir_fd=folder_fd)
        with os.fdopen(fd, "rb") as handle:
            return handle.read() == expected

    def apply(self):
        plan, project = self.plan, self.project
        *parents, base = plan["path"].split("/")
        *kept_parents, kept_base = (["config", project.M1_ORIGINALS] + plan["rel"].split("/"))
        name, jfd, record = self.open_journal("started")
        record.update(line=plan["info"]["line"], copy_sha256=sha256(plan["copy"]),
                      file_sha256_before=sha256(plan["staged"]))
        self.journal(jfd, record)
        project_fd = os.open(os.path.join(self.private, "project"), DIR_FLAGS)
        created, fds = [], []
        temporary = "." + base + project.M1_TEMPORARY
        try:
            kept_fd = project.open_below(project_fd, kept_parents, create=True)
            fds.append(kept_fd)
            self.hook("fail-original")
            self.write_new(kept_fd, kept_base, plan["blob"])
            created.append((kept_fd, kept_base, plan["blob"]))
            record["steps"].append("original kept")
            self.journal(jfd, record)
            self.hook("kill-after-original")
            folder_fd = project.open_below(project_fd, parents, create=False)
            fds.append(folder_fd)
            self.hook("fail-temporary")
            self.write_new(folder_fd, temporary, plan["copy"])
            created.append((folder_fd, temporary, plan["copy"]))
            record["steps"].append("copy written")
            self.journal(jfd, record)
            self.hook("kill-after-temporary")
            self.hook("modify-before-rename")
            if not self.still_the_file(folder_fd, base, plan["staged"]):
                raise Stop("the file changed between the checks and the replacement")
            self.hook("fail-rename")
            os.rename(temporary, base, src_dir_fd=folder_fd, dst_dir_fd=folder_fd)
            os.fsync(folder_fd)
            created = []
            self.hook("kill-after-rename")
            record["steps"].append("file replaced")
            record["phase"] = "applied"
            self.journal(jfd, record)
        except (OSError, Stop) as exc:
            undone = self.undo(created)
            record["phase"] = "rolled back"
            record["steps"].append(f"stopped: {type(exc).__name__}; undone: {undone}")
            self.journal(jfd, record)
            raise Stop(("the file changed between the checks and the replacement"
                        if isinstance(exc, Stop) else "a write failed") +
                       f": nothing is left changed ({undone} written file(s) undone); "
                       f"journal {name}") from None
        finally:
            for fd in fds:
                os.close(fd)
            os.close(project_fd)
            os.close(jfd)
        return name

    def undo(self, created):
        """Removes the files this application wrote, each only if it still holds what was
        written: never anything else."""
        undone = 0
        for dir_fd, entry, data in reversed(created):
            try:
                fd = os.open(entry, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK |
                             os.O_CLOEXEC, dir_fd=dir_fd)
                with os.fdopen(fd, "rb") as handle:
                    same = handle.read() == data
                if same:
                    os.unlink(entry, dir_fd=dir_fd)
                    undone += 1
            except OSError:
                pass
        return undone

    def restore(self):
        """The original back in place, then every trace of M-1 (the kept original, a
        temporary file) moved into a new journal folder: nothing is deleted."""
        plan, project = self.plan, self.project
        *parents, base = plan["path"].split("/")
        kept_parts = ["config", project.M1_ORIGINALS] + plan["rel"].split("/")
        name, jfd, record = self.open_journal("restore started")
        project_fd = os.open(os.path.join(self.private, "project"), DIR_FLAGS)
        fds = []
        try:
            folder_fd = project.open_below(project_fd, parents, create=False)
            fds.append(folder_fd)
            for index, entry in enumerate(plan["temporary"]):
                tparents, tbase = entry.rsplit("/", 1) if "/" in entry else ("", entry)
                tfd = project.open_below(project_fd, ["config"] + (tparents.split("/")
                                                                   if tparents else []),
                                         create=False)
                fds.append(tfd)
                os.rename(tbase, f"temporary-{index}", src_dir_fd=tfd, dst_dir_fd=jfd)
                record["steps"].append("a temporary file kept in the journal")
            if plan["staged"] != plan["blob"]:
                temporary = "." + base + project.M1_TEMPORARY
                self.write_new(folder_fd, temporary, plan["blob"])
                if not self.still_the_file(folder_fd, base, plan["staged"]):
                    os.unlink(temporary, dir_fd=folder_fd)
                    raise Stop("the file changed between the checks and the restoration")
                os.rename(temporary, base, src_dir_fd=folder_fd, dst_dir_fd=folder_fd)
                os.fsync(folder_fd)
                record["steps"].append("file restored")
            if plan["kept"]:
                kept_fd = project.open_below(project_fd, kept_parts[:-1], create=False)
                fds.append(kept_fd)
                self.hook("fail-restore-move")
                os.rename(kept_parts[-1], "original-kept", src_dir_fd=kept_fd,
                          dst_dir_fd=jfd)
                record["steps"].append("the kept original moved to the journal")
            record["phase"] = "restored"
            self.journal(jfd, record)
        except (OSError, Stop) as exc:
            record["phase"] = "restore stopped"
            record["steps"].append(f"stopped: {type(exc).__name__}")
            self.journal(jfd, record)
            raise Stop("the restoration stopped: run it again; nothing was deleted; "
                       f"journal {name}") from None
        finally:
            for fd in fds:
                os.close(fd)
            os.close(project_fd)
            os.close(jfd)
        return name


def main(argv):
    pre = argparse.ArgumentParser(add_help=False)
    for option, default in (("--b2", "b2_codegen.py"), ("--engine", "b1_extract.py"),
                            ("--address-compare", "address_compare.py"),
                            ("--private-project", "private_project.py")):
        pre.add_argument(option, default=os.path.join(HERE, default))
    known, rest = pre.parse_known_args(argv)
    engine = load_module(known.engine, "b1_extract")
    compare = load_module(known.address_compare, "address_compare")
    project = load_module(known.private_project, "private_project")
    b2 = load_module(known.b2, "b2_codegen")

    parser = argparse.ArgumentParser(
        prog="fifa2010wc-b2-m1",
        description="J2 step B2, derogation M-1 (D-022): checks, by default without "
                    "writing, the removal of the one consumed entry the established "
                    "correlation names; --apply removes it, --restore puts it back "
                    "(docs/J2_B2_M1.md).")
    parser.add_argument("--private-dir", default=os.environ.get("WC2010_PRIVATE_DIR"),
                        help="private folder (default: $WC2010_PRIVATE_DIR)")
    parser.add_argument("--repo", help="the project repository, refused as private folder")
    parser.add_argument("--guard", default=os.path.join(HERE, "private_guard.py"),
                        help="path of private_guard.py")
    parser.add_argument("--git", default="git", help="the git command")
    parser.add_argument("--source", required=True, help="a local clone of project A")
    parser.add_argument("--commit", default=project.PROJECT_A_COMMIT,
                        help="the full commit id of option C-a (default: the pinned one)")
    parser.add_argument("--run-folder", required=True,
                        help="the run folder whose correlation was established, "
                             "b2-run-<UTC time>")
    parser.add_argument("--module", type=int, required=True,
                        help="the module the correlation named (1 for the first DLL)")
    parser.add_argument("--include", type=int, required=True,
                        help="the include the correlation named, by its position")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true",
                      help="remove the line, after the checks, as a transaction")
    mode.add_argument("--restore", action="store_true",
                      help="put the original back; every trace kept in a journal")
    parser.add_argument("--test-hook", choices=HOOKS, help=argparse.SUPPRESS)
    try:
        args = parser.parse_args(rest)
    except SystemExit as exc:
        return 2 if exc.code else 0
    if not args.private_dir or not os.path.isabs(args.private_dir):
        print("error: give the private folder as an absolute path (WC2010_PRIVATE_DIR)",
              file=sys.stderr)
        return 2
    if not engine.RUN_DIR_RE.fullmatch(args.run_folder) or \
            not args.run_folder.startswith("b2-run-"):
        print("error: --run-folder takes the name of a B2 run folder, b2-run-<UTC time>",
              file=sys.stderr)
        return 2
    if os.geteuid() == 0:
        print("FINDING root: M-1 never runs as root")
        return 1
    mode = "apply" if args.apply else "restore" if args.restore else "check"
    tool = M1(args, engine, compare, project, b2)
    print(f"fifa2010wc B2 M-1 ({DECISION}), {mode}: fixed categories and counts only; no "
          "address, key, name, path, value or hash is shown")
    try:
        tool.assess()
    except Exception as exc:  # noqa: BLE001 - its text could quote a private value
        print(f"error: the checks stopped on an unexpected {type(exc).__name__}; nothing "
              "was written", file=sys.stderr)
        return 1
    print("\n".join(tool.lines))
    if mode == "restore":
        if tool.state not in ("applied", "interrupted") or tool.plan is None:
            print("M-1: refused: there is no M-1 to restore" + (
                "; " + "; ".join(tool.refusals) if tool.refusals else ""))
            return 1
        try:
            name = tool.restore()
        except Stop as exc:
            print(f"M-1: refused: {exc}")
            return 1
        except Exception as exc:  # noqa: BLE001
            print(f"error: the restoration stopped on an unexpected {type(exc).__name__}; "
                  "nothing was deleted", file=sys.stderr)
            return 1
        print(f"M-1: restored: the file is that of project A again; the kept original and "
              f"any temporary file are in the journal {name}")
        return 0
    if tool.refusals:
        print("M-1: refused: " + "; ".join(tool.refusals))
        return 1
    if tool.state == "applied":
        print("M-1: " + ("refused: already applied, nothing written" if mode == "apply"
                         else "applied and verified"))
        return 1 if mode == "apply" else 0
    if mode == "check":
        print("M-1: ready: --apply removes this one line, after keeping the original; "
              "nothing was written")
        return 0
    try:
        name = tool.apply()
    except Stop as exc:
        print(f"M-1: refused: {exc}")
        return 1
    except Exception as exc:  # noqa: BLE001
        print(f"error: the application stopped on an unexpected {type(exc).__name__}",
              file=sys.stderr)
        return 1
    print(f"M-1: applied: one line removed, the original kept next to the one of G-3; "
          f"journal {name}. Check it with `stage-config --check` and `prepare`")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
