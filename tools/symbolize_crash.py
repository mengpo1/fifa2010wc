#!/usr/bin/env python3
"""Name the guest functions of a ReXGlue crash report (D-025, milestone J3).

Why this exists. The crash report of the host writes host addresses as `<library>+0x<offset>`,
where the offset is the faulting address minus the base the loader mapped the library at. The
symbols of that library live at virtual addresses, and the virtual address of a segment is not
its offset in the file: on the module library of this project the executable segment sits
0x1000 further, so every offset of the report is 0x1000 short of the symbol it belongs to.
Reading the offsets as if they were virtual addresses names the wrong function, quietly. Two
rounds of diagnosis were lost that way.

What it does, in this order:
  1. requires the report and the binary to be the same build, by comparing the binary against
     the fingerprint a launcher recorded next to the log (`--record` writes it);
  2. maps each offset of the report to a virtual address through the program headers of the
     ELF, segment by segment, so the shift is derived and never assumed;
  3. names the symbol whose extent *contains* that address, and says so when no symbol's
     extent does -- the host compiler folds and inlines the recompiled bodies, so the nearest
     symbol before an address is not the body that ran;
  4. on request, disassembles the faulting instruction, which is what says which guest access
     faulted.

It reads only the ELF of the host build and the text of a run log: no game data, no generated
code. The addresses and function names it prints are metadata D-025 allows to share.

Only the Python standard library is used, except for the optional disassembly, which calls
objdump when asked. Run it with `python3 -I`.
"""

import argparse
import hashlib
import os
import re
import struct
import subprocess
import sys

FINGERPRINT_SUFFIX = ".sha256"

# The report writes `<name>+0x<offset>`; the name may hold dots and dashes.
FRAME_RE = re.compile(r"(?P<module>[\w.+-]+\.so(?:\.[\w.]+)?)\+0x(?P<offset>[0-9a-fA-F]+)")
EXCEPTION_RE = re.compile(r"^exception: (?P<signal>\S+).*?\((?P<frame>[^)]*)\)")
FAULT_RE = re.compile(r"^fault address: (?P<address>0x[0-9a-fA-F]+)(?: \((?P<access>\w+)\))?")
GUEST_RE = re.compile(r"(unhandled title \w+ of 0x[0-9a-fA-F]+|guest address 0x[0-9a-fA-F]+|"
                      r"guest thread [0-9A-Fa-f]+ [^,]*|guest r1 0x[0-9a-fA-F]+|"
                      r"lr 0x[0-9a-fA-F]+|last indirect target 0x[0-9a-fA-F]+)")


class Elf:
    """The program headers and the function symbols of an ELF64 little-endian file."""

    def __init__(self, path):
        self.path = path
        with open(path, "rb") as handle:
            self.data = handle.read()
        if self.data[:4] != b"\x7fELF":
            raise ValueError(f"{path}: not an ELF file")
        if self.data[4] != 2 or self.data[5] != 1:
            raise ValueError(f"{path}: only ELF64 little-endian is read")
        (self.phoff, self.shoff) = struct.unpack_from("<QQ", self.data, 0x20)
        (self.phentsize, self.phnum, self.shentsize, self.shnum) = struct.unpack_from(
            "<HHHH", self.data, 0x36)
        self.segments = self._segments()
        self.symbols = self._symbols()

    def _segments(self):
        """The PT_LOAD segments, as (offset, vaddr, filesz, flags)."""
        out = []
        for index in range(self.phnum):
            at = self.phoff + index * self.phentsize
            p_type, p_flags = struct.unpack_from("<II", self.data, at)
            p_offset, p_vaddr = struct.unpack_from("<QQ", self.data, at + 0x08)
            p_filesz = struct.unpack_from("<Q", self.data, at + 0x20)[0]
            if p_type == 1:  # PT_LOAD
                out.append((p_offset, p_vaddr, p_filesz, p_flags))
        return sorted(out)

    def _sections(self):
        out = []
        for index in range(self.shnum):
            at = self.shoff + index * self.shentsize
            sh_name, sh_type = struct.unpack_from("<II", self.data, at)
            sh_offset, sh_size = struct.unpack_from("<QQ", self.data, at + 0x18)
            sh_link = struct.unpack_from("<I", self.data, at + 0x28)[0]
            sh_entsize = struct.unpack_from("<Q", self.data, at + 0x38)[0]
            out.append({"name": sh_name, "type": sh_type, "offset": sh_offset, "size": sh_size,
                        "link": sh_link, "entsize": sh_entsize})
        return out

    def _symbols(self):
        """Function symbols with a size, as a sorted list of (value, size, name)."""
        sections = self._sections()
        out = []
        for section in sections:
            if section["type"] not in (2, 11) or not section["entsize"]:  # SYMTAB, DYNSYM
                continue
            strtab = sections[section["link"]] if section["link"] < len(sections) else None
            if not strtab:
                continue
            strings = self.data[strtab["offset"]:strtab["offset"] + strtab["size"]]
            count = section["size"] // section["entsize"]
            for index in range(count):
                at = section["offset"] + index * section["entsize"]
                st_name, st_info = struct.unpack_from("<IB", self.data, at)
                st_value, st_size = struct.unpack_from("<QQ", self.data, at + 0x08)
                if (st_info & 0xF) != 2 or not st_size:  # STT_FUNC with an extent
                    continue
                end = strings.find(b"\0", st_name)
                name = strings[st_name:end if end >= 0 else None].decode("utf-8", "replace")
                if name:
                    out.append((st_value, st_size, name))
        out.sort()
        return out

    def vaddr_of_report_offset(self, offset):
        """The virtual address an offset of the crash report means, or None.

        The report subtracts the base the loader mapped the file at, so its offsets are file
        offsets. A segment's virtual address is its file offset plus the gap the linker left,
        and that gap differs per segment: it is read here, never assumed."""
        for p_offset, p_vaddr, p_filesz, _flags in self.segments:
            if p_offset <= offset < p_offset + p_filesz:
                return offset + (p_vaddr - p_offset)
        return None

    def containing(self, vaddr):
        """(value, size, name) of the symbol whose extent holds vaddr, or None."""
        low, high = 0, len(self.symbols)
        while low < high:
            middle = (low + high) // 2
            if self.symbols[middle][0] <= vaddr:
                low = middle + 1
            else:
                high = middle
        for index in range(low - 1, max(low - 8, -1), -1):
            value, size, name = self.symbols[index]
            if value <= vaddr < value + size:
                return (value, size, name)
        return None

    def neighbours(self, vaddr):
        """The symbol before and the symbol after vaddr, for an address inside no extent."""
        before = after = None
        for value, size, name in self.symbols:
            if value <= vaddr:
                before = (value, size, name)
            else:
                after = (value, size, name)
                break
        return before, after


def guest_name(symbol_name):
    """The guest function a recompiled symbol stands for, or None."""
    match = re.fullmatch(r"(?:__imp__)?(sub_[0-9A-F]{8}|xstart)", symbol_name)
    return match.group(1) if match else None


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def fingerprint_path(log_path, library):
    """Where the fingerprint of `library` for the run of `log_path` is kept."""
    return os.path.join(os.path.dirname(os.path.abspath(log_path)),
                        os.path.basename(library) + FINGERPRINT_SUFFIX)


def record_fingerprints(run_dir, libraries):
    """Writes the fingerprint of each library next to the log of a run. Returns the paths."""
    written = []
    for library in libraries:
        path = os.path.join(run_dir, os.path.basename(library) + FINGERPRINT_SUFFIX)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(f"{sha256_of(library)}  {os.path.basename(library)}\n")
        written.append(path)
    return written


def check_fingerprint(log_path, library):
    """('ok'|'absent'|'mismatch', detail) for the binary against the run that wrote the log."""
    path = fingerprint_path(log_path, library)
    if not os.path.exists(path):
        return "absent", (f"no fingerprint beside the log ({os.path.basename(path)}): the "
                          "binary may have been rebuilt since the report was written")
    try:
        with open(path, encoding="utf-8") as handle:
            recorded = handle.read().split()[0]
    except (OSError, IndexError):
        return "absent", f"the fingerprint beside the log cannot be read ({path})"
    actual = sha256_of(library)
    if recorded != actual:
        return "mismatch", (f"the binary is not the one of this run: recorded "
                            f"{recorded[:16]}..., current {actual[:16]}...")
    return "ok", f"the binary matches the run ({actual[:16]}...)"


def parse_report(text):
    """The frames of a crash report, in the order they appear.

    Returns (sections, guest), where `sections` is a list of (title, [(module, offset)]) and
    `guest` the lines of the report that describe the fault and the guest thread."""
    sections, guest = [], []
    title = None
    frames = []
    for line in text.splitlines():
        stripped = line.strip()
        if "crash report" in stripped:
            title, frames = "exception", []
            sections.append((title, frames))
        if EXCEPTION_RE.match(stripped) or FAULT_RE.match(stripped) or GUEST_RE.search(stripped):
            if "unhandled title" in stripped or "fault address" in stripped or \
                    "exception:" in stripped or "guest r1" in stripped:
                guest.append(stripped)
        if stripped.startswith("stack code addresses"):
            title, frames = "stack", []
            sections.append((title, frames))
            continue
        if stripped.startswith("backtrace:"):
            title, frames = "backtrace", []
            sections.append((title, frames))
            continue
        for match in FRAME_RE.finditer(stripped):
            if title is None:
                title, frames = "exception", []
                sections.append((title, frames))
            frames.append((match.group("module"), int(match.group("offset"), 16)))
    return [(name, items) for name, items in sections if items], guest


def describe(elf, offset, disasm=None):
    """One line about an offset of the report, named through the ELF."""
    vaddr = elf.vaddr_of_report_offset(offset)
    if vaddr is None:
        return f"{offset:#010x}: in no loaded segment of the file"
    held = elf.containing(vaddr)
    if held:
        value, size, name = held
        guest = guest_name(name)
        label = f"{name} +{vaddr - value:#x} / {size:#x}"
        if guest:
            label += f"  [{guest}]"
        line = f"{offset:#010x} -> {vaddr:#010x}: {label}"
    else:
        before, after = elf.neighbours(vaddr)
        parts = []
        if before:
            parts.append(f"after {before[2]} (+{vaddr - before[0]:#x}, extent {before[1]:#x})")
        if after:
            parts.append(f"before {after[2]}")
        line = (f"{offset:#010x} -> {vaddr:#010x}: inside no symbol's extent, "
                + ", ".join(parts)
                + " -- the host compiler folds and inlines these bodies, so no name is sound "
                  "here")
    if disasm:
        line += "\n" + disasm
    return line


def disassemble(library, vaddr, before=0x30, after=0x10, objdump="objdump"):
    """The instructions around a virtual address, or a note why there are none."""
    try:
        out = subprocess.run(
            [objdump, "-d", f"--start-address={vaddr - before:#x}",
             f"--stop-address={vaddr + after:#x}", library],
            capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.SubprocessError) as exc:
        return f"    (no disassembly: {exc})"
    lines = [line for line in out.stdout.splitlines() if re.match(r"^\s+[0-9a-f]+:", line)]
    marked = []
    for line in lines:
        at = int(line.split(":")[0].strip(), 16)
        marked.append(("  >>" if at == vaddr else "    ") + line.strip())
    return "\n".join(marked) or "    (no disassembly at that address)"


def main(argv):
    parser = argparse.ArgumentParser(
        description="Name the guest functions of a ReXGlue crash report.")
    parser.add_argument("--private", default=os.environ.get("WC2010_PRIVATE_DIR"),
                        help="the private folder (default: $WC2010_PRIVATE_DIR)")
    parser.add_argument("--build", help="the host build folder (default: <private>/host/build)")
    parser.add_argument("--log", help="the run log holding the crash report")
    parser.add_argument("--offset", action="append", default=[],
                        help="an offset of the report to name, instead of a log (repeatable)")
    parser.add_argument("--library", help="the library the offsets belong to")
    parser.add_argument("--record", metavar="RUN_DIR",
                        help="write the fingerprint of the libraries beside the log of a run, "
                             "before it runs")
    parser.add_argument("--disasm", action="store_true",
                        help="disassemble the faulting instruction (calls objdump)")
    parser.add_argument("--objdump", default="objdump", help="objdump command")
    parser.add_argument("--allow-any-binary", action="store_true",
                        help="name the frames even when the binary is not the one of the run; "
                             "the names are then not trustworthy")
    args = parser.parse_args(argv)

    if not args.private:
        print("no private folder: pass --private or set WC2010_PRIVATE_DIR", file=sys.stderr)
        return 2
    build = args.build or os.path.join(args.private, "host", "build")
    libraries = []
    if args.library:
        libraries = [args.library]
    else:
        for name in sorted(os.listdir(build)) if os.path.isdir(build) else []:
            if name.endswith(".so") and name.startswith("libwc2010"):
                libraries.append(os.path.join(build, name))

    if args.record:
        if not libraries:
            print(f"no libwc2010*.so in {build}", file=sys.stderr)
            return 2
        for path in record_fingerprints(args.record, libraries):
            print(f"fingerprint written: {os.path.basename(path)}")
        return 0

    if not args.log and not args.offset:
        print("pass --log <run log> or --offset <hex>", file=sys.stderr)
        return 2

    if args.offset:
        if not args.library and len(libraries) != 1:
            print("pass --library with --offset", file=sys.stderr)
            return 2
        elf = Elf(args.library or libraries[0])
        for spec in args.offset:
            offset = int(spec, 16)
            vaddr = elf.vaddr_of_report_offset(offset)
            print(describe(elf, offset,
                           disassemble(elf.path, vaddr, objdump=args.objdump)
                           if args.disasm and vaddr else None))
        return 0

    with open(args.log, encoding="utf-8", errors="replace") as handle:
        text = handle.read()
    sections, guest = parse_report(text)
    if not sections:
        print(f"no crash report in {args.log}")
        return 0

    for line in guest:
        print(line)
    print()

    loaded, refused = {}, {}
    for _title, frames in sections:
        for module, _offset in frames:
            if module in loaded or module in refused:
                continue
            path = os.path.join(build, module)
            if not os.path.exists(path):
                refused[module] = f"not in {build}"
                continue
            state, detail = check_fingerprint(args.log, path)
            print(f"{module}: {detail}")
            if state != "ok" and not args.allow_any_binary:
                refused[module] = detail
                continue
            loaded[module] = Elf(path)
    print()

    exit_code = 0
    for title, frames in sections:
        print(f"--- {title} ---")
        for index, (module, offset) in enumerate(frames):
            if module in refused:
                print(f"{offset:#010x}: {module} not named ({refused[module]}); pass "
                      "--allow-any-binary to name it anyway")
                exit_code = 1
                continue
            elf = loaded[module]
            want_disasm = args.disasm and title == "exception" and index == 0
            vaddr = elf.vaddr_of_report_offset(offset)
            print(describe(elf, offset,
                           disassemble(elf.path, vaddr, objdump=args.objdump)
                           if want_disasm and vaddr else None))
        print()
    return exit_code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
