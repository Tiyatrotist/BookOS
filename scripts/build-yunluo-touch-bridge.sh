#!/bin/sh
# Cross-build the AArch64 glibc touch bridge used by the Plasma X11 fallback
# (bookos-gui.sh refuses to start without /usr/local/sbin/bookos-touch-bridge).
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
SYSROOT=${SYSROOT:-"$ROOT/build/rootfs"}
CLANG=${CLANG:-"$ROOT/kernel/android-build/prebuilts-master/clang/host/linux-x86/clang-r416183b/bin/clang"}
OUTPUT=${OUTPUT:-"$ROOT/out/ui-tools/bookos-touch-bridge"}

need() { [ -e "$1" ] || { echo "missing $2: $1" >&2; exit 1; }; }
for tool in file sha256sum; do
    command -v "$tool" >/dev/null || { echo "missing host tool: $tool" >&2; exit 1; }
done
need "$CLANG" "Android clang r416183b (set CLANG=)"
need "$SYSROOT/usr/include/linux/uinput.h" \
    "ARM64 Debian sysroot with linux-libc-dev (set SYSROOT= or run: sudo ./scripts/build.sh bootstrap-rootfs)"
mkdir -p "$(dirname "$OUTPUT")"

TMP="$OUTPUT.tmp"
trap 'rm -f "$TMP"' EXIT
# PIE matches the binary originally compiled on the device with Debian gcc.
"$CLANG" --target=aarch64-linux-gnu --sysroot="$SYSROOT" -fuse-ld=lld \
    -O2 -Wall -Wextra -Werror -fPIE -pie \
    "$ROOT/device/yunluo/bookos-touch-bridge.c" -o "$TMP"

TYPE=$(file -b "$TMP")
case "$TYPE" in
    *'ELF 64-bit LSB pie executable, ARM aarch64'*'interpreter /lib/ld-linux-aarch64.so.1'*) ;;
    *) echo "unexpected output type for $OUTPUT: $TYPE" >&2; exit 1 ;;
esac
mv -f "$TMP" "$OUTPUT"
sha256sum "$OUTPUT"
