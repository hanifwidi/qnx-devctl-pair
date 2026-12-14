#!/bin/sh
# Build all four matrix binaries with the QNX SDP 8.0 toolchain.
set -eu
cd "$(dirname "$0")"
# shellcheck disable=SC1091
. "$HOME/qnx800/qnxsdp-env.sh" >/dev/null
mkdir -p build
for v in 1 2; do
  qcc -Vgcc_ntox86_64 -O2 -Wall -DLAYOUT=$v -o build/client_v$v src/client.c
  qcc -Vgcc_ntox86_64 -O2 -Wall -DLAYOUT=$v -o build/driver_v$v src/driver.c
done
md5sum build/client_v1 build/client_v2 build/driver_v1 build/driver_v2
