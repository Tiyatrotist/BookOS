#!/bin/sh
# Cross-build the AArch64 MTK display-PQ neutralization helper.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
SYSROOT=${SYSROOT:-"$ROOT/build/rootfs"}
CLANG=${CLANG:-"$ROOT/kernel/android-build/prebuilts-master/clang/host/linux-x86/clang-r416183b/bin/clang"}
OUTPUT=${OUTPUT:-"$ROOT/out/ui-tools/bookos-mtk-pq-bypass"}

need() { [ -e "$1" ] || { echo "missing $2: $1" >&2; exit 1; }; }
for tool in file sha256sum; do
    command -v "$tool" >/dev/null || { echo "missing host tool: $tool" >&2; exit 1; }
done
need "$CLANG" "Android clang r416183b (set CLANG=)"
# Debian multiarch keeps sys/ioctl.h under the target triplet directory.
need "$SYSROOT/usr/include/aarch64-linux-gnu/sys/ioctl.h" \
    "ARM64 Debian sysroot with libc6-dev (set SYSROOT= or run: sudo ./scripts/build.sh bootstrap-rootfs)"
mkdir -p "$(dirname "$OUTPUT")"

# Build next to the destination and move it into place only after the checks,
# so a failed build never leaves a binary that build.sh ui would package.
TMP="$OUTPUT.tmp"
trap 'rm -f "$TMP"' EXIT
"$CLANG" --target=aarch64-linux-gnu --sysroot="$SYSROOT" -fuse-ld=lld \
    -O2 -Wall -Wextra -Werror \
    "$ROOT/device/yunluo/bookos-mtk-pq-bypass.c" -o "$TMP"

file "$TMP" | grep -q 'ELF 64-bit LSB executable, ARM aarch64' || {
    echo "unexpected output type for $OUTPUT: $(file -b "$TMP")" >&2; exit 1; }
mv -f "$TMP" "$OUTPUT"
sha256sum "$OUTPUT"
