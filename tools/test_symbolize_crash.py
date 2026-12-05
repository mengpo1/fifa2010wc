#!/usr/bin/env python3
"""Tests for symbolize_crash.py (D-025, milestone J3).

Every ELF file is synthesized in a temporary folder at run time: no test reads, needs or
produces game data, generated code or a host build. Run with
`python3 -I tools/test_symbolize_crash.py`.
"""

import importlib.util
import os
import struct
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = importlib.util.spec_from_file_location("symbolize_crash",
                                              os.path.join(HERE, "symbolize_crash.py"))
sym = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(sym)

PHENTSIZE = 0x38
SHENTSIZE = 0x40
SYMENTSIZE = 0x18
STT_FUNC = 2
PT_LOAD = 1
SHT_SYMTAB = 2
SHT_STRTAB = 3


def build_elf(segments, symbols):
    """A minimal ELF64 little-endian file holding `segments` and `symbols`.

    `segments` is a list of (offset, vaddr, filesz); `symbols` a list of (value, size, name).
    Only the fields symbolize_crash reads are filled; the rest is zero, which is enough
    because nothing else parses this file."""
    header = bytearray(0x40)
    header[0:4] = b"\x7fELF"
    header[4] = 2  # ELF64
    header[5] = 1  # little endian
    phoff = 0x40
    phdrs = bytearray()
    for offset, vaddr, filesz in segments:
        entry = bytearray(PHENTSIZE)
        struct.pack_into("<II", entry, 0, PT_LOAD, 0x5)
        struct.pack_into("<QQ", entry, 0x08, offset, vaddr)
        struct.pack_into("<Q", entry, 0x20, filesz)
        phdrs += entry
    strings = bytearray(b"\0")
    symtab = bytearray(SYMENTSIZE)  # the first entry of a symbol table is reserved
    for value, size, name in symbols:
        at = len(strings)
        strings += name.encode("utf-8") + b"\0"
        entry = bytearray(SYMENTSIZE)
        struct.pack_into("<IB", entry, 0, at, STT_FUNC)
        struct.pack_into("<QQ", entry, 0x08, value, size)
        symtab += entry
    symtab_off = phoff + len(phdrs)
    strtab_off = symtab_off + len(symtab)
    shoff = strtab_off + len(strings)
    shdrs = bytearray(SHENTSIZE)  # the first section header is reserved
    for sh_type, off, size, link, entsize in (
            (SHT_SYMTAB, symtab_off, len(symtab), 2, SYMENTSIZE),
            (SHT_STRTAB, strtab_off, len(strings), 0, 0)):
        entry = bytearray(SHENTSIZE)
        struct.pack_into("<II", entry, 0, 0, sh_type)
        struct.pack_into("<QQ", entry, 0x18, off, size)
        struct.pack_into("<I", entry, 0x28, link)
        struct.pack_into("<Q", entry, 0x38, entsize)
        shdrs += entry
    struct.pack_into("<QQ", header, 0x20, phoff, shoff)
    struct.pack_into("<HHHH", header, 0x36, PHENTSIZE, len(segments), SHENTSIZE, 3)
    return bytes(header) + bytes(phdrs) + bytes(symtab) + bytes(strings) + bytes(shdrs)


class ElfTest(unittest.TestCase):
    """The segment mapping and the symbol extents, the two things that were got wrong."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = os.path.join(self.folder.name, "lib.so")
        # A read-only segment at offset 0, then an executable one whose virtual address sits
        # 0x1000 further than its offset: the layout of the module library of this project.
        with open(self.path, "wb") as handle:
            handle.write(build_elf(
                segments=[(0x0, 0x0, 0x1000), (0x1000, 0x2000, 0x3000)],
                symbols=[(0x2000, 0x40, "__imp__sub_82000000"),
                         (0x2100, 0x20, "__imp__sub_82000100"),
                         (0x2200, 0x10, "something_else")]))
        self.elf = sym.Elf(self.path)

    def test_an_offset_of_the_first_segment_is_its_own_address(self):
        self.assertEqual(self.elf.vaddr_of_report_offset(0x10), 0x10)

    def test_an_offset_of_the_executable_segment_is_shifted(self):
        self.assertEqual(self.elf.vaddr_of_report_offset(0x1000), 0x2000)
        self.assertEqual(self.elf.vaddr_of_report_offset(0x1234), 0x2234)

    def test_an_offset_in_no_segment_has_no_address(self):
        self.assertIsNone(self.elf.vaddr_of_report_offset(0x9999))

    def test_the_symbol_that_holds_an_address(self):
        self.assertEqual(self.elf.containing(0x2000)[2], "__imp__sub_82000000")
        self.assertEqual(self.elf.containing(0x203F)[2], "__imp__sub_82000000")

    def test_an_address_past_a_symbol_belongs_to_no_symbol(self):
        # 0x2040 is past the extent of the first symbol and before the second: naming it after
        # the nearest symbol before it is the mistake this tool exists to stop.
        self.assertIsNone(self.elf.containing(0x2040))
        before, after = self.elf.neighbours(0x2040)
        self.assertEqual(before[2], "__imp__sub_82000000")
        self.assertEqual(after[2], "__imp__sub_82000100")

    def test_reading_a_report_offset_as_an_address_names_the_wrong_symbol(self):
        # The regression this tool prevents: 0x1100 is the report's offset of the second
        # symbol; read as an address it falls in the first segment and names nothing.
        self.assertEqual(self.elf.containing(self.elf.vaddr_of_report_offset(0x1100))[2],
                         "__imp__sub_82000100")
        self.assertIsNone(self.elf.containing(0x1100))

    def test_a_file_that_is_not_an_elf_is_refused(self):
        path = os.path.join(self.folder.name, "not.so")
        with open(path, "wb") as handle:
            handle.write(b"not an elf at all")
        with self.assertRaises(ValueError):
            sym.Elf(path)


class GuestNameTest(unittest.TestCase):
    def test_a_recompiled_body_names_its_guest_function(self):
        self.assertEqual(sym.guest_name("__imp__sub_836601A8"), "sub_836601A8")
        self.assertEqual(sym.guest_name("sub_836601A8"), "sub_836601A8")
        self.assertEqual(sym.guest_name("__imp__xstart"), "xstart")

    def test_anything_else_names_no_guest_function(self):
        self.assertIsNone(sym.guest_name("rex_something"))
        self.assertIsNone(sym.guest_name("__imp__RtlEnterCriticalSection"))


REPORT = """2026-12-02 00:00:00.000 I cpu t1 something happened
==== wc2010 crash report, rexglue 0.11.0.0-dev.unknown ====
exception: SIGSEGV (0xb) at 0x00007f0000001000 (libwc2010_fifadllzf.so+0x04a26045)
fault address: 0x0000000100000170 (read)
unhandled title read of 0x00000170, guest address 0x00000170, guest thread 00000018 \
RenderThread (F8000344), guest r1 0x7086F2F0, lr 0x00000000, last indirect target 0x00000000
registers:
    rip = 0x00007f0000001000   eflags = 0x00210286
stack code addresses (sp 0x00007f0000002000):
    [sp+0x018] 0x00007f0000003000 (libwc2010_fifadllzf.so+0x057fe6c5)
backtrace:
    [ 0] 0x00007f0000004000 (librexbase.so+0x0010f141)
    [ 1] 0x00007f0000005000 (libwc2010_fifadllzf.so+0x04a26045)
==== end of crash report ====
"""


class ParseReportTest(unittest.TestCase):
    def setUp(self):
        self.sections, self.guest = sym.parse_report(REPORT)

    def test_the_three_groups_of_frames_are_kept_apart(self):
        self.assertEqual([name for name, _ in self.sections],
                         ["exception", "stack", "backtrace"])

    def test_the_exception_frame(self):
        self.assertEqual(dict(exception=self.sections[0][1])["exception"],
                         [("libwc2010_fifadllzf.so", 0x04a26045)])

    def test_the_backtrace_keeps_every_module(self):
        self.assertEqual(self.sections[2][1],
                         [("librexbase.so", 0x0010f141),
                          ("libwc2010_fifadllzf.so", 0x04a26045)])

    def test_the_guest_state_is_reported(self):
        joined = " ".join(self.guest)
        self.assertIn("guest r1 0x7086F2F0", joined)
        self.assertIn("unhandled title read of 0x00000170", joined)
        self.assertIn("fault address", joined)

    def test_a_log_without_a_report_has_no_frames(self):
        sections, guest = sym.parse_report("nothing to see here\n")
        self.assertEqual(sections, [])
        self.assertEqual(guest, [])


class FingerprintTest(unittest.TestCase):
    """The report and the binary must be the same build, or the names mean nothing."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.run_dir = os.path.join(self.folder.name, "run")
        os.makedirs(self.run_dir)
        self.log = os.path.join(self.run_dir, "start.log")
        with open(self.log, "w", encoding="utf-8") as handle:
            handle.write("log\n")
        self.library = os.path.join(self.folder.name, "libwc2010_x.so")
        with open(self.library, "wb") as handle:
            handle.write(b"first build")

    def test_absent_without_a_record(self):
        state, detail = sym.check_fingerprint(self.log, self.library)
        self.assertEqual(state, "absent")
        self.assertIn("no fingerprint", detail)

    def test_ok_after_a_record(self):
        sym.record_fingerprints(self.run_dir, [self.library])
        state, _ = sym.check_fingerprint(self.log, self.library)
        self.assertEqual(state, "ok")

    def test_mismatch_after_a_rebuild(self):
        sym.record_fingerprints(self.run_dir, [self.library])
        with open(self.library, "wb") as handle:
            handle.write(b"second build, same name")
        state, detail = sym.check_fingerprint(self.log, self.library)
        self.assertEqual(state, "mismatch")
        self.assertIn("not the one of this run", detail)

    def test_the_record_lands_beside_the_log(self):
        written = sym.record_fingerprints(self.run_dir, [self.library])
        self.assertEqual([os.path.dirname(path) for path in written], [self.run_dir])
        self.assertTrue(os.path.basename(written[0]).endswith(".sha256"))


class DescribeTest(unittest.TestCase):
    """What the tool prints, which is what the next diagnosis will read."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = os.path.join(self.folder.name, "lib.so")
        with open(self.path, "wb") as handle:
            handle.write(build_elf(segments=[(0x0, 0x0, 0x1000), (0x1000, 0x2000, 0x3000)],
                                   symbols=[(0x2000, 0x40, "__imp__sub_82000000")]))
        self.elf = sym.Elf(self.path)

    def test_a_named_frame_shows_the_guest_function_and_the_extent(self):
        line = sym.describe(self.elf, 0x1010)
        self.assertIn("0x00002010", line)
        self.assertIn("__imp__sub_82000000 +0x10 / 0x40", line)
        self.assertIn("[sub_82000000]", line)

    def test_a_frame_inside_no_extent_says_so_instead_of_guessing(self):
        line = sym.describe(self.elf, 0x1100)
        self.assertIn("inside no symbol's extent", line)
        self.assertIn("folds and inlines", line)

    def test_a_frame_outside_every_segment_says_so(self):
        self.assertIn("in no loaded segment", sym.describe(self.elf, 0x9000))


if __name__ == "__main__":
    unittest.main(verbosity=2)
