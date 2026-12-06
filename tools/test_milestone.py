#!/usr/bin/env python3
"""Tests for milestone.py (D-025, J4-01).

Every folder is synthesized in a temporary folder at run time: no test reads, needs or produces
game data, a real build or a real generation. Run with `python3 -I tools/test_milestone.py`.
"""

import contextlib
import importlib.util
import io
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = importlib.util.spec_from_file_location("milestone", os.path.join(HERE, "milestone.py"))
milestone = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(milestone)


class MilestoneCase(unittest.TestCase):
    """A synthetic private folder with a configuration tree, a generated tree and binaries."""

    def setUp(self):
        self.private = tempfile.mkdtemp(prefix="milestone-test-")
        self.addCleanup(shutil.rmtree, self.private, True)
        self.repo = tempfile.mkdtemp(prefix="milestone-repo-")
        self.addCleanup(shutil.rmtree, self.repo, True)
        self.build = os.path.join(self.private, "host", "build")
        os.makedirs(self.build)
        self.write("project/wc2010_manifest.toml", "[project]\nname = \"wc2010\"\n")
        self.write("project/config/autofix/fifadllzf.toml", "[functions]\n")
        self.write("generated/fifadllzf/wc2010_recomp.0.cpp", "// a body\n")
        self.write("generated/fifadllzf/wc2010_init.cpp", "// a table\n")
        os.makedirs(os.path.join(self.private, "logs", "b2-run-20261202T120000Z"))
        for name in milestone.BINARIES:
            with open(os.path.join(self.build, name), "wb") as handle:
                handle.write(name.encode("ascii") * 64)
        os.makedirs(os.path.join(self.repo, "patches", "rexglue-sdk"))
        with open(os.path.join(self.repo, "patches/rexglue-sdk/0001-one.patch"), "w",
                  encoding="utf-8") as handle:
            handle.write("a patch\n")
        # No git and no nix in the sandbox of a test: both answer None, which is a state too.
        self.patches = [mock.patch.object(milestone, "git", lambda *a: None),
                        mock.patch.object(milestone, "sdk_path", lambda repo: "/nix/store/x-sdk")]
        for one in self.patches:
            one.start()
            self.addCleanup(one.stop)

    def write(self, rel, text):
        path = os.path.join(self.private, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)

    def run_main(self, argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = milestone.main(["--private", self.private, "--repo", self.repo,
                                   "--build", self.build, *argv])
        return code, out.getvalue()


class SaveTest(MilestoneCase):
    def test_a_save_copies_the_trees_and_the_binaries(self):
        code, out = self.run_main(["save", "--name", "j3", "--note", "menu seen"])
        self.assertEqual(code, 0, out)
        folder = os.path.join(self.private, "milestones", "j3")
        self.assertTrue(os.path.exists(os.path.join(folder, "manifest.json")))
        for tree in milestone.TREES:
            self.assertTrue(os.path.isdir(os.path.join(folder, tree)), tree)
        for binary in milestone.BINARIES:
            self.assertTrue(os.path.exists(os.path.join(folder, "binaries", binary)), binary)

    def test_the_manifest_holds_what_identifies_the_state(self):
        self.run_main(["save", "--name", "j3", "--note", "menu seen"])
        with open(os.path.join(self.private, "milestones", "j3", "manifest.json"),
                  encoding="utf-8") as handle:
            kept = json.load(handle)
        self.assertEqual(kept["note"], "menu seen")
        self.assertEqual(kept["sdk_store_path"], "/nix/store/x-sdk")
        self.assertEqual(kept["b2_run"], "b2-run-20261202T120000Z")
        self.assertIn("0001-one.patch", kept["sdk_patches"])
        self.assertEqual(set(kept["trees"]), set(milestone.TREES))
        self.assertEqual(set(kept["binaries"]), set(milestone.BINARIES))

    def test_a_second_save_under_the_same_name_is_refused(self):
        self.run_main(["save", "--name", "j3"])
        code, out = self.run_main(["save", "--name", "j3"])
        self.assertEqual(code, 2)
        self.assertIn("already there", out)

    def test_no_copy_writes_only_the_manifest(self):
        code, _out = self.run_main(["save", "--name", "light", "--no-copy"])
        self.assertEqual(code, 0)
        folder = os.path.join(self.private, "milestones", "light")
        self.assertTrue(os.path.exists(os.path.join(folder, "manifest.json")))
        self.assertFalse(os.path.isdir(os.path.join(folder, "generated")))

    def test_it_copies_no_file_of_the_game(self):
        # The game folder is never read: a milestone holds the configuration, the generated
        # code and the binaries, and nothing else (D-007).
        os.makedirs(os.path.join(self.private, "game"))
        self.write("game/secret.big", "proprietary")
        self.run_main(["save", "--name", "j3"])
        folder = os.path.join(self.private, "milestones", "j3")
        found = [name for _r, _d, files in os.walk(folder) for name in files]
        self.assertNotIn("secret.big", found)


class VerifyTest(MilestoneCase):
    def test_a_fresh_save_is_identical(self):
        self.run_main(["save", "--name", "j3"])
        code, out = self.run_main(["verify", "--name", "j3"])
        self.assertEqual(code, 0, out)
        self.assertIn("identical", out)

    def test_a_changed_configuration_shows_up(self):
        self.run_main(["save", "--name", "j3"])
        self.write("project/config/autofix/fifadllzf.toml", "[functions]\n0x1 = { }\n")
        code, out = self.run_main(["verify", "--name", "j3"])
        self.assertEqual(code, 1)
        self.assertIn("trees/project", out)

    def test_a_changed_binary_shows_up(self):
        self.run_main(["save", "--name", "j3"])
        with open(os.path.join(self.build, "wc2010"), "ab") as handle:
            handle.write(b"more")
        code, out = self.run_main(["verify", "--name", "j3"])
        self.assertEqual(code, 1)
        self.assertIn("binaries/wc2010", out)

    def test_a_changed_patch_shows_up(self):
        self.run_main(["save", "--name", "j3"])
        with open(os.path.join(self.repo, "patches/rexglue-sdk/0001-one.patch"), "w",
                  encoding="utf-8") as handle:
            handle.write("another patch\n")
        code, out = self.run_main(["verify", "--name", "j3"])
        self.assertEqual(code, 1)
        self.assertIn("0001-one.patch", out)

    def test_an_unknown_milestone_is_refused(self):
        code, out = self.run_main(["verify", "--name", "absent"])
        self.assertEqual(code, 2)
        self.assertIn("no milestone", out)


class RestoreTest(MilestoneCase):
    def test_restoring_needs_the_confirmation(self):
        self.run_main(["save", "--name", "j3"])
        code, out = self.run_main(["restore", "--name", "j3"])
        self.assertEqual(code, 2)
        self.assertIn("--confirm", out)

    def test_a_restore_puts_the_state_back_and_keeps_the_previous_one(self):
        self.run_main(["save", "--name", "j3"])
        self.write("project/config/autofix/fifadllzf.toml", "[functions]\n0x1 = { }\n")
        with open(os.path.join(self.build, "wc2010"), "wb") as handle:
            handle.write(b"broken")
        code, out = self.run_main(["restore", "--name", "j3", "--confirm"])
        self.assertEqual(code, 0, out)
        code, out = self.run_main(["verify", "--name", "j3"])
        self.assertEqual(code, 0, out)
        self.assertTrue(os.path.isdir(os.path.join(self.private, "project.before-restore")))

    def test_a_restore_refuses_to_overwrite_a_previous_set_aside(self):
        self.run_main(["save", "--name", "j3"])
        os.makedirs(os.path.join(self.private, "project.before-restore"))
        code, out = self.run_main(["restore", "--name", "j3", "--confirm"])
        self.assertEqual(code, 2)
        self.assertIn("move it away first", out)


class ListTest(MilestoneCase):
    def test_the_list_names_each_milestone_with_its_note(self):
        self.run_main(["save", "--name", "j3", "--note", "menu seen"])
        code, out = self.run_main(["list"])
        self.assertEqual(code, 0)
        self.assertIn("j3", out)
        self.assertIn("menu seen", out)

    def test_an_empty_list_says_so(self):
        code, out = self.run_main(["list"])
        self.assertEqual(code, 0)
        self.assertIn("no milestone kept", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
