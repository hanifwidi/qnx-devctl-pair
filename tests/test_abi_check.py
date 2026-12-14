#!/usr/bin/env python3
"""Host unit tests for tools/abi_check.py. Run: python3 tests/test_abi_check.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import abi_check

ROOT = os.path.join(os.path.dirname(__file__), "..")
V1 = os.path.join(ROOT, "headers/v1/audiovol.h")
V2 = os.path.join(ROOT, "headers/v2/audiovol.h")
passed = failed = 0

def expect(cond, label):
    global passed, failed
    print(("PASS " if cond else "FAIL ") + label)
    passed, failed = passed + bool(cond), failed + (not cond)

r = abi_check.check(V1, V2)
expect(r["verdict"] == "LAYOUT-CHANGED", "v1->v2 flagged LAYOUT-CHANGED")
expect(any("'left' moved: offset 0 -> 2" in d for d in r["differences"]),
       "left move 0->2 detected")
expect(any("'right' moved: offset 2 -> 0" in d for d in r["differences"]),
       "right move 2->0 detected")
expect(any("field order changed" in d for d in r["differences"]),
       "left/right order swap detected")
expect(any("struct size changed: 4 -> 8" in d for d in r["differences"]),
       "size change 4->8 detected")
expect(any("SILENT-MISMATCH RISK" in x for x in r["risks"]),
       "silent-mismatch risk predicted")
expect(abi_check.main([V1, V2]) == 2, "CLI exit 2 on v1->v2")

r = abi_check.check(V1, V1)
expect(r["verdict"] == "COMPATIBLE" and not r["differences"],
       "v1 vs v1 identical = COMPATIBLE, clean")
expect(abi_check.main([V1, V1]) == 0, "CLI exit 0 on identical pair")
r = abi_check.check(V2, V2)
expect(r["verdict"] == "COMPATIBLE", "v2 vs v2 identical = COMPATIBLE")

print(f"\n{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
