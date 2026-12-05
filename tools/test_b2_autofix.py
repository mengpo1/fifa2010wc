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
BUILD = "d025-lot2-20261201T010000Z"
ENTRY_INCLUDES = ["config/codegen_options.toml", "config/default.toml"]
MODULE_INCLUDES = ["config/codegen_options.toml", "config/fifadllzf.toml",
                   "config/fifadllzf_pointers.toml"]


def sink(level, text, category="codegen"):
    return f"2026-12-01 00:00:00.000 {level} {category:<10} t00315 {text}"


def diagnostic(private, unit, address, line=10, column=5):
    """A clang error of a host build, on a generated file of the private folder."""
    path = os.path.join(private, "generated", "fifadllzf", f"wc2010_recomp.{unit}.cpp")
    return f"{path}:{line}:{column}: error: use of undeclared label 'loc_{address:08X}'"


def analysis_error(target, site, body=None):
    """A line of AnalysisErrorLog::PrintReport, as the log file sink writes it."""
    body = body or f"b 0x{target:08X} from 0x{site:08X} has a target in no function"
    return sink("E", f"  0x{target:08X} from 0x{site:08X}: {body}")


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
        self.write("project/config/fifadllzf_pointers.toml",
                   '[functions]\n0x82100900 = { name = "sub_82100900" }\n')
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

    def source(self, unit, addresses, head=0):
        """A generated file with one DEFINE_REX_FUNC per address, as the code writer emits it,
        after `head` lines of its own. {address: the line of a statement inside it}."""
        lines = ['#include "wc2010_pch.h"'] * head
        inside = {}
        for address in addresses:
            lines.append(f"DEFINE_REX_FUNC(sub_{address:08X}) {{")
            lines.append("\tREX_FUNC_PROLOGUE();")
            lines.append("\tgoto loc_00000000;")
            inside[address] = len(lines)
            lines.append("}")
        self.write(f"generated/fifadllzf/wc2010_recomp.{unit}.cpp", "\n".join(lines) + "\n")
        return inside

    def build_log(self, lines):
        self.write(f"logs/{BUILD}/build1.log", "\n".join(lines) + "\n")
        return f"{BUILD}/build1.log"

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
        self.assertIn("0 seeds added, 0 ends lowered to the next start, "
                      "1 overlay entries", text)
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

    def test_seed_from_a_build_log_adds_one_start_per_undeclared_label(self):
        log = self.build_log([
            diagnostic(self.private, 27, 0x82000400),
            diagnostic(self.private, 40, 0x82000200),  # configured
            diagnostic(self.private, 45, 0x82100700),
            diagnostic(self.private, 87, 0x82100700),  # the same target, another unit
            diagnostic(self.private, 119, 0x90000100),  # another level
            "error: use of undeclared label 'loc_8210'",  # near
            "[12/361] Building CXX object CMakeFiles/wc2010_fifadllzf.dir/wc2010_recomp.9.cpp.o",
        ])
        text = "\n".join(autofix.seed(self.private, build_log=log))
        self.assertIn("diagnostics read: 5", text)
        self.assertIn("lines near them in another form, not read: 1", text)
        self.assertIn("undeclared label: 5", text)
        self.assertIn("targets in no module's code, or in two: 1", text)
        self.assertIn("[entrypoint]: 2 distinct targets, 1 already configured, 1 seeds added",
                      text)
        self.assertIn("[[modules]] #0: 1 distinct targets, 0 already configured, 1 seeds added",
                      text)
        entry = tomllib.loads(self.read("project/config/autofix/default.toml"))
        module = tomllib.loads(self.read("project/config/autofix/fifadllzf.toml"))
        self.assertEqual(entry, {"functions": {"0x82000400": {"name": "sub_82000400"}}})
        self.assertEqual(module, {"functions": {"0x82100700": {"name": "sub_82100700"}}})
        self.assertEqual(self.manifest()["modules"][0]["includes"],
                         MODULE_INCLUDES + ["config/autofix/fifadllzf.toml"])
        # No address reaches the output.
        self.assertNotRegex(text, r"0x[0-9A-Fa-f]{8}|sub_|loc_")

    def test_the_two_sources_add_up_in_the_same_overlay(self):
        autofix.seed(self.private, RUN)
        log = self.build_log([diagnostic(self.private, 27, 0x82100700)])
        text = "\n".join(autofix.seed(self.private, build_log=log))
        self.assertIn("[[modules]] #0: 1 distinct targets, 0 already configured, 1 seeds "
                      "added, 0 ends lowered to the next start, 2 overlay entries", text)
        module = tomllib.loads(self.read("project/config/autofix/fifadllzf.toml"))
        self.assertEqual(sorted(module["functions"]), ["0x82100500", "0x82100700"])

    def test_seed_from_the_analysis_errors_of_a_run(self):
        self.log([
            analysis_error(0x82000500, 0x82000510),
            analysis_error(0x82100A00, 0x82100A10),
            analysis_error(0x82100A00, 0x82100A20),  # the same target, another site
            sink("E", "  0x82100B00 from 0x82100B10: b has a target in no function"),  # near
            sink("I", "  0x82100C00 from 0x82100C10: b 0x82100C00 from 0x82100C10 has a "
                      "target in no function"),  # near, not at the error level
        ])
        text = "\n".join(autofix.seed(self.private, analysis=RUN))
        self.assertIn("analysis errors read: 3", text)
        self.assertIn("lines near them in another form, not read: 2", text)
        self.assertIn("unresolved_call: 3", text)
        self.assertIn("millicode: 0", text)
        self.assertIn("[entrypoint]: 1 distinct targets, 0 already configured, 1 seeds added",
                      text)
        self.assertIn("[[modules]] #0: 1 distinct targets, 0 already configured, 1 seeds added",
                      text)
        module = tomllib.loads(self.read("project/config/autofix/fifadllzf.toml"))
        self.assertEqual(module, {"functions": {"0x82100A00": {"name": "sub_82100A00"}}})
        self.assertNotRegex(text, r"0x[0-9A-Fa-f]{8}|sub_|loc_")

    def test_a_millicode_analysis_error_is_refused(self):
        self.log([analysis_error(0x82100A00, 0x82100A10,
                                 "b 0x82100A00 from 0x82100A10 is inside a millicode run, "
                                 "off its entries")])
        with self.assertRaises(autofix.Refused):
            autofix.seed(self.private, analysis=RUN)
        self.assertFalse(os.path.exists(os.path.join(self.private, "project", "config",
                                                     "autofix")))

    def test_bound_cuts_the_function_whose_body_holds_the_branch(self):
        inside = self.source(27, [0x82100900])
        log = self.build_log([diagnostic(self.private, 27, 0x82100A00, inside[0x82100900])])
        text = "\n".join(autofix.bound(self.private, log))
        self.assertIn("diagnostics read: 1", text)
        self.assertIn("[[modules]] #0: 1 diagnostics, 1 bounds added, 0 already bounded, "
                      "0 with no function above the line, 0 in a function the configuration "
                      "names, 0 branching below their own function, 0 whose configuration "
                      "says more than a default name, "
                      "0 ends lowered to the next start, 1 overlay entries", text)
        module = tomllib.loads(self.read("project/config/autofix/fifadllzf.toml"))
        self.assertEqual(module, {"functions": {
            "0x82100900": {"name": "sub_82100900", "end": 0x82100A00}}})
        self.assertEqual(project.autofix_check(
            self.read("project/config/autofix/fifadllzf.toml").encode())[0], [])
        self.assertEqual(self.manifest()["modules"][0]["includes"],
                         MODULE_INCLUDES + ["config/autofix/fifadllzf.toml"])
        self.assertFalse(os.path.exists(os.path.join(self.private, "project", "config",
                                                     "autofix", "default.toml")))
        self.assertNotRegex(text, r"0x[0-9A-Fa-f]{8}|sub_|loc_")

    def test_the_function_of_the_branch_is_not_the_one_of_the_target(self):
        # The branch reaches past the next function start: the target falls in 0x82100A00,
        # the branch sits in 0x82100900, and it is that one which must stop.
        inside = self.source(27, [0x82100900])
        self.write("project/config/fifadllzf_pointers.toml",
                   '[functions]\n0x82100900 = { name = "sub_82100900" }\n'
                   '0x82100A00 = { name = "sub_82100A00" }\n')
        log = self.build_log([diagnostic(self.private, 27, 0x82100A80, inside[0x82100900])])
        text = "\n".join(autofix.bound(self.private, log))
        self.assertIn("1 bounds added", text)
        module = tomllib.loads(self.read("project/config/autofix/fifadllzf.toml"))
        self.assertEqual(sorted(module["functions"]), ["0x82100900"])
        self.assertEqual(module["functions"]["0x82100900"]["end"], 0x82100A00,
                         "the end comes down to the next configured start")

    def test_the_lowest_target_of_a_function_wins_and_a_second_bound_adds_nothing(self):
        inside = self.source(27, [0x82100900])
        line = inside[0x82100900]
        log = self.build_log([diagnostic(self.private, 27, 0x82100B00, line),
                              diagnostic(self.private, 27, 0x82100A00, line)])
        text = "\n".join(autofix.bound(self.private, log))
        self.assertIn("2 diagnostics, 1 bounds added, 1 already bounded", text)
        module = tomllib.loads(self.read("project/config/autofix/fifadllzf.toml"))
        self.assertEqual(module["functions"]["0x82100900"]["end"], 0x82100A00)
        again = "\n".join(autofix.bound(self.private, log))
        self.assertIn("0 bounds added, 2 already bounded", again)

    def test_bound_counts_what_it_cannot_cut(self):
        inside = self.source(27, [0x82100400])  # its configuration says a size
        head = self.source(40, [0x82100900], head=3)
        self.write("generated/fifadllzf/wc2010_recomp.54.cpp",
                   "DEFINE_REX_FUNC(__savevmx_64) {\n\tgoto loc_00000000;\n}\n")
        log = self.build_log([
            diagnostic(self.private, 27, 0x82100A00, inside[0x82100400]),
            diagnostic(self.private, 40, 0x82100500, head[0x82100900]),  # below its function
            diagnostic(self.private, 40, 0x82100A00, 2),  # no definition above the line
            diagnostic(self.private, 54, 0x82100A00, 2),  # a function the configuration names
        ])
        text = "\n".join(autofix.bound(self.private, log))
        self.assertIn("4 diagnostics, 0 bounds added, 0 already bounded, 1 with no function "
                      "above the line, 1 in a function the configuration names, 1 branching "
                      "below their own function, 1 whose configuration says more than a "
                      "default name, 0 ends lowered to the next start, 0 overlay entries",
                      text)
        self.assertFalse(os.path.exists(os.path.join(self.private, "project", "config",
                                                     "autofix")))

    def test_a_diagnostic_outside_the_private_folder_is_refused(self):
        log = self.build_log(["/etc/passwd.cpp:1:1: error: use of undeclared label "
                              "'loc_82100A00'"])
        with self.assertRaises(autofix.Refused):
            autofix.bound(self.private, log)

    def test_a_seed_and_a_bound_hold_in_the_same_overlay(self):
        autofix.seed(self.private, RUN)
        inside = self.source(27, [0x82100900])
        log = self.build_log([diagnostic(self.private, 27, 0x82100A00, inside[0x82100900])])
        autofix.bound(self.private, log)
        module = tomllib.loads(self.read("project/config/autofix/fifadllzf.toml"))
        self.assertEqual(module, {"functions": {
            "0x82100500": {"name": "sub_82100500"},
            "0x82100900": {"name": "sub_82100900", "end": 0x82100A00}}})
        self.assertEqual(project.autofix_check(
            self.read("project/config/autofix/fifadllzf.toml").encode())[0], [])

    def test_a_seed_inside_a_bounded_function_lowers_its_end(self):
        # ReXGlue refuses the manifest when two explicit boundaries overlap, so the end of the
        # function a new start falls in comes down to that start.
        inside = self.source(27, [0x82100900])
        autofix.bound(self.private, self.build_log(
            [diagnostic(self.private, 27, 0x82100B00, inside[0x82100900])]))
        self.log([sink("E", "Unresolved conditional branch to 0x82100A00 from 0x82100A80")])
        text = "\n".join(autofix.seed(self.private, RUN))
        self.assertIn("1 seeds added, 1 ends lowered to the next start, 2 overlay entries", text)
        module = tomllib.loads(self.read("project/config/autofix/fifadllzf.toml"))
        self.assertEqual(module["functions"]["0x82100900"]["end"], 0x82100A00)
        self.assertEqual(module["functions"]["0x82100A00"], {"name": "sub_82100A00"})
        self.assertEqual(project.autofix_check(
            self.read("project/config/autofix/fifadllzf.toml").encode())[0], [])

    def test_normalize_lowers_the_ends_it_finds_and_adds_nothing(self):
        inside = self.source(27, [0x82100900])
        autofix.bound(self.private, self.build_log(
            [diagnostic(self.private, 27, 0x82100B00, inside[0x82100900])]))
        # A start between the function and its end, written as a seed of its own.
        self.write("project/config/autofix/fifadllzf.toml",
                   '[functions]\n0x82100900 = { name = "sub_82100900", end = 0x82100B00 }\n'
                   '0x82100A00 = { name = "sub_82100A00" }\n')
        text = "\n".join(autofix.normalize(self.private))
        self.assertIn("[[modules]] #0: 1 ends lowered to the next start, 2 overlay entries",
                      text)
        module = tomllib.loads(self.read("project/config/autofix/fifadllzf.toml"))
        self.assertEqual(module["functions"]["0x82100900"]["end"], 0x82100A00)
        again = "\n".join(autofix.normalize(self.private))
        self.assertIn("0 ends lowered to the next start", again)

    def test_pin_seeds_the_address_it_names(self):
        text = "\n".join(autofix.pin(self.private, ["0x82100A00", "0x82100400", "0x90000000"]))
        self.assertIn("addresses read: 3", text)
        self.assertIn("in no module's code, or in two: 1", text)
        self.assertIn("[[modules]] #0: 2 addresses, 1 seeds added, 1 already configured", text)
        module = tomllib.loads(self.read("project/config/autofix/fifadllzf.toml"))
        self.assertEqual(module["functions"], {"0x82100A00": {"name": "sub_82100A00"}})
        autofix.forget(self.private, ["0x82100A00"])
        module = tomllib.loads(self.read("project/config/autofix/fifadllzf.toml"))
        self.assertEqual(module["functions"], {})
        with self.assertRaises(autofix.Refused):
            autofix.pin(self.private, ["0x82100A00 "])

    def test_pin_marks_an_entry_as_sharing_registers(self):
        # A function carved out of the middle of another one must let its caller sync the
        # registers ReXGlue keeps in locals, or a wait loop split that way never ends.
        text = "\n".join(autofix.pin(self.private, ["0x82100A00", "0x82100400"],
                                     share_registers=True))
        self.assertIn("2 addresses, 1 seeds added, 1 already configured, "
                      "2 marked (sharing registers or a chunk)", text)
        module = tomllib.loads(self.read("project/config/autofix/fifadllzf.toml"))
        self.assertEqual(module["functions"]["0x82100A00"],
                         {"name": "sub_82100A00", "share_registers": True})
        self.assertEqual(module["functions"]["0x82100400"],
                         {"name": "sub_82100400", "share_registers": True})
        self.assertEqual(project.autofix_check(
            self.read("project/config/autofix/fifadllzf.toml").encode())[0], [])
        self.assertNotRegex(text, r"0x[0-9A-Fa-f]{8}|sub_")

    def test_pin_marks_a_chunk_of_another_function(self):
        text = "\n".join(autofix.pin(self.private, ["0x82100A00"], parent="0x82100900"))
        self.assertIn("1 marked (sharing registers or a chunk)", text)
        module = tomllib.loads(self.read("project/config/autofix/fifadllzf.toml"))
        self.assertEqual(module["functions"]["0x82100A00"],
                         {"name": "sub_82100A00", "parent": 0x82100900})
        self.assertEqual(project.autofix_check(
            self.read("project/config/autofix/fifadllzf.toml").encode())[0], [])

    def test_forget_removes_the_entries_it_names(self):
        autofix.seed(self.private, RUN)
        before = tomllib.loads(self.read("project/config/autofix/fifadllzf.toml"))
        self.assertIn("0x82100500", before["functions"])
        text = "\n".join(autofix.forget(self.private, ["0x82100500", "0x82999999"]))
        self.assertIn("[[modules]] #0: 1 entries removed", text)
        self.assertIn("[entrypoint]: 0 entries removed", text)
        module = tomllib.loads(self.read("project/config/autofix/fifadllzf.toml"))
        self.assertEqual(module["functions"], {})
        with self.assertRaises(autofix.Refused):
            autofix.forget(self.private, ["82100500"])

    def test_a_build_log_outside_one_folder_of_logs_is_refused(self):
        for name in ("build1.log", "../build1.log", f"{BUILD}/../../build1.log",
                     f"{BUILD}/build1.txt", f"{BUILD}/sub/build1.log"):
            with self.assertRaises(autofix.Refused):
                autofix.seed(self.private, build_log=name)

    def test_naming_both_sources_or_none_is_refused(self):
        with self.assertRaises(autofix.Refused):
            autofix.seed(self.private)
        with self.assertRaises(autofix.Refused):
            autofix.seed(self.private, RUN, f"{BUILD}/build1.log")
        with self.assertRaises(autofix.Refused):
            autofix.seed(self.private, RUN, analysis=RUN)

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



class ParentOverItsChunksTest(AutofixTest):
    """A parent declared over the pieces a pointer seed cut out of it (D-029, G-6)."""

    def test_an_end_that_spans_a_chunk_of_the_same_entry_is_kept(self):
        entries = {"0x82001000": {"name": "parent_fn", "end": 0x82001040},
                   "0x82001010": {"name": "piece_fn", "parent": 0x82001000}}
        lowered = autofix.no_overlap(entries, {0x82001000, 0x82001010})
        self.assertEqual(lowered, 0)
        self.assertEqual(entries["0x82001000"]["end"], 0x82001040)

    def test_an_end_that_spans_another_start_is_still_lowered(self):
        entries = {"0x82001000": {"name": "parent_fn", "end": 0x82001040},
                   "0x82001010": {"name": "other_fn"}}
        lowered = autofix.no_overlap(entries, {0x82001000, 0x82001010})
        self.assertEqual(lowered, 1)
        self.assertEqual(entries["0x82001000"]["end"], 0x82001010)

    def test_an_end_that_spans_a_chunk_of_someone_else_is_lowered(self):
        entries = {"0x82001000": {"name": "parent_fn", "end": 0x82001040},
                   "0x82001010": {"name": "piece_fn", "parent": 0x82000800}}
        lowered = autofix.no_overlap(entries, {0x82001000, 0x82001010})
        self.assertEqual(lowered, 1)

    def test_pin_writes_the_end_and_the_parent(self):
        autofix.pin(self.private, ["0x82100500"], end="0x82100560")
        autofix.pin(self.private, ["0x82100520"], parent="0x82100500")
        module = tomllib.loads(self.read("project/config/autofix/fifadllzf.toml"))
        entries = module["functions"]
        self.assertEqual(entries["0x82100500"]["end"], 0x82100560)
        self.assertEqual(entries["0x82100520"]["parent"], 0x82100500)
        self.assertNotIn("size", entries["0x82100500"])

    def test_the_end_of_a_parent_survives_a_later_seed_of_its_chunk(self):
        autofix.pin(self.private, ["0x82100500"], end="0x82100560")
        autofix.pin(self.private, ["0x82100520"], parent="0x82100500")
        module = tomllib.loads(self.read("project/config/autofix/fifadllzf.toml"))
        self.assertEqual(module["functions"]["0x82100500"]["end"], 0x82100560)


if __name__ == "__main__":
    unittest.main()
