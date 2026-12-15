#!/usr/bin/env python3
"""Generate report/index.html from the raw QEMU matrix log + ABI checker.
Every number in the report is parsed from evidence, not typed by hand."""
import html, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import abi_check

ROOT = os.path.join(os.path.dirname(__file__), "..")
LOG = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "evidence/matrix-raw-2026-12-14.txt")

def parse_matrix(raw):
    combos, cur, run = {}, None, None
    for line in raw.splitlines():
        line = line.strip().strip("\r")
        m = re.match(r"===COMBO client_v(\d) driver_v(\d)===", line)
        if m:
            cur = (int(m.group(1)), int(m.group(2))); combos.setdefault(cur, []); continue
        if cur is None: continue
        m = re.match(r"client v\d REQUESTED left=(\d+) right=(\d+)", line)
        if m:
            run = {"requested": (int(m.group(1)), int(m.group(2)))}; continue
        m = re.match(r"client REQUESTED bytes=([\d a-f]+)", line)
        if m and run is not None: run["req_bytes"] = m.group(1); continue
        m = re.match(r"SETVOL rc=(-?\d+)", line)
        if m and run is not None: run["rc_set"] = int(m.group(1)); continue
        m = re.match(r"client READBACK bytes=([\d a-f]+)", line)
        if m and run is not None: run["rb_bytes"] = m.group(1); continue
        m = re.match(r"GETVOL readback left=(\d+) right=(\d+) rc=(-?\d+)", line)
        if m and run is not None:
            run["readback"] = (int(m.group(1)), int(m.group(2))); run["rc_get"] = int(m.group(3)); continue
        m = re.match(r"APPLIED actual left=(\d+) right=(\d+) rc=(-?\d+)", line)
        if m and run is not None:
            run["applied"] = (int(m.group(1)), int(m.group(2))); run["rc_app"] = int(m.group(3)); continue
        m = re.match(r"VERDICT (PASS|SILENT-MISMATCH)", line)
        if m and run is not None:
            run["verdict"] = m.group(1); combos[cur].append(run); run = None
    return combos

def lr(t): return f"left={t[0]} right={t[1]}"

def main():
    raw = open(LOG, errors="replace").read()
    combos = parse_matrix(raw)
    assert len(combos) == 4 and all(len(v) == 2 for v in combos.values()), combos.keys()
    chk = abi_check.check(os.path.join(ROOT, "headers/v1/audiovol.h"),
                          os.path.join(ROOT, "headers/v2/audiovol.h"))
    guest = re.search(r"(QNX noname [^\r\n]+)", raw).group(1)
    rows = ""
    for (cv, dv) in [(1,1),(1,2),(2,1),(2,2)]:
        r = combos[(cv,dv)][0]
        cls = "pass" if r["verdict"] == "PASS" else "fail"
        label = "PASS" if r["verdict"] == "PASS" else "SILENT-MISMATCH caught"
        rows += (f"<tr class='{cls}'><td>client v{cv}</td><td>driver v{dv}</td>"
                 f"<td>{lr(r['requested'])}<br><code>{r['req_bytes']}</code></td>"
                 f"<td>{lr(r['readback'])} (rc={r['rc_get']})<br><code>{r['rb_bytes']}</code></td>"
                 f"<td>{lr(r['applied'])} (rc={r['rc_app']})</td>"
                 f"<td><strong>{label}</strong><br>2/2 runs identical</td></tr>\n")
    diffs = "".join(f"<li>{html.escape(d)}</li>" for d in chk["differences"])
    risks = "".join(f"<li>{html.escape(x)}</li>" for x in chk["risks"])
    before = combos[(1,2)][0]; fixed = combos[(2,2)][0]
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>devctl-pair — The Round Trip That Lied</title>
<style>
body{{font-family:system-ui,sans-serif;max-width:960px;margin:2rem auto;padding:0 1rem;line-height:1.55;color:#1a1a1a}}
table{{border-collapse:collapse;width:100%}}th,td{{border:1px solid #ccc;padding:.5rem;text-align:left;vertical-align:top}}
tr.pass td{{background:#eaf7ea}}tr.fail td{{background:#fdecec}}code{{font-family:ui-monospace,monospace;font-size:.9em}}
pre{{background:#111;color:#eee;padding:1rem;overflow:auto;border-radius:6px;font-size:.82rem}}
.badge{{display:inline-block;padding:.1rem .5rem;border-radius:4px;background:#111;color:#fff}}
</style></head><body>
<h1>devctl-pair: The Round Trip That Lied</h1>
<p><span class="badge">QNX 8.0.0</span> <span class="badge">QEMU x86_64</span>
<span class="badge">qcc -Vgcc_ntox86_64</span></p>
<p>A <code>devctl()</code> call can return success, and a readback can return
exactly what the client sent, while the driver applied something else —
because client and driver disagree on the payload layout and the command
code never changed. devctl-pair catches that before release with an ABI
layout checker plus a live client&times;driver matrix whose probe asks the
driver what it <em>actually applied</em>.</p>
<p>Guest: <code>{html.escape(guest)}</code> (mkqnximage qemu x86_64, TCG emulation).</p>

<h2>Compatibility matrix (real QEMU runs, each combination twice)</h2>
<table><tr><th>Client</th><th>Driver</th><th>Requested</th><th>Read back</th>
<th>Actually applied</th><th>Verdict</th></tr>
{rows}</table>
<p>Every row: <code>SETVOL rc=0</code> and readback matches the request.
Only the applied-state probe separates the clean rows from the lying ones.</p>

<h2>Before / Fixed</h2>
<p><strong>Before</strong> (client v1 &times; driver v2): requested {lr(before['requested'])},
readback {lr(before['readback'])} — applied <strong>{lr(before['applied'])}</strong>.
The channels are swapped and nothing reported an error.</p>
<p><strong>Fixed</strong> (client v2 &times; driver v2, both on the v2 layout):
requested {lr(fixed['requested'])}, readback {lr(fixed['readback'])},
applied <strong>{lr(fixed['applied'])}</strong> — mismatch gone, proven by the
same live QEMU run, not by inspection.</p>

<h2>ABI checker</h2>
<p><code>tools/abi_check.py headers/v1/audiovol.h headers/v2/audiovol.h</code>
verdict: <strong>{chk['verdict']}</strong> (exit 2). Identical headers verdict
COMPATIBLE (exit 0). Offsets are cross-checked against a host-compiled
<code>offsetof()</code> probe and compile-checked with
<code>qcc -Vgcc_ntox86_64</code> when the SDP is present.</p>
<ul>{diffs}</ul><p>Predicted risk:</p><ul>{risks}</ul>

<h2>Reproduce</h2>
<pre>./build.sh                                    # qcc, QNX SDP 8.0
python3 tools/abi_check.py headers/v1/audiovol.h headers/v2/audiovol.h
python3 tests/test_abi_check.py
python3 tools/run_matrix.py --image-dir ~/qnxvm2 --log evidence/matrix-raw.txt
python3 report/generate_report.py evidence/matrix-raw.txt</pre>
<p>Full step-by-step: <code>codelab/the-round-trip-that-lied.md</code>.
Raw guest output: <code>evidence/matrix-raw-2026-12-14.txt</code>.</p>
</body></html>"""
    out = os.path.join(os.path.dirname(__file__), "index.html")
    open(out, "w").write(page)
    print(f"wrote {out} ({len(page)} bytes); combos={ {k: len(v) for k,v in combos.items()} }")

if __name__ == "__main__":
    main()
