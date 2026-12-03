#!/usr/bin/env python3
"""Tests for chain_audit.py (D-033, C1 to C5).

Every module is synthesized in a temporary folder at run time: no test reads, needs or produces
game data, a real generation or a host build. Run with `python3 -I tools/test_chain_audit.py`.
"""

import importlib.util
import json
import os
import shutil
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = importlib.util.spec_from_file_location("chain_audit", os.path.join(HERE, "chain_audit.py"))
audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit)

# The millicode helpers, registered by name as codegen registers them, so the tool can map an
# address to "saves r28 and up" without being told.
SAVE_28 = 0x828334C8
REST_28 = 0x82833518
HELPERS = {SAVE_28: "__savegprlr_28", REST_28: "__restgprlr_28"}


class Module:
    """A synthetic module: starts at chosen addresses, each with a body of instructions."""

    def __init__(self, folder):
        self.folder = folder
        self.starts = {}
        self.bodies = {}
        self.tails = {}

    def add(self, address, name, instructions, tail=None, returns=0, stub=False):
        self.starts[address] = name
        if not stub:
            self.bodies[name] = instructions
            self.tails[name] = (tail, returns)
        return self

    def write(self):
        os.makedirs(self.folder, exist_ok=True)
        table = "\n".join(f"\t{{ 0x{a:08X}, {n} }}," for a, n in sorted(
            {**self.starts, **HELPERS}.items()))
        with open(os.path.join(self.folder, "wc2010_init.cpp"), "w", encoding="utf-8") as handle:
            handle.write("static const Entry kTable[] = {\n" + table + "\n};\n")
        out = []
        for address in sorted(self.starts):
            name = self.starts[address]
            if name not in self.bodies:
                continue
            lines = [f"DEFINE_REX_FUNC({name}) {{", "\tREX_FUNC_PROLOGUE();"]
            for one in self.bodies[name]:
                lines.append(f"\t// {one}")
                lines.append("\tctx.r11.u64 = 0;")
            tail, returns = self.tails[name]
            for _ in range(returns):
                lines.append("\treturn;")
            if tail:
                lines.append(f"\tREX_MUSTTAIL return {tail}(ctx, base);")
            lines.append("}")
            out.append("\n".join(lines))
        with open(os.path.join(self.folder, "wc2010_recomp.0.cpp"), "w",
                  encoding="utf-8") as handle:
            handle.write("\n".join(out) + "\n")
        return self


class AuditCase(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="chain-audit-test-")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.folder = os.path.join(self.root, "generated", "fifadllzf")

    def module(self):
        return Module(self.folder)

    def run_audit(self, executed=frozenset()):
        return audit.classify(self.folder, executed)

    def heads(self, classified, bucket):
        return sorted(row["head"] for row in classified[bucket])


class SimpleTest(AuditCase):
    def test_a_balanced_function_is_not_a_candidate(self):
        self.module().add(0x82000000, "sub_82000000", [
            "mflr r12", f"bl {SAVE_28:#x}", "stwu r1,-96(r1)", "addi r29,r3,4", "addi r1,r1,96",
            f"b {REST_28:#x}"], returns=1).add(0x82000100, "sub_82000100", ["blr"],
                                               returns=1).write()
        classified, coverage = self.run_audit()
        self.assertEqual(coverage["raw candidates"], 0, classified)
        self.assertEqual(self.heads(classified, "demonstrated violation"), [])

    def test_a_non_volatile_register_never_restored_is_a_violation(self):
        self.module().add(0x82000000, "sub_82000000", [
            "mflr r12", "stwu r1,-96(r1)", "std r31,-16(r1)", "addi r29,r3,4", "ld r31,-16(r1)",
            "addi r1,r1,96", "blr"], returns=1).add(0x82000100, "sub_82000100", ["blr"],
                                                    returns=1).write()
        classified, _coverage = self.run_audit()
        heads = self.heads(classified, "demonstrated violation")
        self.assertIn("sub_82000000", heads)
        row = next(r for r in classified["demonstrated violation"] if r["head"] == "sub_82000000")
        self.assertIn("r29", row["unrestored"])

    def test_a_frame_never_released_is_a_violation(self):
        self.module().add(0x82000000, "sub_82000000", [
            "mflr r12", "stwu r1,-96(r1)", "li r3,0", "blr"], returns=1).add(
            0x82000100, "sub_82000100", ["blr"], returns=1).write()
        classified, _coverage = self.run_audit()
        row = next(r for r in classified["demonstrated violation"] if r["head"] == "sub_82000000")
        self.assertTrue(row["frame_open"])

    def test_a_body_without_instructions_is_not_analysable(self):
        self.module().add(0x82000000, "sub_82000000", ["mflr r12", "stwu r1,-96(r1)", "blr"],
                          returns=1).add(0x82000100, "sub_82000100", [], stub=True).write()
        classified, _coverage = self.run_audit()
        self.assertIn("sub_82000100", self.heads(classified, "not analysable"))


class ChainTest(AuditCase):
    def fragments(self, second_releases=True):
        """A function cut in two: the head saves and allocates, the tail restores and releases.

        The head saves r28 and up through the millicode, as the original compiler does, and
        writes r29 and r31 -- so body by body it looks like a function that loses both, which is
        exactly the shape a naive detector flagged fifteen thousand times.
        """
        tail_body = []
        if second_releases:
            tail_body += ["addi r1,r1,96"]
        tail_body += [f"b {REST_28:#x}"]
        return self.module().add(0x82000000, "sub_82000000", [
            "mflr r12", f"bl {SAVE_28:#x}", "stwu r1,-96(r1)", "mr r31,r3",
            "addi r29,r3,4"], tail="sub_82000014").add(
            0x82000014, "sub_82000014", tail_body, returns=1).add(
            0x82000100, "sub_82000100", ["blr"], returns=1)

    def test_a_chain_of_fragments_that_balances_is_a_demonstrated_false_positive(self):
        self.fragments().write()
        classified, coverage = self.run_audit()
        self.assertEqual(coverage["links demonstrated"], 1, coverage)
        self.assertIn("sub_82000000", self.heads(classified, "demonstrated false positive"))
        self.assertEqual(self.heads(classified, "demonstrated violation"), [])

    def test_a_chain_whose_exit_is_wrong_is_a_violation(self):
        self.fragments(second_releases=False).write()
        classified, _coverage = self.run_audit()
        row = next(r for r in classified["demonstrated violation"] if r["head"] == "sub_82000000")
        self.assertTrue(row["frame_open"])
        self.assertEqual(row["bodies"], 2)

    def test_the_head_of_a_chain_is_the_only_entry_reported(self):
        self.fragments().write()
        classified, _coverage = self.run_audit()
        every = [row["head"] for bucket in audit.BUCKETS for row in classified[bucket]]
        self.assertNotIn("sub_82000014", every)

    def test_a_shared_epilogue_reached_by_a_call_is_a_tail_call_not_a_continuation(self):
        # Two fragments end by jumping to one epilogue that something else also calls: the
        # epilogue is a function in its own right, so neither chain swallows it.
        module = self.module()
        module.add(0x82000000, "sub_82000000", [
            "mflr r12", "stwu r1,-96(r1)", "mr r31,r3", "bl 0x82000200"],
            tail="sub_82000200")
        module.add(0x82000100, "sub_82000100", [
            "mflr r12", "stwu r1,-96(r1)", "mr r30,r3", "bl 0x82000200"],
            tail="sub_82000200")
        module.add(0x82000200, "sub_82000200", ["addi r1,r1,96", "blr"], returns=1)
        module.add(0x82000300, "sub_82000300", ["blr"], returns=1).write()
        classified, coverage = self.run_audit()
        self.assertEqual(coverage["links demonstrated"], 0, coverage)
        self.assertGreaterEqual(coverage["links tail call"], 2)

    def test_several_exit_paths_are_all_weighed(self):
        # Two returns, and the release is on only one of them: body level sees a release, chain
        # level too -- the tool reports what it can see and says the rest is not followed.
        self.module().add(0x82000000, "sub_82000000", [
            "mflr r12", "stwu r1,-96(r1)", "cmpwi cr6,r3,0", "beq cr6,0x82000020", "addi r1,r1,96",
            "blr", "li r3,0", "blr"], returns=2).add(
            0x82000100, "sub_82000100", ["blr"], returns=1).write()
        classified, coverage = self.run_audit()
        self.assertEqual(coverage["raw candidates"], 0, classified)

    def test_an_indirect_exit_leaves_the_chain_undetermined(self):
        self.module().add(0x82000000, "sub_82000000", [
            "mflr r12", "stwu r1,-96(r1)", "mr r29,r3", "mtctr r11", "bctr"]).add(
            0x82000100, "sub_82000100", ["blr"], returns=1).write()
        classified, _coverage = self.run_audit()
        row = next(r for r in classified["undetermined"] if r["head"] == "sub_82000000")
        self.assertEqual(row["why_undetermined"], "an exit this model cannot follow")

    def test_a_legitimate_tail_call_stops_the_chain(self):
        # The target has a prologue of its own: a function, not a fragment.
        self.module().add(0x82000000, "sub_82000000", [
            "mflr r12", "stwu r1,-96(r1)", "addi r1,r1,96"], tail="sub_82000010").add(
            0x82000010, "sub_82000010", ["mflr r12", "stwu r1,-32(r1)", "addi r1,r1,32", "blr"],
            returns=1).add(0x82000100, "sub_82000100", ["blr"], returns=1).write()
        classified, coverage = self.run_audit()
        self.assertEqual(coverage["links demonstrated"], 0)
        self.assertEqual(coverage["links tail call"], 1)

    def test_an_ambiguous_attachment_is_not_a_verdict(self):
        # No prologue, nothing calls it, but it does not begin where the first body ends.
        self.module().add(0x82000000, "sub_82000000", [
            "mflr r12", "stwu r1,-96(r1)", "mr r29,r3"], tail="sub_82000400").add(
            0x82000400, "sub_82000400", ["addi r1,r1,96", "blr"], returns=1).add(
            0x82000500, "sub_82000500", ["blr"], returns=1).write()
        classified, coverage = self.run_audit()
        self.assertEqual(coverage["links ambiguous"], 1, coverage)
        row = next(r for r in classified["undetermined"] if r["head"] == "sub_82000000")
        self.assertEqual(row["why_undetermined"], "an ambiguous attachment")

    def test_a_closed_cycle_is_undetermined_and_does_not_hang(self):
        # Two fragments, neither with a prologue, each continuing into the other: the cycle has no
        # head, so nothing would have started a walk on it. It must still be seen and reported.
        self.module().add(0x82000000, "sub_82000000", [
            "mr r29,r3", "nop"], tail="sub_82000400").add(
            0x82000400, "sub_82000400", ["nop", "nop"], tail="sub_82000000").add(
            0x82000500, "sub_82000500", ["blr"], returns=1).write()
        classified, coverage = self.run_audit()
        self.assertEqual(coverage["cyclic chains"], 1, coverage)
        heads = [r["head"] for r in classified["undetermined"]]
        self.assertTrue(heads, classified)
        row = classified["undetermined"][0]
        self.assertTrue(row["cyclic"])
        self.assertEqual(row["why_undetermined"], "a cycle in the chain")


class PriorityTest(AuditCase):
    def test_a_chain_on_an_executed_path_is_marked(self):
        self.module().add(0x82000000, "sub_82000000", [
            "mflr r12", "stwu r1,-96(r1)", "li r3,0", "blr"], returns=1).add(
            0x82000100, "sub_82000100", ["blr"], returns=1).write()
        classified, _coverage = self.run_audit(executed={0x82000000})
        row = next(r for r in classified["demonstrated violation"] if r["head"] == "sub_82000000")
        self.assertTrue(row["executed"])

    def test_addresses_are_read_from_a_crash_report(self):
        path = os.path.join(self.root, "crash.log")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("guest r1 0x7018D610, lr 0x830380A8, r3 0x00000000\n")
        found = audit.read_executed([path])
        self.assertIn(0x830380A8, found)
        self.assertNotIn(0, found)


class DifferentialTest(AuditCase):
    def snapshot(self):
        classified, coverage = self.run_audit()
        return audit.snapshot(classified, coverage)

    def test_a_new_anomaly_a_gone_one_and_a_reclassification_are_told_apart(self):
        # Before: one violation.
        self.module().add(0x82000000, "sub_82000000", [
            "mflr r12", "stwu r1,-96(r1)", "li r3,0", "blr"], returns=1).add(
            0x82000100, "sub_82000100", ["blr"], returns=1).write()
        before = self.snapshot()
        # After: that one is fixed, and another appears.
        self.module().add(0x82000000, "sub_82000000", [
            "mflr r12", "stwu r1,-96(r1)", "addi r1,r1,96", "blr"], returns=1).add(
            0x82000100, "sub_82000100", [
                "mflr r12", "stwu r1,-64(r1)", "mr r29,r3", "mtctr r11", "bctr"]).add(
            0x82000200, "sub_82000200", ["blr"], returns=1).write()
        after = self.snapshot()
        lines = "\n".join(audit.compare(before, after))
        self.assertIn("new: 1", lines)
        self.assertIn("sub_82000100", lines)
        self.assertIn("gone: 1", lines)
        self.assertIn("sub_82000000", lines)

    def test_a_snapshot_round_trips_through_json(self):
        self.module().add(0x82000000, "sub_82000000", [
            "mflr r12", "stwu r1,-96(r1)", "li r3,0", "blr"], returns=1).add(
            0x82000100, "sub_82000100", ["blr"], returns=1).write()
        path = os.path.join(self.root, "snap.json")
        code = audit.main(["--private", self.root, "--save", path])
        self.assertEqual(code, 0)
        with open(path, encoding="utf-8") as handle:
            kept = json.load(handle)
        self.assertIn("sub_82000000", kept["heads"])
        self.assertEqual(audit.main(["--private", self.root, "--against", path]), 0)

    def test_a_coverage_change_is_reported(self):
        self.module().add(0x82000000, "sub_82000000", [
            "mflr r12", "stwu r1,-96(r1)", "addi r1,r1,96", "blr"], returns=1).write()
        before = self.snapshot()
        self.module().add(0x82000000, "sub_82000000", [
            "mflr r12", "stwu r1,-96(r1)", "addi r1,r1,96", "blr"], returns=1).add(
            0x82000100, "sub_82000100", ["blr"], returns=1).write()
        after = self.snapshot()
        lines = "\n".join(audit.compare(before, after))
        self.assertIn("coverage", lines)


class ReadOnlyTest(AuditCase):
    def test_the_generated_tree_is_not_touched(self):
        self.module().add(0x82000000, "sub_82000000", [
            "mflr r12", "stwu r1,-96(r1)", "li r3,0", "blr"], returns=1).write()
        def read(path):
            with open(path, "rb") as handle:
                return handle.read()

        before = {}
        for folder, _dirs, files in os.walk(self.folder):
            for name in files:
                path = os.path.join(folder, name)
                before[path] = (os.path.getmtime(path), read(path))
        self.run_audit()
        for path, (when, content) in before.items():
            self.assertEqual(os.path.getmtime(path), when, path)
            self.assertEqual(read(path), content, path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
