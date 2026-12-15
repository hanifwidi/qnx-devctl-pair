# devctl-pair — catch silent QNX devctl compatibility failures

A `devctl()` call can return success, and a readback can return exactly
what the client sent, while the driver applied something else — because
client and driver disagree on the payload layout and the command code
never changed. **devctl-pair** catches that before release:

1. **ABI checker** (`tools/abi_check.py`) — diffs two versions of a
   devctl payload struct (field offsets, order, size, types), predicts
   silent-mismatch risk, cross-checks offsets against a compiled
   `offsetof()` probe and compile-checks with `qcc -Vgcc_ntox86_64`.
2. **Live matrix** (`tools/run_matrix.py`) — runs client v1/v2 ×
   driver v1/v2 on a real QNX 8.0 QEMU guest, twice per combination,
   comparing Requested vs Read Back vs **Actually Applied**.
3. **HTML report** (`report/generate_report.py` → `report/index.html`)
   — parsed from the raw guest log, including the Before/Fixed pair.

## Proof it runs on QNX (not a mock)

- Target: **QNX 8.0.0** (`QNX noname 8.0.0 2026/10/30-09:10:05EDT
  x86pc x86_64`), mkqnximage QEMU x86_64 guest, TCG emulation, 2 GB RAM.
- Toolchain: QNX SDP 8.0, `qcc -Vgcc_ntox86_64` (see `build.sh`).
- Driver: real QNX resource manager (`resmgr_attach`, `io_devctl`)
  serving `/dev/audiovol`; client uses `devctl()` with
  `__DIOTF`/`__DIOF`-encoded commands (`src/common.h`).
- Raw guest output: `evidence/matrix-raw-2026-12-14.txt`;
  terminal capture: `evidence/terminal-capture.png`;
  first native proof (12 Dec): `evidence/native-proof-2026-12-12.txt`.

Matrix result, 14 Dec 2026, each combination run twice, identical:

| Client | Driver | Requested | Read back | Applied | Verdict |
|---|---|---|---|---|---|
| v1 | v1 | left=20 right=80 (`14 00 50 00`) | 20/80, rc=0 | 20/80 | PASS |
| v1 | v2 | left=20 right=80 (`14 00 50 00`) | 20/80, rc=0 | **80/20** | SILENT-MISMATCH caught |
| v2 | v1 | left=20 right=80 (`50 00 14 00 00 00 00 00`) | 20/80, rc=0 | **80/20** | SILENT-MISMATCH caught |
| v2 | v2 | left=20 right=80 (`50 00 14 00 00 00 00 00`) | 20/80, rc=0 | 20/80 | PASS (the fix) |

## Quick start

```sh
source ~/qnx800/qnxsdp-env.sh   # QNX SDP 8.0
./build.sh                      # client_v1/v2, driver_v1/v2 via qcc
python3 tools/abi_check.py headers/v1/audiovol.h headers/v2/audiovol.h  # exit 2
python3 tests/test_abi_check.py                                          # 10 passed
python3 tools/run_matrix.py --image-dir ~/qnxvm2 --log evidence/matrix-raw.txt
python3 report/generate_report.py evidence/matrix-raw.txt
```

Without an argument, the generator reads the archived 14 December guest log that backs this submission; pass your own log path to report your run.

Full from-scratch walkthrough (myQNX → SDP → QEMU image → matrix):
[codelab/the-round-trip-that-lied.md](codelab/the-round-trip-that-lied.md).

## Layout

- `src/` — `common.h` (layouts + command codes), `client.c`, `driver.c`
  (build with `-DLAYOUT=1|2`)
- `headers/v1|v2/audiovol.h` — payload definitions the checker diffs
- `tools/` — `abi_check.py`, `run_matrix.py`
- `report/` — HTML report generator + generated report
- `tests/` — host unit tests for the checker
- `codelab/` — step-by-step tutorial
- `evidence/` — raw QEMU guest logs and terminal capture

## License

MIT — see [LICENSE](LICENSE).
