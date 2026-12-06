#!/usr/bin/env python3
"""Audits the identifiers of the decision register.

Written after a real collision: two new decisions were filed as D-027 and D-028 while those numbers
already belonged to G-5 and to the J3-01..J3-11 arbitrations. Nothing caught it, because the summary
table stopped at D-026 while the detailed sections ran to D-036 -- so the table, which is what one
reads to find the next free number, was the very thing that was wrong.

The lesson is not "be careful with numbers": it is that a register whose two halves can disagree
needs a check that compares them. That is what this does.

Run:  python3 tools/decisions_audit.py [docs/DECISIONS.md]
      python3 tools/decisions_audit.py --selftest
"""

import argparse
import collections
import pathlib
import re
import sys

SECTION = re.compile(r"^## (D-\d+)\b")
ROW = re.compile(r"^\| (D-\d+) \|")
ANY_REFERENCE = re.compile(r"\bD-(\d+)\b")


def audit(text):
    """Returns a list of findings; empty means the register is consistent."""
    findings = []
    sections = [m.group(1) for line in text.splitlines() if (m := SECTION.match(line))]
    rows = [m.group(1) for line in text.splitlines() if (m := ROW.match(line))]

    for name, ids in (("section", sections), ("table row", rows)):
        for ident, count in sorted(collections.Counter(ids).items()):
            if count > 1:
                findings.append(f"{ident} appears {count} times as a {name}")

    missing_rows = sorted(set(sections) - set(rows))
    missing_sections = sorted(set(rows) - set(sections))
    for ident in missing_rows:
        findings.append(f"{ident} has a section but no table row")
    for ident in missing_sections:
        findings.append(f"{ident} has a table row but no section")

    # A number formatted differently is a number nobody will find when looking for the next free
    # one, which is how the collision happened.
    for ident in sorted(set(sections) | set(rows)):
        digits = ident.split("-", 1)[1]
        if len(digits) != 3:
            findings.append(f"{ident} is not written with three digits")

    numbers = sorted(int(i.split("-", 1)[1]) for i in set(sections))
    if numbers:
        expected = list(range(1, numbers[-1] + 1))
        gaps = sorted(set(expected) - set(numbers))
        for gap in gaps:
            findings.append(f"D-{gap:03d} is missing: the numbering has a hole")
    return findings


def dangling(text, others):
    """Identifiers cited elsewhere that the register does not define."""
    defined = {m.group(1) for line in text.splitlines() if (m := SECTION.match(line))}
    findings = []
    for path, body in others:
        for match in ANY_REFERENCE.finditer(body):
            ident = f"D-{match.group(1)}"
            if ident not in defined:
                findings.append(f"{path} cites {ident}, which the register does not define")
    return sorted(set(findings))


SELFTESTS = [
    ("a consistent register passes",
     "| D-001 | a | **x** |\n| D-002 | b | **x** |\n## D-001 — a\n## D-002 — b\n", []),
    ("a duplicated section is found",
     "| D-001 | a | **x** |\n## D-001 — a\n## D-001 — again\n",
     ["D-001 appears 2 times as a section"]),
    ("a duplicated row is found",
     "| D-001 | a | **x** |\n| D-001 | a | **x** |\n## D-001 — a\n",
     ["D-001 appears 2 times as a table row"]),
    ("a section with no row is found -- the collision's real cause",
     "| D-001 | a | **x** |\n## D-001 — a\n## D-002 — b\n",
     ["D-002 has a section but no table row"]),
    ("a row with no section is found",
     "| D-001 | a | **x** |\n| D-002 | b | **x** |\n## D-001 — a\n",
     ["D-002 has a table row but no section"]),
    ("a hole in the numbering is found",
     "| D-001 | a | **x** |\n| D-003 | c | **x** |\n## D-001 — a\n## D-003 — c\n",
     ["D-002 is missing: the numbering has a hole"]),
    ("a two-digit identifier is found",
     "| D-01 | a | **x** |\n## D-01 — a\n",
     ["D-01 is not written with three digits"]),
]


def selftest():
    failures = 0
    for name, text, expected in SELFTESTS:
        got = audit(text)
        if sorted(got) == sorted(expected):
            print(f"ok   {name}")
        else:
            failures += 1
            print(f"FAIL {name}: expected {expected}, got {got}")
    # dangling references, checked apart
    register = "| D-001 | a | **x** |\n## D-001 — a\n"
    got = dangling(register, [("x.md", "see D-001 and D-099")])
    want = ["x.md cites D-099, which the register does not define"]
    if got == want:
        print("ok   a citation of an undefined identifier is found")
    else:
        failures += 1
        print(f"FAIL dangling: expected {want}, got {got}")
    print(f"\n{len(SELFTESTS) + 1 - failures} passed, {failures} failed")
    return 1 if failures else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("register", nargs="?", default="docs/DECISIONS.md")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--also", nargs="*", default=[],
                        help="further documents, checked for citations of undefined identifiers")
    args = parser.parse_args()
    if args.selftest:
        return selftest()

    text = pathlib.Path(args.register).read_text(encoding="utf-8")
    findings = audit(text)
    others = [(p, pathlib.Path(p).read_text(encoding="utf-8")) for p in args.also]
    findings += dangling(text, others)
    for finding in findings:
        print(f"FINDING: {finding}")
    sections = len([1 for line in text.splitlines() if SECTION.match(line)])
    rows = len([1 for line in text.splitlines() if ROW.match(line)])
    print(f"{rows} table rows, {sections} sections, {len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
