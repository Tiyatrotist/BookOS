#!/bin/sh
# Cross-build the AArch64 MTK display-PQ neutralization helper.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
SYSROOT=${SYSROOT:-"$ROOT/build/rootfs"}
CLANG=${CLANG:-"$ROOT/kernel/android-build/prebuilts-master/clang/host/linux-x86/clang-r416183b/bin/clang"}
OUTPUT=${OUTPUT:-"$ROOT/out/ui-tools/bookos-mtk-pq-bypass"}

test -x "$CLANG"
test -f "$SYSROOT/usr/include/sys/ioctl.h"
mkdir -p "$(dirname "$OUTPUT")"

"$CLANG" --target=aarch64-linux-gnu --sysroot="$SYSROOT" -fuse-ld=lld \
    -O2 -Wall -Wextra -Werror \
    "$ROOT/device/yunluo/bookos-mtk-pq-bypass.c" -o "$OUTPUT"

file "$OUTPUT" | grep -q 'ELF 64-bit LSB executable, ARM aarch64'
sha256sum "$OUTPUT"
