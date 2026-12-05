#!/usr/bin/env python3
"""Classify the function starts of a module's configuration (D-025, J3-16).

Why. A pointer of the game's data can name a "function" at an address that is not one. Our
configuration carries thousands of such seeds, inherited and harvested, and some of them cut a
real function into pieces: the pieces then no longer share the stack frame the real prologue
allocated, and a branch from one piece into another leaves the function -- which the builder
writes as a return, without the epilogue. One such cut killed the title (report §11.7).

The cure is to declare the pieces chunks of their parent, and that must not be applied blindly:
an address something really calls must stay a function of its own. This classifies each start
so the decision rests on evidence.

Families, in the order they are decided:
  data island      the generated code holds no body for it, or codegen made it a stub
  real function    its body begins with a prologue: mflr, a frame, or the save millicode
  shared epilogue  its body only restores and returns
  multiple entry   no prologue, but something calls it: a direct bl, or a word of the data
                   that is also the target of an indirect call site
  internal block   no prologue, nothing calls it, a branch of the module reaches it or the
                   body before it runs into it, and a chain of bodies that each cover their
                   whole extent leads back to a start that has a prologue
  undetermined     anything else, which is reported and left alone

Contiguity is proved, not assumed: a body covers its extent when the number of instructions it
holds times four equals the distance to the next start. A chain of such bodies is what makes an
owner demonstrable; where the chain breaks, the start is reported undetermined rather than
attached to a guess.

What it reads: the generated code of the private folder (the instruction comments only), the
registration table codegen writes, and the optional harvest of code pointers that
tools/symbolize_crash.py's sibling probe produced. It writes nothing. The addresses and family
names it prints are metadata D-025 allows to share; no body of generated code leaves it.

Only the Python standard library is used. Run it with `python3 -I`.
"""

import argparse
import bisect
import glob
import os
import re
import sys

FAMILIES = ("data island", "real function", "shared epilogue", "multiple entry",
            "internal block", "undetermined")

DEFINE = re.compile(r"^DEFINE_REX_FUNC\((\w+)\)")
COMMENT = re.compile(r"^\t// (.+)$")
REGISTERED = re.compile(r"\{ 0x([0-9A-F]{8}), (sub_[0-9A-F]{8}|xstart|__[a-z0-9_]+) \}")
CALL = re.compile(r"^\t// bl 0x([0-9a-f]+)$")
# The generator writes a tail call only for a jump -- a branch out of a body, or a body that
# runs into the next one. A call keeps its own form, so these targets are jumps, not calls.
TAIL = re.compile(r"^\tREX_MUSTTAIL return (?:sub_([0-9A-F]{8})|\w+)\(ctx, base\);$")
BRANCH = re.compile(r"^\t// (?:b|ba|bc|bca|bne|beq|blt|bgt|ble|bge|bdnz|bdz|bdnzf|bdzf|bdnzt|"
                    r"bdzt)[a-z+-]* (?:cr\d,)?0x([0-9a-f]+)$")

PROLOGUE = (re.compile(r"^mflr r12$"), re.compile(r"^stwu r1,-\d+\(r1\)$"),
            re.compile(r"^bl 0x828334[0-9a-f]{2}$"))
RESTORE = re.compile(r"^(?:ld|lwz) r\d+,-?\d+\(r1\)$|^bl 0x8283351[0-9a-f]$|^b 0x8283351[0-9a-f]$")
RELEASE = re.compile(r"^addi r1,r1,\d+$")


def read_module(folder):
    """(bodies, head, calls, branches, last, tails): the instruction comments of each body, its
    first ten and its last, the direct call targets, the branch targets, and the targets the
    generator entered by a tail call -- which it writes for a jump, never for a call."""
    bodies, head, calls, branches, last, tails = {}, {}, set(), set(), {}, set()
    for path in sorted(glob.glob(os.path.join(folder, "wc2010_recomp.*.cpp"))):
        current = None
        with open(path, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                found = DEFINE.match(line)
                if found:
                    current = found.group(1)
                    bodies[current] = 0
                    head[current] = []
                    last[current] = ""
                    continue
                if current is None:
                    continue
                text = COMMENT.match(line)
                if text:
                    bodies[current] += 1
                    last[current] = text.group(1)
                    if len(head[current]) < 10:
                        head[current].append(text.group(1))
                call = CALL.match(line)
                if call:
                    calls.add(int(call.group(1), 16))
                    continue
                branch = BRANCH.match(line)
                if branch:
                    branches.add(int(branch.group(1), 16))
                    continue
                tail = TAIL.match(line)
                if tail and tail.group(1):
                    tails.add(int(tail.group(1), 16))
    return bodies, head, calls, branches, last, tails


def read_registered(folder):
    path = os.path.join(folder, "wc2010_init.cpp")
    with open(path, encoding="utf-8", errors="replace") as handle:
        text = handle.read()
    return {int(address, 16): name for address, name in REGISTERED.findall(text)}


def read_pointers(path):
    """{value: [addresses that hold it]} from the harvest of code pointers, or {}."""
    out = {}
    if not path or not os.path.exists(path):
        return out
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            parts = line.split()
            if len(parts) == 2:
                try:
                    out.setdefault(int(parts[1], 16), []).append(int(parts[0], 16))
                except ValueError:
                    pass
    return out


def has_prologue(head):
    return any(any(pattern.match(one) for pattern in PROLOGUE) for one in head[:4])


def only_restores(head):
    if not head:
        return False
    return all(RESTORE.match(one) or RELEASE.match(one) or one == "blr" for one in head)


TERMINATOR = re.compile(r"^(?:blr|blrl|b|ba|bctr)(?: |$)")


def covers_extent(name, address, starts, bodies, index):
    """True when the body holds at least as many instructions as its extent has words.

    A body whose blocks do not reach the next start leaves a gap, and a gap breaks any claim
    that the flow of one body runs into the next: contiguity is measured here, never assumed.
    A body that holds *more* than its extent is contiguous too, and then some: its blocks reach
    past the next start, so that start is already inside it. Requiring equality missed exactly
    that case on the module, where one body of 102 instructions over an extent of 70 words
    ran into the piece that held the silent return (report §11.12)."""
    if index + 1 >= len(starts):
        return False
    extent = starts[index + 1] - address
    return extent > 0 and bodies.get(name, 0) * 4 >= extent


def owner_of(address, index, starts, registered, bodies, prologues):
    """The start with a prologue a contiguous chain of bodies leads back to, or None.

    Walks back one start at a time and stops as soon as a body does not cover its extent: the
    chain is then broken and nothing can be demonstrated about an owner."""
    at = index
    while at:
        at -= 1
        candidate = starts[at]
        if candidate in prologues:
            return candidate
        if not covers_extent(registered.get(candidate, ""), candidate, starts, bodies, at):
            return None
    return None


def classify(address, name, bodies, head, calls, branches, pointers, starts,
             prologues, last, registered, tails=frozenset()):
    """The family of one start, and the reason in one phrase."""
    if name not in bodies or bodies[name] == 0:
        return "data island", "no body in the generated code"
    lines = head[name]
    if has_prologue(lines):
        return "real function", "its body begins with a prologue"
    if only_restores(lines):
        return "shared epilogue", "its body only restores and returns"
    if address in calls:
        return "multiple entry", "a direct call names it"
    if address in pointers:
        return "multiple entry", f"{len(pointers[address])} word(s) of the data hold it"
    index = bisect.bisect_left(starts, address)
    reached_by_tail = address in tails
    reached_by_branch = address in branches
    reached_by_fall = False
    if index:
        previous_start = starts[index - 1]
        previous = registered.get(previous_start, "")
        tail = last.get(previous, "")
        reached_by_fall = (bool(tail) and not TERMINATOR.match(tail)
                           and covers_extent(previous, previous_start, starts, bodies,
                                             index - 1))
    if reached_by_tail or reached_by_branch or reached_by_fall:
        how = ("a body enters it by a jump" if reached_by_tail
               else "a branch reaches it" if reached_by_branch
               else "the body before it covers its extent and runs into it")
        owner = owner_of(address, index, starts, registered, bodies, prologues)
        if owner is not None:
            return "internal block", f"{how}, under sub_{owner:08X} by a contiguous chain"
        return "undetermined", f"{how}, but no contiguous chain leads to a prologue"
    return "undetermined", "no prologue, nothing calls it, nothing branches to it and the body "\
                           "before it does not run into it"


def main(argv):
    parser = argparse.ArgumentParser(description="Classify the function starts of a module.")
    parser.add_argument("--private", default=os.environ.get("WC2010_PRIVATE_DIR"),
                        help="the private folder (default: $WC2010_PRIVATE_DIR)")
    parser.add_argument("--module", default="fifadllzf", help="the generated module folder")
    parser.add_argument("--pointers", help="the harvest of code pointers, '<at> <value>' a line")
    parser.add_argument("--from", dest="low", help="only starts at or above this address")
    parser.add_argument("--to", dest="high", help="only starts below this address")
    parser.add_argument("--family", action="append", default=[],
                        help="only these families (repeatable)")
    parser.add_argument("--list", action="store_true", help="one line per start, not a summary")
    args = parser.parse_args(argv)

    if not args.private:
        print("no private folder: pass --private or set WC2010_PRIVATE_DIR", file=sys.stderr)
        return 2
    folder = os.path.join(args.private, "generated", args.module)
    if not os.path.isdir(folder):
        print(f"no generated module at {folder}", file=sys.stderr)
        return 2

    bodies, head, calls, branches, last, tails = read_module(folder)
    registered = read_registered(folder)
    pointers = read_pointers(args.pointers)
    starts = sorted(registered)
    prologues = {address for address in starts
                 if registered[address] in head and has_prologue(head[registered[address]])}

    low = int(args.low, 16) if args.low else 0
    high = int(args.high, 16) if args.high else 0xFFFFFFFF
    counts = {family: 0 for family in FAMILIES}
    rows = []
    for address in starts:
        if not low <= address < high:
            continue
        name = registered[address]
        if name.startswith("__"):
            continue
        family, reason = classify(address, name, bodies, head, calls, branches,
                                  pointers, starts, prologues, last, registered, tails)
        counts[family] += 1
        if not args.family or family in args.family:
            rows.append((address, name, family, reason))

    if args.list:
        for address, name, family, reason in rows:
            print(f"{address:#010x} {name:16s} {family:16s} {reason}")
    print("starts classified: " + ", ".join(f"{family} {counts[family]}" for family in FAMILIES
                                            if counts[family]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
