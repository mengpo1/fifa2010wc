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
COMMENT = re.compile(r"^\s*// (.+?)\s*$")
TAIL = re.compile(r"^\s*REX_MUSTTAIL return (\w+)\(ctx, base\);$")
LABEL = re.compile(r"^\s*loc_([0-9A-F]+):")
CALL_EMITTED = re.compile(r"^\s*(?:\w+ = )?(sub_[0-9A-F]{8})\(ctx, base\);$")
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
        # The emission order, with the labels that reset the guest address: ("label", address) or
        # ("ins", text). The path engine needs it to lay a chain out at its real addresses.
        self.stream = []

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
                label = LABEL.match(line)
                if label:
                    current.stream.append(("label", int(label.group(1), 16)))
                    continue
                text = COMMENT.match(line)
                if text:
                    current.instructions.append(text.group(1))
                    current.stream.append(("ins", text.group(1)))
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


# --- the path engine (D-035, reserves S1 to S4) ----------------------------------------------
#
# What the first model did, and why it was not enough. It gathered the registers a chain wrote,
# saved and restored into three sets and compared them. An independent review was right that sets
# demonstrate nothing: not the order, not the memory slots, not whether a *particular exit* passes
# through the restore (S3). They also hid the shape that has now broken this port three times --
# a function cut into fragments where the save is in one piece, the restore in another, and one
# exit reaches the caller without it (J3, G-7, G-8).
#
# So a verdict is now reached per **path**. The chain's instructions are laid out at their guest
# addresses, a control-flow graph is built from the branches the generator emitted, and every path
# from the head to an exit is walked while tracking:
#
#   - the displacement of the stack pointer, so "a release exists somewhere" is never mistaken for
#     "this path releases what it allocated" (S2);
#   - which registers were saved, at which **absolute slot**, and which of those were restored
#     from that same slot before the exit (S3);
#   - every exit, and every destination of every tail call, not one of them (S1, S4).
#
# What it refuses to decide, and says so: a path that reaches an indirect branch, a computed
# target, or an address outside the chain is **undetermined**, never clean.

STWU = re.compile(r"^stwu r1,-(\d+)\(r1\)$")
ADDI_R1 = re.compile(r"^addi r1,r1,(-?\d+)$")
R1_UNKNOWN = re.compile(r"^(?:mr r1,r\d+|lwz r1,0\(r1\)|ld r1,0\(r1\)|addi r1,r\d+,-?\d+)$")
SAVE_SLOT = re.compile(rf"^(?:std|stw) {NONVOLATILE},(-?\d+)\(r1\)$")
REST_SLOT = re.compile(rf"^(?:ld|lwz) {NONVOLATILE},(-?\d+)\(r1\)$")
# One regex, and the mnemonic decides -- because a greedy alternation does not. A first version
# matched an unconditional branch as `^(?:b|ba)[a-z+-]* 0x...`, which also matches `bdnz`, `bne`
# and even `bl`: every loop then had no way out, no path ever reached an epilogue, and the engine
# reported no paths at all on a chain whose defect was known. The mnemonic is now parsed, and
# anything unrecognised is said rather than guessed.
MNEMONIC = re.compile(r"^([a-z][a-z0-9_.+-]*)(?:\s+(.*))?$")
UNCONDITIONAL = {"b", "ba", "b+", "b-"}
CALLS = {"bl", "bla", "bl+", "bl-"}
RETURNS = {"blr", "blr+", "blr-"}
INDIRECT_EXITS = {"bctr", "bctr+", "bctr-", "blrl", "bcctr"}
INDIRECT_CALLS = {"bctrl", "bctrl+", "bctrl-", "bcctrl"}
TARGET = re.compile(r"(?:cr\d,)?0x([0-9a-f]+)\s*$")


def flow_of(text):
    """(kind, target) for one instruction: how the flow leaves it.

    kind is one of "straight", "call", "branch", "conditional", "return", "indirect exit",
    "indirect call", "unknown branch". A conditional branch keeps its fall-through; an
    unconditional one does not; a call does not change the path, because the callee is judged as
    its own chain.
    """
    found = MNEMONIC.match(text)
    if not found:
        return "straight", None
    mnemonic, rest = found.group(1), found.group(2) or ""
    base = mnemonic.rstrip("+-")
    target = None
    hit = TARGET.search(rest)
    if hit:
        target = int(hit.group(1), 16)
    if mnemonic in RETURNS or base == "blr":
        return "return", None
    if mnemonic in INDIRECT_EXITS or base in ("bctr", "blrl", "bcctr"):
        return "indirect exit", None
    if mnemonic in INDIRECT_CALLS or base in ("bctrl", "bcctrl"):
        return "indirect call", None
    if mnemonic in CALLS or base in ("bl", "bla"):
        return "call", target
    if mnemonic in UNCONDITIONAL or base in ("b", "ba"):
        return ("branch", target) if target is not None else ("unknown branch", None)
    if base.startswith("b") and target is not None:
        # Every other b-mnemonic with a target is conditional: bc, bne, beq, bdnz, bdz and the
        # rest. Keeping the fall-through is what lets a loop end.
        return "conditional", target
    if base.startswith("b") and base not in ("bl", "b"):
        return "unknown branch", None
    return "straight", None

MAX_STATES = 40000


def chain_instructions(chain, bodies, registered, address_of):
    """[(address, text)] for a whole chain, at guest addresses, in emission order.

    A loc_ label in the generated text resets the address, which is how the generator writes a
    block that is not contiguous with the previous one.
    """
    out = []
    for name in chain:
        body = bodies.get(name)
        if body is None:
            continue
        at = address_of.get(name)
        if at is None:
            continue
        for item in body.stream:
            if item[0] == "label":
                at = item[1]
                continue
            out.append((at, item[1]))
            at += 4
    return out


def exits_and_graph(instructions, inside):
    """({address: [targets]}, {address: kind}) -- the flow, and where a path leaves the chain."""
    by_address = {address: text for address, text in instructions}
    order = [address for address, _text in instructions]
    index = {address: i for i, address in enumerate(order)}
    graph, leaves = {}, {}
    for i, address in enumerate(order):
        text = by_address[address]
        next_address = order[i + 1] if i + 1 < len(order) else None
        targets = []
        kind, target = flow_of(text)
        if kind == "return":
            leaves[address] = "return"
        elif kind == "indirect exit":
            leaves[address] = "an indirect branch"
        elif kind == "unknown branch":
            leaves[address] = "a branch the model does not recognise"
        elif kind == "branch":
            if target in inside:
                targets.append(target)
            else:
                leaves[address] = "a branch out of the chain"
        elif kind == "conditional":
            if target in inside:
                targets.append(target)
            else:
                leaves[address] = "a conditional branch out of the chain"
            if next_address is not None:
                targets.append(next_address)
            else:
                leaves.setdefault(address, "the end of the chain")
        else:
            # "straight", "call" and "indirect call" all continue at the next instruction.
            if next_address is not None:
                targets.append(next_address)
            else:
                leaves[address] = "the end of the chain"
        graph[address] = targets
    return graph, leaves, by_address, order


def walk_paths(chain, bodies, registered, address_of, millicode):
    """Per-path verdicts for one chain.

    Returns (paths, states_visited) where each path is a dict with the exit it reached, the stack
    displacement there, the registers saved and not restored, and whether the model could follow
    it to the end.
    """
    instructions = chain_instructions(chain, bodies, registered, address_of)
    if not instructions:
        return [], 0
    inside = {address for address, _text in instructions}
    graph, leaves, by_address, order = exits_and_graph(instructions, inside)
    head = order[0]
    results = []
    seen = set()
    stack = [(head, 0, frozenset(), frozenset(), 0)]
    states = 0
    while stack:
        address, displacement, saved, restored, depth = stack.pop()
        states += 1
        if states > MAX_STATES:
            results.append({"exit": "the state budget", "determined": False,
                            "displacement": None, "missing": [], "why": "too many paths"})
            break
        key = (address, displacement, saved, restored)
        if key in seen:
            continue
        seen.add(key)
        text = by_address.get(address)
        if text is None:
            continue
        unknown_r1 = False
        found = STWU.match(text)
        if found:
            displacement -= int(found.group(1))
        else:
            found = ADDI_R1.match(text)
            if found:
                displacement += int(found.group(1))
            elif R1_UNKNOWN.match(text):
                unknown_r1 = True
        found = SAVE_SLOT.match(text)
        if found:
            saved = saved | {(found.group(1), displacement + int(found.group(2)))}
        found = REST_SLOT.match(text)
        if found:
            slot = (found.group(1), displacement + int(found.group(2)))
            restored = restored | {slot}
        kind, target = flow_of(text)
        if target is not None and kind in ("call", "branch", "conditional"):
            helper = millicode.get(target)
            if helper:
                which, family, first = helper
                if family == "gprlr":
                    bag = {(f"r{number}", "millicode") for number in range(first, 32)}
                    if which == "save":
                        saved = saved | bag
                    else:
                        restored = restored | bag
        if unknown_r1:
            results.append({"exit": f"{address:#010x}", "determined": False,
                            "displacement": None, "missing": [],
                            "why": "the stack pointer is set from a value the model cannot follow"})
            continue
        if address in leaves:
            why = leaves[address]
            determined = why == "return"
            missing = sorted(f"{r}@{s}" for r, s in (saved - restored))
            results.append({"exit": f"{address:#010x} ({why})", "determined": determined,
                            "displacement": displacement, "missing": missing,
                            "why": None if determined else why})
            if why != "return":
                continue
            continue
        for target in graph.get(address, []):
            stack.append((target, displacement, saved, restored, depth + 1))
    return results, states


def shape_of(chain, bodies, registered, address_of, millicode, links):
    """The structural defect of J3, G-7 and G-8, or None.

    It is one shape, stated once: a chain of more than one fragment where some exit the model can
    follow to the end either leaves the stack displaced or leaves a register saved and never
    restored from its slot. Anything the model cannot follow is reported apart, never as clean.
    """
    paths, states = walk_paths(chain, bodies, registered, address_of, millicode)
    determined = [p for p in paths if p["determined"]]
    undetermined = [p for p in paths if not p["determined"]]
    bad = [p for p in determined if p["displacement"] != 0 or p["missing"]]
    good = [p for p in determined if p["displacement"] == 0 and not p["missing"]]
    cut = len(chain) > 1
    return {
        "head": chain[0],
        "fragments": len(chain),
        "paths": len(paths),
        "determined": len(determined),
        "undetermined": len(undetermined),
        "bad_paths": bad,
        "good_paths": len(good),
        "states": states,
        "cut": cut,
        # The shape: a cut chain with at least one followable exit that does not restore, and at
        # least one that does -- which is what makes it a *split* epilogue rather than a function
        # that simply never restores.
        "is_shape": bool(cut and bad and good),
        "is_violation": bool(bad),
    }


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


def enumerate_shape(folder, executed=frozenset(), only=None):
    """The regions that show the structural defect of J3, G-7 and G-8.

    `only` restricts the pass to chains whose head is in that set of names, which is how the
    detector is checked against a region whose answer is already known.
    """
    registered = read_registered(folder)
    bodies = read_module(folder)
    chains, links, millicode, cycles = build_chains(folder, bodies, registered)
    address_of = {name: address for address, name in registered.items()}
    rows, skipped = [], 0
    for chain in chains:
        if chain[0].startswith("__"):
            continue
        if only is not None and chain[0] not in only:
            continue
        if len(chain) < 2:
            continue
        verdict = shape_of(chain, bodies, registered, address_of, millicode, links)
        verdict["chain"] = chain
        verdict["cyclic"] = chain[0] in cycles
        verdict["executed"] = any(address_of.get(n) in executed for n in chain)
        if verdict["states"] > MAX_STATES:
            skipped += 1
        if verdict["is_violation"] or verdict["is_shape"]:
            rows.append(verdict)
    rows.sort(key=lambda r: (not r["executed"], not r["is_shape"], r["head"]))
    return rows, skipped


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
    parser.add_argument("--shape", action="store_true",
                        help="enumerate the regions that show the structural defect of J3, G-7 "
                             "and G-8, judged per path")
    parser.add_argument("--only", action="append", default=[],
                        help="restrict --shape to these chain heads (repeatable)")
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

    if args.shape:
        rows, skipped = enumerate_shape(folder, read_executed(args.executed),
                                        set(args.only) or None)
        print(f"chains showing the shape or a violation: {len(rows)}"
              + (f", {skipped} over the state budget" if skipped else ""))
        for row in rows:
            mark = " [executed]" if row["executed"] else ""
            kind = "shape" if row["is_shape"] else "violation"
            print(f"  {row['head']:14s} {kind:9s} fragments {row['fragments']} "
                  f"paths {row['paths']} (determined {row['determined']}, "
                  f"undetermined {row['undetermined']}), good exits {row['good_paths']}, "
                  f"bad exits {len(row['bad_paths'])}"
                  + (" , cyclic" if row["cyclic"] else "") + mark)
            for bad in row["bad_paths"][:4]:
                print(f"      exit {bad['exit']}: displacement {bad['displacement']}, "
                      f"saved and never restored {bad['missing']}")
        return 0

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
