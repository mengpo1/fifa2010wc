"""Tests of tools/b2_autofix.py and of the autofix overlay checks (D-025), on a synthetic
private folder: made-up addresses, no data of the game."""

import importlib.util
import os
import shutil
import tempfile
import tomllib
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


autofix = _load("b2_autofix")
project = autofix.project

RUN = "b2-run-20261201T000000Z"
ENTRY_INCLUDES = ["config/codegen_options.toml", "config/default.toml"]
MODULE_INCLUDES = ["config/codegen_options.toml", "config/fifadllzf.toml",
                   "config/fifadllzf_pointers.toml"]


def sink(level, text, category="codegen"):
    return f"2026-12-01 00:00:00.000 {level} {category:<10} t00315 {text}"


def includes(values):
    return "includes = [" + ", ".join(f'"{v}"' for v in values) + "]"


class AutofixTest(unittest.TestCase):
    def setUp(self):
        self.private = tempfile.mkdtemp(prefix="autofix-test-")
        self.addCleanup(shutil.rmtree, self.private, True)
        p = self.private
        os.makedirs(os.path.join(p, "project", "config"))
        os.makedirs(os.path.join(p, "logs", RUN))
        self.write("project/wc2010_manifest.toml", "\n".join([
            '[project]', 'name = "wc2010"', 'game_root = "../game"', '',
            '[entrypoint]', 'file_path = "../game/default.xex"',
            'out_directory_path = "../generated/default"', includes(ENTRY_INCLUDES), '',
            '[[modules]]', 'guest_path = "\\\\Device\\\\Harddisk0\\\\Partition1\\\\fifadllzf.xex"',
            'file_path = "../game/fifadllzf.xex"',
            'out_directory_path = "../generated/fifadllzf"', includes(MODULE_INCLUDES), '']))
        self.write("project/config/codegen_options.toml", "skip_lr = false\n")
        self.write("project/config/default.toml",
                   '[functions]\n0x82000200 = { name = "sub_82000200" }\n')
        self.write("project/config/fifadllzf.toml",
                   'includes = ["fifadllzf_extra.toml"]\n[functions]\n')
        self.write("project/config/fifadllzf_extra.toml",
                   '[functions]\n0x82100400 = { size = 0x20 }\n')
        self.write("project/config/fifadllzf_pointers.toml", "[functions]\n")
        self.pch("generated/default/wc2010_pch.h", 0x82000100, 0x1000)
        self.pch("generated/fifadllzf/fifadllzf_pch.h", 0x82100100, 0x1000)
        self.log([
            sink("E", "Unresolved conditional branch to 0x82000300 from 0x82000210"),
            sink("E", "Unresolved conditional branch to 0x82000300 from 0x82000220"),
            sink("W", "Unresolved b target 0x82100500 from 0x82100410"),
            sink("E", "Unresolved function 0x82100500 from 0x82100414 (no CallTarget in "
                      "FunctionNode)"),
            sink("E", "Unresolved bl target 0x82100400 from 0x82100420"),  # configured
            sink("E", "Unresolved conditional branch to 0x82000200 from 0x82000230"),
            sink("E", "Unresolved conditional branch to 0x90000000 from 0x82000240"),
            sink("I", "Unresolved b target 0x82100600 from 0x82100610"),  # another level
            sink("E", "unresolved  branch to 0x8210070 from somewhere"),  # near
            sink("I", "Codegen summary: 2 modules"),
        ])

    def write(self, rel, text):
        path = os.path.join(self.private, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def read(self, rel):
        with open(os.path.join(self.private, rel), encoding="utf-8") as f:
            return f.read()

    def pch(self, rel, base, size):
        self.write(rel, f"#pragma once\n#define REX_IMAGE_BASE 0x82000000ull\n"
                        f"#define REX_CODE_BASE 0x{base:X}ull\n"
                        f"#define REX_CODE_SIZE 0x{size:X}ull\n")

    def log(self, lines):
        self.write(f"logs/{RUN}/codegen.log", "\n".join(lines) + "\n")

    def manifest(self):
        return tomllib.loads(self.read("project/wc2010_manifest.toml"))

    def test_seed_adds_one_start_per_new_target_and_names_the_overlays(self):
        lines = autofix.seed(self.private, RUN)
        text = "\n".join(lines)
        self.assertIn("builder messages read: 7", text)
        self.assertIn("lines near them in another form, not read: 2", text)
        self.assertIn("targets in no module's code, or in two: 1", text)
        self.assertIn("[entrypoint]: 2 distinct targets, 1 already configured, 1 seeds added",
                      text)
        self.assertIn("[[modules]] #0: 2 distinct targets, 1 already configured, 1 seeds "
                      "added", text)
        entry = tomllib.loads(self.read("project/config/autofix/default.toml"))
        module = tomllib.loads(self.read("project/config/autofix/fifadllzf.toml"))
        self.assertEqual(entry, {"functions": {"0x82000300": {"name": "sub_82000300"}}})
        self.assertEqual(module, {"functions": {"0x82100500": {"name": "sub_82100500"}}})
        manifest = self.manifest()
        self.assertEqual(manifest["entrypoint"]["includes"],
                         ENTRY_INCLUDES + ["config/autofix/default.toml"])
        self.assertEqual(manifest["modules"][0]["includes"],
                         MODULE_INCLUDES + ["config/autofix/fifadllzf.toml"])
        # No address reaches the output.
        self.assertNotRegex(text, r"0x[0-9A-Fa-f]{8}|sub_")

    def test_the_checks_of_stage_config_accept_it_and_nothing_else(self):
        autofix.seed(self.private, RUN)
        root_fd = os.open(self.private, project.DIR_FLAGS)
        self.addCleanup(os.close, root_fd)
        manifest = self.manifest()
        self.assertEqual(project.autofix_findings(
            root_fd, "default.xex", manifest["entrypoint"]["includes"], ENTRY_INCLUDES),
            ([], 1))
        self.assertEqual(project.autofix_findings(root_fd, "default.xex", ENTRY_INCLUDES,
                                                  ENTRY_INCLUDES), ([], 0))
        problems, _ = project.autofix_findings(
            root_fd, "default.xex", ["config/autofix/default.toml"] + ENTRY_INCLUDES,
            ENTRY_INCLUDES)
        self.assertEqual(len(problems), 1)
        problems, _ = project.autofix_findings(
            root_fd, "default.xex", ENTRY_INCLUDES + ["config/autofix/fifadllzf.toml"],
            ENTRY_INCLUDES)
        self.assertEqual(len(problems), 1)

    def test_a_second_seed_on_the_same_run_adds_nothing(self):
        autofix.seed(self.private, RUN)
        before = self.read("project/config/autofix/default.toml")
        text = "\n".join(autofix.seed(self.private, RUN))
        self.assertIn("0 seeds added, 1 overlay entries", text)
        self.assertEqual(self.read("project/config/autofix/default.toml"), before)

    def test_a_dry_run_writes_nothing(self):
        manifest = self.read("project/wc2010_manifest.toml")
        autofix.seed(self.private, RUN, dry_run=True)
        self.assertFalse(os.path.exists(os.path.join(self.private, "project", "config",
                                                     "autofix")))
        self.assertEqual(self.read("project/wc2010_manifest.toml"), manifest)

    def test_drop_restores_the_includes_and_keeps_the_files(self):
        manifest = self.read("project/wc2010_manifest.toml")
        autofix.seed(self.private, RUN)
        autofix.drop(self.private)
        self.assertEqual(self.read("project/wc2010_manifest.toml"), manifest)
        self.assertTrue(os.path.exists(os.path.join(self.private, "project", "config",
                                                    "autofix", "default.toml")))
        status = "\n".join(autofix.status(self.private))
        self.assertIn("[entrypoint]: 1 overlay entries, not named by the manifest", status)

    def test_overlay_content_outside_the_format_is_refused(self):
        cases = {
            '[functions]\n0x82000300 = { name = "sub_82000304" }\n': "name",
            '[functions]\n0x82000300 = { size = 4, end = 0x82000310 }\n': "both",
            '[functions]\n0x82000300 = { end = 0x82000300 }\n': "end",
            '[functions]\n0x82000300 = { size = 0 }\n': "size",
            '[functions]\n0x82000300 = { name = "sub_82000300", skip = true }\n': "table",
            '[functions]\n0x8200030 = { name = "sub_8200030" }\n': "address",
            '[functions]\n0x82000abc = { name = "sub_82000abc" }\n': "address",
            'function_table_base = 0x90000000\n': "outside",
            'includes = ["x.toml"]\n': "outside",
            '[functions\n': "TOML",
        }
        for text, word in cases.items():
            with self.subTest(text=text):
                problems, _ = project.autofix_check(text.encode())
                self.assertTrue(problems)
                self.assertIn(word, problems[0])
                self.assertNotRegex(" ".join(problems), r"0x[0-9A-Fa-f]{6,}")
        good = ('[functions]\n0x82000300 = { name = "sub_82000300" }\n'
                '0x82000400 = { size = 0x40 }\n0x82000500 = { parent = 0x82000300 }\n')
        self.assertEqual(project.autofix_check(good.encode()), ([], 3))

    def test_an_output_folder_without_its_code_range_refuses(self):
        os.remove(os.path.join(self.private, "generated", "fifadllzf", "fifadllzf_pch.h"))
        with self.assertRaises(autofix.Refused):
            autofix.seed(self.private, RUN)
        self.assertFalse(os.path.exists(os.path.join(self.private, "project", "config",
                                                     "autofix")))

    def test_a_run_name_that_is_not_a_b2_run_is_refused(self):
        for run in ("../project", "b2-run-x", "m1-20261201T000000Z"):
            with self.subTest(run=run), self.assertRaises(autofix.Refused):
                autofix.seed(self.private, run)


if __name__ == "__main__":
    unittest.main()
