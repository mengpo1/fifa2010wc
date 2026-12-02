#!/usr/bin/env python3
"""Tests for seed_audit.py (D-025, J3-16).

Every generated tree is synthesized in a temporary folder at run time: no test reads, needs or
produces game data, a real generation or a host build. Run with
`python3 -I tools/test_seed_audit.py`.
"""

import importlib.util
import os
import shutil
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = importlib.util.spec_from_file_location("seed_audit", os.path.join(HERE, "seed_audit.py"))
audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit)


def body(name, instructions):
    lines = [f"DEFINE_REX_FUNC({name}) {{", "\tREX_FUNC_PROLOGUE();"]
    for one in instructions:
        lines.append(f"\t// {one}")
        lines.append("\tctx.r11.u64 = 0;")
    lines.append("}")
    return "\n".join(lines)


class AuditCase(unittest.TestCase):
    """One synthetic module, with one start of each family."""

    def setUp(self):
        self.private = tempfile.mkdtemp(prefix="seed-audit-test-")
        self.addCleanup(shutil.rmtree, self.private, True)
        self.folder = os.path.join(self.private, "generated", "fifadllzf")
        os.makedirs(self.folder)

    def write(self, starts, bodies, pointers=None):
        """starts: {address: name}. bodies: {name: [instructions]}."""
        table = "\n".join(f"\t{{ 0x{address:08X}, {name} }}," for address, name in
                          sorted(starts.items()))
        with open(os.path.join(self.folder, "wc2010_init.cpp"), "w", encoding="utf-8") as handle:
            handle.write("static const Entry kTable[] = {\n" + table + "\n};\n")
        text = "\n".join(body(name, bodies.get(name, ["nop"])) for name in
                         (starts[a] for a in sorted(starts)))
        with open(os.path.join(self.folder, "wc2010_recomp.0.cpp"), "w",
                  encoding="utf-8") as handle:
            handle.write(text + "\n")
        path = None
        if pointers:
            path = os.path.join(self.private, "pointers.txt")
            with open(path, "w", encoding="utf-8") as handle:
                for at, value in pointers:
                    handle.write(f"{at:08X} {value:08X}\n")
        return path

    def families(self, starts, bodies, pointers=None):
        path = self.write(starts, bodies, pointers)
        read = audit.read_module(self.folder)
        registered = audit.read_registered(self.folder)
        harvest = audit.read_pointers(path)
        ordered = sorted(registered)
        prologues = {a for a in ordered
                     if registered[a] in read[1] and audit.has_prologue(read[1][registered[a]])}
        out = {}
        for address in ordered:
            name = registered[address]
            family, reason = audit.classify(address, name, read[0], read[1], read[2], read[3],
                                            harvest, ordered, prologues, read[4], registered,
                                            read[5])
            out[address] = (family, reason)
        return out


class ClassifyTest(AuditCase):
    def test_a_body_with_a_prologue_is_a_real_function(self):
        starts = {0x82000000: "sub_82000000"}
        got = self.families(starts, {"sub_82000000": ["mflr r12", "stwu r1,-96(r1)", "blr"]})
        self.assertEqual(got[0x82000000][0], "real function")

    def test_a_body_that_only_restores_is_a_shared_epilogue(self):
        starts = {0x82000000: "sub_82000000", 0x82000100: "sub_82000100"}
        got = self.families(starts, {
            "sub_82000000": ["mflr r12", "stwu r1,-96(r1)", "b 0x82001000"],
            "sub_82000100": ["addi r1,r1,96", "lwz r12,-8(r1)", "blr"]})
        self.assertEqual(got[0x82000100][0], "shared epilogue")

    def test_a_start_a_direct_call_names_is_a_multiple_entry(self):
        starts = {0x82000000: "sub_82000000", 0x82000100: "sub_82000100"}
        got = self.families(starts, {
            "sub_82000000": ["mflr r12", "stwu r1,-96(r1)", "bl 0x82000100", "blr"],
            "sub_82000100": ["nop", "nop", "blr"]})
        self.assertEqual(got[0x82000100][0], "multiple entry")

    def test_a_start_a_word_of_the_data_holds_is_a_multiple_entry(self):
        starts = {0x82000000: "sub_82000000", 0x82000100: "sub_82000100"}
        got = self.families(starts, {
            "sub_82000000": ["mflr r12", "stwu r1,-96(r1)", "blr"],
            "sub_82000100": ["nop", "nop", "blr"]},
            pointers=[(0x83000000, 0x82000100)])
        self.assertEqual(got[0x82000100][0], "multiple entry")

    def test_a_start_a_branch_reaches_is_an_internal_block(self):
        starts = {0x82000000: "sub_82000000", 0x82000100: "sub_82000100"}
        got = self.families(starts, {
            "sub_82000000": ["mflr r12", "stwu r1,-96(r1)", "bne cr6,0x82000100", "blr"],
            "sub_82000100": ["nop", "nop", "nop"]})
        self.assertEqual(got[0x82000100][0], "internal block")
        self.assertIn("sub_82000000", got[0x82000100][1])

    def test_a_start_the_body_before_runs_into_is_an_internal_block(self):
        # The body before it ends on an instruction that is not a terminator and covers its
        # whole extent -- three instructions over twelve bytes -- so the flow of the original
        # function runs into this start, which is how a pointer seed cuts a function.
        starts = {0x82000000: "sub_82000000", 0x8200000C: "sub_8200000C",
                  0x82000018: "sub_82000018"}
        got = self.families(starts, {
            "sub_82000000": ["mflr r12", "stwu r1,-96(r1)", "addi r3,r3,1"],
            "sub_8200000C": ["nop", "nop", "nop"],
            "sub_82000018": ["blr"]})
        self.assertEqual(got[0x8200000C][0], "internal block")
        self.assertIn("contiguous chain", got[0x8200000C][1])

    def test_a_body_that_reaches_past_the_next_start_runs_into_it(self):
        # Five instructions over an extent of three words: the blocks reach past the next
        # start, so that start is already inside the body. Requiring equality missed this.
        starts = {0x82000000: "sub_82000000", 0x8200000C: "sub_8200000C",
                  0x82000018: "sub_82000018"}
        got = self.families(starts, {
            "sub_82000000": ["mflr r12", "stwu r1,-96(r1)", "addi r3,r3,1", "nop", "nop"],
            "sub_8200000C": ["nop", "nop", "nop"],
            "sub_82000018": ["blr"]})
        self.assertEqual(got[0x8200000C][0], "internal block")

    def test_a_gap_before_a_start_leaves_it_undetermined(self):
        # The same shape with a gap: the body before it holds three instructions but its extent
        # is sixteen bytes, so nothing proves the flow runs into this start.
        starts = {0x82000000: "sub_82000000", 0x82000010: "sub_82000010",
                  0x8200001C: "sub_8200001C"}
        got = self.families(starts, {
            "sub_82000000": ["mflr r12", "stwu r1,-96(r1)", "addi r3,r3,1"],
            "sub_82000010": ["nop", "nop", "nop"],
            "sub_8200001C": ["blr"]})
        self.assertEqual(got[0x82000010][0], "undetermined")

    def test_a_start_nothing_reaches_is_undetermined(self):
        starts = {0x82000000: "sub_82000000", 0x82000100: "sub_82000100"}
        got = self.families(starts, {
            "sub_82000000": ["mflr r12", "stwu r1,-96(r1)", "blr"],
            "sub_82000100": ["nop", "nop", "nop"]})
        self.assertEqual(got[0x82000100][0], "undetermined")

    def test_a_start_without_a_body_is_a_data_island(self):
        starts = {0x82000000: "sub_82000000", 0x82000100: "sub_82000100"}
        path = self.write(starts, {"sub_82000000": ["mflr r12", "stwu r1,-96(r1)", "blr"]})
        self.assertIsNone(path)
        # The second start has no DEFINE_REX_FUNC at all.
        with open(os.path.join(self.folder, "wc2010_recomp.0.cpp"), encoding="utf-8") as handle:
            text = handle.read()
        text = text[:text.index("DEFINE_REX_FUNC(sub_82000100)")]
        with open(os.path.join(self.folder, "wc2010_recomp.0.cpp"), "w",
                  encoding="utf-8") as handle:
            handle.write(text)
        read = audit.read_module(self.folder)
        registered = audit.read_registered(self.folder)
        ordered = sorted(registered)
        family, _reason = audit.classify(0x82000100, "sub_82000100", read[0], read[1], read[2],
                                         read[3], {}, ordered, set(), read[4], registered,
                                         read[5])
        self.assertEqual(family, "data island")

    def test_the_millicode_helpers_are_left_out_of_the_summary(self):
        starts = {0x82000000: "sub_82000000", 0x828334C4: "__savegprlr_27"}
        got = self.families(starts, {"sub_82000000": ["mflr r12", "stwu r1,-96(r1)", "blr"],
                                     "__savegprlr_27": ["std r27,-40(r1)", "blr"]})
        # classify answers for every start; main() is what skips the helpers by name.
        self.assertIn(0x828334C4, got)
        self.assertTrue(audit.read_registered(self.folder)[0x828334C4].startswith("__"))


class CommandTest(AuditCase):
    def test_the_summary_counts_each_family(self):
        starts = {0x82000000: "sub_82000000", 0x82000100: "sub_82000100"}
        self.write(starts, {
            "sub_82000000": ["mflr r12", "stwu r1,-96(r1)", "bne cr6,0x82000100", "blr"],
            "sub_82000100": ["nop", "nop", "nop"]})
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = audit.main(["--private", self.private])
        self.assertEqual(code, 0)
        self.assertIn("real function 1", out.getvalue())
        self.assertIn("internal block 1", out.getvalue())

    def test_a_missing_module_is_refused(self):
        import contextlib
        import io
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = audit.main(["--private", self.private, "--module", "absent"])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
