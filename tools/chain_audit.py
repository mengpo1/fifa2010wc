#!/usr/bin/env python3
"""Audits non-volatile register preservation and stack balance, by chain (D-033, C1 to C5).

Why by chain. A pointer of the game's data can name a "function" in the middle of another, and
the generator then writes the pieces as separate bodies. Judging one body alone is meaningless:
the piece that allocates a frame is usually not the piece that releases it, and the piece that
saves r28-r31 is usually not the piece that restores them. A first-cut detector that looked at
single bodies raised about fifteen thousand candidates on this module, almost all of them
structural noise (docs/J4_STATIC_CHECK_FEASIBILITY.md, §3). The unit of analysis here is the
**chain**: a head body and the pieces that continue it.

What a continuation is, and what it is not. A tail call is not automatically a continuation of
the original function -- that assumption is exactly what makes a detector lie. Four kinds are
kept apart:

  demonstrated continuation  the target begins where this body's extent ends, has no prologue of
                             its own, and nothing else reaches it: no direct call, no code pointer
  genuine tail call          the target has its own prologue, or something else calls it, so it is
                             a function in its own right and the chain stops there
  ambiguous attachment       contiguous but also called elsewhere, or no prologue but not
                             contiguous: the evidence does not decide
  undetermined exit          an exit this model cannot follow: bctr, a computed branch, a call
                             through a register, longjmp

Results are classified, never merged:

  1 raw candidate            a chain that looks wrong before the evidence is weighed
  2 demonstrated violation   wrong *within this model*, with every exit followed and no
                             undetermined path in the chain
  3 demonstrated false       looks wrong body by body, and the chain demonstrably makes it right
    positive
  4 undetermined             the chain holds an ambiguous attachment or an exit this model cannot
                             follow, so no verdict is given
  5 not analysable           no body at all, or a body whose instructions cannot be read

It reads the generated code of the private folder and writes nothing. Addresses, family names and
counts are metadata D-025 allows to share; no body of generated code leaves it. Results about the
real title stay in the private folder.

Only the Python standard library is used. Run it with `python3 -I`.
"""

import argparse
import bisect
import glob
import json
import os
import re
import sys

DEFINE = re.compile(r"^DEFINE_REX_FUNC\((\w+)\)")
COMMENT = re.compile(r"^\t// (.+?)\s*$")
TAIL = re.compile(r"^\tREX_MUSTTAIL return (\w+)\(ctx, base\);$")
CALL_EMITTED = re.compile(r"^\t(?:\w+ = )?(sub_[0-9A-F]{8})\(ctx, base\);$")
REGISTERED = re.compile(r"\{ 0x([0-9A-F]{8}), (\w+) \}")
MILLICODE = re.compile(r"^__(save|rest)(gprlr|fpr|vmx)_(\d+)$")

BL = re.compile(r"^bl 0x([0-9a-f]+)$")
BRANCH = re.compile(r"^(?:b|ba|bc|bca|bne|beq|blt|bgt|ble|bge|bdnz|bdz|bdnzf|bdzf|bdnzt|bdzt)"
                    r"[a-z+-]* (?:cr\d,)?0x([0-9a-f]+)$")
INDIRECT = re.compile(r"^(?:bctr|bctrl|blrl|bcctr|bcctrl)\b")
TERMINATOR = re.compile(r"^(?:blr|blrl|b|ba|bctr)(?: |$)")
ALLOC = re.compile(r"^stwu r1,-(\d+)\(r1\)$")
RELEASE_ADD = re.compile(r"^addi r1,r1,(\d+)$")
RELEASE_OTHER = re.compile(r"^(?:mr r1,r\d+|lwz r1,0\(r1\)|ld r1,0\(r1\))$")
NONVOLATILE = r"(r1[4-9]|r2\d|r3[01])"
SAVE_STD = re.compile(rf"^(?:std|stw) {NONVOLATILE},(-?\d+)\(r1\)$")
REST_LD = re.compile(rf"^(?:ld|lwz) {NONVOLATILE},(-?\d+)\(r1\)$")
WRITE = re.compile(rf"^(?:addi?|addis|addic|subf|subfic|mr|li|lis|lwz|lwzu|lwzx|lbz|lhz|lha|ld|"
                   rf"ldx|or|ori|oris|and|andi|xor|xori|nor|rlwinm|rlwimi|rldicl|rldicr|slw|srw|"
                   rf"sraw|srawi|sld|srd|mulli|mullw|mulhw|divw|divwu|neg|not|extsb|extsh|extsw|"
                   rf"cntlzw|mfspr|mflr|mfcr|cmpl?wi?)\.?\s+{NONVOLATILE}\b")
PROLOGUE = (re.compile(r"^mflr r12$"), re.compile(r"^stwu r1,-\d+\(r1\)$"))

# "raw candidate" is the superset: every chain that a body-by-body detector would flag. The four
# others are its disjoint breakdown, which is the whole point of judging by chain.
BUCKETS = ("demonstrated violation", "demonstrated false positive", "undetermined",
           "not analysable")
CATEGORIES = BUCKETS


def read_registered(folder):
    """{address: name} from the table codegen writes."""
    path = os.path.join(folder, "wc2010_init.cpp")
    with open(path, encoding="utf-8", errors="replace") as handle:
        text = handle.read()
    return {int(address, 16): name for address, name in REGISTERED.findall(text)}


def millicode_map(registered):
    """{address: (kind, first register)} for the save and restore helpers, by their own names."""
    out = {}
    for address, name in registered.items():
        found = MILLICODE.match(name)
        if found:
            out[address] = (found.group(1), found.group(2), int(found.group(3)))
    return out


class Body:
    """One generated body, reduced to what the two properties need."""

    def __init__(self, name):
        self.name = name
        self.instructions = []
        self.tails = []        # targets of REX_MUSTTAIL
        self.emitted_calls = []  # targets the builder wrote as a call
        self.returns = 0

    @property
    def count(self):
        return len(self.instructions)


def read_module(folder):
    """{name: Body} for every body of the module."""
    bodies = {}
    for path in sorted(glob.glob(os.path.join(folder, "wc2010_recomp.*.cpp"))):
        current = None
        with open(path, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                found = DEFINE.match(line)
                if found:
                    current = Body(found.group(1))
                    bodies[current.name] = current
                    continue
                if current is None:
                    continue
                text = COMMENT.match(line)
                if text:
                    current.instructions.append(text.group(1))
                    continue
                tail = TAIL.match(line)
                if tail:
                    current.tails.append(tail.group(1))
                    continue
                call = CALL_EMITTED.match(line)
                if call:
                    current.emitted_calls.append(call.group(1))
                    continue
                if line.strip() == "return;":
                    current.returns += 1
    return bodies


def has_prologue(body):
    return any(any(p.match(one) for p in PROLOGUE) for one in body.instructions[:4])


def covers_extent(body, address, starts, index):
    """True when the body holds at least as many instructions as its extent has words."""
    if index + 1 >= len(starts):
        return False
    extent = starts[index + 1] - address
    return extent > 0 and body.count * 4 >= extent


def frame_of(body):
    """(allocated, released, explicit release sizes) for one body."""
    allocated = [int(m.group(1)) for one in body.instructions for m in [ALLOC.match(one)] if m]
    released = [int(m.group(1)) for one in body.instructions for m in [RELEASE_ADD.match(one)] if m]
    other = any(RELEASE_OTHER.match(one) for one in body.instructions)
    return allocated, released, other


def registers_of(body, millicode):
    """(written, saved, restored) sets of non-volatile registers for one body."""
    written, saved, restored = set(), set(), set()
    for one in body.instructions:
        found = WRITE.match(one)
        if found:
            written.add(found.group(1))
        found = SAVE_STD.match(one)
        if found:
            saved.add(found.group(1))
        found = REST_LD.match(one)
        if found:
            restored.add(found.group(1))
        call = BL.match(one) or BRANCH.match(one)
        if call:
            target = int(call.group(1), 16)
            helper = millicode.get(target)
            if helper:
                kind, family, first = helper
                if family == "gprlr":
                    bag = saved if kind == "save" else restored
                    for number in range(first, 32):
                        bag.add(f"r{number}")
    return written, saved, restored


def exits_of(body):
    """('return', 'tail', 'indirect', 'fall') for how a body can leave."""
    kinds = set()
    if body.returns:
        kinds.add("return")
    if body.tails:
        kinds.add("tail")
    if any(INDIRECT.match(one) for one in body.instructions):
        kinds.add("indirect")
    if body.instructions and not TERMINATOR.match(body.instructions[-1]):
        kinds.add("fall")
    return kinds


def build_chains(folder, bodies, registered):
    """Chains, and the evidence each link rests on.

    Returns (chains, links) where a chain is a list of names and links maps a name to the kind of
    continuation that follows it: demonstrated, tail call, ambiguous or none.
    """
    starts = sorted(registered)
    millicode = millicode_map(registered)
    address_of = {name: address for address, name in registered.items()}
    called = set()
    branched = set()
    for body in bodies.values():
        for one in body.instructions:
            found = BL.match(one)
            if found:
                called.add(int(found.group(1), 16))
                continue
            found = BRANCH.match(one)
            if found:
                branched.add(int(found.group(1), 16))
        for target in body.emitted_calls:
            if target in address_of:
                called.add(address_of[target])
    links = {}
    for address in starts:
        name = registered[address]
        body = bodies.get(name)
        if body is None or not body.instructions:
            continue
        index = bisect.bisect_left(starts, address)
        following = starts[index + 1] if index + 1 < len(starts) else None
        # Where does this body go when it leaves by a jump or by running off its end?
        target_name = None
        if body.tails:
            target_name = body.tails[-1]
        elif "fall" in exits_of(body) and covers_extent(body, address, starts, index) and following:
            target_name = registered.get(following)
        if target_name is None or target_name not in bodies:
            links[name] = ("none", None)
            continue
        target_address = address_of.get(target_name)
        if target_address is None:
            links[name] = ("none", None)
            continue
        target = bodies[target_name]
        contiguous = following is not None and target_address == following and \
            covers_extent(body, address, starts, index)
        own_prologue = has_prologue(target)
        reached_otherwise = target_address in called
        if contiguous and not own_prologue and not reached_otherwise:
            links[name] = ("demonstrated", target_name)
        elif own_prologue or reached_otherwise:
            links[name] = ("tail call", target_name)
        else:
            links[name] = ("ambiguous", target_name)
    # Heads: bodies nothing continues into.
    continued = {t for kind, t in links.values() if kind in ("demonstrated", "ambiguous") and t}
    chains = []
    cycles = set()
    for address in starts:
        name = registered[address]
        if name not in bodies or not bodies[name].instructions or name in continued:
            continue
        chain = [name]
        seen = {name}
        cycle = False
        while True:
            kind, target = links.get(chain[-1], ("none", None))
            if kind not in ("demonstrated", "ambiguous") or target is None:
                break
            if target in seen:
                cycle = True
                break
            chain.append(target)
            seen.add(target)
        chains.append(chain)
        if cycle:
            cycles.add(name)
    # A closed cycle has no head at all -- every one of its bodies is continued into -- so the
    # walk above never starts on it. Those bodies would otherwise be silently absent from the
    # pass, which is the one thing a coverage number must not allow.
    covered = {name for chain in chains for name in chain}
    for address in starts:
        name = registered[address]
        if name not in bodies or not bodies[name].instructions or name in covered:
            continue
        chain = [name]
        covered.add(name)
        while True:
            kind, target = links.get(chain[-1], ("none", None))
            if kind not in ("demonstrated", "ambiguous") or target is None or target in chain:
                break
            chain.append(target)
            covered.add(target)
        chains.append(chain)
        cycles.add(name)
    return chains, links, millicode, cycles


def suspicion_of(body, millicode):
    """What a body-by-body detector would see: (unrestored registers, frame left open)."""
    written, saved, restored = registers_of(body, millicode)
    unkept = sorted((written & saved) - restored)
    if not unkept and has_prologue(body):
        unkept = sorted(w for w in written if w not in saved and w not in restored)
    allocated, released, other = frame_of(body)
    return unkept, bool(allocated) and not released and not other


def judge(chain, links, bodies, millicode, cyclic=False):
    """(raw candidate?, bucket, evidence) for one chain.

    A chain is a *raw candidate* when any one of its bodies looks wrong on its own -- which is
    what the naive detector reported fifteen thousand times. The bucket then says what the chain
    demonstrates about it, and only a chain whose every exit this model can follow is ever called
    a violation.
    """
    written, saved, restored = set(), set(), set()
    allocated, released, other_release = [], [], False
    kinds = set()
    ambiguous = False
    body_level = False
    for name in chain:
        body = bodies[name]
        w, s, r = registers_of(body, millicode)
        written |= w
        saved |= s
        restored |= r
        a, rel, other = frame_of(body)
        allocated += a
        released += rel
        other_release = other_release or other
        kinds |= exits_of(body)
        if links.get(name, ("none", None))[0] == "ambiguous":
            ambiguous = True
        unkept_here, open_here = suspicion_of(body, millicode)
        body_level = body_level or bool(unkept_here) or open_here
    head = bodies[chain[0]]
    unkept = sorted((written & saved) - restored)
    if not unkept and has_prologue(head):
        unkept = sorted(w for w in written if w not in saved and w not in restored)
    frame_open = bool(allocated) and not released and not other_release
    evidence = {
        "chain": chain,
        "bodies": len(chain),
        "instructions": sum(bodies[n].count for n in chain),
        "written": sorted(written),
        "saved": sorted(saved),
        "restored": sorted(restored),
        "allocated": allocated,
        "released": released,
        "other_release": other_release,
        "exits": sorted(kinds),
        "ambiguous_link": ambiguous,
        "cyclic": cyclic,
        "unrestored": unkept,
        "frame_open": frame_open,
        "raw_candidate": body_level,
    }
    if not head.instructions:
        return body_level, "not analysable", evidence
    if cyclic or ambiguous or "indirect" in kinds:
        evidence["why_undetermined"] = ("a cycle in the chain" if cyclic else
                                        "an ambiguous attachment" if ambiguous else
                                        "an exit this model cannot follow")
        return body_level, "undetermined", evidence
    if unkept or frame_open:
        return True, "demonstrated violation", evidence
    return body_level, "demonstrated false positive", evidence


def classify(folder, executed=frozenset()):
    """({bucket: [evidence]}, coverage). Clean chains are counted, never listed."""
    registered = read_registered(folder)
    bodies = read_module(folder)
    starts = sorted(registered)
    chains, links, millicode, cycles = build_chains(folder, bodies, registered)
    out = {name: [] for name in BUCKETS}
    address_of = {name: address for address, name in registered.items()}
    clean = 0
    raw = 0
    for chain in chains:
        if chain[0].startswith("__"):
            continue
        candidate, bucket, evidence = judge(chain, links, bodies, millicode,
                                            cyclic=chain[0] in cycles)
        evidence["head"] = chain[0]
        evidence["executed"] = any(address_of.get(n) in executed for n in chain)
        if not candidate and bucket == "demonstrated false positive":
            clean += 1
            continue
        raw += 1
        out[bucket].append(evidence)
    missing = [registered[a] for a in starts
               if registered[a] not in bodies or not bodies[registered[a]].instructions]
    missing = [name for name in missing if not name.startswith("__")]
    out["not analysable"].extend({"head": name, "chain": [name], "reason": "no body",
                                  "raw_candidate": False, "executed": False}
                                 for name in missing)
    coverage = {
        "registered starts": len(starts),
        "bodies": len(bodies),
        "chains": len(chains),
        "chains clean": clean,
        "raw candidates": raw,
        "links demonstrated": sum(1 for k, _ in links.values() if k == "demonstrated"),
        "links tail call": sum(1 for k, _ in links.values() if k == "tail call"),
        "links ambiguous": sum(1 for k, _ in links.values() if k == "ambiguous"),
        "links none": sum(1 for k, _ in links.values() if k == "none"),
        "cyclic chains": len(cycles),
    }
    return out, coverage


def read_executed(paths):
    """Guest addresses named by dynamic evidence: crash reports, probe logs, anything."""
    out = set()
    for path in paths or []:
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                for found in re.finditer(r"\b(?:0x)?(8[0-9A-Fa-f]{7})\b", line):
                    out.add(int(found.group(1), 16))
    return out


def summarise(classified, coverage):
    lines = ["coverage: " + ", ".join(f"{k} {v}" for k, v in coverage.items())]
    lines.append(f"raw candidates: {coverage['raw candidates']}, broken down as:")
    for name in BUCKETS:
        rows = classified[name]
        executed = sum(1 for r in rows if r.get("executed"))
        lines.append(f"{name}: {len(rows)}" + (f", on an executed path {executed}" if executed
                                               else ""))
    return lines


def snapshot(classified, coverage):
    """What the differential mode compares: one line per chain head, plus the coverage."""
    heads = {}
    for name in BUCKETS:
        for row in classified[name]:
            heads[row["head"]] = {"category": name, "bodies": len(row.get("chain", [])),
                                  "unrestored": row.get("unrestored", []),
                                  "frame_open": row.get("frame_open", False)}
    return {"coverage": coverage, "heads": heads}


def compare(before, after):
    """Pre-existing, new, gone, reclassified, and how the coverage moved."""
    old, new = before.get("heads", {}), after.get("heads", {})
    interesting = {"demonstrated violation", "undetermined"}
    was = {h for h, v in old.items() if v["category"] in interesting}
    now = {h for h, v in new.items() if v["category"] in interesting}
    lines = [
        f"pre-existing: {len(was & now)}",
        f"new: {len(now - was)}" + ("" if not (now - was) else ": " + ", ".join(sorted(now - was)[:12])),
        f"gone: {len(was - now)}" + ("" if not (was - now) else ": " + ", ".join(sorted(was - now)[:12])),
    ]
    moved = [h for h in old.keys() & new.keys() if old[h]["category"] != new[h]["category"]]
    lines.append(f"reclassified: {len(moved)}" +
                 ("" if not moved else ": " + ", ".join(f"{h} {old[h]['category']} -> "
                                                        f"{new[h]['category']}" for h in sorted(moved)[:12])))
    for key in sorted(set(before.get("coverage", {})) | set(after.get("coverage", {}))):
        one = before.get("coverage", {}).get(key)
        other = after.get("coverage", {}).get(key)
        if one != other:
            lines.append(f"coverage {key}: {one} -> {other}")
    return lines


def main(argv):
    parser = argparse.ArgumentParser(description="Audit register preservation and stack balance "
                                                 "by chain.")
    parser.add_argument("--private", default=os.environ.get("WC2010_PRIVATE_DIR"))
    parser.add_argument("--module", default="fifadllzf")
    parser.add_argument("--executed", action="append",
                        help="a log or crash report whose guest addresses mark executed paths")
    parser.add_argument("--category", action="append", default=[],
                        help="list the chains of these categories (repeatable)")
    parser.add_argument("--save", help="write a snapshot for the differential mode")
    parser.add_argument("--against", help="compare with a snapshot instead of summarising")
    args = parser.parse_args(argv)

    if not args.private:
        print("no private folder: pass --private or set WC2010_PRIVATE_DIR", file=sys.stderr)
        return 2
    folder = os.path.join(args.private, "generated", args.module)
    if not os.path.isdir(folder):
        print(f"no generated module at {folder}", file=sys.stderr)
        return 2

    classified, coverage = classify(folder, read_executed(args.executed))
    if args.against:
        with open(args.against, encoding="utf-8") as handle:
            before = json.load(handle)
        for line in compare(before, snapshot(classified, coverage)):
            print(line)
    else:
        for line in summarise(classified, coverage):
            print(line)
    for name in args.category:
        for row in classified.get(name, []):
            print(f"{name}: {row['head']} chain of {len(row.get('chain', []))} "
                  f"unrestored {row.get('unrestored', [])} frame_open {row.get('frame_open')}"
                  + (" [executed]" if row.get("executed") else ""))
    if args.save:
        with open(args.save, "w", encoding="utf-8") as handle:
            json.dump(snapshot(classified, coverage), handle, indent=1, sort_keys=True)
        print(f"snapshot written to {args.save}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
