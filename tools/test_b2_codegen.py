#!/usr/bin/env python3
"""Tests of tools/b2_codegen.py (J2 step B2, docs/J2_B2_COMPATIBILITY.md), on synthetic
folders only.

No disc image, no module and no game file is used. game/ holds a few lines of text named
like the two modules, the configuration of "project A" is made of obviously synthetic
addresses, and `rexglue codegen` is a small Python script that writes outputs and a log in
the formats of ReXGlue v0.11.0 (the formats address_compare.py reads). The fixture of the
B1 tests is reused as it is: the same synthetic machine, fake bubblewrap, journal, store
closure and private_guard (tools/test_b1_extract.py). RealSandboxTest runs the real
bubblewrap where the machine allows it. The Nix check b2-codegen-selftest also runs the
real `rexglue codegen` on a synthetic project, in the real sandbox.

Run: python3 -I tools/test_b2_codegen.py, as an unprivileged user, with TMPDIR outside
/tmp for RealSandboxTest.
"""

import importlib.util
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
B2_TOOL = os.path.join(HERE, "b2_codegen.py")
TEMPLATE = os.path.join(ROOT, "config", "private-template", "wc2010_manifest.toml")
B2_PROOF_DIR = "b2-rehearse-20000101T000000Z"


def load(path, name):
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


t1 = load(os.path.join(HERE, "test_b1_extract.py"), "test_b1_extract")
b1 = t1.b1
b2 = load(B2_TOOL, "b2_codegen")
b2_compare = load(os.path.join(HERE, "address_compare.py"), "address_compare")
B2 = b2.make_profile(b1, b2_compare,
                     load(os.path.join(HERE, "private_project.py"), "private_project"))
SENTINEL = t1.SENTINEL

# The fake `rexglue codegen`. It records its arguments, working folder, core size limit and
# environment in the run folder, then follows the plan, in the formats of ReXGlue v0.11.0
# (docs/J2_B2_COMPATIBILITY.md §6): in each output folder the ten outputs of a module and a
# codegen.stamp that lists them; in the folder of the entry module codegen.d (the inputs:
# modules, manifest, configurations included, transitively), codegen.build.stamp and the
# module registry; the `Codegen summary` line in the log; the rewrite of
# [project].sdk_version after a success. It can also misbehave: write in game/,
# project/config/, project/ or outside, change a file at constant size and mtime, change the
# manifest, leave out or spoil an output, list another input, write a partial, truncated or
# empty log, crash or hang.
FAKE_CODEGEN = r'''
import errno, hashlib, json, os, resource, signal, sys, time, tomllib
plan = json.loads(os.environ["B1_FAKE_PLAN_JSON"]) if "B1_FAKE_PLAN_JSON" in os.environ \
    else json.load(open(os.environ["B1_FAKE_PLAN"]))
args = sys.argv[1:]
run_dir = os.environ["REX_APP_LOG_ROOT"]
record = {"argv": args, "cwd": os.getcwd(),
          "core": list(resource.getrlimit(resource.RLIMIT_CORE)), "attempts": {}}
def save():
    with open(os.path.join(run_dir, "fake-record.json"), "w") as f:
        json.dump(record, f)
save()
if args[:4] != ["--log-level", "info", "--log-file", args[3]] or args[4] != "codegen":
    sys.exit(106)
log_path, manifest = args[3], args[5]
base = os.path.dirname(manifest)
with open(manifest, "rb") as f:
    table = tomllib.load(f)
binaries = [table["entrypoint"]] + table.get("modules", [])
INFO = "[2026-11-27 12:00:00.000] [rexglue] [info] "
log = open(log_path, "a")
log.write(INFO + "Recompiling wc2010\n")
for line in plan.get("log_lines", []):
    log.write(line + "\n")
errors = plan.get("unresolved", 0) + plan.get("millicode", 0)
details = ([f"  bl 0x8200{i:04X} from 0x8210{i:04X} has a target in no function"
            for i in range(plan.get("unresolved", 0))]
           + [f"  bl 0x8300{i:04X} from 0x8310{i:04X} is inside a millicode run, off its "
              "entries" for i in range(plan.get("millicode", 0))])
# ReXGlue v0.11.0 writes the detail of the errors to the log (analyze.cpp:100-130) and the
# `Validation failed` summary to stderr only, on the Failed line (phase_validate.cpp:197-200,
# main.cpp:146-153). A partial log loses an error line.
for line in details[:-1] if plan.get("partial_log") else details:
    log.write(line + "\n")
summary = (f"Validation failed: {plan.get('unresolved', 0)} unresolved calls, "
           f"{plan.get('millicode', 0)} millicode errors")
if errors and plan.get("summary_in_log"):
    log.write("[error] " + plan.get("log_summary", summary) + "\n")
log.close()
# stderr in the formats of ui/progress.cpp (not a terminal): the modules are analysed one
# after the other, each through its phases, and the first failure ends the run.
names = plan.get("stderr_names") or [os.path.basename(b["file_path"]) for b in binaries]
stderr = ["ReXGlue v0.11.0.0-dev.unknown Recompilation Toolkit", "", "  Project:  wc2010",
          "", "Recompiling wc2010"]
failing = plan.get("fail_module", 0) if errors or plan.get("fail_reason") else None
for index, name in enumerate(names):
    stderr.append(f"  start  {name}")
    for phase in ("Register", "Scan", "Discover", "GapFill", "Merge", "Validate"):
        if phase == "Validate" and plan.get("no_validate_line") == index:
            continue
        stderr.append(f"  phase  {name}: {phase}")
        if index == failing and plan.get("fail_reason") and phase == plan["fail_phase"]:
            break
    if index == failing:
        stderr.append(f"Failed: {plan.get('fail_reason') or summary} (after 1.0s)")
        break
def write_stderr(lines):
    if plan.get("no_stderr"):
        return
    text = "".join(line + "\n" for line in lines)
    sys.stderr.write(text[:-8] if plan.get("cut_stderr") else text)
    sys.stderr.flush()
if plan.get("fail_reason"):
    with open(log_path, "a") as log:
        log.write(f"[2026-11-27 12:00:01.000] [codegen] [error] Analysis failed for "
                  f"'{names[failing].split('.')[0]}'\n")
    write_stderr(stderr)
    sys.exit(1)
def attempt(name, action):
    try:
        action()
        record["attempts"][name] = "written"
    except OSError as exc:
        record["attempts"][name] = errno.errorcode.get(exc.errno, str(exc.errno))
for path in plan.get("write_outside", []):
    def action(path=path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write("written outside\n")
    attempt(path, action)
if plan.get("modify_module"):
    def action():
        with open(os.path.join(base, "..", "game", "default.xex"), "a") as f:
            f.write("changed\n")
    attempt("module", action)
if plan.get("modify_config"):
    def action():
        with open(os.path.join(base, "config", "default.toml"), "a") as f:
            f.write("# changed\n")
    attempt("config", action)
for rel in plan.get("same_stat", []):
    # One byte changed, the size and the modification time kept.
    def action(path=os.path.normpath(os.path.join(base, rel))):
        st = os.stat(path)
        with open(path, "r+b") as f:
            data = f.read()
            f.seek(0)
            f.write(bytes([data[0] ^ 1]) + data[1:])
        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))
    attempt(rel, action)
save()
if plan.get("sleep"):
    time.sleep(plan["sleep"])
if plan.get("signal"):
    os.kill(os.getpid(), getattr(signal, "SIG" + plan["signal"]))
if errors:
    write_stderr(stderr)
    sys.exit(1)
for name in names:
    stderr += [f"  start  {name}", f"  phase  {name}: Write"]
    if plan.get("write_failed"):
        stderr.append(f"Failed: Write failed for '{name}' (after 2.0s)")
        write_stderr(stderr)
        sys.exit(1)
    stderr.append(f"  done   {name} (1.0s)")
def consumed(tbl, folder, chain):
    found = []
    for include in tbl.get("includes", []):
        path = os.path.realpath(os.path.join(folder, include))
        if path in chain:
            continue
        with open(path, "rb") as f:
            sub = tomllib.load(f)
        found += [path] + consumed(sub, os.path.dirname(path), chain + [path])
    return found
def escape(path):
    return path.replace("$", "$$").replace(" ", "\\ ").replace("#", "\\#")
SUFFIXES = ("_pch.h", "_funcs.h", "_init.h", "_init.cpp", "_register.cpp", "_funcs.0.h",
            "_recomp.0.cpp")
fingerprints, inputs, listed = [], [], 0
for index, binary in enumerate(binaries):
    if plan.get("no_outputs"):
        break
    out = os.path.normpath(os.path.join(base, binary["out_directory_path"]))
    # Every binary takes the project name as prefix (src/codegen/manifest.cpp:59).
    names = [table["project"]["name"] + s for s in SUFFIXES] + [
        "sources.cmake", "codegen.partition.json", "codegen.mmio.json"]
    for name in names:
        with open(os.path.join(out, name), "w") as f:
            if name.endswith("_init.cpp"):
                f.write("const PPCFuncMapping kPPCFuncMappings[] = {\n"
                        "\t{ 0x82000000, sub_82000000 },\n\t{ 0, nullptr }\n};\n")
            else:
                f.write("// synthetic output\n")
    module_inputs = [base + "/" + binary["file_path"], manifest] + consumed(binary, base, [])
    fingerprint = hashlib.sha256(json.dumps([names, module_inputs]).encode()).hexdigest()
    with open(os.path.join(out, "codegen.stamp"), "w") as f:
        if plan.get("bad_stamp") == index:
            f.write("not a stamp\n")
        elif plan.get("no_stamp") != index:
            json.dump({"version": 1, "fingerprint": fingerprint, "outputs": sorted(names)},
                      f, indent=2)
    if plan.get("no_stamp") == index:
        os.unlink(os.path.join(out, "codegen.stamp"))
    if plan.get("missing_output") == index:
        os.unlink(os.path.join(out, names[6]))
    fingerprints.append(fingerprint)
    inputs += module_inputs
    listed += len(names)
entry = os.path.normpath(os.path.join(base, binaries[0]["out_directory_path"]))
if not plan.get("no_outputs"):
    listing = sorted(set(inputs)) + plan.get("depfile_extra", [])
    if plan.get("depfile_skip_configs"):
        listing = [p for p in listing if not p.endswith(".toml") or p == manifest]
    build_stamp = os.path.join(entry, "codegen.build.stamp")
    with open(os.path.join(entry, "codegen.d"), "w") as f:
        f.write(escape(build_stamp) + ":" + "".join(" \\\n  " + escape(p) for p in listing)
                + "\n")
    with open(build_stamp, "w") as f:
        f.write("".join(fp + "\n" for fp in fingerprints[::-1 if plan.get("swap_build")
                                                         else 1]))
    for name in ("module_registry.cpp", "dll_targets.cmake"):
        if plan.get("no_registry") != name:
            with open(os.path.join(entry, name), "w") as f:
                f.write("// synthetic registry\n")
    if plan.get("unlisted"):
        with open(os.path.join(entry, "stray.txt"), "w") as f:
            f.write("not listed\n")
    if plan.get("leave_link"):
        os.symlink("/etc/passwd", os.path.join(entry, "link"))
    if plan.get("unreadable_dir"):
        os.mkdir(os.path.join(entry, "hidden"))
        os.chmod(os.path.join(entry, "hidden"), 0)
written = listed + 2 + plan.get("summary_offset", 0)
with open(log_path, "a") as log:
    if not plan.get("truncated_log"):
        log.write(INFO + f"Codegen summary: {written} written, 0 unchanged, 0 deleted, "
                  "0 module(s) up to date\n")
if plan.get("empty_log"):
    open(log_path, "w").close()
if plan.get("cut_log"):
    with open(log_path, "rb+") as f:
        f.truncate(os.path.getsize(log_path) - 1)
with open(manifest) as f:
    text = f.read()
text = text.replace('sdk_version = "0.11.0"', 'sdk_version = "0.11.0"  # rewritten', 1)
if plan.get("change_manifest"):
    text = text.replace('name = "wc2010"', 'name = "other"', 1)
tmp = manifest + ".tmp"
with open(tmp, "w") as f:
    f.write(text)
os.rename(tmp, manifest)
if plan.get("extra_project_file"):
    def action():
        with open(os.path.join(base, "stray.toml"), "w") as f:
            f.write("\n")
    attempt("project", action)
    save()
write_stderr(stderr + ["  start  project::module_registry", "  done   project phase",
                       "Done in 3.0s."] + (["Failed: Write failed for 'x' (after 3.0s)"]
                                          if plan.get("failed_after_success") else []))
sys.exit(int(plan.get("exit", 0)))
'''

GAME_TREE = {
    "default.xex": "synthetic entry module, not a XEX\n",
    "fifadllzf.xex": "synthetic second module, not a XEX\n",
    "media": {"a.txt": "a\n", "sub": {"b.txt": "b\n"}},
}
# Synthetic configuration of "project A": made-up addresses, not those of any game.
TEST_CONFIG = {
    "default.toml": '[functions]\n0x82000010 = {}\n0x82000020 = {}\n',
    "fifadllzf.toml": ('setjmp_address = 0x82100000\nlongjmp_address = 0x82100040\n'
                       '[functions]\n0x82100080 = {}\n'),
}
# Derogation G-3 (D-021): the kept original of default.toml, with its function_table_base
# line (a made-up value); config/default.toml is that file less the line.
G3_ORIGINAL = "function_table_base = 0x8C100000\n" + TEST_CONFIG["default.toml"]


def read_text(path):
    with open(path) as f:
        return f.read()


def write_tree(folder, tree):
    for name, value in tree.items():
        path = os.path.join(folder, name)
        if isinstance(value, dict):
            os.mkdir(path)
            write_tree(path, value)
        else:
            with open(path, "w") as f:
                f.write(value)


class B2Fixture(t1.Fixture):
    """The B1 fixture, after B1: game/ holds the PB-1 tree of the test reference, project/
    holds the copy of the A5 template with the synthetic test configuration included, and
    generated/ holds the two empty output folders."""

    def setUp(self):
        super().setUp()
        write_script = t1.write_script
        write_script(os.path.join(self.sdk, "bin", "rexglue"), FAKE_CODEGEN)
        write_tree(self.game, GAME_TREE)
        self.tree = GAME_TREE
        self.write_reference(t1.reference_for(GAME_TREE))
        self.project = os.path.join(self.private, "project")
        os.mkdir(self.project, 0o700)
        os.mkdir(os.path.join(self.project, "config"), 0o700)
        for name, text in TEST_CONFIG.items():
            with open(os.path.join(self.project, "config", name), "w") as f:
                f.write(text)
        os.mkdir(os.path.join(self.project, "config", "original"), 0o700)
        with open(os.path.join(self.project, "config", "original", "default.toml"), "w") as f:
            f.write(G3_ORIGINAL)
        self.manifest = os.path.join(self.project, "wc2010_manifest.toml")
        self.write_manifest()
        for name in ("default", "fifadllzf"):
            os.mkdir(os.path.join(self.private, "generated", name), 0o700)
        self.plan["probe_results"] = [{"name": n, "ok": True, "detail": ""}
                                      for n in B2.probe_checks()]
        self.write_proof()

    def write_manifest(self, includes=True, extra=""):
        with open(TEMPLATE) as f:
            text = f.read()
        if includes:
            text = text.replace('out_directory_path = "../generated/default"\nincludes = []',
                                'out_directory_path = "../generated/default"\n'
                                'includes = ["config/default.toml"]', 1)
            text = text.replace('out_directory_path = "../generated/fifadllzf"\n'
                                'includes = []',
                                'out_directory_path = "../generated/fifadllzf"\n'
                                'includes = ["config/fifadllzf.toml"]', 1)
        with open(self.manifest, "w") as f:
            f.write(text + extra)

    def argv(self, command, *extra):
        argv = super().argv(command, *extra)
        return [argv[0], "-I", B2_TOOL] + argv[3:]

    def run_dirs(self):
        return sorted(os.path.join(self.logs, name) for name in os.listdir(self.logs)
                      if name.startswith("b2-") and name != B2_PROOF_DIR)

    def remove_proof(self):
        shutil.rmtree(os.path.join(self.logs, B2_PROOF_DIR), ignore_errors=True)

    def write_proof(self, state_changes=None, proved_at=None, profile=None, **changes):
        """A completed B2 rehearsal holding the proof of option B, bound to the B2 profile
        (or to `profile`)."""
        if not hasattr(self, "project"):
            return  # the B1 fixture calls this before game/ and project/ exist
        profile = profile or B2
        folder = os.path.join(self.logs, f"{profile.name}-rehearse-20000101T000000Z")
        os.makedirs(folder, exist_ok=True)
        ctx = types.SimpleNamespace(profile=profile, args=types.SimpleNamespace(
            core_pattern_file=self.core_pattern, suid_dumpable_file=self.suid,
            bwrap=self.bwrap, store_closure=self.closure))
        identity = b1.proof_identity(ctx)
        identity.update(changes)
        state = {"tool_version": b1.TOOL_VERSION, "command": "rehearse",
                 "phase": "complete", "controls_clean": True, "evidence_incomplete": [],
                 "core_proof": dict(identity, result="validated",
                                    proved_at=time.time() if proved_at is None
                                    else proved_at)}
        state.update(state_changes or {})
        b1.write_state(folder, state)

    def fake_rexglue_pids(self):
        pids = []
        for entry in os.listdir("/proc"):
            if entry.isdigit():
                try:
                    with open(f"/proc/{entry}/cmdline", "rb") as f:
                        if self.sdk.encode() in f.read():
                            pids.append(int(entry))
                except OSError:
                    pass
        return pids

    def outputs(self):
        found = []
        for top, dirs, files in os.walk(os.path.join(self.private, "generated")):
            found += [os.path.relpath(os.path.join(top, n), self.private) for n in files]
        return sorted(found)


class PrepareTest(B2Fixture):
    def test_prepare_passes_and_writes_nothing(self):
        before = t1.snapshot(self.w, skip=(self.records,))
        self.assertEqual(self.tool("prepare"), 0, self.output)
        self.assertEqual(t1.snapshot(self.w, skip=(self.records,)), before)
        self.assertIn("fifa2010wc B2 summary", self.output)
        for line in ("game-tree            ok                game_files 4, game_directories 2, "
                     "game_anomalies 0, game_modules_match True",
                     "project              ok                manifest_findings 0, "
                     "output_folders 2, output_folders_empty True, project_entries_ok True",
                     "test-config          ok                config_files 2, "
                     "binary_config_files 2, shared_config_files 0, config_tree_files 3, "
                     "config_unused_files 1, include_depth 1, hook_files 0, template_dirs 0, "
                     "function_entries 3, crt_entries 2, table_base_settings 0, "
                     "timeout_seconds 7200, g3_original_present True, g3_derogation_ok True",
                     "resources            ok                memory_total_mib ",
                     "store-closure        ok"):
            self.assertIn(line, self.output)
        self.assert_shareable(self.output)
        self.assertNotIn("0x82", self.output)

    def test_game_must_be_the_pb1_tree(self):
        """game/ is an input: it must still be the tree PB-1 validated."""
        cases = (("extra file", lambda: self.write_text(os.path.join(self.game, "x"), "x")),
                 ("module changed", lambda: self.write_text(
                     os.path.join(self.game, "default.xex"), "other\n")),
                 ("a .xexp", lambda: self.write_text(
                     os.path.join(self.game, "default.xexp"), "patch\n")))
        for name, change in cases:
            with self.subTest(name=name):
                with open(os.path.join(self.game, "default.xex")) as f:
                    original = f.read()
                change()
                self.assertEqual(self.tool("run"), 1)
                self.assertTrue("finding game-tree-differs" in self.output or
                                "finding xexp-present" in self.output, self.output)
                self.assertIsNone(self.recorded())
                for path in ("x", "default.xexp"):
                    if os.path.exists(os.path.join(self.game, path)):
                        os.unlink(os.path.join(self.game, path))
                self.write_text(os.path.join(self.game, "default.xex"), original)
        self.assertEqual(self.tool("prepare"), 0, self.output)

    def test_unreadable_entries_are_findings(self):
        """An entry the survey cannot read is a finding, not an entry left out: in game/ it
        breaks the PB-1 figures, in project/config/ it makes the inventory incomplete."""
        for folder, code in ((os.path.join(self.game, "media", "sub"), "game-tree-differs"),
                             (os.path.join(self.project, "config", "extra"),
                              "tree-unreadable")):
            with self.subTest(folder=folder):
                os.makedirs(folder, exist_ok=True)
                os.chmod(folder, 0)
                self.addCleanup(lambda folder=folder: os.path.isdir(folder) and
                                os.chmod(folder, 0o700))
                self.assertEqual(self.tool("run"), 1)
                self.assertIn(f"finding {code}", self.output)
                self.assertIsNone(self.recorded())
                if folder.endswith("extra"):
                    # The state of M-1 (D-022) is not known either: a finding, not a crash.
                    self.assertEqual(self.tool("prepare"), 1)
                    self.assertIn("finding m1-derogation-invalid", self.output)
                    self.assertNotIn("Traceback", self.output)
                os.chmod(folder, 0o700)
                if folder.endswith("extra"):
                    os.rmdir(folder)
        self.assertEqual(self.tool("prepare"), 0, self.output)

    def test_manifest_outputs_and_test_config(self):
        cases = (("invalid manifest", lambda: self.write_manifest(
                     extra='\n[[modules]]\nguest_path = "x"\nfile_path = "/etc/passwd"\n'
                           'out_directory_path = "../generated/x"\n'), "manifest-invalid"),
                 ("output not empty", lambda: self.write_text(
                     os.path.join(self.private, "generated", "default", "old.cpp"), "x"),
                  "generated-not-empty"),
                 ("app configuration", lambda: self.write_text(
                     os.path.join(self.private, "app", "rexglue.toml"), ""),
                  "app-config-present"),
                 ("no test configuration", lambda: self.write_manifest(includes=False),
                  "test-config-absent"),
                 ("another file in project/", lambda: self.write_text(
                     os.path.join(self.project, "notes.toml"), ""),
                  "project-unexpected-entry"))
        os.makedirs(os.path.join(self.private, "app"), exist_ok=True)
        for name, change, code in cases:
            with self.subTest(name=name):
                change()
                self.assertEqual(self.tool("run"), 1)
                self.assertIn(f"finding {code}", self.output)
                self.assertIsNone(self.recorded())
                self.write_manifest()
                for path in ("generated/default/old.cpp", "app/rexglue.toml",
                             "project/notes.toml"):
                    if os.path.exists(os.path.join(self.private, path)):
                        os.unlink(os.path.join(self.private, path))
        self.assertEqual(self.tool("prepare"), 0, self.output)

    def test_without_test_configuration_rehearse_still_runs(self):
        """The test input of project A is needed to generate, not to rehearse."""
        self.write_manifest(includes=False)
        self.remove_proof()
        self.assertEqual(self.tool("rehearse"), 1)
        report = self.report()
        self.assertEqual(sorted(set(self.codes(report))),
                         ["core-proof-missing", "test-config-absent"])
        self.assertTrue(self.step(report, "core-probe")["facts"]["proof_acquired"])


class ConfigInputsTest(B2Fixture):
    """Review 7220519596, point 1: the configuration inputs codegen consumes are
    inventoried, transitively, must lie in project/config/, and must not change."""

    def config(self, name, text):
        path = os.path.join(self.project, "config", name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        return path

    def test_transitive_includes_are_inventoried_and_listed_by_codegen(self):
        self.config("fifadllzf.toml", 'includes = ["common/base.toml"]\n' +
                    TEST_CONFIG["fifadllzf.toml"])
        self.config("common/base.toml", 'includes = ["more.toml"]\n'
                    '[functions]\n0x82000030 = {}\n')
        self.config("common/more.toml", "[functions]\n0x82000040 = {}\n")
        self.config("unused.txt", "notes\n")
        self.assertEqual(self.tool("run"), 0, self.output)
        report = self.report()
        facts = self.step(report, "test-config")["facts"]
        self.assertEqual((facts["config_files"], facts["binary_config_files"],
                          facts["include_depth"], facts["config_tree_files"],
                          facts["config_unused_files"], facts["function_entries"]),
                         (4, 4, 3, 6, 2, 5))
        inputs = self.step(report, "codegen-inputs")["facts"]
        self.assertEqual((inputs["depfile_found"], inputs["unexpected_inputs"],
                          inputs["configs_not_in_depfile"]), (True, 0, 0))
        self.assertNotIn("0x82", self.summary())

    def test_inputs_must_stay_in_config_and_be_valid(self):
        outside = os.path.join(self.private, "app", "x.toml")
        os.makedirs(os.path.dirname(outside), exist_ok=True)
        self.write_text(outside, "[functions]\n")
        target = self.config("real.toml", "[functions]\n")
        cases = (
            ("include outside", '"../app/x.toml"', None, "config-outside"),
            ("include through a link", '"config/link.toml"',
             lambda: os.symlink(target, os.path.join(self.project, "config", "link.toml")),
             "config-outside"),
            ("link to outside", '"config/out.toml"',
             lambda: os.symlink(outside, os.path.join(self.project, "config", "out.toml")),
             "config-outside"),
            ("missing", '"config/none.toml"', None, "test-config-invalid"),
            ("not a path", "1", None, "test-config-invalid"),
            ("circular", '"config/loop.toml"',
             lambda: self.config("loop.toml", 'includes = ["loop.toml"]\n'),
             "test-config-invalid"),
            ("sets a key of the manifest", '"config/path.toml"',
             lambda: self.config("path.toml", 'file_path = "../../game/default.xex"\n'),
             "test-config-invalid"),
            ("too deep", '"config/d0.toml"', lambda: [
                self.config(f"d{i}.toml", f'includes = ["d{i + 1}.toml"]\n')
                for i in range(33)] + [self.config("d33.toml", "\n")],
             "test-config-invalid"))
        for name, include, setup, code in cases:
            with self.subTest(name=name):
                if setup:
                    setup()
                self.write_manifest()
                with open(self.manifest) as f:
                    text = f.read()
                self.write_text(self.manifest, text.replace(
                    'includes = ["config/default.toml"]',
                    f'includes = ["config/default.toml", {include}]', 1))
                self.assertEqual(self.tool("run"), 1)
                self.assertIn(f"finding {code}", self.output)
                self.assertIsNone(self.recorded())
                for entry in os.listdir(os.path.join(self.project, "config")):
                    path = os.path.join(self.project, "config", entry)
                    if entry not in TEST_CONFIG and entry not in ("real.toml", "original"):
                        os.unlink(path)
        for key, value in (("hook_sources", '["../app"]'), ("template_dir", '"../app"')):
            with self.subTest(key=key):
                self.write_manifest()
                with open(self.manifest) as f:
                    text = f.read()
                if key == "hook_sources":
                    text = text.replace('game_root = "../game"',
                                        f'game_root = "../game"\nhook_sources = {value}', 1)
                else:
                    text = f"template_dir = {value}\n" + text
                self.write_text(self.manifest, text)
                self.assertEqual(self.tool("run"), 1)
                self.assertIn("finding config-outside", self.output)
                self.assertIsNone(self.recorded())
        os.unlink(target)
        self.write_manifest()
        self.assertEqual(self.tool("prepare"), 0, self.output)

    def test_an_include_changed_between_prepare_and_the_step_stops_it(self):
        """Substitution after prepare: the inventory is taken again right before codegen."""
        path = os.path.join(self.project, "config", "default.toml")
        self.plan["probe_writes"] = [[path, TEST_CONFIG["default.toml"].replace("10", "14")]]
        self.assertEqual(self.tool("run"), 1)
        report = self.report()
        before = self.step(report, "before-extraction")
        self.assertIn("config-changed", [f["code"] for f in before["findings"]])
        self.assertIsNone(self.recorded())
        self.assertEqual(self.step(report, "codegen")["status"], "skipped")

    def test_changes_during_the_step_are_findings(self):
        """In the fake sandbox nothing is read-only: an include changed, one changed at
        constant size and modification time, and another file in project/ are seen."""
        for plan, code in (({"modify_config": True}, "config-changed"),
                           ({"same_stat": ["config/fifadllzf.toml"]}, "config-changed"),
                           ({"extra_project_file": True}, "project-unexpected-entry")):
            with self.subTest(plan=plan):
                saved = dict(self.plan)
                self.plan.update(plan)
                self.assertEqual(self.tool("run"), 1)
                report = self.report()
                self.assertIn(code, self.codes(report))
                self.assertIn("  configuration inputs unchanged (project/config/, project/): "
                              "DIFFERS", self.output)
                self.plan = saved
                shutil.rmtree(self.run_dir)
                for name in ("default.toml", "fifadllzf.toml"):
                    self.write_text(os.path.join(self.project, "config", name),
                                    TEST_CONFIG[name])
                for out in ("default", "fifadllzf"):
                    folder = os.path.join(self.private, "generated", out)
                    shutil.rmtree(folder)
                    os.mkdir(folder, 0o700)
                if os.path.exists(os.path.join(self.project, "stray.toml")):
                    os.unlink(os.path.join(self.project, "stray.toml"))
                self.write_manifest()

    def test_codegen_inputs_are_checked_against_the_inventory(self):
        for plan, code in (({"depfile_extra": ["/etc/hosts"]}, "codegen-input-unexpected"),
                           ({"depfile_skip_configs": True}, "config-inventory-differs")):
            with self.subTest(plan=plan):
                saved = dict(self.plan)
                self.plan.update(plan)
                self.assertEqual(self.tool("run"), 1)
                self.assertIn(code, self.codes(self.report()))
                self.plan = saved
                shutil.rmtree(self.run_dir)
                for out in ("default", "fifadllzf"):
                    folder = os.path.join(self.private, "generated", out)
                    shutil.rmtree(folder)
                    os.mkdir(folder, 0o700)
                self.write_manifest()


class ArbitrationTest(B2Fixture):
    """The arbitrations of the owner (D-021): C-a staged by private_project stage-config,
    F-a (no function_table_base), T-a (two hours at most, resources recorded), L-a (info)."""

    def config(self, name, text):
        path = os.path.join(self.project, "config", name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)

    def test_the_table_base_of_derogation_g4_is_the_one_setting_allowed(self):
        """G-4: the test copy may carry its function_table_base line set to the value the
        project pins. prepare then reads one consumed setting, state `set`, and no conflict;
        any other value is neither form of the copy and stops B2."""
        import private_project as pp_module  # the module the profile was built with
        pinned = f"function_table_base = 0x{pp_module.TABLE_BASE_J3:X}\n"
        self.config("default.toml", pinned + TEST_CONFIG["default.toml"])
        self.assertEqual(self.tool("prepare"), 0)
        self.assertIn("table_base_settings 1, ", self.output)
        self.assertIn("table_base_state set", self.output)
        self.assertNotIn("table-base-conflict", self.output)

    def test_a_table_base_in_any_consumed_configuration_blocks_run(self):
        """F-a: a value set in an include, even an indirect one, is a conflict; a 0 in the
        manifest does not undo it (MergeScalar keeps a non-zero value) and is counted too.
        Nothing is changed in the configuration, and codegen does not start."""
        cases = (
            ("in an include", lambda: self.config(
                "default.toml", "function_table_base = 0x8C100000\n" +
                TEST_CONFIG["default.toml"]), 1),
            ("in an indirect include", lambda: (
                self.config("default.toml", 'includes = ["common/base.toml"]\n' +
                            TEST_CONFIG["default.toml"]),
                self.config("common/base.toml", "function_table_base = 0x8C100000\n")), 1),
            ("a 0 in the manifest over an inherited value", lambda: (
                self.config("default.toml", "function_table_base = 0x8C100000\n" +
                            TEST_CONFIG["default.toml"]),
                self.write_manifest(),
                self.write_text(self.manifest, read_text(self.manifest).replace(
                    'out_directory_path = "../generated/default"\n',
                    'out_directory_path = "../generated/default"\n'
                    'function_table_base = 0\n', 1))), 2))
        for name, setup, count in cases:
            with self.subTest(name=name):
                setup()
                with open(os.path.join(self.project, "config", "default.toml")) as f:
                    staged = f.read()
                # Found by the checks before any write: no run folder, nothing started.
                self.assertEqual(self.tool("run"), 1)
                self.assertIn(f"table_base_settings {count}, ", self.output)
                self.assertIn("finding table-base-conflict", self.output)
                self.assertEqual(self.run_dirs(), [])
                self.assertIsNone(self.recorded())
                with open(os.path.join(self.project, "config", "default.toml")) as f:
                    self.assertEqual(f.read(), staged)
                self.assertNotIn("0x8C1", self.output)
                self.assert_shareable(self.output)
                self.config("default.toml", TEST_CONFIG["default.toml"])
                shutil.rmtree(os.path.join(self.project, "config", "common"),
                              ignore_errors=True)
                self.write_manifest()
        self.assertEqual(self.tool("prepare"), 0, self.output)

    def test_the_autofix_overlay_is_counted_and_checked(self):
        """D-025: an overlay named last in a binary's includes, config/autofix/<module>.toml,
        holding only [functions] entries of name, size, end and parent, is consumed and
        counted; anything else in it, or an overlay named for another binary, blocks run."""
        overlay = '[functions]\n0x82100300 = { name = "sub_82100300" }\n' \
                  '0x82100400 = { size = 0x40 }\n'
        self.config("autofix/fifadllzf.toml", overlay)
        self.config("autofix/default.toml", '[functions]\n0x82000300 = { end = 0x82000340 }\n')
        self.write_text(self.manifest, read_text(self.manifest).replace(
            'includes = ["config/fifadllzf.toml"]',
            'includes = ["config/fifadllzf.toml", "config/autofix/fifadllzf.toml"]', 1))
        self.assertEqual(self.tool("prepare"), 0, self.output)
        self.assertIn("autofix_files 1, autofix_entries 2", self.output)
        self.assertNotIn("0x821", self.output)
        cases = (
            ("another key", '[functions]\n0x82100300 = { name = "sub_82100300", x = 1 }\n'),
            ("a wrong name", '[functions]\n0x82100300 = { name = "sub_82100304" }\n'),
            ("a setting", "function_table_base = 0x8C100000\n"),
        )
        for name, text in cases:
            with self.subTest(name=name):
                self.config("autofix/fifadllzf.toml", text)
                self.assertEqual(self.tool("run"), 1)
                self.assertIn("finding autofix-invalid", self.output)
                self.assertEqual(self.run_dirs(), [])
                self.assertNotIn("0x821", self.output)
                self.assert_shareable(self.output)
        self.config("autofix/fifadllzf.toml", overlay)
        # The overlay of the entrypoint, named by the module.
        self.write_text(self.manifest, read_text(self.manifest).replace(
            '"config/autofix/fifadllzf.toml"', '"config/autofix/default.toml"', 1))
        self.assertEqual(self.tool("run"), 1)
        self.assertIn("finding autofix-invalid", self.output)
        self.assertEqual(self.run_dirs(), [])

    def test_g3_is_checked_at_each_prepare(self):
        """G-3: the kept original is there and consumed by nothing, and default.toml is it
        less its one function_table_base line, nothing else; a residual inherited value
        elsewhere is still a conflict. Each case stops before anything starts."""
        original = os.path.join(self.project, "config", "original", "default.toml")
        cases = (
            ("original missing", lambda: os.unlink(original), "g3-original-missing"),
            ("another change", lambda: self.config(
                "default.toml", TEST_CONFIG["default.toml"] + "0x82000030 = {}\n"),
             "g3-derogation-invalid"),
            ("line not removed", lambda: self.config("default.toml", G3_ORIGINAL),
             "g3-derogation-invalid"),
            ("original consumed", lambda: self.write_text(self.manifest, read_text(
                self.manifest).replace('includes = ["config/default.toml"]',
                                       'includes = ["config/default.toml", '
                                       '"config/original/default.toml"]', 1)),
             "g3-original-consumed"),
            ("residual inherited value", lambda: self.config(
                "fifadllzf.toml", "function_table_base = 0x8C200000\n" +
                TEST_CONFIG["fifadllzf.toml"]), "table-base-conflict"))
        for name, change, code in cases:
            with self.subTest(name=name):
                change()
                self.assertEqual(self.tool("run"), 1)
                self.assertIn(f"finding {code}", self.output)
                self.assertEqual(self.run_dirs(), [])
                self.assertIsNone(self.recorded())
                self.write_text(original, G3_ORIGINAL)
                for rel, text in TEST_CONFIG.items():
                    self.config(rel, text)
                self.write_manifest()
        self.assertEqual(self.tool("prepare"), 0, self.output)

    def test_a_time_out_above_two_hours_is_refused(self):
        for value in ("7201", "0"):
            with self.subTest(value=value):
                self.assertEqual(self.tool("run", "--timeout", value), 1)
                self.assertIn("finding timeout-above-t-a", self.output)
                self.assertEqual(self.run_dirs(), [])
                self.assertIsNone(self.recorded())
        self.assertEqual(self.tool("prepare", "--timeout", "7200"), 0, self.output)

    def test_resources_are_recorded_without_a_claimed_need(self):
        meminfo = os.path.join(self.records, "meminfo")
        self.write_text(meminfo, "MemTotal:       16384000 kB\nMemFree:  1 kB\n"
                                 "MemAvailable:    8192000 kB\nSwapTotal:       0 kB\n")
        self.assertEqual(self.tool("prepare", "--meminfo", meminfo), 0, self.output)
        self.assertIn("resources            ok                memory_total_mib 16000, "
                      "memory_available_mib 8000, swap_total_mib 0, disk_free_mib ",
                      self.output)
        self.assertIn(", shm_default_limit_mib 8000\n", self.output)
        self.assert_shareable(self.output)

    def test_the_log_level_is_info_and_local(self):
        """L-a: the command sets the info level, and the log stays in the run folder."""
        self.assertEqual(b2.LOG_LEVEL, "info")
        self.assertEqual(self.tool("run"), 0, self.output)
        record = self.recorded()
        self.assertEqual(record["argv"][:2], ["--log-level", "info"])
        self.assertEqual(os.path.dirname(record["argv"][3]), self.run_dirs()[0])
        for level in ("debug", "trace"):
            self.assertNotIn(level, record["argv"])

    def test_the_staged_configuration_of_c_a_passes_prepare(self):
        """C-a end to end, on a synthetic clone with the layout of project A: stage-config
        copies the files and names them; prepare then sees what codegen will consume."""
        pp = load(os.path.join(HERE, "private_project.py"), "private_project_stage")
        shutil.rmtree(os.path.join(self.project, "config"))
        self.write_text(self.manifest, read_text(TEMPLATE))
        source = os.path.join(self.w, "project-a")
        files = {
            "pc/fifawc10_manifest.toml":
                '[project]\nname = "fifawc10"\n\n[entrypoint]\n'
                'file_path = "../out/game-files/default.xex"\n'
                'includes = ["config/codegen_options.toml", "config/default.toml", '
                '"config/default_pointers.toml"]\n\n[[modules]]\nguest_path = "fifadllzf.xex"\n'
                'file_path = "../out/game-files/fifadllzf.xex"\n'
                'includes = ["config/codegen_options.toml", "config/fifadllzf.toml", '
                '"config/fifadllzf_pointers.toml"]\n',
            "pc/config/codegen_options.toml": "\n",
            "pc/config/default.toml": G3_ORIGINAL,
            "pc/config/default_pointers.toml": "[functions]\n0x82000030 = {}\n",
            "pc/config/fifadllzf.toml": TEST_CONFIG["fifadllzf.toml"],
            "pc/config/fifadllzf_pointers.toml": "[functions]\n0x821000C0 = {}\n"}
        for rel, text in files.items():
            os.makedirs(os.path.dirname(os.path.join(source, rel)), exist_ok=True)
            self.write_text(os.path.join(source, rel), text)
        git = ["git", "-C", source, "-c", "user.name=test", "-c",
               "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]
        subprocess.run(["git", "init", "-q", source], check=True)
        subprocess.run(git + ["add", "-A"], check=True)
        subprocess.run(git + ["commit", "-q", "-m", "synthetic project A"], check=True)
        commit = subprocess.run(["git", "-C", source, "rev-parse", "HEAD"], check=True,
                                capture_output=True, text=True).stdout.strip()
        findings, notes = pp.stage_config(self.private, source, t1.GUARD, repo=self.repo,
                                          commit=commit)
        self.assertEqual(findings, [], notes)
        self.assertEqual(self.tool("prepare"), 0, self.output)
        self.assertIn("config_files 5, binary_config_files 5, shared_config_files 0, "
                      "config_tree_files 6, config_unused_files 1, include_depth 1", self.output)
        self.assertIn("function_entries 5, crt_entries 2, table_base_settings 0, "
                      "timeout_seconds 7200, g3_original_present True, g3_derogation_ok True",
                      self.output)
        with open(os.path.join(self.project, "config", "original", "default.toml")) as f:
            self.assertEqual(f.read(), G3_ORIGINAL)
        with open(os.path.join(self.project, "config", "default.toml")) as f:
            self.assertEqual(f.read(), TEST_CONFIG["default.toml"])
        self.assertEqual(self.tool("run"), 0, self.output)
        self.assertIn("  B2 result for PB-2 (C2.1 met and generation complete): yes",
                      self.output)


class RunTest(B2Fixture):
    def reset_outputs(self):
        shutil.rmtree(self.run_dir)
        for out in ("default", "fifadllzf"):
            folder = os.path.join(self.private, "generated", out)
            for top, dirs, _ in os.walk(folder):
                for d in dirs:
                    os.chmod(os.path.join(top, d), 0o700)
            shutil.rmtree(folder)
            os.mkdir(folder, 0o700)
        self.write_manifest()

    def test_run_success(self):
        self.assertEqual(self.tool("run"), 0, self.output)
        record = self.recorded()
        log = os.path.join(self.run_dirs()[0], "codegen.log")
        self.assertEqual(record["argv"], ["--log-level", "info", "--log-file", log,
                                          "codegen", self.manifest])
        self.assertNotIn("-f", record["argv"])
        self.assertNotIn("--force", record["argv"])
        self.assertEqual(record["cwd"], self.project)
        self.assertEqual(record["core"], [1, 1])
        for line in ("  game/ unchanged (content, metadata and identity of every entry; "
                     "PB-1 figures): match",
                     "  configuration inputs unchanged (project/config/, project/): match",
                     "  manifest changed only by its sdk_version line: match",
                     "  codegen exit status: expected 0, found 0: match",
                     "  codegen reason (stderr): none, stage unknown, Failed line none",
                     "  validation measured (D-023, every module known from a complete "
                     "stderr): yes, 2 of 2 modules",
                     "  unresolved calls: expected 0, found 0: match",
                     "  millicode errors: expected 0, found 0: match",
                     "  configuration errors: expected 0, found 0: match",
                     "  C2.1 met: yes",
                     "  output folders with a valid codegen.stamp: expected 2, found 2: match",
                     "  files listed by no codegen.stamp: expected 0, found 0: match",
                     "  generation complete (every listed output, every kind, the entry "
                     "files, the log summary): yes",
                     "  B2 result for PB-2 (C2.1 met and generation complete): yes",
                     "decision: this tool does not declare PB-2"):
            self.assertIn(line, self.output)
        self.assertIn("generated_files 26, generated_anomalies 0, generated_unreadable 0",
                      self.output)
        self.assertIn("game_files 4, game_modules_match True, game_entries_hashed 4",
                      self.output)
        self.assert_shareable(self.output)
        self.assert_shareable(self.summary())
        self.assertNotIn("0x82", self.summary())
        # A second run is refused: the output folders are no longer empty.
        self.assertEqual(self.tool("run"), 1)
        self.assertIn("finding generated-not-empty", self.output)

    def test_unresolved_calls_fail_c21_and_stay_local(self):
        # ReXGlue writes the summary on stderr only (S-3): the errors of the log are counted
        # against it. Failing in the first module, the second is not measured (S-2); in the
        # last, every module is.
        for module, measured, counted in (
                (0, "no, 1 of 2 modules", "found at least {} in 1 of 2 modules: DIFFERS"),
                (1, "yes, 2 of 2 modules", "found {}: DIFFERS")):
            with self.subTest(module=module):
                saved = dict(self.plan)
                self.plan.update(unresolved=3, millicode=1, fail_module=module)
                self.assertEqual(self.tool("run"), 1)
                report = self.report()
                self.assertEqual(sorted(set(self.codes(report))),
                                 ["c21-not-met", "codegen-failed"])
                for line in ("  codegen reason (stderr): validation, stage analysis, Failed "
                             "line one, complete",
                             "  validation measured (D-023, every module known from a "
                             "complete stderr): " + measured,
                             "  unresolved calls: expected 0, " + counted.format(3),
                             "  millicode errors: expected 0, " + counted.format(1),
                             "  C2.1 met: no",
                             "  B2 result for PB-2 (C2.1 met and generation complete): no"):
                    self.assertIn(line, self.output)
                self.assertEqual(self.step(report, "c21")["facts"]["validation_failed"], True)
                self.assertEqual(self.outputs(), [])
                self.assertNotIn("0x82", self.output)
                self.assertNotIn("0x83", self.summary())
                self.plan = saved
                self.reset_outputs()

    def test_a_failure_before_validate_measures_nothing(self):
        # S-1 and S-2, the case of the first real run: a refusal in Register. The reason is
        # read on stderr, by identifier; the counts of a module not validated are not
        # measured, never zeros, and C2.1 is "not measured", not "not met".
        reason = "function 0x82100200 is millicode, which no config entry may replace"
        for module, measured, counts in (
                (1, "no, 1 of 2 modules", "not measured (0 in 1 of 2 modules)"),
                (0, "no, 0 of 2 modules", "not measured")):
            with self.subTest(module=module):
                saved = dict(self.plan)
                self.plan.update(fail_reason=reason, fail_phase="Register", fail_module=module)
                self.assertEqual(self.tool("run"), 1)
                report = self.report()
                self.assertEqual(sorted(set(self.codes(report))),
                                 ["c21-not-measured", "codegen-failed"])
                for line in ("  codegen reason (stderr): millicode-config, stage analysis, "
                             "Failed line one, complete",
                             "  validation measured (D-023, every module known from a "
                             "complete stderr): " + measured,
                             "  unresolved calls: " + counts,
                             "  millicode errors: " + counts,
                             "  configuration errors: " + counts,
                             "  diagnostics on configured entries: not measured",
                             "  C2.1 met: no"):
                    self.assertIn(line, self.output)
                self.assertNotIn("calls: expected 0, found 0", self.output)
                facts = self.step(report, "c21")["facts"]
                self.assertEqual((facts["c21_measured"], facts["c21_met"]), (False, False))
                if module == 0:
                    self.assertNotIn("unresolved_calls", facts)
                self.assertIn("codegen-reason       ok                codegen_reason "
                              "millicode-config, codegen_stage analysis, failure_line one, "
                              "complete", self.summary())
                self.assertNotIn("0x82", self.summary())
                self.assertNotIn("8210", self.output)
                self.assert_shareable(self.summary())
                self.plan = saved
                self.reset_outputs()

    def test_the_summary_of_stderr_is_checked_against_the_log(self):
        # S-3: the summary of stderr stands for the one the log lacks; one in the log too
        # must be the same; the errors of the log must agree with it.
        cases = (({"summary_in_log": True}, None),
                 ({"summary_in_log": True,
                   "log_summary": "Validation failed: 5 unresolved calls, 1 millicode errors"},
                  "codegen-log-refused"),
                 ({"partial_log": True}, "codegen-log-refused"))
        for extra, refused in cases:
            with self.subTest(extra=extra):
                saved = dict(self.plan)
                self.plan.update(unresolved=2, millicode=1, fail_module=1, **extra)
                self.assertEqual(self.tool("run"), 1)
                codes = set(self.codes(self.report()))
                if refused:
                    self.assertIn(refused, codes)
                    self.assertIn("  C2.1: the log was refused, not measured", self.output)
                else:
                    self.assertNotIn("codegen-log-refused", codes)
                    self.assertIn("  unresolved calls: expected 0, found 2: DIFFERS",
                                  self.output)
                self.plan = saved
                self.reset_outputs()

    def test_c21_is_measured_only_on_a_complete_stderr_for_every_module(self):
        # S-2: even after an exit status 0 and a whole log, C2.1 is met only when the
        # validation of every module is known: a cut or missing stderr, or a module without
        # its Validate line, leaves it not measured, and B2 does not succeed.
        for plan in ({"cut_stderr": True}, {"no_stderr": True}, {"no_validate_line": 1}):
            with self.subTest(plan=plan):
                saved = dict(self.plan)
                self.plan.update(plan)
                self.assertEqual(self.tool("run"), 1)
                report = self.report()
                self.assertIn("c21-not-measured", self.codes(report))
                self.assertNotIn("c21-not-met", self.codes(report))
                facts = self.step(report, "c21")["facts"]
                self.assertEqual((facts["c21_measured"], facts["c21_met"]), (False, False))
                for line in ("  codegen exit status: expected 0, found 0: match",
                             "  C2.1 met: no",
                             "  B2 result for PB-2 (C2.1 met and generation complete): no"):
                    self.assertIn(line, self.output)
                self.assertNotIn("calls: expected 0, found 0", self.output)
                self.plan = saved
                self.reset_outputs()

    def test_an_inconsistent_stderr_measures_nothing(self):
        # Review 7258486859, R01, through run: other names with the right count, or a
        # Failed line after an exit status 0: nothing is measured, and it is a finding.
        for plan in ({"stderr_names": ["a.xex", "b.xex"]}, {"failed_after_success": True}):
            with self.subTest(plan=plan):
                saved = dict(self.plan)
                self.plan.update(plan)
                self.assertEqual(self.tool("run"), 1)
                report = self.report()
                codes = self.codes(report)
                self.assertIn("codegen-stderr-inconsistent", codes)
                self.assertIn("c21-not-measured", codes)
                facts = self.step(report, "c21")["facts"]
                self.assertEqual((facts["c21_measured"], facts["c21_met"]), (False, False))
                self.assertIn("stderr_sequence inconsistent", self.summary())
                self.assertIn("  B2 result for PB-2 (C2.1 met and generation complete): no",
                              self.output)
                self.assertNotIn("a.xex", self.summary())
                self.plan = saved
                self.reset_outputs()

    def test_a_failure_after_the_validation_is_measured(self):
        # Every module validated, then the writing fails: the validation is measured, its
        # counts are zeros that mean something. Not every message of the code builder was
        # written (D-024; PR #41, review 7281022608, R03): C2.1 is not measured, and not
        # met, since codegen exited with 1.
        self.plan.update(write_failed=True)
        self.assertEqual(self.tool("run"), 1)
        report = self.report()
        self.assertEqual(sorted(set(self.codes(report))),
                         ["c21-not-measured", "codegen-failed"])
        for line in ("  codegen reason (stderr): write, stage write, Failed line one, complete",
                     "  validation measured (D-023, every module known from a complete "
                     "stderr): yes, 2 of 2 modules",
                     "  unresolved calls: expected 0, found 0: match",
                     "  messages of the code builder (D-024, each one blocks C2.1): not "
                     "measured",
                     "  C2.1 measured (the validation, D-023, and every message of the code "
                     "builder, D-024): no",
                     "  C2.1 met: no"):
            self.assertIn(line, self.output)
        facts = self.step(report, "c21")["facts"]
        self.assertEqual((facts["validation_measured"], facts["builder_measured"],
                          facts["c21_measured"]), (True, False, False))
        self.assertFalse([k for k in facts if k.startswith("builder_unresolved")])

    def test_a_partial_log_is_refused_not_counted(self):
        self.plan.update(unresolved=2, partial_log=True)
        self.assertEqual(self.tool("run"), 1)
        self.assertIn("finding codegen-log-refused", self.output)
        self.assertIn("  C2.1: the log was refused, not measured", self.output)

    def test_an_empty_or_truncated_log_after_exit_0_is_refused(self):
        """Review 7220519596, point 2: after an exit status 0, a log without the
        `Codegen summary` line, cut in its last line, or empty, is refused: C2.1 is not
        measured, and B2 does not succeed."""
        for key in ("truncated_log", "cut_log", "empty_log"):
            with self.subTest(key=key):
                self.plan[key] = True
                self.assertEqual(self.tool("run"), 1)
                report = self.report()
                self.assertIn("codegen-log-refused", self.codes(report))
                self.assertIn("  C2.1: the log was refused, not measured", self.output)
                self.assertIn("  B2 result for PB-2 (C2.1 met and generation complete): no",
                              self.output)
                del self.plan[key]
                self.reset_outputs()

    def test_success_needs_a_complete_generation(self):
        """Review 7220519596, point 2: an exit status 0 and a clean log are not enough.
        Each missing or spoiled output is a finding, apart from C2.1."""
        cases = (({"no_outputs": True}, "generation-incomplete"),
                 ({"no_stamp": 1}, "generation-incomplete"),
                 ({"bad_stamp": 0}, "generation-incomplete"),
                 ({"missing_output": 1}, "generation-incomplete"),
                 ({"no_registry": "dll_targets.cmake"}, "generation-incomplete"),
                 ({"swap_build": True}, "generation-incomplete"),
                 ({"summary_offset": 1}, "generation-incomplete"),
                 ({"unlisted": True}, "generated-unlisted"),
                 ({"unreadable_dir": True}, "tree-unreadable"),
                 ({"leave_link": True}, "generated-anomaly"))
        for plan, code in cases:
            with self.subTest(plan=plan):
                self.plan.update(plan)
                self.assertEqual(self.tool("run"), 1)
                report = self.report()
                self.assertIn(code, self.codes(report), self.output)
                self.assertTrue(self.step(report, "c21")["facts"]["c21_met"])
                self.assertIn("  C2.1 met: yes", self.output)
                self.assertIn("  B2 result for PB-2 (C2.1 met and generation complete): no",
                              self.output)
                for key in plan:
                    del self.plan[key]
                self.reset_outputs()

    def test_changes_to_inputs_and_outputs_are_findings(self):
        """In the fake sandbox nothing is read-only: the controls after the step must see a
        changed module, another change to the manifest, and a link in the outputs."""
        self.plan.update(modify_module=True, change_manifest=True, leave_link=True)
        self.assertEqual(self.tool("run"), 1)
        codes = set(self.codes(self.report()))
        self.assertTrue({"game-changed", "manifest-changed", "generated-anomaly"} <= codes,
                        codes)
        self.assertIn("  game/ unchanged (content, metadata and identity of every entry; "
                      "PB-1 figures): DIFFERS", self.output)

    def test_a_module_changed_at_constant_size_and_mtime_is_seen(self):
        """Review 7220519596, point 3: the inventory of game/ hashes every file, so a
        change that keeps the size and the modification time is a finding, for a module
        and for any other file."""
        for rel in ("../game/default.xex", "../game/media/sub/b.txt"):
            with self.subTest(rel=rel):
                path = os.path.normpath(os.path.join(self.project, rel))
                with open(path, "rb") as f:
                    original = f.read()
                before = os.stat(path)
                self.plan["same_stat"] = [rel]
                self.assertEqual(self.tool("run"), 1)
                self.assertIn("game-changed", self.codes(self.report()))
                after = os.stat(path)
                self.assertEqual((after.st_size, after.st_mtime_ns),
                                 (before.st_size, before.st_mtime_ns))
                del self.plan["same_stat"]
                with open(path, "wb") as f:
                    f.write(original)
                os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
                self.reset_outputs()

    def test_crash_and_time_out_are_findings_and_postflight_runs(self):
        for key, value, code in (("signal", "KILL", "codegen-crashed"),
                                 ("sleep", 60, "codegen-timeout")):
            with self.subTest(key=key):
                saved = dict(self.plan)
                self.plan[key] = value
                self.assertEqual(self.tool("run", "--timeout", "2"), 1)
                report = self.report()
                self.assertIn(code, self.codes(report))
                self.assertEqual(self.step(report, "postflight")["exit_code"], 0)
                self.plan = saved
                shutil.rmtree(self.run_dir)

    def test_the_proof_is_per_profile(self):
        """A B1 proof does not open B2: the proof is bound to the profile and its file. A
        B2 rehearsal acquires its own, and run then passes."""
        self.remove_proof()
        self.write_proof(profile=b1.B1_PROFILE)
        self.assertEqual(self.tool("run"), 1)
        self.assertIn("finding core-proof-missing", self.output)
        self.assertIsNone(self.recorded())
        self.write_proof(profile_sha256="0" * 64)
        self.assertEqual(self.tool("run"), 1)
        self.assertIn("finding core-proof-missing", self.output)
        self.remove_proof()
        self.assertEqual(self.tool("rehearse"), 1)
        self.assertEqual(self.codes(self.report()), ["core-proof-missing"])
        self.assertEqual(self.tool("run"), 0, self.output)

    def test_nothing_is_sent_anywhere(self):
        self.assertEqual(self.tool("run"), 0, self.output)
        with open(self.trap) as f:
            calls = f.read().splitlines()
        self.assertEqual([c for c in calls if c.startswith("UPLOAD")], [])

    def test_killed_supervisor_can_be_resumed(self):
        self.plan["sleep"] = 300
        proc = self.start("run")
        deadline = time.monotonic() + 60
        record_file = None
        while time.monotonic() < deadline:
            dirs = self.run_dirs()
            if dirs and os.path.exists(os.path.join(dirs[0], "fake-record.json")):
                record_file = os.path.join(dirs[0], "fake-record.json")
                break
            time.sleep(0.1)
        self.assertIsNotNone(record_file, "codegen did not start")
        # The supervisor records the sandbox in state.json right after starting it, and the
        # fake codegen inside it can write its record first: wait for both before the kill,
        # as the B1 test does, or the kill can come before the record.
        state = None
        while time.monotonic() < deadline:
            state = b1.read_state(self.run_dirs()[0])
            if state and state.get("phase") == "extracting" and state.get("bwrap_pid"):
                break
            time.sleep(0.1)
        self.assertTrue(state and state.get("bwrap_pid"), "the sandbox was not recorded")
        proc.kill()
        proc.communicate()
        name = os.path.basename(self.run_dirs()[0])
        self.assertEqual(self.tool("prepare"), 1)
        self.assertIn("finding incomplete-run", self.output)
        os.kill(state["bwrap_pid"], 9)
        for _ in range(100):
            if b1.process_start(state["bwrap_pid"]) is None:
                break
            time.sleep(0.05)
        for pid in self.fake_rexglue_pids():
            os.kill(pid, 9)
        self.assertEqual(self.tool("resume", "--run-folder", name), 1, self.output)
        self.assertIn("interrupted", self.codes(self.report("report-resume.json")))
        self.assertEqual(b1.read_state(self.run_dir)["phase"], "complete")


# Outputs of `rexglue codegen` in the formats of ReXGlue v0.11.0, as the real tool wrote them
# on synthetic projects (docs/J2_B2_DIAGNOSIS.md §3), with sentinel paths, made-up
# addresses and values: none of them may reach a diagnosis.
def log_line(level, category, message):
    return f"2026-11-28 19:42:08.123 {level} {category:<10} t00315 {message}\n"


SECRET_PATH = f"/{SENTINEL}/private/project"
RUNTIME_LINES = ["module 'rexkernel' loaded from '/nix/store/x-rexglue-sdk/lib/librexkernel.so'"
                 ", SDK build 0.11.0", "open file limit is 20000, hard limit 20000",
                 "Guest memory mapped at virtual base 0x0000000100000000, physical base "
                 "0x0000000200000000"]
HEADER = ["ReXGlue v0.11.0.0-dev.unknown Recompilation Toolkit", "",
          f"  Manifest: {SECRET_PATH}/wc2010_manifest.toml", "  Project:  wc2010",
          "  Modules:  1 DLL", "  SDK:      0.11.0.0-dev.unknown", "", "Recompiling wc2010"]
BINARY = ["  default.xex", "    Title ID  4D5308D2", "    Media ID  1A2B3C4D",
          "    Version   1.0.0.0", "    Filetime  2010-03-01 12:00:00 UTC"]


def codegen_case(stage):
    """(stderr lines, log lines) of a run that stops at `stage`, reason included."""
    if stage == "not-a-manifest":
        return (["ReXGlue v0.11.0.0-dev.unknown Recompilation Toolkit", "",
                 f"Failed: {SECRET_PATH}/wc2010_manifest.toml has no [project] section and is "
                 "not a manifest. Pre-manifest single-file configs are no longer converted "
                 "automatically. See docs for the layout. (after 0.0s)"], [])
    if stage == "manifest":
        error = f"config included file not found: config/x.toml (resolved from {SECRET_PATH})"
        return (["ReXGlue v0.11.0.0-dev.unknown Recompilation Toolkit", "", error,
                 "Failed: Failed to load manifest (after 0.0s)"],
                [log_line("E", "codegen", error)])
    if stage == "inputs":
        return (HEADER + [f"Failed: Entrypoint XEX not found: {SECRET_PATH}/../game/default.xex"
                          " (after 0.0s)"], [])
    if stage == "runtime":
        error = "Unable to reserve the 4gb guest address space."
        return (HEADER + RUNTIME_LINES[:2] + [error, "Failed: Failed to load entrypoint XEX: "
                                              "runtime load failed, no memory (after 0.1s)"],
                [log_line("I", "core", RUNTIME_LINES[1]), log_line("E", "system", error)])
    if stage == "modules":
        error = "Unknown module magic 73796E74"
        return (HEADER + RUNTIME_LINES + [error, "Failed: Failed to load entrypoint XEX: Failed "
                                          "to load XEX (game:\\default.xex), cannot load "
                                          "game:\\default.xex, status C0000002 (after 1.2s)"],
                [log_line("I", "core", line) for line in RUNTIME_LINES[:2]]
                + [log_line("I", "system", RUNTIME_LINES[2]), log_line("E", "system", error)])
    if stage == "dll":
        return (HEADER + RUNTIME_LINES + BINARY + ["Failed: Failed to load DLL module: "
                                                   "fifadllzf (after 1.5s)"],
                [log_line("I", "system", RUNTIME_LINES[2])])
    if stage == "config-image":
        return (HEADER + RUNTIME_LINES + BINARY + BINARY
                + ["Failed: Manifest entries are in no binary image: functions 0x8C010000 "
                   "(after 2.0s)"], [log_line("I", "system", RUNTIME_LINES[2])])
    if stage == "analysis":
        errors = ["Analyze: found 2 errors", "=== ANALYSIS ERRORS ===", "UnresolvedCall (2):",
                  "  0x8C010040 from 0x8C010000: bl 0x8C010040 from 0x8C010000 has a target "
                  "in no function", "Total: 2 errors", "Analysis failed for 'default'"]
        return (HEADER + RUNTIME_LINES + BINARY + BINARY
                + ["  start  default.xex", "  phase  default.xex: Register",
                   "  phase  default.xex: Scan", "  phase  default.xex: Validate"] + errors
                + ["Failed: Validation failed: 2 unresolved calls, 0 millicode errors "
                   "(after 30.0s)"],
                [log_line("E", "codegen", line) for line in errors])
    if stage == "write":
        error = f"Failed to write {SECRET_PATH}/../generated/default/wc2010_init.cpp"
        return (HEADER + RUNTIME_LINES + BINARY + BINARY
                + ["  start  default.xex", "  phase  default.xex: Validate",
                   "  start  default.xex", "  phase  default.xex: Write", error,
                   "Failed: Write failed for 'default' (after 60.0s)"],
                [log_line("E", "codegen", error)])
    if stage == "finish":
        summary = "Codegen summary: 22 written, 0 unchanged, 0 deleted, 0 module(s) up to date"
        return (HEADER + RUNTIME_LINES + BINARY + BINARY
                + ["  start  default.xex", "  phase  default.xex: Write",
                   "  done   default.xex (5.0s)", "  start  project::module_registry",
                   "  done   project phase", summary, "Done in 90.0s."],
                [log_line("I", "rexglue", summary)])
    raise ValueError(stage)


class DiagnoseFixture(B2Fixture):
    """The helpers of the diagnosis tests: a run folder, a diagnosis that must write and
    record nothing and disclose nothing."""

    def run_folder(self, stderr=None, log=None, stdout="", exit_code=1, extra=None,
                   name="b2-run-20261128T194208Z"):
        run_dir = os.path.join(self.logs, name)
        os.mkdir(run_dir, 0o700)
        for file, content in (("codegen.stderr", stderr), ("codegen.log", log),
                              ("codegen.stdout", stdout)):
            if content is None:
                continue
            mode = "wb" if isinstance(content, bytes) else "w"
            with open(os.path.join(run_dir, file), mode) as f:
                f.write(content)
        for file, content in (extra or {}).items():
            with open(os.path.join(run_dir, file), "w") as f:
                f.write(content)
        b1.write_state(run_dir, {"tool_version": b2.VERSION, "command": "run",
                                 "phase": "complete", "binaries": [{}, {}]})
        with open(os.path.join(run_dir, "report.json"), "w") as f:
            json.dump({"steps": [{"step": "codegen", "exit_code": exit_code}]}, f)
        return name

    def diagnose(self, name, timeout=60):
        # A diagnosis that waits on a FIFO fails here, at the time-out, instead of hanging.
        before = t1.snapshot(self.w, skip=(self.records,))
        self.assertEqual(self.tool("diagnose", "--run-folder", name, timeout=timeout), 0,
                         self.output)
        self.assertEqual(t1.snapshot(self.w, skip=(self.records,)), before, "diagnose wrote")
        self.assertIsNone(self.recorded())
        self.assert_undisclosed(self.output)
        self.assertNotIn("Traceback", self.output)
        return self.output

    def assert_lines(self, out, expected):
        for line in expected:
            self.assertIn(line, out)

    def assert_undisclosed(self, text):
        self.assert_shareable(text)
        for forbidden in (SENTINEL, "/", "0x", "73796E74", "4D5308D2", "C0000002", "wc2010",
                          "default.xex", "fifadllzf", "game:", "Title ID"):
            self.assertNotIn(forbidden, text)
        self.assertIsNone(re.search(r"\b[0-9A-Fa-f]{8}\b", text), text)


class DiagnoseTest(DiagnoseFixture):
    """Issue #32, comment 7244754494: a read-only diagnosis of a B2 run folder, in fixed
    categories and counts; never a line, a path, an address, a value or a hash."""

    def test_each_stage_of_a_failure_is_named(self):
        cases = (("not-a-manifest", "start", "manifest", "not-a-manifest", None),
                 ("manifest", "start", "manifest", "manifest-load", None),
                 ("inputs", "inputs", "inputs", "entry-not-found", None),
                 ("runtime", "runtime", "runtime", "runtime-load", None),
                 ("modules", "runtime", "modules", "entry-load", "NOT_IMPLEMENTED"),
                 ("dll", "modules", "modules", "dll-load", None),
                 ("config-image", "modules", "config-image", "entries-outside-image", None),
                 ("analysis", "analysis", "analysis", "validation", None),
                 ("write", "write", "write", "write", None))
        for index, (stage, reached, failure, reason, status) in enumerate(cases):
            with self.subTest(stage=stage):
                stderr, log = codegen_case(stage)
                name = self.run_folder("\n".join(stderr) + "\n", "".join(log),
                                       name=f"b2-run-20261128T19410{index}Z")
                out = self.diagnose(name)
                self.assert_lines(out, (
                    f"  stage reached            at least {reached}\n",
                    "  later stages             no marker of a later stage on a complete "
                    "stderr\n",
                    "  failure line             one, complete\n",
                    f"  stage of the failure     {failure}\n",
                    "  presumed stage           none: the stage is read on a complete Failed "
                    "line\n",
                    f"  failure reason           {reason} (stage {failure})"
                    + (f", status {status}" if status else "") + "\n",
                    f"codegen diagnosis: stage {failure} (from the Failed line), reason "
                    f"{reason}; the cause is not known from these outputs"))

    def test_markers_phases_and_families_are_counted(self):
        stderr, log = codegen_case("analysis")
        out = self.diagnose(self.run_folder("\n".join(stderr) + "\n", "".join(log)))
        for line in ("  codegen exit status      1",
                     "  stderr markers           banner 1, project-header 1, recompiling 1, "
                     "runtime-modules 1, memory-mapped 1, binary-info 2, module-start 1, "
                     "module-done 0, project-phase 0, done 0",
                     "  analysis phases          Register 1, Scan 1, Discover 0, GapFill 0, "
                     "Merge 0, Validate 1, Write 0, other 0",
                     "  log errors by family     manifest 0, runtime 0, modules 0, analysis 6, "
                     "write 0, unclassified 0",
                     "  log levels               E 6, other format 0",
                     "  binaries loaded          2 of 2",
                     "  failure lines            1"):
            self.assertIn(line, out)

    def test_a_success_reads_as_finished(self):
        stderr, log = codegen_case("finish")
        out = self.diagnose(self.run_folder("\n".join(stderr) + "\n", "".join(log),
                                            exit_code=0))
        self.assert_lines(out, ("  stage reached            at least finish",
                                "  failure reason           none", "  failure line             none",
                                "  codegen summary lines    1", "  stage of the failure     unknown",
                                "  presumed stage           none\n",
                                "codegen diagnosis: stage unknown, reason none; the cause is not "
                                "known from these outputs"))

    def test_missing_partial_and_unknown_outputs(self):
        stderr, log = codegen_case("modules")
        presumed = "  presumed stage           modules, from "
        hint = "; a hint, not a proof"
        cases = (
            ("no log", "\n".join(stderr) + "\n", None,
             ["  codegen.log              absent, lines 0",
              "  stderr lines by family   manifest 0, runtime 0, modules 1",
              "  stage of the failure     modules\n"]),
            # Without stderr, nothing says how far the run went: the log gives a hint only.
            ("no stderr", None, "".join(log),
             ["  codegen.stderr           absent, lines 0", "  failure reason           none",
              "  failure line             no readable stderr",
              "  stage of the failure     unknown",
              presumed + "the last error of the log, whose order against progress is not "
              "known" + hint, "  stage reached            not known",
              "  later stages             not known: no readable stderr",
              "  binaries loaded          not known, 2 expected"]),
            # A cut Failed line is not a proof: its stage is presumed, its lost status is not
            # guessed, and later stages are not excluded.
            ("cut stderr", "\n".join(stderr)[:-40], "".join(log),
             ["  codegen.stderr           partial",
              "  failure reason           entry-load (stage modules)\n",
              "  failure line             one, in a cut stderr",
              "  stage of the failure     unknown",
              presumed + "the Failed line of an incomplete stderr" + hint,
              "  stage reached            at least runtime",
              "  later stages             not excluded: stderr is cut",
              "codegen diagnosis: stage unknown (presumed modules: a hint, not a proof), "
              "reason entry-load; the cause is not known from these outputs"]),
            # A cut log keeps its counts; its last error is a hint at most.
            ("cut log, no stderr", None, "".join(log)[:-4],
             ["  codegen.log              partial", "  log levels               E 1, I 3",
              presumed + "the last error of the log, whose order against progress is not "
              "known" + hint, "  stage of the failure     unknown"]),
            ("not UTF-8, other format", "\n".join(stderr) + "\n",
             "".join(log).encode() + b"\xff\xfe garbage\nfree text\n",
             ["not UTF-8 1", "other format 2"]),
            ("unknown reason", "\n".join(HEADER + [f"Failed: {SENTINEL} unheard of (after "
                                                   "1.0s)"]) + "\n", "",
             ["  failure reason           unknown", "  failure line             one, complete",
              "  stage of the failure     unknown", "  presumed stage           none\n",
              "  codegen.log              empty"]),
            ("several failures", "Failed: Failed to load manifest (after 0.0s)\n"
             "Failed: Write failed for 'default' (after 0.0s)\n", "",
             ["  failure reason           several", "  failure lines            2",
              "  failure line             several", "  stage of the failure     unknown",
              "  presumed stage           none\n", "  stage reached            none seen"]),
            ("nothing at all", None, None,
             ["  codegen.stdout           empty", "  codegen.stderr           absent",
              "  stage reached            not known", "  stage of the failure     unknown",
              "  presumed stage           none\n"]))
        for index, (label, err, log_text, expected) in enumerate(cases):
            with self.subTest(label=label):
                name = self.run_folder(err, log_text, name=f"b2-run-20261128T19420{index}Z")
                self.assert_lines(self.diagnose(name), expected)

    def test_an_error_followed_by_progress_is_not_taken_for_the_failure(self):
        # PR #36, review 7245422818, R02: an early error the run went on after is not the
        # stage of the failure; with no Failed line, the stage is unknown, and only a known
        # message that no progress follows gives a hint.
        early = "config entry ignored: an unused key"
        progress = HEADER[:-1] + [early] + HEADER[-1:] + RUNTIME_LINES + BINARY + BINARY + [
            "  start  default.xex", "  phase  default.xex: Register"]
        log = [log_line("E", "codegen", early), log_line("I", "system", RUNTIME_LINES[2])]
        late = "Import library xam is not loaded"
        cases = (("early error, then an unknown stop", progress, log,
                  ["  log errors by family     manifest 1, runtime 0, modules 0",
                   "  stderr lines by family   manifest 1, runtime 0, modules 0",
                   "  failure reason           none", "  failure line             none",
                   "  stage of the failure     unknown",
                   "  presumed stage           none: each message of a known family is "
                   "followed by progress",
                   "  stage reached            at least analysis",
                   "codegen diagnosis: stage unknown, reason none; the cause is not known "
                   "from these outputs"]),
                 ("a last error with no progress after it", progress + [late],
                  log + [log_line("E", "system", late)],
                  ["  log errors by family     manifest 1, runtime 0, modules 1",
                   "  stage of the failure     unknown",
                   "  presumed stage           modules, from the last message of a known "
                   "family on stderr, with no progress after it; a hint, not a proof",
                   "codegen diagnosis: stage unknown (presumed modules: a hint, not a proof), "
                   "reason none; the cause is not known from these outputs"]))
        for index, (label, err, log_lines, expected) in enumerate(cases):
            with self.subTest(label=label):
                name = self.run_folder("\n".join(err) + "\n", "".join(log_lines),
                                       name=f"b2-run-20261128T19430{index}Z")
                self.assert_lines(self.diagnose(name), expected)

    def test_state_and_report_of_unexpected_types(self):
        # R03: values of unexpected types in state.json or report.json are fixed words.
        stderr, log = codegen_case("modules")
        cases = (({"binaries": 5}, {"steps": [{"step": "codegen", "exit_code": "1"}]}),
                 ({"binaries": SENTINEL}, {"steps": [{"step": "codegen", "exit_code": True}]}),
                 ({"binaries": {SENTINEL: 1}},
                  {"steps": [{"step": "codegen", "exit_code": 10 ** 20}]}),
                 ([], {"steps": [{"step": "codegen", "exit_code": [1]}]}))
        for index, (state, report) in enumerate(cases):
            with self.subTest(index=index):
                name = self.run_folder("\n".join(stderr) + "\n", "".join(log),
                                       name=f"b2-run-20261128T19440{index}Z")
                run_dir = os.path.join(self.logs, name)
                b1.write_state(run_dir, state)
                with open(os.path.join(run_dir, "report.json"), "w") as f:
                    json.dump(report, f)
                self.assert_lines(self.diagnose(name), (
                    "  codegen exit status      invalid",
                    "  binaries loaded          0, expected not known",
                    "  stage of the failure     modules\n"))

    def test_links_fifos_sockets_and_folders_are_not_read(self):
        # R01: an output that is a link, a FIFO without a writer, a socket or a folder is
        # never opened for reading nor waited for, and is left as it is.
        stderr, _ = codegen_case("modules")
        secret = os.path.join(self.w, "elsewhere.txt")
        self.write_text(secret, "\n".join(stderr) + "\n")
        layouts = ({"codegen.stderr": "link", "codegen.log": "fifo", "codegen.stdout": "socket"},
                   {"codegen.stderr": "fifo", "codegen.log": "folder",
                    "codegen.stdout": "dangling link"},
                   {"codegen.stderr": "socket", "codegen.log": "link", "codegen.stdout": "fifo"})
        for index, layout in enumerate(layouts):
            with self.subTest(layout=layout):
                name = self.run_folder(None, None, stdout=None,
                                       name=f"b2-run-20261128T19450{index}Z")
                run_dir = os.path.join(self.logs, name)
                for file, kind in layout.items():
                    path = os.path.join(run_dir, file)
                    if kind == "link":
                        os.symlink(secret, path)
                    else:
                        t1.DiagnoseTest.make_special(self, path, kind)
                modes = {f: os.lstat(os.path.join(run_dir, f)).st_mode
                         for f in os.listdir(run_dir)}
                out = self.diagnose(name)
                for file in layout:
                    self.assertIn(f"  {file:<24} not-regular, lines 0", out)
                self.assert_lines(out, ("  failure reason           none",
                                        "  failure line             no readable stderr",
                                        "  stage reached            not known"))
                self.assertEqual({f: os.lstat(os.path.join(run_dir, f)).st_mode
                                  for f in os.listdir(run_dir)}, modes)

    def test_a_rehearsal_folder_and_other_steps(self):
        name = self.run_folder(None, None, name="b2-rehearse-20261128T193716Z")
        self.assertIn("codegen outputs: none in a rehearsal folder", self.diagnose(name))
        for bad in ("b1-run-20261128T194208Z", "../b2-run-20261128T194208Z", "b2-run-x"):
            with self.subTest(name=bad):
                self.assertEqual(self.tool("diagnose", "--run-folder", bad), 2)

    def test_the_scan_is_bounded(self):
        import tempfile
        stderr, _ = codegen_case("modules")
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "codegen.stderr"), "w") as f:
                f.write("\n".join(stderr) + "\n")
            saved = b2.MAX_SCAN
            b2.MAX_SCAN = 64
            try:
                with b1.RunFolder(root) as folder:
                    facts = b2.codegen_diagnosis(folder, 2, b2_compare.CODEGEN_SUMMARY)
            finally:
                b2.MAX_SCAN = saved
            self.assertEqual(facts["outputs"]["codegen.stderr"]["kind"], "large")
            self.assertEqual(facts["reason"], "none")
            self.assertEqual(facts["failure_line"], "none")
            self.assertEqual(facts["failure_stage"], "unknown")
            self.assertIn("not excluded: stderr is larger than the scan",
                          "\n".join(b2.diagnosis_lines(facts, 1)))


def sequence_stderr(names=("default.xex", "fifadllzf.xex"), stop=None, reason=None,
                    write=True, finish=True, edit=None):
    """A stderr of ReXGlue v0.11.0 (ui/progress.cpp), not a terminal, for `names`: the
    analysis of each module, the writing, the project phases and the end. `stop` is
    (module index, phase) after which the Failed line `reason` ends it; `edit` changes the
    list of lines before it is returned."""
    lines = HEADER + RUNTIME_LINES + BINARY + BINARY
    for index, name in enumerate(names):
        lines.append(f"  start  {name}")
        for phase in ("Register", "Scan", "Discover", "GapFill", "Merge", "Validate"):
            lines.append(f"  phase  {name}: {phase}")
            if stop == (index, phase):
                lines.append(f"Failed: {reason} (after 1.0s)")
                return edit(lines) if edit else lines
    for name in names if write else ():
        lines += [f"  start  {name}", f"  phase  {name}: Write"]
        if stop == (name, "Write"):
            lines.append(f"Failed: {reason} (after 2.0s)")
            return edit(lines) if edit else lines
        lines.append(f"  done   {name} (1.0s)")
    if finish:
        lines += ["  start  project::module_registry", "  done   project phase", "Done in 3.0s."]
    return edit(lines) if edit else lines


class SequenceTest(DiagnoseFixture):
    """PR #39, review 7258486859, R01: the measure of the validation, module by module,
    follows the sequence of the SDK, and anything else is inconsistent: nothing is measured.
    The names are compared with the expected ones and never shown."""

    NAMES = ("default.xex", "fifadllzf.xex")
    MILLICODE = "function 0x82100200 is millicode, which no config entry may replace"
    VALIDATION = "Validation failed: 2 unresolved calls, 0 millicode errors"

    def measure(self, lines, exit_code, cut=False, names=NAMES):
        text = "\n".join(lines) + "\n"
        name = f"b2-run-20261129T17{self.case:04d}Z"
        self.case += 1
        self.run_folder(text[:-10] if cut else text, "", name=name, exit_code=exit_code)
        with b1.RunFolder(os.path.join(self.logs, name)) as folder:
            facts = b2.codegen_diagnosis(folder, len(names), b2_compare.CODEGEN_SUMMARY,
                                         expected_names=list(names), exit_code=exit_code)
        return facts["modules_validated"], facts["stderr_sequence"]

    def test_the_sequence_of_the_sdk_is_measured(self):
        self.case = 0
        cases = (
            ("a success", sequence_stderr(), 0, (2, "consistent")),
            ("a refusal in Register of the second module",
             sequence_stderr(stop=(1, "Register"), reason=self.MILLICODE), 1, (1, "consistent")),
            ("a validation failed in the first module",
             sequence_stderr(stop=(0, "Validate"), reason=self.VALIDATION), 1,
             (1, "consistent")),
            ("a validation failed in the last module",
             sequence_stderr(stop=(1, "Validate"), reason=self.VALIDATION), 1,
             (2, "consistent")),
            ("the writing failed", sequence_stderr(stop=("default.xex", "Write"),
                                                   reason="Write failed for 'default'"), 1,
             (2, "consistent")),
            ("a failure before the analysis", HEADER + RUNTIME_LINES + [
                "Failed: Failed to load entrypoint XEX: Failed to load XEX (game:\\default.xex), "
                "cannot load game:\\default.xex, status C0000002 (after 1.2s)"], 1,
             (0, "consistent")))
        for label, lines, exit_code, expected in cases:
            with self.subTest(case=label):
                self.assertEqual(self.measure(lines, exit_code), expected)

    def test_anything_else_is_inconsistent(self):
        self.case = 100
        def swap(lines):
            return [line.replace("default.xex", "@").replace("fifadllzf.xex", "default.xex")
                    .replace("@", "fifadllzf.xex") if line.startswith("  ") and "start" in line
                    or "phase" in line or "done" in line else line for line in lines]
        def twice(lines):
            index = lines.index("  phase  default.xex: Validate")
            return lines[:index + 1] + [lines[index]] + lines[index + 1:]
        def marker_after_validate(lines):
            index = lines.index("  phase  default.xex: Validate")
            return lines[:index + 1] + ["    Title ID  4D5308D2"] + lines[index + 1:]
        def skip(lines):
            return [line for line in lines if line != "  phase  default.xex: Discover"]
        def other_phase(lines):
            return [line.replace("default.xex: GapFill", "default.xex: Unknown") for line in lines]
        def progress_after_failed(lines):
            return lines + ["  start  fifadllzf.xex"]
        def extra_module(lines):
            index = lines.index("  phase  fifadllzf.xex: Validate")
            return lines[:index + 1] + ["  start  other.xex"] + lines[index + 1:]
        cases = (
            ("other names, the same count", sequence_stderr(names=("a.xex", "b.xex")), 0),
            ("the modules in another order", sequence_stderr(edit=swap), 0),
            ("a Validate line twice", sequence_stderr(edit=twice), 0),
            ("a marker of an earlier stage after a Validate",
             sequence_stderr(edit=marker_after_validate), 0),
            ("a phase missing", sequence_stderr(edit=skip), 0),
            ("an unknown phase", sequence_stderr(edit=other_phase), 0),
            ("a Failed line after an exit status 0",
             sequence_stderr() + ["Failed: Write failed for 'x' (after 3.0s)"], 0),
            ("no Failed line after an exit status 1", sequence_stderr(), 1),
            ("an exit status that is neither 0 nor 1", sequence_stderr(), 137),
            ("progress after the Failed line", sequence_stderr(
                stop=(0, "Register"), reason=self.MILLICODE, edit=progress_after_failed), 1),
            ("a validation failure in Scan", sequence_stderr(
                stop=(0, "Scan"), reason=self.VALIDATION), 1),
            ("a refusal in Register after Validate", sequence_stderr(
                stop=(0, "Validate"), reason=self.MILLICODE), 1),
            ("a reason of an earlier stage in the analysis", sequence_stderr(
                stop=(1, "Register"), reason="Failed to load DLL module: fifadllzf"), 1),
            ("another module after the last validation", sequence_stderr(edit=extra_module), 0),
            ("no end", sequence_stderr(finish=False), 0))
        for label, lines, exit_code in cases:
            with self.subTest(case=label):
                self.assertEqual(self.measure(lines, exit_code), (0, "inconsistent"))
        with self.subTest(case="names that are not distinct"):
            self.assertEqual(self.measure(sequence_stderr(), 0,
                                          names=("default.xex", "default.xex")),
                             (0, "inconsistent"))
        with self.subTest(case="a cut stderr"):
            self.assertEqual(self.measure(sequence_stderr(), 0, cut=True), (0, "not known"))
        # Without the expected names, as diagnose calls it, nothing is measured.
        name = f"b2-run-20261129T17{self.case:04d}Z"
        self.run_folder("\n".join(sequence_stderr()) + "\n", "", name=name, exit_code=0)
        with b1.RunFolder(os.path.join(self.logs, name)) as folder:
            facts = b2.codegen_diagnosis(folder, 2, b2_compare.CODEGEN_SUMMARY)
        self.assertEqual((facts["modules_validated"], facts["stderr_sequence"]),
                         (None, "not known"))


def millicode_case(address, target="fifadllzf"):
    """(stderr lines, log lines) of a run whose second module fails in Register on a
    [functions] entry at a millicode helper (phase_register.cpp:698-704,
    project_recompiler.cpp:549), in the formats of ReXGlue v0.11.0."""
    phases = [f"  phase  default.xex: {p}" for p in
              ("Register", "Scan", "Discover", "GapFill", "Merge", "Validate")]
    return (HEADER + RUNTIME_LINES + BINARY + BINARY + ["  start  default.xex"] + phases
            + ["  start  fifadllzf.xex", "  phase  fifadllzf.xex: Register",
               f"Failed: function 0x{address} is millicode, which no config entry may "
               "replace (after 30.0s)"],
            [log_line("I", "system", RUNTIME_LINES[2]),
             log_line("E", "codegen", f"Analysis failed for '{target}'")])


class LocateTest(DiagnoseFixture):
    """Issue #32, comment 7254346243: for a millicode-config reason, diagnose finds, read
    only, the consumed [functions] entries at its address and names their provenance
    under fixed identifiers; never an address, a key, a name, a path, a value or a hash."""

    ADDRESS = "82100080"  # TEST_CONFIG: the one entry of config/fifadllzf.toml

    def config(self, name):
        return os.path.join(self.project, "config", name)

    def millicode_folder(self, address=None, name="b2-run-20261129T100000Z", log=True,
                         cut=False, record=True):
        stderr, log_lines = millicode_case(address or self.ADDRESS)
        text = "\n".join(stderr) + "\n"
        name = self.run_folder(text[:-15] if cut else text,
                               "".join(log_lines) if log else "", name=name)
        if record:
            b1.write_state(os.path.join(self.logs, name), {
                "tool_version": b2.VERSION, "command": "run", "phase": "complete",
                "binaries": [{}, {}],
                "config_digest": b2.inventory(b1, os.path.join(self.project, "config"))
                ["digest"],
                "manifest_sha256": b2.file_sha256(self.manifest)})
        return name

    def edit_manifest(self, module_includes=None, entry_includes=None, top=""):
        text = read_text(self.manifest)
        if module_includes is not None:
            text = text.replace('includes = ["config/fifadllzf.toml"]',
                                f"includes = {json.dumps(module_includes)}", 1)
        if entry_includes is not None:
            text = text.replace('includes = ["config/default.toml"]',
                                f"includes = {json.dumps(entry_includes)}", 1)
        with open(self.manifest, "w") as f:
            f.write(top + text)

    def test_the_entry_of_a_millicode_reason_is_located(self):
        out = self.diagnose(self.millicode_folder())
        self.assert_lines(out, (
            "  failure reason           millicode-config (stage analysis)\n",
            "  stage of the failure     analysis\n",
            "config correlation: read only; no address, key, name, path, value or hash is "
            "shown",
            "  address of the reason    read, aligned\n",
            "  configuration since run  unchanged (manifest, inventory and files read)\n",
            "  failing binary           module 1, from the log line and the phase counts, "
            "which agree\n",
            "  correlation with run     established\n",
            "  module 1 entries         1 consumed; by provenance include 1 1;",
            "  at the address           entrypoint 0, module 1 1, shared 0\n",
            "  entry 1                  module 1, include 1 (depth 1), fields none, other keys "
            "0, no name, no autofix marker in its file, canonical key\n",
            "correlation: one consumed entry of module 1 is at the address of the reason, in "
            "its include 1. Other entries at millicode addresses, if any, are not known from "
            "these outputs"))

    def test_provenances_layers_and_the_entry_in_effect(self):
        # Several layers at the same address: a nested include, the autofix section of
        # the module's file, a pointer list, the entrypoint's file and the shared layer.
        address = "82100100"
        seed = f'0x{address} = {{ name = "sub_{address}" }}\n'
        os.mkdir(self.config("sub"), 0o700)
        for name, text in (
                ("opts.toml", 'includes = ["sub/nested.toml"]\ncr_as_local = true\n'),
                (os.path.join("sub", "nested.toml"), "[functions]\n" + seed),
                ("fifadllzf.toml", "[functions]\n0x82100080 = {}\n# --- autofix ---\n" + seed),
                ("ptr.toml", "[functions]\n" + seed + '0x82100200 = { name = "x" }\n'),
                ("default.toml", "[functions]\n0x82000010 = {}\n0x82000020 = {}\n" + seed),
                ("shared.toml", "[functions]\n" + seed)):
            with open(self.config(name), "w") as f:
                f.write(text)
        self.edit_manifest(["config/opts.toml", "config/fifadllzf.toml", "config/ptr.toml"],
                           top='includes = ["config/shared.toml"]\n')
        out = self.diagnose(self.millicode_folder(address))
        self.assert_lines(out, (
            "  module 1 entries         5 consumed; by provenance include 1.1 1, include 2 2, "
            "include 3 2; after an autofix marker 1; named sub_<its address> 3; with size, "
            "end or parent 0; non-canonical keys 0; refused keys 0\n",
            "  entrypoint entries       3 consumed; by provenance include 1 3;",
            "  shared entries           1 consumed, merged into a module only when inside its "
            "image\n",
            "  at the address           entrypoint 1, module 1 3, shared 1\n",
            "  entry 1                  entrypoint, include 1 (depth 1)",
            "  entry 2                  module 1, include 1.1 (depth 2), fields name, other "
            "keys 0, a name of the form sub_<its address>, no autofix marker in its file",
            "  entry 3                  module 1, include 2 (depth 1), fields name, other keys "
            "0, a name of the form sub_<its address>, after the autofix marker, canonical key",
            "  entry 4                  module 1, include 3 (depth 1)",
            "  entry 5                  shared, include 1 (depth 1)",
            "  correlation with run     established\n",
            "correlation: 3 consumed entries of module 1 are at the address of the reason; "
            "the last one loaded, in its include 3, is in effect; the shared one is not "
            "merged over it (the module keeps its own entry); 1 entry of another binary is "
            "at it too."))

    def test_keys_and_entries_are_read_as_codegen_reads_them(self):
        # std::stoul after an optional 0x: no prefix, leading zeros and bits above 32 give
        # the same address; an entry codegen refuses while loading is no entry.
        with open(self.config("fifadllzf.toml"), "w") as f:
            f.write("[functions]\n"
                    "0x82100080 = { size = 8, end = 0x82100200 }\n"
                    '"0X82100080" = 5\n'
                    "0x0082100080 = { end = 0x82100000 }\n"
                    '82100080 = { name = "elsewhere", share_registers = true, note = 1 }\n'
                    "0x182100080 = {}\n"
                    "0xZZ = {}\n")
        out = self.diagnose(self.millicode_folder())
        self.assert_lines(out, (
            "  module 1 entries         2 consumed; by provenance include 1 2; after an "
            "autofix marker 0; named sub_<its address> 0; with size, end or parent 0; "
            "non-canonical keys 2; refused keys 4\n",
            "  at the address           entrypoint 0, module 1 2, shared 0\n",
            "  entry 1                  module 1, include 1 (depth 1), fields name, "
            "share_registers, other keys 1, another name, no autofix marker in its file, "
            "non-canonical key\n",
            "  entry 2                  module 1, include 1 (depth 1), fields none, other keys "
            "0, no name, no autofix marker in its file, non-canonical key\n",
            "correlation: 2 consumed entries of module 1 are at the address of the reason; "
            "the last one loaded, in its include 1, is in effect."))
        self.assertNotIn("elsewhere", out)

    def test_the_configuration_is_read_with_the_protections(self):
        # Links, a FIFO without a writer, a folder, a path outside config/ and a link on the
        # way are never read nor waited for, and are left as they are.
        secret = os.path.join(self.w, "elsewhere.toml")
        self.write_text(secret, f"[functions]\n0x{self.ADDRESS} = {{ name = \"{SENTINEL}\" }}\n")
        os.symlink(secret, self.config("link.toml"))
        os.mkfifo(self.config("fifo.toml"), 0o600)
        os.mkdir(self.config("dir.toml"), 0o700)
        os.symlink(os.path.dirname(secret), self.config("sublink"))
        self.edit_manifest(["config/fifadllzf.toml", "config/link.toml", "config/fifo.toml",
                            "config/dir.toml", "config/sublink/elsewhere.toml",
                            "config/missing.toml", "../outside.toml", "/abs.toml"])
        modes = {n: os.lstat(self.config(n)).st_mode for n in os.listdir(self.config(""))}
        out = self.diagnose(self.millicode_folder())
        self.assert_lines(out, (
            "  includes not read        absent 1, not-a-relative-path 1, not-regular 4, "
            "outside-config 1\n",
            "  configuration since run  not known: project config holds an unreadable or "
            "special entry\n",
            "  at the address           entrypoint 0, module 1 1, shared 0\n",
            "  correlation with run     not established: includes not read, configuration "
            "not shown to be the run's\n",
            "correlation: not established; in the files read now, 1 entry of module 1 and 0 "
            "shared are at the address of the reason; no conclusion on which entry the run "
            "consumed or which one was in effect."))
        self.assertEqual({n: os.lstat(self.config(n)).st_mode
                          for n in os.listdir(self.config(""))}, modes)
        # A manifest that is a FIFO, then a project folder that is a link.
        name = self.millicode_folder(name="b2-run-20261129T100001Z")
        os.rename(self.manifest, self.manifest + ".kept")
        os.mkfifo(self.manifest, 0o600)
        out = self.diagnose(name)
        self.assert_lines(out, (
            "  configuration since run  not known: the manifest is not-regular\n",
            "  manifest                 not-regular\n",
            "correlation: not established, the manifest is not readable"))
        os.unlink(self.manifest)
        os.rename(self.manifest + ".kept", self.manifest)
        moved = self.project + ".moved"
        os.rename(self.project, moved)
        os.symlink(moved, self.project)
        try:
            out = self.diagnose(name)
        finally:
            os.unlink(self.project)
            os.rename(moved, self.project)
        self.assertIn("config correlation: not established, the project folder is not "
                      "readable", out)

    def test_changes_missing_log_cut_reason_and_no_entry(self):
        neutral = ("no conclusion on which entry the run consumed or which one was in "
                   "effect.")
        cases = (
            ("configuration changed", dict(), "edit",
             ["  configuration since run  changed since the run\n",
              "  correlation with run     not established: configuration changed since the "
              "run\n",
              "correlation: not established; in the files read now, 1 entry of module 1 and "
              "0 shared are at the address of the reason; " + neutral]),
            ("no log line", dict(log=False), None,
             ["  failing binary           module 1, from the phase counts alone (presumed)\n",
              "  correlation with run     not established: the failing binary rests on one "
              "basis only\n", neutral]),
            ("cut stderr, no log line", dict(log=False, cut=True), None,
             ["  address of the reason    read, aligned, from a Failed line in a cut stderr\n",
              "  failing binary           not known: no log line names it, and the phase "
              "counts do not tell\n",
              "  correlation with run     not established: the Failed line is incomplete, "
              "the failing binary is not known\n",
              "correlation: not established; in the files read now, 1 entry of the binaries "
              "and 0 shared are at the address of the reason; " + neutral]),
            ("no entry at the address", dict(address="82100084"), None,
             ["  at the address           entrypoint 0, module 1 0, shared 0\n",
              "  correlation with run     established\n",
              "correlation: no consumed entry is at the address of the reason: the reading "
              "differs from codegen's."]),
            ("no digest recorded", dict(record=False), None,
             ["  configuration since run  not known: the run recorded no digest\n",
              "  correlation with run     not established: configuration not shown to be the "
              "run's\n", neutral]))
        for index, (label, options, action, expected) in enumerate(cases):
            with self.subTest(label=label):
                name = self.millicode_folder(name=f"b2-run-20261129T10010{index}Z", **options)
                if action == "edit":
                    with open(self.config("fifadllzf.toml"), "a") as f:
                        f.write("0x82100090 = {}\n")
                self.assert_lines(self.diagnose(name), expected)
                if action == "edit":
                    with open(self.config("fifadllzf.toml"), "w") as f:
                        f.write(TEST_CONFIG["fifadllzf.toml"])

    def test_no_conclusion_without_an_established_correlation(self):
        # Review 7255116476, point 1: what the files read now hold is told, but which entry
        # the run consumed, and which one was in effect, only when every condition holds.
        neutral = ("no conclusion on which entry the run consumed or which one was in "
                   "effect.")
        for word in ("in effect;", "one consumed entry", "is in effect."):
            self.assertNotIn(word, neutral)

        def missing_include():
            self.edit_manifest(["config/fifadllzf.toml", "config/missing.toml"])

        def shared_only():
            with open(self.config("fifadllzf.toml"), "w") as f:
                f.write("[functions]\n0x82100100 = {}\n")
            with open(self.config("shared.toml"), "w") as f:
                f.write(f"[functions]\n0x{self.ADDRESS} = {{}}\n")
            self.edit_manifest(top='includes = ["config/shared.toml"]\n')

        def restore():
            with open(self.config("fifadllzf.toml"), "w") as f:
                f.write(TEST_CONFIG["fifadllzf.toml"])
            self.write_manifest()

        stderr, log = millicode_case(self.ADDRESS)
        cases = (
            ("an include not read", missing_include, {},
             "includes not read", "1 entry of module 1 and 0 shared"),
            ("a cut Failed line, the log alone", None, {"cut": True},
             "the Failed line is incomplete, the failing binary rests on one basis only",
             "1 entry of module 1 and 0 shared"),
            ("the log and the phases disagree", None, {"target": "default"},
             "the failing binary is not known", "1 entry of the binaries and 0 shared"),
            ("a shared entry alone", shared_only, {},
             "a shared entry, merged only inside the module image, is not checked",
             "0 entries of module 1 and 1 shared"))
        for index, (label, prepare, options, reasons, seen) in enumerate(cases):
            with self.subTest(label=label):
                if prepare:
                    prepare()
                name = f"b2-run-20261129T10020{index}Z"
                err, log_lines = millicode_case(self.ADDRESS, options.get("target",
                                                                          "fifadllzf"))
                text = "\n".join(err) + "\n"
                self.run_folder(text[:-15] if options.get("cut") else text,
                                "".join(log_lines), name=name)
                b1.write_state(os.path.join(self.logs, name), {
                    "tool_version": b2.VERSION, "command": "run", "phase": "complete",
                    "binaries": [{}, {}],
                    "config_digest": b2.inventory(b1, os.path.join(self.project, "config"))
                    ["digest"], "manifest_sha256": b2.file_sha256(self.manifest)})
                out = self.diagnose(name)
                self.assert_lines(out, (
                    f"  correlation with run     not established: {reasons}\n",
                    f"correlation: not established; in the files read now, {seen} are at the "
                    "address of the reason; " + neutral))
                for word in ("is in effect", "one consumed entry", "not merged over it"):
                    self.assertNotIn(word, out)
                restore()

    def test_the_inputs_are_those_surveyed(self):
        # Review 7255116476, point 2: the bytes parsed are those of the survey taken, on the
        # same tree, before and after the reads, and the survey is the run's.
        identity = (1, 2, 10, 3)
        entry = ["x.toml", "file", 0o100600, 10, 3, 4, 1, 2, "sha-x"]
        survey = ("ok", "digest-run", {"x.toml": entry})
        state = {"config_digest": "digest-run", "manifest_sha256": "sha-m"}
        read = [("m.toml", None, "sha-m"), ("config/x.toml", identity, "sha-x")]
        cases = (
            ("the same", state, survey, survey, read,
             "unchanged (manifest, inventory and files read)"),
            ("no digest", {}, survey, survey, read, "not known: the run recorded no digest"),
            ("the manifest changed", state, survey, survey,
             [("m.toml", None, "sha-other")] + read[1:], "changed since the run"),
            ("the tree changed", state, ("ok", "digest-other", survey[2]), survey, read,
             "changed since the run"),
            ("changed while read", state, survey, ("ok", "digest-other", survey[2]), read,
             "changed while read"),
            ("another inode", state, survey, survey,
             read[:1] + [("config/x.toml", (1, 9, 10, 3), "sha-x")],
             "not known: a file read is not the one surveyed"),
            ("other bytes", state, survey, survey,
             read[:1] + [("config/x.toml", identity, "sha-y")],
             "not known: a file read is not the one surveyed"),
            ("a file outside the survey", state, survey, survey,
             read + [("config/y.toml", identity, "sha-x")],
             "not known: a file read is not the one surveyed"),
            ("a special entry", state, ("special", None, {}), survey, read,
             "not known: project config holds an unreadable or special entry"),
            ("not readable", state, survey, ("not readable", None, {}), read,
             "not known: project config is not readable"),
            ("the manifest not read", state, survey, survey, read[1:],
             "not known: the manifest was not read"))
        for label, st, before, after, files, expected in cases:
            with self.subTest(label=label):
                self.assertEqual(b2.inputs_since_run(st, before, after, files, "m.toml"),
                                 expected)
        # End to end: the same content under another inode is not the run's tree.
        name = self.millicode_folder(name="b2-run-20261129T100300Z")
        path = self.config("fifadllzf.toml")
        os.rename(path, path + ".old")
        self.write_text(path, TEST_CONFIG["fifadllzf.toml"])
        os.unlink(path + ".old")
        self.assert_lines(self.diagnose(name), (
            "  configuration since run  changed since the run\n",
            "  correlation with run     not established: configuration changed since the "
            "run\n"))

    def test_other_reasons_are_not_correlated(self):
        stderr, log = codegen_case("modules")
        out = self.diagnose(self.run_folder("\n".join(stderr) + "\n", "".join(log)))
        self.assertIn("config correlation: not applicable to the reason entry-load", out)
        self.assertNotIn("address of the reason", out)


def real_bwrap():
    return t1.real_bwrap()


RUN2 = "b2-run-20261129T194052Z"
UNRESOLVED = ("Unresolved bl target 0x82000040 from 0x82000010",
              "Unresolved b target 0x82000044 from 0x82000014",
              "Unresolved function 0x82000048 from 0x82000018",
              "Unresolved function 0x8200004C from 0x8200001C (no CallTarget in FunctionNode)",
              "Unresolved conditional branch to 0x82000050 from 0x82000020",
              "Unresolved conditional branch to 0x82000054 from 0x82000024 (no CallTarget)")
CODEGEN_SUMMARY = "Codegen summary: 718 written, 0 unchanged, 0 deleted, 0 module(s) up to date"
row = b2.row


class PostflightFixture(DiagnoseFixture):
    """A run folder of a second real run, as the tool leaves it: the guard output lists
    files written outside the private folder, at made-up places of the fixture, and the
    report holds the same findings with redacted details; the times of the marker, of the
    codegen outputs, of the guard output and of the report are set from now."""

    def redact(self):
        return b1.Redactor(os.path.realpath(self.private), os.path.realpath(self.repo),
                           os.path.realpath(self.home))

    def write_run(self, paths, reported=None, incomplete=False, watch=(), times=None,
                  c21=(), log="", name=RUN2, output="postflight.txt", count=None,
                  codegen_status=0):
        run_dir = os.path.join(self.logs, name)
        os.mkdir(run_dir, 0o700)
        times = dict({"marker": -1000, "end": 1000, "seconds": 1500.0, "postflight": 2000,
                      "report": 3000}, **(times or {}))
        details = [f"file written outside the private folder: {p}" for p in paths]
        if incomplete:
            details.append("incomplete check: 1 location(s) could not be read")
        total = len(details) if count is None else count
        text = "\n".join(["note: optional watched folder absent: none"]
                         + [f"FINDING: {d}" for d in details] + [f"{total} finding(s)"]) + "\n"
        files = {"codegen.stdout": "", "codegen.stderr": "", "codegen.log": log,
                 "b2.marker": "", output: text}
        for file, content in files.items():
            if file in times.get("absent", ()):
                continue
            mode = "wb" if isinstance(content, bytes) else "w"
            with open(os.path.join(run_dir, file), mode) as f:
                f.write(content)
        b1.write_state(run_dir, {"tool_version": b2.VERSION, "command": "run",
                                 "phase": "complete", "binaries": [{}, {}],
                                 "watch": list(watch), "codegen_status": codegen_status})
        redact = self.redact()
        reported = paths if reported is None else reported
        findings = [{"code": "guard-written-outside",
                     "detail": redact(f"file written outside the private folder: {p}")}
                    for p in reported]
        if incomplete:
            findings.append({"code": "guard-incomplete", "detail": "incomplete check"})
        steps = [{"step": "codegen", "exit_code": 0, "seconds": times["seconds"],
                  "facts": {}, "findings": []},
                 {"step": "postflight", "status": "finding", "exit_code": 1,
                  "output": output, "facts": {}, "notes": [], "findings": findings}]
        for detail in ([c21] if isinstance(c21, str) else c21):
            steps.append({"step": "c21", "status": "finding", "facts": {},
                          "findings": [{"code": "codegen-log-refused", "detail": detail}]})
        if len(c21) > 1 and not isinstance(c21, str):
            # Two refusals in one step, as a report could hold them.
            steps = steps[:2] + [{"step": "c21", "status": "finding", "facts": {},
                                  "findings": [{"code": "codegen-log-refused", "detail": d}
                                               for d in c21]}]
        with open(os.path.join(run_dir, "report.json"), "w") as f:
            json.dump({"steps": steps}, f)
        now = time.time()
        for file, key in (("b2.marker", "marker"), ("codegen.stdout", "end"),
                          ("codegen.stderr", "end"), ("codegen.log", "end"),
                          (output, "postflight"), ("report.json", "report")):
            if os.path.exists(os.path.join(run_dir, file)):
                os.utime(os.path.join(run_dir, file), (now, now + times[key]))
        return name

    def make(self, *parts, link=None, content="x"):
        path = os.path.join(*parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if link:
            os.symlink(link, path)
        else:
            with open(path, "w") as f:
                f.write(content)
        return path

    def classify(self, name=RUN2, index=None):
        # postflight_lines in this process, with the places of the fixture.
        ctx = types.SimpleNamespace(private=os.path.realpath(self.private),
                                    home=os.path.realpath(self.home),
                                    tmp_watch=os.path.normpath(self.tmp),
                                    repo=os.path.realpath(self.repo), redact=self.redact())
        saved = b2.private_index
        if index:
            b2.private_index = index
        try:
            with b1.RunFolder(os.path.join(self.logs, name)) as folder:
                _, state = folder.json(b1.STATE_FILE)
                steps = b1.report_steps(folder.json("report.json")[1])
                lines = b2.postflight_lines(ctx, folder, state, steps)
        finally:
            b2.private_index = saved
        text = "\n".join(lines) + "\n"
        self.assert_undisclosed(text)
        return text

    def refusal(self, name=RUN2):
        # log_refusal_lines in this process, on the facts of the run's stderr.
        with b1.RunFolder(os.path.join(self.logs, name)) as folder:
            _, state = folder.json(b1.STATE_FILE)
            steps = b1.report_steps(folder.json("report.json")[1])
            facts = b2.codegen_diagnosis(folder, 2, b2_compare.CODEGEN_SUMMARY)
            lines = b2.log_refusal_lines(folder, state, steps, b2_compare, facts)
        text = "\n".join(lines) + "\n"
        self.assert_undisclosed(text)
        return text

    def external_paths(self):
        return [self.make(self.home, ".cache", "app", "a.bin"),
                self.make(self.home, ".config", "b", link="nowhere"),
                self.make(self.home, "Documents", "v.txt"),
                self.bound_file,
                self.make(self.repo, "result"),
                self.make(self.persist, "p.dat"),
                self.make(self.tmp, "t.txt")]


class PostflightTest(PostflightFixture):
    """Issue #32, comment 7261851098; PR #40, review 7263059484 (R01): the written-outside
    findings of postflight, read only, in fixed categories and counts. The record of the run
    is checked first; the state now is an observation; a global conclusion needs a
    consistent record and every path known now, and a shared identity is always
    signalled."""

    def no_conclusion(self, out, *reasons):
        found = re.search(r"^postflight: no global conclusion: (.*)$", out, re.M)
        self.assertIsNotNone(found, out)
        for reason in reasons:
            self.assertIn(reason, found.group(1))
        self.assertNotIn("postflight: now, the", out)

    def test_findings_are_classified_by_place_nature_and_time(self):
        tmp = self.tmp
        paths = self.external_paths() + [os.path.join(tmp, "gone.txt"),
                                         os.path.join(tmp, "sub", "linkdir", "f"),
                                         "relative/x"]
        self.make(tmp, "elsewhere", "f")
        os.makedirs(os.path.join(tmp, "sub"))
        os.symlink(os.path.join(tmp, "elsewhere"), os.path.join(tmp, "sub", "linkdir"))
        name = self.write_run(paths, watch=[self.persist])
        out = self.diagnose(name)
        self.assert_lines(out, (
            "postflight findings: read only; no path, name, value or hash is shown; the "
            "record of the run, then the state now, which proves nothing of the past\n",
            "postflight record (the run):\n",
            row("findings in the report", "guard-written-outside 10, guard-incomplete 0, "
                                          "guard-error 0, other 0") + "\n",
            row("guard output", "lines 12, in no known form 0, finding lines 10, their count "
                                "matches") + "\n",
            row("correspondence", "written-outside lines 10, in the report 10; the same "
                                  "details as the report") + "\n",
            row("distinct paths", "10 (repeated 0)") + "\n",
            "postflight state now (metadata read today, not at the run):\n",
            row("location now", "private folder by path or identity 0, external 7, "
                                "unknown 3") + "\n",
            row("where", "home 4, mount under home 1, tmp 3, mount under tmp 0, repository 1, "
                         "mount elsewhere 0, none 1 (in 1 of 1 watched mounts)") + "\n",
            row("under home", "cache 1, config 1, data 0, state 0, other .local 0, "
                              "other hidden 0, visible 2, top level 1") + "\n",
            row("now", "regular file 6, link 1, other type 0, gone 1, through a link 1, "
                       "unreadable 0, not absolute 1; with several links 0") + "\n",
            row("owner now", "the user 7, root 0, another 0") + "\n",
            row("last change seen now", "before the marker 0, after the marker, before the "
                "codegen 0, during the codegen 7, after the codegen, before postflight 0, "
                "changed again since postflight 0, in the window, codegen times not known 0, "
                "not known 3") + "\n",
            row("identities now", "distinct 7, shared by several paths 0") + "\n",
            row("relation now", "same identity as a private entry 0, under an alias of the "
                                "private folder 0") + "\n",
            "postflight: no global conclusion: 3 paths not known now\n"))
        self.assertIn(row("private index", "examined "), out)
        self.assertNotIn("ATTENTION", out)

    def test_a_consistent_record_of_known_paths_is_concluded_on_now_only(self):
        name = self.write_run(self.external_paths(), watch=[self.persist])
        out = self.diagnose(name)
        self.assert_lines(out, (
            row("location now", "private folder by path or identity 0, external 7, "
                                "unknown 0"),
            "; complete\n",
            "postflight: now, the 7 paths of a consistent record are outside the private "
            "folder and share no identity with it; this is the state now: it proves neither "
            "what was written during the run nor by whom, nor that no copy was made\n"))

    def test_the_time_of_each_change_is_placed_in_the_window(self):
        cases = (({"marker": 500}, "before the marker"),
                 ({"seconds": 100.0}, "after the marker, before the codegen"),
                 ({}, "during the codegen"),
                 ({"end": -100, "seconds": 10.0}, "after the codegen, before postflight"),
                 ({"end": -100, "seconds": 10.0, "postflight": -50},
                  "changed again since postflight"),
                 ({"absent": ("codegen.stdout", "codegen.stderr", "codegen.log")},
                  "in the window, codegen times not known"),
                 ({"absent": ("b2.marker",)}, "not known"))
        for index, (times, slot) in enumerate(cases):
            with self.subTest(slot=slot):
                path = self.make(self.home, ".cache", f"t{index}")
                name = self.write_run([path], times=times,
                                      name=f"b2-run-20261129T19405{index}Z")
                self.assertIn(b2.counts_line("last change seen now", {slot: 1}, b2.WHEN)
                              + "\n", self.classify(name))

    def test_the_record_must_match_the_report(self):
        one, two, three = (self.make(self.tmp, n) for n in ("one", "two", "three"))
        cases = (
            # The same number of findings, other paths.
            ([one, two], {"reported": [one, three]}, "NOT the same details as the report "
             "(2 differ)", "the output and the report differ"),
            # One finding more in the report.
            ([one, two], {"reported": [one, two, three]}, "NOT the same details as the "
             "report (1 differ)", "the output and the report differ"),
            # A path listed twice, in the output and in the report.
            ([one, one, two], {}, "repeated 1", "repeated paths"),
            # A finding count that is not the number of finding lines.
            ([one, two], {"count": 3}, "their count differs",
             "the finding count of the guard output differs"))
        for index, (paths, changes, shown, reason) in enumerate(cases):
            with self.subTest(reason=reason, shown=shown):
                name = self.write_run(paths, name=f"b2-run-20261129T19406{index}Z",
                                      **changes)
                out = self.classify(name)
                self.assertIn(shown, out)
                self.no_conclusion(out, reason)

    def test_a_name_with_a_line_break_is_ambiguous(self):
        # The guard prints the name on two lines; guard_step split it the same way for the
        # report. The second part is a line in no known form, the first a path gone.
        path = self.make(self.home, "Documents", "a\nb")
        name = self.write_run([path], reported=[path.split("\n")[0]])
        out = self.classify(name)
        self.assert_lines(out, (
            row("guard output", "lines 4, in no known form 1, finding lines 1, their count "
                                "matches"),
            "the same details as the report",
            row("now", "regular file 0, link 0, other type 0, gone 1")))
        self.no_conclusion(out, "lines of the guard output in no known form",
                           "1 paths not known now")

    def test_an_incomplete_check_index_or_output_concludes_nothing(self):
        path = self.make(self.tmp, "t")
        self.no_conclusion(self.classify(self.write_run([path], incomplete=True)),
                           "the postflight check was incomplete")
        name = self.write_run([path], name="b2-run-20261129T194053Z")
        out = self.classify(name, index=lambda private: (
            set(), set(), {"examined": 3, "folders": 1, "other entries": 0},
            {"limit reached": 1}))
        self.assertIn(row("private index", "examined 3, folders 1, other entries 0; "
                                           "INCOMPLETE: limit reached 1"), out)
        self.no_conclusion(out, "the private folder was not read in full")
        name = self.write_run([path], times={"absent": ("postflight.txt",)},
                              name="b2-run-20261129T194054Z")
        self.assert_lines(self.classify(name), (
            row("guard output", "absent"),
            "postflight: no classification and no global conclusion: the guard output is not "
            "readable in full\n"))
        if os.geteuid() != 0:
            locked = os.path.join(self.tmp, "locked")
            self.make(locked, "f")
            os.chmod(locked, 0)
            self.addCleanup(os.chmod, locked, 0o700)
            name = self.write_run([os.path.join(locked, "f")],
                                  name="b2-run-20261129T194055Z")
            out = self.classify(name)
            self.assertIn("unreadable 1, not absolute 0", out)
            self.no_conclusion(out, "1 paths not known now")

    def test_repeated_identities_and_links_are_counted(self):
        one = self.make(self.home, ".local", "state", "h1")
        two = os.path.join(self.home, ".local", "share", "h2")
        os.link(one, two)
        out = self.classify(self.write_run([one, two]))
        self.assert_lines(out, (
            row("under home", "cache 0, config 0, data 1, state 1, other .local 0"),
            "; with several links 2\n",
            row("identities now", "distinct 1, shared by several paths 1")))

    def test_a_shared_identity_is_signalled_even_on_a_partial_record(self):
        private = self.make(self.private, "generated", "default", "out.cpp")
        outside = os.path.join(self.home, "Documents", "copy.cpp")
        os.makedirs(os.path.dirname(outside))
        os.link(private, outside)
        # The report lists one finding more than the output: the record is partial.
        name = self.write_run([outside], reported=[outside, os.path.join(self.tmp, "x")])
        out = self.diagnose(name)
        self.assert_lines(out, (
            row("location now", "private folder by path or identity 1, external 0, "
                                "unknown 0"),
            row("relation now", "same identity as a private entry 1, under an alias of the "
                                "private folder 0"),
            "postflight: ATTENTION, 1 findings share an identity or a folder with the private "
            "folder now: keep the run folder, the private folder and these files as they "
            "are; delete, move or open nothing; start no run; share these counts\n"))
        self.no_conclusion(out, "the output and the report differ", "a shared identity")

    def test_an_alias_of_the_private_folder_is_signalled(self):
        # A bind mount of the private folder needs root: its identity is given to a folder
        # of the fixture instead.
        alias = os.path.join(self.home, "alias")
        path = self.make(alias, "inside", "f")
        st = os.lstat(alias)
        real = b2.private_index

        def index(private):
            folders, entries, counts, problems = real(private)
            return folders | {(st.st_dev, st.st_ino)}, entries, counts, problems

        out = self.classify(self.write_run([path]), index=index)
        self.assert_lines(out, (
            row("location now", "private folder by path or identity 1, external 0, "
                                "unknown 0"),
            row("relation now", "same identity as a private entry 0, under an alias of the "
                                "private folder 1"),
            "postflight: ATTENTION, 1 findings share"))
        self.no_conclusion(out, "a shared identity")

    def test_every_path_must_be_external_for_a_conclusion(self):
        # A path under the private folder by its path, with no identity shared: an index
        # that saw nothing of the private folder lets no relation appear, yet no conclusion
        # is drawn (PR #40, review 7277184349, point 3).
        path = os.path.realpath(self.make(self.private, "x"))
        out = self.classify(self.write_run([path]), index=lambda private: (
            set(), set(), {"examined": 1, "folders": 1, "other entries": 0}, {}))
        self.assertIn(row("location now", "private folder by path or identity 1, external 0, "
                                          "unknown 0"), out)
        self.assertNotIn("ATTENTION", out)
        self.no_conclusion(out, "1 paths in the private folder by path or identity now")

    def test_a_run_without_written_outside_finding_is_told_so(self):
        name = self.run_folder("", "", exit_code=0, name=RUN2)
        out = self.diagnose(name)
        self.assert_lines(out, ("postflight: no written-outside finding in the report\n",
                                "c21 log refusal: none in the report\n"))


class PrivateIndexTest(PostflightFixture):
    """PR #40, review 7263059484 (R02): the private folder is walked with descriptors, never
    through a link, its folders checked before and after, folders and other entries
    counted against the limit, a mount and any change making it incomplete."""

    def index_tree(self):
        top = os.path.join(self.w, "index")
        for rel in ("a/b/c", "a/d", "e"):
            os.makedirs(os.path.join(top, rel))
        for rel in ("f1", "a/f2", "a/b/c/f3"):
            self.make(top, rel)
        outside = self.make(self.w, "outside", "o1")
        os.symlink(os.path.dirname(outside), os.path.join(top, "a", "to-outside"))
        return top, os.lstat(outside)

    def test_the_walk_counts_and_follows_no_link(self):
        top, outside = self.index_tree()
        folders, entries, counts, problems = b2.private_index(top)
        self.assertEqual(problems, {})
        # top, a, a/b, a/b/c, a/d, e; three files and one link; every entry examined.
        self.assertEqual(counts, {"examined": 10, "folders": 6, "other entries": 4})
        self.assertNotIn((outside.st_dev, outside.st_ino), entries)
        st = os.lstat(os.path.join(top, "a", "b"))
        self.assertIn((st.st_dev, st.st_ino), folders)

    def test_the_limit_counts_folders_and_the_depth_is_bounded(self):
        top, _ = self.index_tree()
        self.assertEqual(b2.private_index(top, limit=3)[3], {"limit reached": 1})
        # a and e are walked at depth 1; b and d, below a, are too deep.
        self.assertEqual(b2.private_index(top, depth=1)[3], {"too deep": 2})
        self.assertEqual(b2.private_index(os.path.join(self.w, "absent"))[3],
                         {"unreadable": 1})
        os.symlink(top, os.path.join(self.w, "link"))
        self.assertEqual(b2.private_index(os.path.join(self.w, "link"))[3],
                         {"path through a link": 1})

    def test_changes_and_replacements_during_the_walk_are_seen(self):
        top = os.path.join(self.w, "index")
        self.make(top, "a", "f")
        real, calls = os.scandir, []

        def scandir(fd):
            calls.append(1)
            if len(calls) == 2:
                # While a folder is walked, it is replaced at its place, and the top folder
                # changes.
                os.rename(os.path.join(top, "a"), os.path.join(top, "a-old"))
                os.mkdir(os.path.join(top, "a"))
            return real(fd)

        os.scandir = scandir
        try:
            problems = b2.private_index(top)[3]
        finally:
            os.scandir = real
        self.assertIn("replaced during the walk", problems)
        self.assertIn("changed during the walk", problems)

    def test_the_folder_is_reached_from_the_root_and_checked_again(self):
        # PR #40, review 7277184349, point 1: a folder on the way replaced by a link, and
        # the private folder replaced at its place during the walk.
        top, _ = self.index_tree()
        real = os.path.join(self.w, "real")
        os.rename(top, os.path.join(self.w, "moved"))
        os.mkdir(real)
        os.rename(os.path.join(self.w, "moved"), os.path.join(real, "index"))
        os.symlink(real, os.path.join(self.w, "parent"))
        self.assertEqual(b2.private_index(os.path.join(self.w, "parent", "index"))[3],
                         {"path through a link": 1})
        top = os.path.join(real, "index")
        scandir, calls = os.scandir, []

        def replacing(fd):
            calls.append(1)
            if len(calls) == 1:
                os.rename(top, top + "-old")
                os.mkdir(top)
            return scandir(fd)

        os.scandir = replacing
        try:
            problems = b2.private_index(top)[3]
        finally:
            os.scandir = scandir
        self.assertIn("replaced during the walk", problems)

    def test_a_mount_of_the_same_file_system_is_not_walked(self):
        # A bind mount needs root: the mount id of one folder is made to differ instead.
        top, _ = self.index_tree()
        self.make(top, "e", "inside")
        fd = os.open(top, os.O_PATH | os.O_DIRECTORY)
        try:
            self.assertIsInstance(b2.mount_id(fd), int)
        finally:
            os.close(fd)
        mounted = os.lstat(os.path.join(top, "e"))
        real = b2.mount_id

        def mount_id(fd):
            st = os.fstat(fd)
            value = real(fd)
            return value + 1 if (st.st_dev, st.st_ino) == (mounted.st_dev,
                                                           mounted.st_ino) else value

        b2.mount_id = mount_id
        try:
            _, entries, counts, problems = b2.private_index(top)
            b2.mount_id = lambda fd: None
            unverified = b2.private_index(top)[3]
        finally:
            b2.mount_id = real
        self.assertEqual(problems, {"another mount": 1})
        # Its file is neither listed nor counted.
        inside = os.lstat(os.path.join(top, "e", "inside"))
        self.assertNotIn((inside.st_dev, inside.st_ino), entries)
        self.assertEqual(counts, {"examined": 10, "folders": 6, "other entries": 4})
        self.assertEqual(unverified, {"mounts not verifiable": 1})

    def test_refused_entries_count_towards_the_limit(self):
        top = os.path.join(self.w, "index")
        for name in ("g1", "g2", "g3", "g4"):
            self.make(top, name)
        real = os.stat

        def vanishing(path, *args, dir_fd=None, follow_symlinks=True):
            if dir_fd is not None and path in ("g1", "g2", "g3", "g4"):
                raise FileNotFoundError(path)
            return real(path, *args, dir_fd=dir_fd, follow_symlinks=follow_symlinks)

        os.stat = vanishing
        try:
            _, _, counts, problems = b2.private_index(top, limit=3)
        finally:
            os.stat = real
        self.assertEqual(problems, {"changed during the walk": 2, "limit reached": 1})
        self.assertEqual(counts, {"examined": 3, "folders": 1, "other entries": 0})

    def test_a_folder_on_another_file_system_is_not_walked(self):
        top, _ = self.index_tree()
        real = os.stat

        def fake_stat(path, *args, dir_fd=None, follow_symlinks=True):
            st = real(path, *args, dir_fd=dir_fd, follow_symlinks=follow_symlinks)
            if path == "e" and dir_fd is not None:
                fields = list(st[:10])
                fields[2] += 1
                st = os.stat_result(fields, {k: getattr(st, k) for k in (
                    "st_atime_ns", "st_mtime_ns", "st_ctime_ns", "st_blksize", "st_blocks",
                    "st_rdev")})
            return st

        os.stat = fake_stat
        try:
            _, _, counts, problems = b2.private_index(top)
        finally:
            os.stat = real
        self.assertEqual(problems, {"another file system": 1})
        self.assertEqual(counts["folders"], 6)


class LogRefusalTest(PostflightFixture):
    """Issue #32, comment 7261851098; PR #40, review 7263059484 (R03): the refusal of the
    report is its record; the log read now is parsed again with the arguments of c21, and a
    refusal is reproduced only when it is the very same; partial counts confirm and exclude
    nothing. D-023 stays as it is."""

    def log(self, *lines, summary=True, end="\n"):
        text = "".join([log_line("I", "rexglue", "Recompiling wc2010")]
                       + [log_line("E", "codegen", line) for line in lines]
                       + ([log_line("I", "rexglue", CODEGEN_SUMMARY)] if summary else []))
        return text[:-1] + end if end != "\n" else text

    def test_each_refusal_of_parse_log_has_its_category(self):
        info = log_line("I", "rexglue", CODEGEN_SUMMARY)
        error = "  bl 0x82000040 from 0x82000010 has a target in no function"
        failed = "Validation failed: {} unresolved calls, 0 millicode errors"
        cases = ((b"\xff\n", False, None, "encoding"),
                 (b"\n", False, None, "empty"),
                 (info.rstrip("\n"), True, None, "summary: the last line is cut"),
                 (log_line("I", "x", "hello"), True, None,
                  "summary: no Codegen summary after an exit status 0"),
                 (info + info, True, None, "summary: two Codegen summary lines"),
                 (log_line("E", "codegen", UNRESOLVED[0]), False, None,
                  "format: a line about an entry in no known format"),
                 (log_line("E", "codegen", "Invalid function address key: zz"), False, None,
                  "format: a [functions] key refused by ReXGlue"),
                 (log_line("E", "x", failed.format(1)) + log_line("E", "x", failed.format(2)),
                  False, None, "inconsistency: two failure summaries"),
                 (log_line("E", "x", failed.format(1)) + log_line("E", "x", error), False,
                  (2, 0), "inconsistency: the summaries of the log and stderr differ"),
                 (log_line("E", "x", error), False, None,
                  "inconsistency: errors without a failure summary"),
                 (log_line("E", "x", failed.format(1)) + info, True, None,
                  "summary: a failure summary after an exit status 0"),
                 (log_line("E", "x", failed.format(2)) + log_line("E", "x", error), False,
                  None, "inconsistency: the counts of the summary and the errors differ"))
        for data, completed, summary, category in cases:
            with self.subTest(category=category):
                data = data if isinstance(data, bytes) else data.encode()
                with self.assertRaises(b2_compare.Refused) as caught:
                    b2_compare.parse_log("codegen.log", completed=completed,
                                         stderr_summary=summary, data=data)
                self.assertEqual(b2.refusal_reason(str(caught.exception)), category)
        for detail, category in (("codegen.log: absent", "read"),
                                 ("codegen.log: unreadable", "read"),
                                 ("codegen.log: not-regular", "read"),
                                 ("cannot read codegen.log: denied", "read"),
                                 ("codegen.log: larger than the scan", "size"),
                                 ("a reason of a later version", "other")):
            self.assertEqual(b2.refusal_reason(detail), category)

    def test_the_lines_of_the_log_are_counted_by_family(self):
        log = ([log_line("I", "rexglue", "Recompiling wc2010")]
               + [log_line("E" if "bl" in line or "function" in line else "W", "codegen",
                           line) for line in UNRESOLVED]
               + [log_line("E", "codegen", UNRESOLVED[0]),
                  log_line("E", "codegen", "functions 0x82000058 in a format of a later "
                                           "version"),
                  log_line("W", "codegen", "Analyze: function 0x8200005C not in any code "
                                           "region"),
                  "free text\n", log_line("I", "rexglue", CODEGEN_SUMMARY)])
        counts, builder = b2.log_lines_count("".join(log).encode(), b2_compare)
        self.assertEqual((counts["lines"], counts["E"], counts["W"], counts["I"],
                          counts["other format"], counts["no known format"],
                          counts["known diagnostics"], counts["Codegen summary"]),
                         (12, 5, 4, 2, 1, 8, 1, 1))
        self.assertEqual(builder, {"unresolved function, no call target": 1,
                                   "unresolved function": 1,
                                   "unresolved conditional branch, no call target": 1,
                                   "unresolved conditional branch": 1, "unresolved b": 1,
                                   "unresolved bl": 2, "other": 1})

    def test_the_same_refusal_is_reproduced_without_disclosure(self):
        name = self.write_run([], log=self.log(*UNRESOLVED),
                              c21="codegen.log:2: diagnostic in an unknown format")
        out = self.diagnose(name)
        self.assert_lines(out, (
            "c21 log refusal: read only; no line, address, name or value is shown; the "
            "record of the run, then the log read now\n",
            "c21 log refusal record (the run):\n",
            row("refusals in the report", "1; category format: a line about an entry in no "
                                          "known format") + "\n",
            row("fingerprint of the log", "none was kept at the run") + "\n",
            "c21 log refusal now (the log read today):\n",
            row("log now", "lines 8, complete; changed after the report no (by its "
                           "modification time)") + "\n",
            row("parser now", "format: a line about an entry in no known format") + "\n",
            row("concordance", "the same refusal as the report") + "\n",
            row("refused line now", "builder: unresolved bl") + "\n",
            row("lines by level (complete)", "E 6, W 0, I 2, other level 0, other format 0")
            + "\n",
            row("known lines (complete)", "unresolved calls 0, millicode 0, failure "
                "summaries 0, Codegen summary 1, refused keys 0, known diagnostics 0") + "\n",
            row("no known format (complete)", "6: builder unresolved function, no call "
                "target 1, builder unresolved function 1, builder unresolved conditional "
                "branch, no call target 1, builder unresolved conditional branch 1, builder "
                "unresolved b 1, builder unresolved bl 1, other 0") + "\n",
            "c21 log refusal: reproduced on the log read now: the refusal of the report, at "
            "the same line, a line of the code builder about an unresolved target "
            "(unresolved bl); the log holds 6 such lines; the log was not fingerprinted at "
            "the run; C2.1 stays not measured (D-023); to count such lines is a change of "
            "the rule, for arbitration\n",
            "postflight: no written-outside finding in the report\n"))
        self.assertNotIn("c21 log refusal: the counts are partial", out)

    def test_a_refusal_is_not_reproduced_without_the_same_record(self):
        log = self.log(*UNRESOLVED)
        unknown = "codegen.log:2: diagnostic in an unknown format"
        cases = (
            # The report names another line.
            ({"c21": "codegen.log:3: diagnostic in an unknown format"},
             "NOT the refusal of the report"),
            # Two refusals in the report.
            ({"c21": [unknown, "codegen.log: not UTF-8"]},
             "not established: several refusals in the report"),
            # The log was modified after the report was written.
            ({"c21": unknown, "times": {"report": 500}},
             "not established: the log may have changed after the report"))
        for index, (changes, concordance) in enumerate(cases):
            with self.subTest(concordance=concordance):
                name = self.write_run([], log=log, name=f"b2-run-20261129T19407{index}Z",
                                      **changes)
                out = self.refusal(name)
                self.assertIn(row("concordance", concordance), out)
                self.assertNotIn("refused line now", out)
                self.assertIn(f"c21 log refusal: not reproduced ({concordance}); the "
                              "category of the report stays", out)
                self.assertNotIn("reproduced on the log read now", out)

    def test_a_global_refusal_comes_before_the_lines(self):
        cases = (
            # Cut after its last line: the parser refuses it before reading a line.
            (self.log(*UNRESOLVED, end=""), "summary: the last line is cut",
             "PARTIAL: last line cut"),
            # Not UTF-8: refused as a whole.
            (self.log(*UNRESOLVED).encode() + b"\xff\n", "encoding", "PARTIAL: not UTF-8"),
            # No Codegen summary after an exit status 0.
            (self.log(*UNRESOLVED, summary=False), "summary: no Codegen summary after an "
             "exit status 0", "complete"))
        for index, (log, parser, state) in enumerate(cases):
            with self.subTest(parser=parser):
                name = self.write_run([], log=log, name=f"b2-run-20261129T19408{index}Z",
                                      c21="codegen.log:2: diagnostic in an unknown format")
                out = self.refusal(name)
                self.assertIn(row("parser now", parser), out)
                self.assertIn(state, out)
                self.assertIn(row("concordance", "NOT the refusal of the report"), out)
                if state != "complete":
                    self.assertIn("c21 log refusal: the counts are partial", out)
                    self.assertIn("they neither confirm C2.1 nor exclude another diagnosis",
                                  out)
        # The same global refusal in the report: reproduced, and no line is named.
        name = self.write_run([], log=self.log(*UNRESOLVED, summary=False),
                              name="b2-run-20261129T194089Z",
                              c21="codegen.log: no 'Codegen summary' line after an exit "
                                  "status 0: truncated log, or a level above info")
        out = self.refusal(name)
        self.assertIn(row("concordance", "the same refusal as the report"), out)
        self.assertNotIn("refused line now", out)
        self.assertIn("c21 log refusal: reproduced on the log read now: the refusal of the "
                      "report (summary: no Codegen summary after an exit status 0)", out)

    def test_a_log_larger_than_the_scan_is_partial(self):
        name = self.write_run([], log=self.log(*UNRESOLVED),
                              c21="codegen.log: larger than the scan")
        saved = b2.MAX_SCAN
        b2.MAX_SCAN = 200
        try:
            out = self.refusal(name)
        finally:
            b2.MAX_SCAN = saved
        self.assert_lines(out, (row("parser now", "size"),
                                "PARTIAL: larger than the scan",
                                row("concordance", "the same refusal as the report"),
                                "c21 log refusal: the counts are partial (larger than the "
                                "scan"))

    def test_an_unreadable_log_reproduces_nothing(self):
        name = self.write_run([], c21="codegen.log:2: diagnostic in an unknown format",
                              times={"absent": ("codegen.log",)})
        self.assert_lines(self.refusal(name), (
            row("log now", "absent"),
            "c21 log refusal: not reproduced, the log is not readable now; no cause is "
            "concluded; C2.1 stays not measured (D-023)\n"))


def sink_line(level, text, category="codegen"):
    # A line of the log file sink of ReXGlue v0.11.0 (log_sink.cpp:48-70).
    return f"2026-11-29 19:42:08.123 {level} {category:<10} t00315 {text}"


# The six messages of the code builder (D-024), with their pinned levels; made-up addresses.
BUILDER_SIX = (("W", "Unresolved b target 0x82000044 from 0x82000014"),
               ("E", "Unresolved bl target 0x82000040 from 0x82000010"),
               ("E", "Unresolved function 0x82000048 from 0x82000018"),
               ("E", "Unresolved function 0x8200004C from 0x8200001C (no CallTarget in "
                     "FunctionNode)"),
               ("E", "Unresolved conditional branch to 0x82000054 from 0x82000024 "
                     "(no CallTarget)"),
               ("E", "Unresolved conditional branch to 0x82000050 from 0x82000020"))
BY_FAMILY = ("unresolved b (W) {}, unresolved bl (E) {}, unresolved function (E) {}, "
             "unresolved function, no call target (E) {}, unresolved conditional branch, no "
             "call target (E) {}, unresolved conditional branch (E) {}")
D024_LABEL = "  messages of the code builder (D-024, each one blocks C2.1): "


class BuilderRunTest(B2Fixture):
    """D-024 (issue #32, comment 7278605328) in a run: the messages of the code builder are
    counted apart from the measure of the validation, by family and level; each one blocks
    C2.1; a validation that is not proved keeps C2.1 not measured, and the counts seen are
    a lower bound, never a zero."""

    reset_outputs = RunTest.reset_outputs

    def test_messages_of_the_builder_block_c21_after_a_measured_validation(self):
        self.plan["log_lines"] = ([sink_line(level, text) for level, text in BUILDER_SIX]
                                  + [sink_line("W", BUILDER_SIX[0][1])])
        self.assertEqual(self.tool("run"), 1, self.output)
        report = self.report()
        self.assertEqual(sorted(set(self.codes(report))), ["c21-not-met"])
        for line in ("  codegen exit status: expected 0, found 0: match",
                     "  validation measured (D-023, every module known from a complete "
                     "stderr): yes, 2 of 2 modules",
                     "  unresolved calls: expected 0, found 0: match",
                     "  millicode errors: expected 0, found 0: match",
                     "  configuration errors: expected 0, found 0: match",
                     D024_LABEL + "expected 0, found 7: DIFFERS",
                     "    by family: " + BY_FAMILY.format(2, 1, 1, 1, 1, 1),
                     "  C2.1 measured (the validation, D-023, and every message of the code "
                     "builder, D-024): yes",
                     "  C2.1 met: no",
                     "  generation complete (every listed output, every kind, the entry "
                     "files, the log summary): yes",
                     "  B2 result for PB-2 (C2.1 met and generation complete): no"):
            self.assertIn(line, self.output)
        facts = self.step(report, "c21")["facts"]
        self.assertEqual((facts["validation_measured"], facts["builder_measured"],
                          facts["builder_messages"], facts["builder_unresolved_b"],
                          facts["builder_unresolved_conditional_branch_no_call_target"],
                          facts["c21_measured"], facts["c21_met"]),
                         (True, True, 7, 2, 1, True, False))
        self.assert_shareable(self.output)
        self.assert_shareable(self.summary())
        self.assertNotIn("0x82", self.summary())

    def test_without_them_the_count_is_a_measured_zero(self):
        self.assertEqual(self.tool("run"), 0, self.output)
        self.assertIn(D024_LABEL + "expected 0, found 0: match", self.output)
        self.assertIn("    by family: " + BY_FAMILY.format(0, 0, 0, 0, 0, 0), self.output)
        self.assertIn("  C2.1 met: yes", self.output)

    def test_a_validation_not_proved_keeps_them_a_lower_bound(self):
        for lines, shown in (([sink_line("E", BUILDER_SIX[1][1])],
                              D024_LABEL + "expected 0, found at least 1: DIFFERS"),
                             ([], D024_LABEL + "not measured")):
            with self.subTest(shown=shown):
                saved = dict(self.plan)
                # Names foreign to the manifest: stderr is inconsistent, nothing is measured.
                self.plan.update(log_lines=lines,
                                 stderr_names=["other.xex", "fifadllzf.xex"])
                self.tool("run")
                self.assertIn("  validation measured (D-023, every module known from a "
                              "complete stderr): no", self.output)
                self.assertIn(shown, self.output)
                self.assertNotIn(D024_LABEL + "expected 0, found 0", self.output)
                self.assertIn("  C2.1 met: no", self.output)
                self.report()
                self.plan = saved
                self.reset_outputs()

    def test_a_stopped_write_keeps_what_it_saw_as_a_minimum(self):
        # PR #41, review 7281022608, R03: the validation is measured, the writing stops;
        # the messages written so far are a minimum, by the families seen only, and C2.1 is
        # neither measured nor met.
        self.plan.update(write_failed=True, log_lines=[sink_line("E", BUILDER_SIX[1][1])] * 2)
        self.assertEqual(self.tool("run"), 1)
        report = self.report()
        self.assertEqual(sorted(set(self.codes(report))), ["c21-not-met", "codegen-failed"])
        for line in (D024_LABEL + "expected 0, found at least 2: DIFFERS",
                     "    by family, at least: unresolved bl (E) 2\n",
                     "  C2.1 measured (the validation, D-023, and every message of the code "
                     "builder, D-024): no"):
            self.assertIn(line, self.output + "\n")
        facts = self.step(report, "c21")["facts"]
        self.assertEqual({k: v for k, v in facts.items() if k.startswith("builder")},
                         {"builder_measured": False, "builder_messages_at_least": 2,
                          "builder_at_least_unresolved_bl": 2})

    def test_messages_read_before_a_refusal_stay_a_minimum(self):
        # A line near the six, after one of them: the log is refused; the message read
        # before stays, as a minimum, without making the log valid.
        self.plan["log_lines"] = [sink_line("W", BUILDER_SIX[0][1]),
                                  sink_line("E", "Unresolved bl target 0x8200004 from "
                                                 "0x8200001")]
        self.assertEqual(self.tool("run"), 1)
        report = self.report()
        item = self.step(report, "c21")
        self.assertEqual([f["code"] for f in item["findings"]], ["codegen-log-refused"])
        self.assertIn("a line near a message of the code builder", item["findings"][0]["detail"])
        self.assertEqual({k: v for k, v in item["facts"].items() if k.startswith("builder")},
                         {"builder_measured": False, "builder_messages_at_least": 1,
                          "builder_at_least_unresolved_b": 1})
        for line in ("  C2.1: the log was refused, not measured",
                     "  messages of the code builder read before the refusal (D-024): at least "
                     "1: DIFFERS",
                     "    by family, at least: unresolved b (W) 1"):
            self.assertIn(line, self.output)
        self.assertNotIn("0x82", self.summary())

    def test_an_incomplete_validation_records_minimums_only(self):
        # PR #41, review 7281927408, point 2: the first module fails its validation; the
        # counts of the validation are not measured: the facts give the values seen as
        # minimums, and no zero.
        self.plan.update(unresolved=3, millicode=1, fail_module=0)
        self.assertEqual(self.tool("run"), 1)
        facts = self.step(self.report(), "c21")["facts"]
        self.assertEqual({k: v for k, v in facts.items() if k not in (
            "modules_measured", "validation_measured", "builder_measured", "c21_measured",
            "c21_met")}, {"unresolved_calls_at_least": 3, "millicode_errors_at_least": 1,
                          "validation_failed": True})
        self.assertEqual((facts["validation_measured"], facts["c21_measured"]),
                         (False, False))

    def test_with_a_failed_validation_the_log_is_refused(self):
        self.plan.update(unresolved=1, fail_module=1,
                         log_lines=[sink_line("E", BUILDER_SIX[1][1])])
        self.assertEqual(self.tool("run"), 1)
        report = self.report()
        refused = [f["detail"] for f in self.step(report, "c21")["findings"]]
        self.assertEqual(len(refused), 1)
        self.assertIn("messages of the code builder with a failed validation", refused[0])
        self.assertIn("  C2.1: the log was refused, not measured", self.output)


class MeasureNowTest(DiagnoseFixture):
    """D-024 (comment 7278605328): C2.1 measured now on a kept run, read only, apart from
    its report; measured only when the outputs read now give the decision the report
    kept."""

    NAMES = ("default.xex", "fifadllzf.xex")

    def kept_run(self, log_lines=(), name="b2-run-20261129T194052Z", record=None,
                 reason=None, times=None, stderr=None, status=0, c21=True, d024=False,
                 findings=None, drop=(), exit_code=None):
        run_dir = os.path.join(self.logs, name)
        os.mkdir(run_dir, 0o700)
        log = "".join(line + "\n" for line in
                      [sink_line("I", "Recompiling wc2010", "rexglue")] + list(log_lines)
                      + [sink_line("I", "Codegen summary: 718 written, 0 unchanged, 0 "
                                        "deleted, 0 module(s) up to date", "rexglue")])
        stderr = "\n".join(sequence_stderr(self.NAMES) if stderr is None else stderr) + "\n"
        for file, content in (("codegen.log", log), ("codegen.stderr", stderr),
                              ("codegen.stdout", "")):
            with open(os.path.join(run_dir, file), "w") as f:
                f.write(content)
        b1.write_state(run_dir, {"tool_version": b2.VERSION, "command": "run",
                                 "phase": "complete", "codegen_status": status,
                                 "binaries": [{"module": f"game/{n}"} for n in self.NAMES]})
        # The record the run made, as c21 writes it: the diagnosis of stderr, and the
        # decision of its parser, before D-024 or under it.
        with b1.RunFolder(run_dir) as folder:
            facts = b2.codegen_diagnosis(folder, 2, b2_compare.CODEGEN_SUMMARY,
                                         expected_names=list(self.NAMES), exit_code=status)
        kept = {"codegen_reason": facts["reason"], "codegen_stage": facts["failure_stage"],
                "failure_line": facts["failure_line"],
                "stderr_sequence": facts["stderr_sequence"]}
        kept.update(reason or {})
        steps = [{"step": "codegen", "exit_code": status if exit_code is None else exit_code},
                 {"step": "codegen-reason", "status": "ok", "facts": kept, "findings": []}]
        if c21:
            # The decision of c21, by the rules of its kind, as the run would record it;
            # `record`, `drop` and `findings` then change it.
            builder = {} if d024 else None
            try:
                outcome = ("parsed",) + b2_compare.parse_log(
                    "codegen.log", completed=status == 0, data=log.encode(),
                    builder=builder) + (builder or {},)
            except b2_compare.Refused as exc:
                outcome = ("refused", str(exc), builder or {})
            c21_facts, c21_findings, _ = b2.c21_decision(
                "under D-024" if d024 else "before D-024", status, 2,
                facts["modules_validated"], facts["stderr_sequence"], outcome)
            c21_facts.update(record or {})
            for key in drop:
                c21_facts.pop(key, None)
            steps.append({"step": "c21", "status": "finding", "facts": c21_facts,
                          "findings": [{"code": c, "detail": d} for c, d in c21_findings]
                          if findings is None else findings})
        with open(os.path.join(run_dir, "report.json"), "w") as f:
            json.dump({"steps": steps}, f)
        now = time.time()
        times = dict({"report": 100, "outputs": -100}, **(times or {}))
        for file, key in (("codegen.log", "outputs"), ("codegen.stderr", "outputs"),
                          ("report.json", "report")):
            os.utime(os.path.join(run_dir, file), (now, now + times[key]))
        return name

    def measured_now(self, out):
        found = re.search(r"^C2\.1 under D-024: (.*)$", out, re.M)
        self.assertIsNotNone(found, out)
        return found.group(1)

    def test_the_kept_run_is_measured_now_apart_from_its_report(self):
        name = self.kept_run([sink_line(level, text) for level, text in BUILDER_SIX])
        out = self.diagnose(name)
        self.assert_lines(out, (
            "C2.1 under D-024, measured now: read only; the report is not rewritten; an "
            "observation made now, not the record of the run\n",
            b2.row("record of the run", "log refused, category format: a line about an "
                                        "entry in no known format, before D-024") + "\n",
            b2.row("fingerprints", "none was kept at the run") + "\n",
            b2.row("validation now", "modules 2 of 2, stderr sequence consistent") + "\n",
            b2.row("validation errors now", "unresolved calls 0, millicode errors 0, "
                                            "configuration errors 0, failure summary no")
            + "\n",
            b2.row("builder messages now", "6: " + BY_FAMILY.format(1, 1, 1, 1, 1, 1))
            + "\n"))
        self.assertEqual(self.measured_now(out),
                         "measured now on the kept run: not met (6 messages of the code "
                         "builder, each one blocking); the report keeps its own decision; "
                         "PB-2 is not crossed by this")
        # The report is the record: it is not rewritten.
        with open(os.path.join(self.logs, name, "report.json")) as f:
            self.assertNotIn("builder", f.read())

    def test_a_record_that_is_not_reproduced_is_not_measured(self):
        six = [sink_line(level, text) for level, text in BUILDER_SIX]
        cases = (
            ({"times": {"report": -200}}, "codegen.log was modified after the report"),
            ({"reason": {"stderr_sequence": "inconsistent"}},
             "the diagnosis of stderr now differs from the report"),
            ({"record": {"modules_measured": 1}},
             "the modules validated now differ from the report"),
            ({"stderr": sequence_stderr(self.NAMES)[:-2]},
             "the validation of every module is not proved now"),
            ({"c21": False}, "the report has no c21 step"),
            ({"status": 1}, "the run did not return 0"))
        for index, (changes, reason) in enumerate(cases):
            with self.subTest(reason=reason):
                name = self.kept_run(six, name=f"b2-run-20261129T19409{index}Z", **changes)
                verdict = self.measured_now(self.diagnose(name))
                self.assertTrue(verdict.startswith("not measured now: "), verdict)
                self.assertIn(reason, verdict)
                self.assertIn("messages of the code builder seen now, at least 6", verdict)

    def test_another_refusal_in_the_record_is_not_reproduced(self):
        name = self.kept_run([sink_line(level, text) for level, text in BUILDER_SIX])
        path = os.path.join(self.logs, name, "report.json")
        with open(path) as f:
            report = json.load(f)
        report["steps"][-1]["findings"][0]["detail"] = ("codegen.log:3: diagnostic in an "
                                                        "unknown format")
        stat_before = os.stat(path)
        with open(path, "w") as f:
            json.dump(report, f)
        os.utime(path, ns=(stat_before.st_atime_ns, stat_before.st_mtime_ns))
        self.assertIn("the decision of the report is not given again by its own rules",
                      self.measured_now(self.diagnose(name)))

    def test_a_log_refused_under_d024_stays_not_measured(self):
        # A message of the builder at another level: refused before and after D-024.
        name = self.kept_run([sink_line("W", BUILDER_SIX[1][1])])
        verdict = self.measured_now(self.diagnose(name))
        self.assertIn("the log is refused under D-024 (format: a message of the code builder "
                      "in an unexpected form)", verdict)
        self.assertTrue(verdict.startswith("not measured now: "), verdict)

    def test_a_clean_kept_run_is_met_now(self):
        name = self.kept_run([])
        out = self.diagnose(name)
        self.assertIn(b2.row("record of the run", "measured, met, before D-024"), out)
        self.assertTrue(self.measured_now(out).startswith("measured now on the kept run: met;"))

    def test_a_record_under_d024_is_replayed_with_d024(self):
        name = self.kept_run([sink_line(level, text) for level, text in BUILDER_SIX],
                             d024=True)
        out = self.diagnose(name)
        self.assertIn(b2.row("record of the run", "measured, not met, under D-024"), out)
        self.assertEqual(self.measured_now(out),
                         "measured now on the kept run: not met (6 messages of the code "
                         "builder, each one blocking); the report keeps its own decision; "
                         "PB-2 is not crossed by this")
        # The same record, read by the parser before D-024, would be refused: it is not.
        name = self.kept_run([sink_line(level, text) for level, text in BUILDER_SIX],
                             d024=True, record={"builder_unresolved_bl": 2,
                                                "builder_messages": 7},
                             name="b2-run-20261129T194099Z")
        self.assertIn("the decision of the report is not given again by its own rules",
                      self.measured_now(self.diagnose(name)))

    def test_an_invalid_or_contradictory_record_is_not_measured(self):
        # PR #41, review 7281022608, R02: typed facts, no zero by default, nothing of the
        # record copied out; a contradictory record measures nothing.
        six = [sink_line(level, text) for level, text in BUILDER_SIX]
        cases = (
            ({"record": {"c21_measured": f"{SECRET_PATH} 0x82000040"}}, "invalid"),
            ({"record": {"modules_measured": True}}, "invalid"),
            ({"record": {"modules_measured": None}}, "invalid"),
            ({"record": {"another_fact": 1}}, "invalid"),
            ({"findings": [{"code": "another", "detail": SECRET_PATH}]}, "invalid"),
            ({"record": {"c21_met": True}}, "contradictory"),
            ({"record": {"unresolved_calls": 0}}, "contradictory"),
            ({"record": {"builder_measured": False}}, "contradictory"),
            ({"d024": True, "lines": [], "record": {"builder_messages": 5}},
             "contradictory"),
            ({"d024": True, "lines": [], "record": {"builder_measured": False}},
             "contradictory"))
        for index, (changes, problem) in enumerate(cases):
            with self.subTest(problem=problem, changes=changes):
                lines = changes.pop("lines", six)
                name = self.kept_run(lines, name=f"b2-run-20261129T19410{index}Z", **changes)
                out = self.diagnose(name)
                self.assertIn(b2.row("record of the run", problem), out)
                verdict = self.measured_now(out)
                self.assertIn(f"the record of c21 is {problem}", verdict)
                self.assertTrue(verdict.startswith("not measured now: "), verdict)

    def test_the_whole_decision_of_the_record_is_replayed(self):
        # PR #41, review 7281927408, point 1: the record must have the profile of its kind
        # (contradictory otherwise), and its decision is made again by the rules of that
        # kind and compared fact by fact, finding by finding, with the real exit status.
        six = [sink_line(level, text) for level, text in BUILDER_SIX]
        cut = sequence_stderr(self.NAMES)[:-2]
        cases = (
            # Met, with a positive count: under D-024, and before it.
            ({"lines": six, "d024": True, "record": {"c21_met": True}, "findings": []},
             "the record of c21 is contradictory"),
            ({"lines": [], "record": {"unresolved_calls": 2}}, "the record of c21 is "
                                                               "contradictory"),
            # Partial groups of facts.
            ({"lines": [], "drop": ("entry_diagnostics",)},
             "the record of c21 is contradictory"),
            ({"lines": six, "d024": True, "drop": ("builder_unresolved_b",)},
             "the record of c21 is contradictory"),
            # A zero of the validation recorded without its measure.
            ({"lines": six, "d024": True, "stderr": cut, "record": {"unresolved_calls": 0}},
             "the record of c21 is contradictory"),
            # Not measured, while the proof of the run measures it: consistent alone,
            # contradicted by the decision made again.
            ({"lines": [], "record": {"c21_measured": False, "c21_met": False},
              "findings": [{"code": "c21-not-measured", "detail": "2 of 2 modules"}]},
             "the decision of the report is not given again by its own rules"),
            ({"lines": six, "d024": True, "record": {"c21_measured": False,
                                                     "builder_measured": False},
              "drop": ("builder_messages", *[b2.builder_fact(f) for f in
                                             b2_compare.BUILDER_FAMILIES]),
              "findings": [{"code": "c21-not-measured", "detail": "2 of 2 modules"}]},
             "the decision of the report is not given again by its own rules"),
            # The exit status of the report is not that of the state.
            ({"lines": [], "exit_code": 1},
             "the exit status of the report is not that of the state"))
        for index, (changes, reason) in enumerate(cases):
            with self.subTest(reason=reason, changes=sorted(changes)):
                lines = changes.pop("lines")
                name = self.kept_run(lines, name=f"b2-run-20261129T19412{index}Z", **changes)
                verdict = self.measured_now(self.diagnose(name))
                self.assertTrue(verdict.startswith("not measured now: "), verdict)
                self.assertIn(reason, verdict)

    def test_no_zero_of_the_validation_without_its_measure(self):
        # Point 2: without the proof of the validation, what is seen now is a minimum; no
        # count is shown as a zero.
        cut = sequence_stderr(self.NAMES)[:-2]
        out = self.diagnose(self.kept_run([], stderr=cut))
        self.assertIn(b2.row("validation errors seen now", "none seen; not measured"), out)
        self.assertNotIn("validation errors now", out)
        self.assertNotIn("unresolved calls 0", out)
        summary = "Validation failed: 1 unresolved calls, 0 millicode errors"
        stderr = sequence_stderr(self.NAMES, stop=(1, "Validate"), reason=summary)
        out = self.diagnose(self.kept_run(
            [sink_line("E", summary),
             sink_line("E", "  bl 0x82000040 from 0x82000010 has a target in no function")],
            stderr=stderr, status=1, name="b2-run-20261129T194130Z"))
        self.assertIn(b2.row("validation errors seen now", "at least: unresolved calls 1, a "
                                                           "failure summary"), out)
        self.assertNotIn("millicode errors 0", out)

    def test_outputs_changed_between_the_reads_are_not_measured(self):
        # PR #41, review 7281022608, R02: the log and stderr are those of the reads of the
        # diagnosis; the report is read once; a substitution in between measures nothing.
        name = self.kept_run([sink_line(level, text) for level, text in BUILDER_SIX])
        run_dir = os.path.join(self.logs, name)

        def replace(file):
            path = os.path.join(run_dir, file)
            shutil.copy2(path, path + ".new")
            os.replace(path + ".new", path)

        class Swapping:
            # Replaces the report right after the measure has read it.
            def __init__(self, folder):
                self.folder, self.done = folder, False

            def read(self, file, limit, out=None):
                result = self.folder.read(file, limit, out)
                if file == "report.json" and not self.done:
                    self.done = True
                    replace(file)
                return result

            def __getattr__(self, attr):
                return getattr(self.folder, attr)

        for changed in ("codegen.log", "codegen.stderr", "report.json"):
            with self.subTest(changed=changed), b1.RunFolder(run_dir) as folder:
                _, state = folder.json(b1.STATE_FILE)
                raw, meta = {}, {}
                facts = b2.codegen_diagnosis(folder, 2, b2_compare.CODEGEN_SUMMARY,
                                             expected_names=list(self.NAMES), exit_code=0,
                                             raw=raw, meta=meta)
                reader = folder
                if changed == "report.json":
                    reader = Swapping(folder)
                else:
                    replace(changed)
                lines = b2.measure_now_lines(reader, state, b2_compare, b1, facts, raw, meta)
                text = "\n".join(lines) + "\n"
                self.assert_undisclosed(text)
                self.assertIn(f"{changed} changed while it was read", lines[-1])
                self.assertTrue(lines[-1].startswith("C2.1 under D-024: not measured now: "))


class LogFamiliesTest(DiagnoseFixture):
    """Comment 7278576962: the E and W lines of a log by the families of the sources, and the
    distinct targets, sites and pairs of the builder; read only, counts and fixed names."""

    NAMES = MeasureNowTest.NAMES
    kept_run = MeasureNowTest.kept_run

    def families(self, name):
        with b1.RunFolder(os.path.join(self.logs, name)) as folder:
            read = folder.read("codegen.log", b2.MAX_SCAN)
        lines = b2.log_families_lines(b2_compare, read)
        text = "\n".join(lines) + "\n"
        self.assert_undisclosed(text)
        return text

    def test_each_line_has_its_family(self):
        lines = [sink_line(level, text) for level, text in BUILDER_SIX]
        # The b and the call the builder emits right after it, at the same site.
        lines += [sink_line("W", BUILDER_SIX[0][1]),
                  sink_line("E", "Unresolved function 0x82000044 from 0x82000014 (no "
                                 "CallTarget in FunctionNode)"),
                  sink_line("E", "Jump target 0x82000060 unresolved at bctr 0x82000030"),
                  sink_line("E", "Jump target 0x82000064 classified as function but not in "
                                 "graph at bctr 0x82000030"),
                  sink_line("W", "Unimplemented: vrlimi128 at 0x82000034"),
                  sink_line("W", "bc at 82000038 branches outside function to 82000070"),
                  sink_line("W", "functions 0x82000010 is not a function entry point"),
                  sink_line("W", "SEH function 0x82000080: could not determine frame size "
                                 "from prolog"),
                  sink_line("E", "0x82000090 reaches the register block at 0x7FC80000 "
                                 "through an instruction codegen cannot route, it stays a "
                                 "plain access"),
                  sink_line("W", "config the key x is deprecated"),
                  sink_line("W", "[shim] memcpy at 0x820000A0 has no function, skipped"),
                  # Near the six: refused by C2.1 under D-024, classified as such here.
                  sink_line("E", "Unresolved bl target 0x8200004 from 0x8200001"),
                  sink_line("W", "a message of a later version"),
                  sink_line("E", "an error of a later version"),
                  sink_line("W", "No GPU recipient is attached", "core"),
                  sink_line("E", "a module refused", "kernel"),
                  sink_line("W", "something", "plugin"),
                  sink_line("I", "Codegen summary: 718 written, 0 unchanged, 0 deleted, 0 "
                                 "module(s) up to date", "rexglue")]
        name = self.kept_run(lines)
        out = self.families(name)
        self.assert_lines(out, (
            b2.row("E and W lines", "E 12, W 11; codegen 20, other categories 3; complete"),
            b2.row("other lines", "critical 0, other levels 3, unknown level 0, in no form "
                                  "of the log 0"),
            b2.row("configuration", "configuration message E 0 W 1"),
            b2.row("registration", "exception frame size E 0 W 1"),
            b2.row("analysis", "configured entry E 0 W 1, register block not routed E 1 W 0"),
            b2.row("validation", "none"),
            b2.row("construction (D-024)", "unresolved b E 0 W 2, unresolved bl E 1 W 0, "
                   "unresolved function E 1 W 0, unresolved function, no call target E 2 W 0, "
                   "unresolved conditional branch, no call target E 1 W 0, unresolved "
                   "conditional branch E 1 W 0, a line near a builder message E 1 W 0"),
            b2.row("construction", "jump table target unresolved E 2 W 0, instruction not "
                   "implemented E 0 W 1, branch outside the function E 0 W 1"),
            b2.row("writer", "shim without function E 0 W 1"),
            b2.row("codegen, no family", "E 1, W 1"),
            b2.row("other categories", "another category E 0 W 1, core E 0 W 1, kernel E 1 "
                                       "W 0"),
            # Six builder pairs, two of a jump table at one site; the call the builder
            # emits after the b shares its values. Values, not sites: no module is known.
            b2.row("address values, strict", "target values 8, site values 7, pairs of "
                                             "values 8; modules not known"),
            b2.row("pairs in b and no call target", "1 of 1 pairs of b; common values, "
                                                    "neither an order nor a cause")))
        # The diagnosis of the run shows the same section.
        self.assertIn(b2.row("E and W lines", "E 12, W 11;"), self.diagnose(name))

    def test_lines_in_no_form_or_of_an_unknown_level_are_told(self):
        # PR #42, review 7281023637, R01: a line in no form of the log, a level that is not
        # one of the logger, an empty log: counted, and the classification is incomplete.
        cases = (
            ([sink_line("E", BUILDER_SIX[1][1]), "a continuation of a message"],
             "in no form of the log 1", "lines in no form of the log"),
            ([sink_line("X", "a level of no logger")], "unknown level 1",
             "lines of an unknown level"),
            ([sink_line("C", "a critical message")], "critical 1", None))
        for index, (lines, shown, reason) in enumerate(cases):
            with self.subTest(shown=shown):
                out = self.families(self.kept_run(lines,
                                                  name=f"b2-run-20261129T19411{index}Z"))
                self.assertIn(shown, out)
                if reason:
                    self.assertIn(f"INCOMPLETE: {reason}", out)
                    self.assertIn("the classification is incomplete", out)
                else:
                    self.assertIn("; complete\n", out)
        name = self.kept_run([], name="b2-run-20261129T194119Z")
        with open(os.path.join(self.logs, name, "codegen.log"), "w"):
            pass
        self.assertIn("INCOMPLETE: last line cut, empty log", self.families(name))

    def test_address_values_come_from_strict_families_only(self):
        # PR #42, review 7281023637, R02: an unexpected form or a line near the six gives no
        # value; the same values in two families are one pair of values.
        lines = [sink_line("W", BUILDER_SIX[0][1]),
                 # b at the level of bl: an unexpected form, other values.
                 sink_line("E", "Unresolved b target 0x82000090 from 0x82000080"),
                 sink_line("E", "Unresolved bl target 0x8200009 from 0x82000081"),
                 sink_line("E", "Unresolved function 0x82000044 from 0x82000014 (no "
                                "CallTarget in FunctionNode)")]
        out = self.families(self.kept_run(lines))
        self.assert_lines(out, (
            b2.row("construction (D-024)", "unresolved b E 0 W 1, unresolved function, no "
                   "call target E 1 W 0, a builder message in an unexpected form E 1 W 0, a "
                   "line near a builder message E 1 W 0"),
            b2.row("address values, strict", "target values 1, site values 1, pairs of "
                                             "values 1; modules not known"),
            b2.row("pairs in b and no call target", "1 of 1 pairs of b;")))

    def test_a_partial_or_absent_log_is_told(self):
        name = self.kept_run([sink_line("E", BUILDER_SIX[1][1])])
        path = os.path.join(self.logs, name, "codegen.log")
        with open(path, "ab") as f:
            f.write(b"\xff cut")
        out = self.families(name)
        self.assertIn("INCOMPLETE: last line cut, not UTF-8", out)
        self.assertIn("log E and W lines: the classification is incomplete; it classifies "
                      "nothing for certain", out)
        os.unlink(path)
        self.assertIn(b2.row("log", "absent"), self.families(name))


class RealSandboxTest(B2Fixture):
    def setUp(self):
        super().setUp()
        self.real, self.reason = real_bwrap()
        self.assertTrue(os.environ.get("B1_PYTHON_CLOSURE"),
                        "set B1_PYTHON_CLOSURE to a closureInfo folder of this Python")

    def test_real_sandbox_keeps_game_read_only(self):
        """With the real bubblewrap: the B2 probe passes (game/ and project/config/
        write-denied, generated/ and project/ writable), and a fake codegen that writes
        into game/, project/config/, the home folder and the repository, even at constant
        size and modification time, is refused by the sandbox, while its outputs and the
        rewrite of the manifest in project/ succeed."""
        if self.real is None:
            self.fail("bubblewrap is required for this test (B1_REAL_BWRAP or PATH)")
        self.bwrap = self.real
        if self.reason:
            t1.say_mode(f"REAL SANDBOX: unavailable ({self.reason})")
            self.assertEqual(self.tool("rehearse"), 1)
            self.assertIn("sandbox-unavailable", self.codes(self.report()))
            return
        t1.say_mode("REAL SANDBOX: available")
        self.remove_proof()
        self.set_core_pattern("core")
        self.assertEqual(self.tool("rehearse"), 1, self.output)
        report = self.report()
        sandbox = self.step(report, "sandbox")
        self.assertEqual(sandbox["facts"]["probe_failed_checks"], [], sandbox)
        self.assertEqual(sandbox["facts"]["probe_checks_passed"], len(B2.probe_checks()))
        self.assertIn("write-denied-game", B2.probe_checks())
        self.assertIn("write-denied-project-config", B2.probe_checks())
        shutil.rmtree(self.run_dir)
        self.set_core_pattern(t1.PIPE)
        self.write_proof()
        targets = [os.path.join(self.game, "leak"), os.path.join(self.home, "leak"),
                   os.path.join(self.repo, "leak"),
                   os.path.join(self.project, "config", "leak.toml")]
        self.plan["write_outside"] = targets
        self.plan["modify_module"] = True
        self.plan["modify_config"] = True
        self.plan["same_stat"] = ["config/default.toml", "../game/fifadllzf.xex"]
        self.assertEqual(self.tool("run"), 0, self.output)
        record = self.recorded()
        for target in targets:
            self.assertEqual(record["attempts"][target], "EROFS")
            self.assertFalse(os.path.exists(target))
        for name in ("module", "config", "config/default.toml", "../game/fifadllzf.xex"):
            self.assertEqual(record["attempts"][name], "EROFS", name)
        self.assertEqual(record["core"], [1, 1])
        for line in ("  C2.1 met: yes",
                     "  game/ unchanged (content, metadata and identity of every entry; "
                     "PB-1 figures): match",
                     "  configuration inputs unchanged (project/config/, project/): match",
                     "  manifest changed only by its sdk_version line: match",
                     "  B2 result for PB-2 (C2.1 met and generation complete): yes"):
            self.assertIn(line, self.output)


class UnitTest(unittest.TestCase):
    def test_probe_checks_of_b2(self):
        checks = B2.probe_checks()
        self.assertEqual(len(checks), len(set(checks)))
        for name in ("write-denied-game", "write-denied-project-config", "writable-generated",
                     "writable-project", "writable-app", "writable-tmp",
                     "store-closure-only", "core-limit-one", "shm-private"):
            self.assertIn(name, checks)
        self.assertNotIn("writable-game", checks)
        self.assertEqual(len(checks), 30)
        self.assertEqual(b1.B1_PROFILE.probe_checks(), b1.PROBE_CHECKS)

    def test_inventory_sees_content_identity_and_errors(self):
        """Review 7220519596, point 3: the inventory hashes every file and keeps its
        identity, so a change at constant size and modification time, or a file replaced
        by an identical copy, changes it; an unreadable folder is an anomaly."""
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            write_tree(root, GAME_TREE)
            before = b2.inventory(b1, root)
            self.assertEqual(b2.inventory(b1, root)["digest"], before["digest"])
            self.assertEqual(sum(1 for e in before["entries"] if e[1] == "file" and e[8]), 4)
            path = os.path.join(root, "media", "a.txt")
            st = os.stat(path)
            with open(path, "w") as f:
                f.write("b\n")
            os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))
            self.assertEqual(os.stat(path).st_size, st.st_size)
            changed = b2.inventory(b1, root)
            self.assertNotEqual(changed["digest"], before["digest"])
            copy = path + ".new"
            shutil.copy2(path, copy)
            os.replace(copy, path)
            self.assertNotEqual(b2.inventory(b1, root)["digest"], changed["digest"])
            sub = os.path.join(root, "media", "sub")
            os.chmod(sub, 0)
            try:
                if os.geteuid() != 0:
                    found = b2.inventory(b1, root)
                    self.assertEqual([a[0] for a in found["unreadable"]],
                                     ["unreadable folder"])
            finally:
                os.chmod(sub, 0o700)

    def test_survey_tree_is_unchanged_without_listing(self):
        """B1 calls survey_tree without listing: its figures keep their keys."""
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            write_tree(root, GAME_TREE)
            figures = b1.survey_tree(root, {"default.xex": ""})
            self.assertNotIn("entries", figures)
            listed = b1.survey_tree(root, {"default.xex": ""}, listing=True, content=True)
            self.assertEqual(figures["modules"], listed["modules"])
            self.assertEqual({k: v for k, v in listed.items() if k != "entries"}, figures)

    def test_depfile_and_stamp_formats(self):
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            dep = os.path.join(root, "codegen.d")
            with open(dep, "w") as f:
                f.write("/a b/codegen.build.stamp: \\\n  /x/y\\ z.toml \\\n  /p/$$q#.xex\n"
                        .replace("#", "\\#"))
            self.assertEqual(b2.read_depfile(dep), ("/a b/codegen.build.stamp",
                                                    ["/x/y z.toml", "/p/$q#.xex"]))
            with open(dep, "w") as f:
                f.write("/a: \\\n  /x")
            self.assertIsNone(b2.read_depfile(dep))
            stamp = os.path.join(root, "codegen.stamp")
            for doc, ok in (({"version": 1, "fingerprint": "f", "outputs": ["a.cpp"]}, True),
                            ({"version": 2, "fingerprint": "f", "outputs": ["a.cpp"]}, False),
                            ({"version": 1, "fingerprint": "", "outputs": ["a.cpp"]}, False),
                            ({"version": 1, "fingerprint": "f", "outputs": []}, False),
                            ({"version": 1, "fingerprint": "f", "outputs": ["../x"]}, False),
                            ({"version": 1, "fingerprint": "f", "outputs": ["a", "a"]},
                             False)):
                with self.subTest(doc=doc):
                    with open(stamp, "w") as f:
                        json.dump(doc, f)
                    self.assertEqual(b2.read_stamp(stamp) is not None, ok)


if __name__ == "__main__":
    unittest.main(verbosity=2)
