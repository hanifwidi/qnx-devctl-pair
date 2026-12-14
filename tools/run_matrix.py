#!/usr/bin/env python3
"""Run the client x driver compatibility matrix in a QNX QEMU guest.

Boots the mkqnximage QEMU image, drives the serial console, and runs
every client_v{1,2} x driver_v{1,2} combination twice. Raw guest output
is saved verbatim; the summary is parsed from that output, never typed
by hand. Binaries must already be baked into the image at
/data/home/root/ (see codelab).
"""
import argparse, os, re, subprocess, sys, tempfile

EXPECT_TEMPLATE = r'''
set timeout 180
log_file -noappend {log}
spawn qemu-system-x86_64 -smp 2 --cpu max -m 2G \
  -drive file={disk},if=ide,id=drv0 \
  -netdev user,id=net0,hostfwd=tcp::2222-:22 \
  -device virtio-net-pci,netdev=net0,mac=52:54:00:ff:98:86 \
  -nographic -kernel {ifs} -serial mon:stdio \
  -object rng-random,filename=/dev/urandom,id=rng0 \
  -device virtio-rng-pci,rng=rng0
expect {{ "Startup complete" {{}} timeout {{ exit 1 }} }}
send "\r"
expect -re {{# }}
proc run {{cmd}} {{ send "$cmd\r"; expect -re {{# }} }}
run "echo ===DEVCTL-PAIR-MATRIX-START==="
run "uname -a"
run "chmod 755 /data/home/root/client_v1 /data/home/root/client_v2 /data/home/root/driver_v1 /data/home/root/driver_v2"
run "ls -l /data/home/root/"
foreach dv {{1 2}} {{
  foreach cv {{1 2}} {{
    run "echo ===COMBO client_v$cv driver_v$dv==="
    send "/data/home/root/driver_v$dv &\r"
    expect "driver v$dv ready"
    send "\r"
    expect -re {{# }}
    run "/data/home/root/client_v$cv; echo client_exit=\$?"
    run "/data/home/root/client_v$cv; echo client_exit=\$?"
    run "slay driver_v$dv; sleep 1; echo driver_stopped"
  }}
}}
run "echo ===DEVCTL-PAIR-MATRIX-END==="
send "\x01x"
expect eof
'''

def summarize(raw):
    rows, combo = [], None
    for line in raw.splitlines():
        line = line.strip().strip("\r")
        m = re.match(r"===COMBO client_v(\d) driver_v(\d)===", line)
        if m:
            combo = (int(m.group(1)), int(m.group(2))); continue
        m = re.match(r"VERDICT (PASS|SILENT-MISMATCH)", line)
        if m and combo:
            rows.append((combo[0], combo[1], m.group(1)))
    return rows

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--image-dir", default=os.path.expanduser("~/qnxvm2"))
    ap.add_argument("--log", default="evidence/matrix-raw.txt")
    a = ap.parse_args()
    script = EXPECT_TEMPLATE.format(
        log=os.path.abspath(a.log),
        disk=os.path.join(a.image_dir, "output/disk-qemu.vmdk"),
        ifs=os.path.join(a.image_dir, "output/ifs.bin"))
    with tempfile.NamedTemporaryFile("w", suffix=".exp", delete=False) as f:
        f.write(script); path = f.name
    r = subprocess.run(["expect", path], timeout=300)
    raw = open(a.log, errors="replace").read()
    rows = summarize(raw)
    for cv, dv, verdict in rows:
        print(f"client_v{cv} x driver_v{dv}: {verdict}")
    expected = {(1,1):"PASS",(2,1):"SILENT-MISMATCH",
                (1,2):"SILENT-MISMATCH",(2,2):"PASS"}
    ok = len(rows) == 8 and all(expected[(c,d)] == v for c,d,v in rows)
    print("MATRIX", "OK: matched layouts pass, mismatched layouts caught"
          if ok else "UNEXPECTED RESULT - see raw log")
    return 0 if ok and r.returncode == 0 else 1

if __name__ == "__main__":
    sys.exit(main())
