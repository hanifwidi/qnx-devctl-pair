# The Round Trip That Lied — Test a QNX 8 devctl Upgrade

You will reproduce a silent compatibility failure on QNX 8.0: a client
sends left=20 / right=80 with `devctl()`, the call succeeds, a readback
returns 20/80 — and the driver applied 80/20. Then you will catch it
two ways: statically with an ABI layout checker, and live with a
client×driver matrix on a QEMU guest.

Time: about 45 minutes plus SDP download. You need a free myQNX
account, a Linux host, and QEMU. No QNX hardware required; the guest
runs under QEMU TCG emulation, so timings are not real-time
measurements.

## 1. Get QNX SDP 8.0

1. Create a myQNX account at https://www.qnx.com/getqnx and request the
   free non-commercial license (QNX Everywhere).
2. In the License Manager, **accept** the license and then **deploy**
   it. Accept alone is not enough — the installer will not see it.
3. Download the QNX Software Center installer for Linux hosts
   (`qnx-setup-*-linux.run`, ~100 MB) and run it. Install
   **QNX SDP 8.0** to `~/qnx800`. Skip the 20 GB Quick Start package;
   you will build a small image locally instead.
4. Verify:

   ```sh
   source ~/qnx800/qnxsdp-env.sh
   which qcc mkqnximage
   ```

## 2. Build the four matrix binaries

```sh
git clone https://github.com/hanifwidi/qnx-devctl-pair.git
cd qnx-devctl-pair
./build.sh
```

`build.sh` compiles `src/client.c` and `src/driver.c` twice each with
`qcc -Vgcc_ntox86_64 -DLAYOUT=1` and `-DLAYOUT=2`, producing
`build/client_v1`, `client_v2`, `driver_v1`, `driver_v2`.

The story in the code (`src/common.h`): the v1 payload is
`{left, right}`; the v2 payload is `{right, left, flags, pad}`. The
devctl command codes were encoded from the v1 type and never
re-encoded — that is the bug class. The driver is a real QNX resource
manager (`resmgr_attach` on `/dev/audiovol`) that stores the raw
SETVOL bytes, returns them verbatim on GETVOL, but *applies* them
according to its own layout. A third command, `DCMD_AUDIO_APPLIED`,
is the devctl-pair probe: it reports what was actually applied, in
canonical `{left, right}` order.

## 3. Catch it statically first

```sh
python3 tools/abi_check.py headers/v1/audiovol.h headers/v2/audiovol.h
echo "exit=$?"   # 2 = layout changed
python3 tools/abi_check.py headers/v1/audiovol.h headers/v1/audiovol.h
echo "exit=$?"   # 0 = compatible
python3 tests/test_abi_check.py
```

The checker reports that `left` moved from offset 0 to 2 and `right`
from 2 to 0, the field order swapped, and the struct grew 4 → 8 bytes —
and predicts the silent-mismatch risk before anything runs. Offsets are
cross-checked against a host-compiled `offsetof()` probe and
compile-checked with `qcc -Vgcc_ntox86_64` when the SDP is present.

## 4. Build a QEMU guest image with the binaries inside

```sh
mkdir -p ~/qnxvm2 && cd ~/qnxvm2
source ~/qnx800/qnxsdp-env.sh
mkqnximage --type=qemu --arch=x86_64 --ssh-ident="$HOME/.ssh/id_ed25519.pub" --build
```

Then bake the matrix binaries into the data partition. Edit
`~/qnxvm2/local/snippets/data_files.custom` (host paths must be
absolute):

```
home/root/client_v1=/home/YOU/qnx-devctl-pair/build/client_v1
home/root/client_v2=/home/YOU/qnx-devctl-pair/build/client_v2
home/root/driver_v1=/home/YOU/qnx-devctl-pair/build/driver_v1
home/root/driver_v2=/home/YOU/qnx-devctl-pair/build/driver_v2
```

Copy your license to `~/.qnx/license/` first if `mkqnximage` asks,
then rebuild:

```sh
mkqnximage --build
```

Note: `--build` regenerates the data partition, and the baked files
land in the guest at `/data/home/root/` with mode 644 — the matrix
runner `chmod 755`s them before executing.

## 5. Run the matrix on the guest

```sh
cd ~/qnx-devctl-pair
python3 tools/run_matrix.py --image-dir ~/qnxvm2 --log evidence/matrix-raw.txt
```

This boots QEMU directly with user-mode networking (host 2222 → guest
22) and drives the serial console. Do not use `mkqnximage --run`: it
uses bridge networking and the guest is unreachable without libvirt.
The stock sshd in the image crashes at boot ("Memory fault") — that is
expected and irrelevant; the serial console is the reliable path.

Each of the four combinations runs twice. Expected result:

| Client | Driver | Requested | Read back | Applied | Verdict |
|---|---|---|---|---|---|
| v1 | v1 | left=20 right=80 | 20/80 OK | 20/80 | PASS |
| v1 | v2 | left=20 right=80 | 20/80 OK | **80/20** | SILENT-MISMATCH |
| v2 | v1 | left=20 right=80 | 20/80 OK | **80/20** | SILENT-MISMATCH |
| v2 | v2 | left=20 right=80 | 20/80 OK | 20/80 | PASS |

Every row returns `rc=0` from both SETVOL and GETVOL. Readback alone
cannot tell the lying rows from the honest ones — the applied-state
probe can. The last row is the fix: once client and driver agree on
the v2 layout, the mismatch is gone, proven on the same live guest.

## 6. Generate the report

```sh
python3 report/generate_report.py evidence/matrix-raw.txt
xdg-open report/index.html
```

Without an argument, the generator reads the archived 14 December guest log that backs this submission; pass your own log path to report your run. The report is parsed from the raw guest log — requested/readback/
applied values, payload bytes, the Before/Fixed pair, and the checker
summary. Nothing is typed by hand.

## What to take into your own driver

- Never change a devctl payload layout without changing the command
  code (or versioning the payload). Same code + new layout = silent
  corruption with a successful return value.
- A readback of stored bytes proves storage, not application. Probe
  the applied state.
- Gate upgrades on both checks: ABI layout diff in CI, and a
  client×driver matrix on the target (QEMU is enough) before release.
