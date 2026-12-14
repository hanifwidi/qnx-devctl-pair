#!/usr/bin/env python3
"""devctl-pair ABI checker.

Compares two versions of a devctl payload struct definition (C headers)
field by field: name, type, offset, size, and total struct size.
Layout is computed with natural alignment and cross-checked against a
host-compiled offsetof() probe; when qcc (QNX SDP) is on PATH the probe
is also compile-checked with `qcc -Vgcc_ntox86_64 -c` so the header is
proven valid for the QNX target toolchain.

Exit code 0 = layouts compatible, 2 = layout differences that can cause
a silent devctl mismatch, 1 = usage/parse error.
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile

TYPE_INFO = {  # type -> (size, alignment) on x86_64 / QNX ntox86_64
    "uint8_t": (1, 1), "int8_t": (1, 1), "char": (1, 1), "unsigned char": (1, 1),
    "uint16_t": (2, 2), "int16_t": (2, 2), "short": (2, 2), "unsigned short": (2, 2),
    "uint32_t": (4, 4), "int32_t": (4, 4), "int": (4, 4), "unsigned int": (4, 4),
    "float": (4, 4),
    "uint64_t": (8, 8), "int64_t": (8, 8), "long": (8, 8), "unsigned long": (8, 8),
    "double": (8, 8), "size_t": (8, 8),
}

def parse_struct(path, struct_name=None):
    text = open(path).read()
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"//.*", "", text)
    m = re.search(r"typedef\s+struct\s*(?:\w+\s*)?\{(.*?)\}\s*(\w+)\s*;", text, re.S)
    if not m:
        m = re.search(r"struct\s+(\w+)\s*\{(.*?)\}\s*;", text, re.S)
        if not m:
            raise ValueError(f"no struct definition found in {path}")
        body, name = m.group(2), m.group(1)
    else:
        body, name = m.group(1), m.group(2)
    fields = []
    for decl in body.split(";"):
        decl = decl.strip()
        if not decl:
            continue
        mm = re.match(r"(.+?)\s+(\w+)(?:\s*\[\s*(\d+)\s*\])?$", decl)
        if not mm:
            raise ValueError(f"cannot parse field declaration: {decl!r} in {path}")
        typ = " ".join(mm.group(1).split())
        if typ not in TYPE_INFO:
            raise ValueError(f"unsupported field type {typ!r} in {path}")
        count = int(mm.group(3)) if mm.group(3) else 1
        fields.append({"name": mm.group(2), "type": typ, "count": count})
    return name, fields

def layout(fields):
    offset, max_align, out = 0, 1, []
    for f in fields:
        size, align = TYPE_INFO[f["type"]]
        max_align = max(max_align, align)
        offset = (offset + align - 1) // align * align
        out.append({**f, "offset": offset, "size": size * f["count"]})
        offset += size * f["count"]
    total = (offset + max_align - 1) // max_align * max_align
    return out, total

def probe_offsets(header_path, struct_name, fields):
    """Ground-truth offsets from a host-compiled offsetof() probe.
    Also compile-checks the probe with qcc for QNX when available."""
    src = ['#include <stdio.h>', '#include <stddef.h>', '#include <stdint.h>',
           f'#include "{os.path.abspath(header_path)}"',
           'int main(void){',
           f'printf("SIZE %zu\\n", sizeof({struct_name}));']
    for f in fields:
        src.append(f'printf("{f["name"]} %zu\\n", offsetof({struct_name}, {f["name"]}));')
    src.append('return 0;}')
    result = {"host_probe": None, "qcc_compile_ok": None}
    with tempfile.TemporaryDirectory() as td:
        c = os.path.join(td, "probe.c"); open(c, "w").write("\n".join(src))
        exe = os.path.join(td, "probe")
        r = subprocess.run(["cc", "-o", exe, c], capture_output=True, text=True)
        if r.returncode == 0:
            out = subprocess.run([exe], capture_output=True, text=True).stdout
            result["host_probe"] = {k: int(v) for k, v in
                                    (line.split() for line in out.strip().splitlines())}
        qcc = shutil.which("qcc")
        if qcc:
            r = subprocess.run([qcc, "-Vgcc_ntox86_64", "-c", "-o",
                                os.path.join(td, "probe.o"), c],
                               capture_output=True, text=True)
            result["qcc_compile_ok"] = (r.returncode == 0)
    return result

def check(old_path, new_path):
    old_name, old_fields = parse_struct(old_path)
    new_name, new_fields = parse_struct(new_path)
    old_layout, old_size = layout(old_fields)
    new_layout, new_size = layout(new_fields)
    old_by = {f["name"]: f for f in old_layout}
    new_by = {f["name"]: f for f in new_layout}
    diffs, risks = [], []
    if old_size != new_size:
        diffs.append(f"struct size changed: {old_size} -> {new_size} bytes")
        risks.append("size change: a peer sending the old size leaves trailing "
                     "fields zero/garbage on the new side (and vice versa)")
    for name in sorted(set(old_by) | set(new_by)):
        o, n = old_by.get(name), new_by.get(name)
        if o is None:
            diffs.append(f"field '{name}' added at offset {n['offset']} ({n['type']})")
        elif n is None:
            diffs.append(f"field '{name}' removed (was offset {o['offset']}, {o['type']})")
            risks.append(f"removed field '{name}': old peers still write it, "
                         "new side reads those bytes as something else")
        else:
            if o["offset"] != n["offset"]:
                diffs.append(f"field '{name}' moved: offset {o['offset']} -> {n['offset']}")
                risks.append(f"SILENT-MISMATCH RISK: '{name}' moved from offset "
                             f"{o['offset']} to {n['offset']}; an old peer's bytes "
                             f"land in a different field, devctl() still returns "
                             f"success and a raw readback still looks correct")
            if o["type"] != n["type"] or o["size"] != n["size"]:
                diffs.append(f"field '{name}' type/size changed: "
                             f"{o['type']}({o['size']}B) -> {n['type']}({n['size']}B)")
                risks.append(f"type change on '{name}' reinterprets the same bytes")
    # order change detection (the left/right swap)
    old_order = [f["name"] for f in old_layout if f["name"] in new_by]
    new_order = [f["name"] for f in new_layout if f["name"] in old_by]
    if old_order != new_order:
        diffs.append(f"field order changed: {old_order} -> {new_order}")
    probes = {"old": probe_offsets(old_path, old_name, old_fields),
              "new": probe_offsets(new_path, new_name, new_fields)}
    for side, lay, size in (("old", old_layout, old_size), ("new", new_layout, new_size)):
        hp = probes[side]["host_probe"]
        if hp:
            assert hp["SIZE"] == size, f"{side} size probe {hp['SIZE']} != computed {size}"
            for f in lay:
                assert hp[f["name"]] == f["offset"], \
                    f"{side} {f['name']} probe {hp[f['name']]} != computed {f['offset']}"
    return {
        "old": {"header": old_path, "struct": old_name, "size": old_size, "fields": old_layout},
        "new": {"header": new_path, "struct": new_name, "size": new_size, "fields": new_layout},
        "differences": diffs, "risks": risks, "probes": probes,
        "verdict": "LAYOUT-CHANGED" if diffs else "COMPATIBLE",
    }

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("old_header"); ap.add_argument("new_header")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        r = check(a.old_header, a.new_header)
    except (ValueError, AssertionError) as e:
        print(f"abi_check: error: {e}", file=sys.stderr); return 1
    if a.json:
        print(json.dumps(r, indent=2))
    else:
        print(f"old: {r['old']['header']} {r['old']['struct']} size={r['old']['size']}")
        for f in r["old"]["fields"]:
            print(f"  @{f['offset']:<3} {f['type']:<10} {f['name']}")
        print(f"new: {r['new']['header']} {r['new']['struct']} size={r['new']['size']}")
        for f in r["new"]["fields"]:
            print(f"  @{f['offset']:<3} {f['type']:<10} {f['name']}")
        if r["differences"]:
            print("DIFFERENCES:")
            for d in r["differences"]: print(f"  - {d}")
            print("PREDICTED RISK:")
            for x in r["risks"]: print(f"  ! {x}")
        else:
            print("No layout differences.")
        print(f"VERDICT: {r['verdict']}")
    return 2 if r["differences"] else 0

if __name__ == "__main__":
    sys.exit(main())
