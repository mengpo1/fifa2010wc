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
diagnose), for the parameters of the mandate only (the run folder, module 1, include 3):
- by default, it checks everything and writes nothing;
- with --apply, the same checks, then the removal, as a transaction: the original kept,
  the copy written next to the file, the file checked again, then the two exchanged at
  once (renameat2, RENAME_EXCHANGE) and the file that was replaced checked to be the one
  the checks read; whatever fails before the exchange is undone and the undoing checked;
  whatever fails after it leaves a state that every check calls interrupted, until
  --restore; a journal in logs/m1-<UTC time>/, private, is the proof of the application;
- with --restore, the pinned file put back by the same exchange, never over a file that is
  neither the pinned file nor its M-1 copy, and every trace kept in a journal folder.

What is checked (PR #38, review 7258486404): the parameters are those of the mandate; the
run folder gives one complete Failed line millicode-config; the correlation with the run
is established on the very bytes the run consumed; the one entry at its address is in that
module and that include, a canonical seed with its name only; the private copy is that of
project A at the pinned commit, but for G-3; the file loses one whole line and its table
that entry only; no application was made before, even one restored since. The state of M-1
is read by private_project.m1_verify, the function prepare and stage-config --check use.
The common lock (an advisory flock on project/config/) is held for the whole command,
exclusive to write. Every file is read without a link, regular, bounded, never waited for.
The output names fixed categories and counts (CP-5): never an address, a key, a name, a
path, a value or a hash.
"""

import argparse
import ctypes
import errno
import hashlib
import importlib.util
import json
import os
import stat
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
VERSION = 2
DECISION = "D-022"
JOURNAL = "journal.json"
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
RENAME_EXCHANGE = 2  # include/uapi/linux/fs.h
# Test points only (tools/test_b2_m1.py), hidden from --help: failures, kills and changes by
# another process at each step of the transaction and of the restoration.
HOOKS = ("fail-journal-start", "fail-original", "fail-temporary", "fail-exchange",
         "modify-before-exchange", "replace-before-exchange", "fail-after-exchange",
         "fail-journal-applied", "fail-undo", "kill-after-original", "kill-after-temporary",
         "kill-after-exchange", "modify-before-restore", "fail-restore-move")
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


def exchange(dir_fd, first, second):
    """Exchanges the two entries of the folder `dir_fd` at once (renameat2 with
    RENAME_EXCHANGE): neither is ever absent nor overwritten. Raises OSError, EINVAL where
    the file system cannot, and then nothing changed."""
    libc = ctypes.CDLL(None, use_errno=True)
    renameat2 = getattr(libc, "renameat2", None)
    if renameat2 is None:
        raise OSError(errno.ENOSYS, "renameat2 is not available")
    renameat2.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p,
                          ctypes.c_uint]
    if renameat2(dir_fd, os.fsencode(first), dir_fd, os.fsencode(second),
                 RENAME_EXCHANGE) != 0:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))


class M1:
    def __init__(self, args, engine, compare, project, b2, mode):
        self.args, self.engine, self.compare, self.project, self.b2 = (
            args, engine, compare, project, b2)
        self.mode = mode
        self.private = os.path.realpath(args.private_dir)
        self.logs = os.path.join(self.private, "logs")
        self.manifest = os.path.basename(b2.MANIFEST)
        self.refusals, self.lines = [], []
        self.state, self.plan, self.facts, self.verify = "not known", None, {}, None
        self.root_fd = self.lock_fd = None

    def close(self):
        for fd in (self.lock_fd, self.root_fd):
            if fd is not None:
                os.close(fd)
        self.root_fd = self.lock_fd = None

    def hook(self, name):
        if self.args.test_hook != name:
            return
        if name.startswith("kill"):
            os._exit(137)
        path = os.path.join(self.private, "project", self.plan["path"])
        if name in ("modify-before-exchange", "modify-before-restore"):
            # Another process changes the file in place: the same inode, other bytes.
            with open(path, "ab") as f:
                f.write(b"\n# changed by another process\n")
            return
        if name == "replace-before-exchange":
            # Another process puts another file in its place: another inode.
            with open(path + ".other", "wb") as f:
                f.write(self.plan["staged"])
            os.rename(path + ".other", path)
            return
        raise OSError(errno.EIO, f"test point {name}")

    def refuse(self, text):
        self.refusals.append(text)

    # --- what the tree and the run hold ------------------------------------------------

    def assess(self):
        """Every check, without writing: the lines to show, the refusals, the state of M-1
        (m1_verify) and the plan of an application or a restoration."""
        a, project = self.args, self.project
        if (a.run_folder, a.module, a.include) != (project.M1_RUN, project.M1_MODULE,
                                                   project.M1_INCLUDE):
            self.refuse("the run folder, module and include are not those of the mandate "
                        "(D-022): no other is authorised")
            return
        guard = project.load_guard(a.guard)
        found = guard.check_dir(self.private, repo=a.repo, git=a.git)
        if found:
            self.refuse(f"the private folder fails CP-1 ({len(found)} findings)")
            return
        try:
            self.root_fd = os.open(self.private, DIR_FLAGS)
            self.lock_fd = project.open_below(self.root_fd, ["project", project.CONFIG_DIR],
                                              create=False)
        except OSError:
            self.refuse("the configuration folder is not readable")
            return
        if not project.m1_lock(self.lock_fd, exclusive=self.mode != "check"):
            self.refuse("another M-1 tool, prepare or stage-config --check holds the lock: "
                        "try again once it ends")
            return
        try:
            folder = self.engine.RunFolder(os.path.join(self.logs, a.run_folder))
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
        pa, includes, problems, _ = project.project_a_inputs(a.git, a.source, a.commit)
        if problems:
            self.refuse("project A: the pinned commit is not readable in the clone")
            self.lines.append(f"  {'project A':<24} not readable")
            return
        if a.commit != project.PROJECT_A_COMMIT:
            self.lines.append(f"  {'commit':<24} not the pinned commit of C-a (a test)")
        self.pa, self.includes = pa, includes
        verify = self.verify = project.m1_verify(self.root_fd, blobs=pa, commit=a.commit)
        self.state = verify["state"]
        self.lines.append(f"  {'state':<24} {self.state} (kept originals but G-3 "
                          f"{verify['removals']}, journals of applications "
                          f"{verify['ever']}, interrupted {len(verify['unresolved'])})")
        if self.state == "not applied":
            try:
                tree = self.engine.ReadOnlyTree(os.path.join(self.private, "project"))
            except OSError:
                self.refuse("the project folder is not readable")
                return
            with tree:
                self.read_tree(tree, state)
        elif self.state == "applied":
            self.assess_applied()
        elif self.state == "interrupted":
            self.refuse("an application or a restoration of M-1 was interrupted: restore "
                        "first")
            self.plan_restore()
        elif self.state == "restored":
            self.refuse("M-1 was applied, then restored: a second removal needs a new "
                        "arbitration (D-022)")
        else:
            self.lines.append(f"  {'proof':<24} {len(verify['problems'])} problems")
            self.refuse("the state of M-1 does not match its proof: nothing is written; a "
                        "new arbitration is needed")

    def read_tree(self, tree, state):
        a, b2 = self.args, self.b2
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
        if rel is None or rel != self.verify["rel"]:
            self.refuse("the include is not a file M-1 may change")
            return
        blob = self.pa.get(rel)
        if blob is None:
            self.refuse("the include is not a file of option C-a")
            return
        out = {}
        status, staged, more = tree.read(path, b2.MAX_CONFIG_READ, out)
        if status != "ok" or more:
            self.refuse(f"the file is {status if status != 'ok' else 'large'}")
            return
        self.plan = {"path": path, "rel": rel, "blob": blob, "staged": staged,
                     "identity": out.get("identity")}
        self.assess_not_applied(result, staged, read, blob)

    def staged_findings(self):
        findings, _, _ = self.project.staged_findings(self.root_fd, self.pa, self.includes,
                                                      self.args.commit)
        return findings

    def assess_not_applied(self, result, staged, read, blob):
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
        check = self.staged_findings()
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

    def assess_applied(self):
        """The application, verified against its proof by m1_verify (the journal, the run,
        the manifest, the kept original compared with the pinned file), and the rest of the
        private copy against the pinned commit."""
        check = self.staged_findings()
        self.lines.append(f"  {'proof':<24} journal, run, include, kept original and line "
                          "verified")
        self.lines.append(f"  {'project A':<24} "
                          + ("pinned commit read; private copy as pinned but for G-3 and "
                             "M-1" if not check else f"not as pinned: {len(check)} findings"))
        if check:
            self.refuse("the private copy is not that of the pinned commit, but for G-3 and "
                        "one M-1")
        self.plan_restore()

    def plan_restore(self):
        """What a restoration needs, read now: the file, its kept original and the
        temporary files, with their identities. Without writing."""
        project, rel = self.project, self.verify["rel"]
        if rel is None or rel not in self.pa:
            self.plan = None
            return
        parts = ["project", project.CONFIG_DIR]
        out, kept_out = {}, {}
        status, staged = project.read_below(self.root_fd, parts + rel.split("/"), out=out)
        kept_status, kept = project.read_below(
            self.root_fd, parts + [project.M1_ORIGINALS] + rel.split("/"), out=kept_out)
        temporary, unreadable = [], []
        for name in project.files_below(self.root_fd, parts, unreadable) or []:
            if os.path.basename(name).startswith(".") and name.endswith(project.M1_TEMPORARY):
                tout = {}
                tstatus, _ = project.read_below(self.root_fd, parts + name.split("/"),
                                                out=tout)
                temporary.append((name, tstatus, tout.get("identity")))
        self.plan = {"path": f"config/{rel}", "rel": rel, "blob": self.pa[rel],
                     "staged": staged if status == "ok" else None,
                     "identity": out.get("identity"), "kept_status": kept_status,
                     "kept": kept, "kept_identity": kept_out.get("identity"),
                     "temporary": temporary, "unreadable": len(unreadable),
                     "restores": ([self.verify["applied"]] if self.verify["applied"] else [])
                     + self.verify["unresolved"]}

    # --- writing ------------------------------------------------------------------------

    def write_new(self, dir_fd, name, data, created, hook=None):
        """Creates `name` (O_EXCL, no link), records it in `created` with its identity
        before the first byte is written, so that a partial file is undone too, writes
        `data` and syncs it."""
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW |
                     os.O_CLOEXEC, 0o600, dir_fd=dir_fd)
        try:
            st = os.fstat(fd)
            created.append((dir_fd, name, (st.st_dev, st.st_ino)))
            if hook is not None and self.args.test_hook == hook:
                os.write(fd, data[:len(data) // 2])
                raise OSError(errno.EIO, f"test point {hook}")
            view = memoryview(data)
            while view:
                view = view[os.write(fd, view):]
            os.fsync(fd)
        finally:
            os.close(fd)

    def check_written(self, dir_fd, name, data, ident):
        status, read, found = self.project.read_regular(dir_fd, name)
        if status != "ok" or read != data or found[:2] != ident:
            raise OSError(errno.EIO, "a file written is not what was written")

    def journal(self, jfd, record, hook=None):
        record["updated"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        if hook is not None and self.args.test_hook == hook:
            raise OSError(errno.EIO, f"test point {hook}")
        temporary = "." + JOURNAL + ".tmp"
        try:
            os.unlink(temporary, dir_fd=jfd)
        except FileNotFoundError:
            pass
        self.write_new(jfd, temporary, json.dumps(record, indent=1).encode(), [])
        os.rename(temporary, JOURNAL, src_dir_fd=jfd, dst_dir_fd=jfd)
        os.fsync(jfd)

    def try_journal(self, jfd, record, phase, step):
        record["phase"] = phase
        record["steps"].append(step)
        try:
            self.journal(jfd, record)
            return True
        except OSError:
            return False

    def open_journal(self, phase, extra):
        """A new private journal folder, logs/m1-<UTC time>/, with its first record. When
        the record cannot be written, the folder is removed if it is empty; otherwise it is
        left, and every check calls the state interrupted."""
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
                raise Stop("too many journals in one second: try again; nothing was written")
            jfd = os.open(name, DIR_FLAGS, dir_fd=logs_fd)
            record = dict({"tool": "b2_m1", "version": VERSION, "decision": DECISION,
                           "phase": phase, "started": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                                    time.gmtime()),
                           "run_folder": self.args.run_folder, "module": self.args.module,
                           "include": self.args.include,
                           "file": "project/" + self.plan["path"],
                           "project_a_commit": self.args.commit,
                           "original_sha256": sha256(self.plan["blob"]), "steps": []},
                          **extra)
            try:
                self.journal(jfd, record, hook="fail-journal-start")
            except OSError:
                os.close(jfd)
                try:
                    os.rmdir(name, dir_fd=logs_fd)
                except OSError:
                    raise Stop(f"the journal could not be written; its folder {name} is left:"
                               " every check calls the state interrupted until --restore") \
                        from None
                raise Stop("the journal could not be written: nothing was written") from None
        finally:
            os.close(logs_fd)
        return name, jfd, record

    def still_the_file(self, folder_fd, name, expected, ident):
        """The file is still, by identity and content, the one the checks read."""
        status, data, found = self.project.read_regular(folder_fd, name)
        return status == "ok" and found == ident and data == expected

    def undo(self, created):
        """Removes the files this command created, each only if it is still the file it
        created (same device and inode, a regular file): never anything else. Returns
        (removed, failed); failed counts the files that are not checked gone."""
        removed = failed = 0
        for dir_fd, entry, ident in reversed(created):
            try:
                st = os.stat(entry, dir_fd=dir_fd, follow_symlinks=False)
            except FileNotFoundError:
                continue
            except OSError:
                failed += 1
                continue
            if not stat.S_ISREG(st.st_mode) or (st.st_dev, st.st_ino) != ident:
                failed += 1
                continue
            try:
                os.unlink(entry, dir_fd=dir_fd)
                removed += 1
            except OSError:
                failed += 1
        for dir_fd, _, _ in created:
            try:
                os.fsync(dir_fd)
            except OSError:
                failed += 1
        for dir_fd, entry, ident in created:
            try:
                st = os.stat(entry, dir_fd=dir_fd, follow_symlinks=False)
                if (st.st_dev, st.st_ino) == ident:
                    failed += 1
            except FileNotFoundError:
                pass
            except OSError:
                failed += 1
        return removed, failed

    def apply(self):
        plan, project = self.plan, self.project
        *parents, base = plan["path"].split("/")
        *kept_parents, kept_base = (["config", project.M1_ORIGINALS] + plan["rel"].split("/"))
        name, jfd, record = self.open_journal("started", {
            "line": plan["info"]["line"], "copy_sha256": sha256(plan["copy"]),
            "file_sha256_before": sha256(plan["staged"]), "exchange": "renameat2"})
        project_fd = os.open(os.path.join(self.private, "project"), DIR_FLAGS)
        created, fds, exchanged = [], [], False
        temporary = "." + base + project.M1_TEMPORARY
        why = "a write failed"
        try:
            kept_fd = project.open_below(project_fd, kept_parents, create=True)
            fds.append(kept_fd)
            self.write_new(kept_fd, kept_base, plan["blob"], created, hook="fail-original")
            self.check_written(kept_fd, kept_base, plan["blob"], created[-1][2])
            record["steps"].append("original kept")
            self.journal(jfd, record)
            self.hook("kill-after-original")
            folder_fd = project.open_below(project_fd, parents, create=False)
            fds.append(folder_fd)
            self.write_new(folder_fd, temporary, plan["copy"], created, hook="fail-temporary")
            self.check_written(folder_fd, temporary, plan["copy"], created[-1][2])
            record["steps"].append("copy written")
            self.journal(jfd, record)
            self.hook("kill-after-temporary")
            if self.args.test_hook == "fail-undo":
                # Another process puts a file of its own in the place of the kept original:
                # the undoing must not remove it, and must not claim to have undone.
                other = os.path.join(self.private, "project", "config",
                                     project.M1_ORIGINALS, plan["rel"])
                with open(other + ".x", "wb") as f:
                    f.write(plan["blob"])
                os.rename(other + ".x", other)
                raise OSError(errno.EIO, "test point fail-undo")
            if not self.still_the_file(folder_fd, base, plan["staged"], plan["identity"]):
                why = "the file changed between the checks and the replacement"
                raise Stop(why)
            self.hook("modify-before-exchange")
            self.hook("replace-before-exchange")
            self.hook("fail-exchange")
            exchange(folder_fd, temporary, base)
            exchanged = True
            # The file replaced is now at the temporary name: it must be the one the checks
            # read, or another process changed it, and the exchange is undone.
            status, old, ident = project.read_regular(folder_fd, temporary)
            if status != "ok" or ident != plan["identity"] or old != plan["staged"]:
                exchange(folder_fd, temporary, base)
                exchanged = False
                why = "the file changed between the checks and the replacement"
                raise Stop(why)
            self.check_written(folder_fd, base, plan["copy"], created[-1][2])
            self.hook("fail-after-exchange")
            self.hook("kill-after-exchange")
            # The file replaced, byte for byte the kept original, is removed.
            st = os.stat(temporary, dir_fd=folder_fd, follow_symlinks=False)
            if (st.st_dev, st.st_ino) != ident[:2]:
                raise OSError(errno.EIO, "the file replaced changed")
            os.unlink(temporary, dir_fd=folder_fd)
            os.fsync(folder_fd)
            created = [c for c in created if c[1] != temporary]
            record["steps"].append("file exchanged, the file replaced removed")
            record["phase"] = "applied"
            self.journal(jfd, record, hook="fail-journal-applied")
        except (OSError, Stop) as exc:
            if exchanged:
                written = self.try_journal(jfd, record, "interrupted",
                                           f"stopped after the exchange: {type(exc).__name__}")
                raise Stop("the file was exchanged, but the application is not complete"
                           + ("" if written else ", and the journal could not say so")
                           + f": the state is interrupted; prepare and every check refuse "
                           f"until --restore; journal {name}") from None
            removed, failed = self.undo(created)
            if failed:
                self.try_journal(jfd, record, "interrupted",
                                 f"stopped: {type(exc).__name__}; not undone: {failed}")
                raise Stop(f"{why}, and {failed} written file(s) could not be checked "
                           f"removed: not rolled back; the state is interrupted; prepare "
                           f"and every check refuse until --restore; journal {name}") from None
            if not self.try_journal(jfd, record, "rolled back",
                                    f"stopped: {type(exc).__name__}; undone and checked: "
                                    f"{removed}"):
                raise Stop(f"{why}: the files written were removed and checked, but the "
                           f"journal could not say so: every check calls the state "
                           f"interrupted until --restore; journal {name}") from None
            raise Stop(f"{why}: nothing is left changed (checked; {removed} written file(s) "
                       f"removed); journal {name}") from None
        finally:
            for fd in fds:
                os.close(fd)
            os.close(project_fd)
            os.close(jfd)
        return name

    def move_into(self, src_fd, entry, jfd, dest, ident):
        """Moves `entry` into the journal folder, under `dest`, kept: by a rename, or, on
        another file system, a copy checked, then the removal of the entry if it is still
        the file read."""
        try:
            os.rename(entry, dest, src_dir_fd=src_fd, dst_dir_fd=jfd)
            return
        except OSError as exc:
            if exc.errno != errno.EXDEV:
                raise
        status, data, found = self.project.read_regular(src_fd, entry)
        if status != "ok" or found != ident:
            raise OSError(errno.EIO, "the file to keep changed")
        created = []
        self.write_new(jfd, dest, data, created)
        self.check_written(jfd, dest, data, created[-1][2])
        st = os.stat(entry, dir_fd=src_fd, follow_symlinks=False)
        if (st.st_dev, st.st_ino) != ident[:2]:
            raise OSError(errno.EIO, "the file to keep changed")
        os.unlink(entry, dir_fd=src_fd)

    def restore_checks(self):
        """A restoration never overwrites a change of another process: the file must be
        the pinned file or its M-1 copy (one canonical seed line less); the kept original,
        if any, the pinned file. Every entry must be readable."""
        plan, project = self.plan, self.project
        if plan is None:
            return "the file of the mandate is not known"
        if plan["staged"] is None or plan["identity"] is None:
            return "the file is not readable"
        if plan["unreadable"] or any(status != "ok" for _, status, _ in plan["temporary"]):
            return "a temporary file or a folder is not readable"
        if plan["kept_status"] not in ("ok", "absent"):
            return f"the kept original is {plan['kept_status']}"
        if plan["kept_status"] == "ok" and plan["kept"] != plan["blob"]:
            return "the kept original is not the pinned file"
        if plan["staged"] != plan["blob"]:
            problems, _ = project.m1_check(plan["blob"], plan["staged"])
            if problems:
                return "the file is neither the pinned file nor its M-1 copy"
        return None

    def restore(self):
        """The pinned file back in place, by an exchange whose replaced file is checked to
        be the one read, then every trace of M-1 (the file replaced, the kept original, the
        temporary files) moved into a new journal folder: nothing is deleted, nothing is
        overwritten."""
        plan, project = self.plan, self.project
        problem = self.restore_checks()
        if problem:
            raise Stop(f"{problem}: nothing is written or moved")
        *parents, base = plan["path"].split("/")
        kept_parts = ["config", project.M1_ORIGINALS] + plan["rel"].split("/")
        name, jfd, record = self.open_journal("restore started",
                                              {"restores": plan["restores"]})
        project_fd = os.open(os.path.join(self.private, "project"), DIR_FLAGS)
        fds, created, exchanged = [], [], False
        try:
            folder_fd = project.open_below(project_fd, parents, create=False)
            fds.append(folder_fd)
            for index, (entry, _, ident) in enumerate(plan["temporary"]):
                tparents, tbase = entry.rsplit("/", 1) if "/" in entry else ("", entry)
                tfd = project.open_below(project_fd, ["config"] + (tparents.split("/")
                                                                   if tparents else []),
                                         create=False)
                fds.append(tfd)
                self.move_into(tfd, tbase, jfd, f"temporary-{index}", ident)
                record["steps"].append("a temporary file kept in the journal")
                self.journal(jfd, record)
            if plan["staged"] != plan["blob"]:
                temporary = "." + base + project.M1_TEMPORARY
                self.write_new(folder_fd, temporary, plan["blob"], created)
                self.check_written(folder_fd, temporary, plan["blob"], created[-1][2])
                if not self.still_the_file(folder_fd, base, plan["staged"], plan["identity"]):
                    raise Stop("the file changed between the checks and the restoration")
                self.hook("modify-before-restore")
                exchange(folder_fd, temporary, base)
                exchanged = True
                status, old, ident = project.read_regular(folder_fd, temporary)
                if status != "ok" or ident != plan["identity"] or old != plan["staged"]:
                    exchange(folder_fd, temporary, base)
                    exchanged = False
                    raise Stop("the file changed between the checks and the restoration")
                created = []
                os.fsync(folder_fd)
                self.move_into(folder_fd, temporary, jfd, "file-before-restore", ident)
                os.fsync(folder_fd)
                record["steps"].append("file restored; the file replaced kept in the journal")
                self.journal(jfd, record)
            if plan["kept_status"] == "ok":
                kept_fd = project.open_below(project_fd, kept_parts[:-1], create=False)
                fds.append(kept_fd)
                self.hook("fail-restore-move")
                self.move_into(kept_fd, kept_parts[-1], jfd, "original-kept",
                               plan["kept_identity"])
                os.fsync(kept_fd)
                record["steps"].append("the kept original moved to the journal")
            record["phase"] = "restored"
            self.journal(jfd, record)
        except (OSError, Stop) as exc:
            undone = ""
            if created and not exchanged:
                _, failed = self.undo(created)
                undone = "" if not failed else f"; {failed} file(s) not checked removed"
            self.try_journal(jfd, record, "restore stopped",
                             f"stopped: {type(exc).__name__}{undone}")
            reason = str(exc) if isinstance(exc, Stop) else "a step failed"
            raise Stop(f"the restoration stopped ({reason}): nothing was deleted or "
                       f"overwritten; the state is interrupted; run --restore again; "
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
                    "(docs/J2_B2_M1.md). Only for the run folder, module and include of "
                    "the mandate.")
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
                        help=f"the run folder of the mandate, {project.M1_RUN}")
    parser.add_argument("--module", type=int, required=True,
                        help=f"the module of the mandate, {project.M1_MODULE}")
    parser.add_argument("--include", type=int, required=True,
                        help=f"the include of the mandate, {project.M1_INCLUDE}")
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
    tool = M1(args, engine, compare, project, b2, mode)
    print(f"fifa2010wc B2 M-1 ({DECISION}), {mode}: fixed categories and counts only; no "
          "address, key, name, path, value or hash is shown")
    try:
        return run(tool, mode)
    finally:
        tool.close()


def run(tool, mode):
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
                  "nothing was deleted; run --restore again", file=sys.stderr)
            return 1
        print(f"M-1: restored: the file is that of project A again; the kept original and "
              f"every file replaced or left are in the journal {name}")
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
        print(f"error: the application stopped on an unexpected {type(exc).__name__}; "
              "check the state with the tool before anything else", file=sys.stderr)
        return 1
    print(f"M-1: applied: one line removed, the original kept next to the one of G-3; "
          f"journal {name}. Check it with `stage-config --check` and `prepare`")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
