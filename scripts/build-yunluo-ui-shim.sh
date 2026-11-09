#!/bin/sh
# Cross-build the small AArch64 KWin/QPainter output-transform shim.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
SYSROOT=${SYSROOT:-"$ROOT/build/rootfs"}
CLANG=${CLANG:-"$ROOT/kernel/android-build/prebuilts-master/clang/host/linux-x86/clang-r416183b/bin/clang++"}
QT_HEADERS=${QT_HEADERS:-"$ROOT/work/qt6-dev-arm64/root/usr/include/aarch64-linux-gnu/qt6"}
OUTPUT=${OUTPUT:-"$ROOT/out/ui-shim/libbookos-kwin-transform.so"}

need() { [ -e "$1" ] || { echo "missing $2: $1" >&2; exit 1; }; }
for tool in file readelf sha256sum; do
    command -v "$tool" >/dev/null || { echo "missing host tool: $tool" >&2; exit 1; }
done
need "$CLANG" "Android clang++ r416183b (set CLANG=)"
need "$QT_HEADERS/QtGui/qpainter.h" "ARM64 Qt 6 development headers (set QT_HEADERS=)"
need "$SYSROOT/usr/include/aarch64-linux-gnu/c++/14/bits/c++config.h" \
    "ARM64 Debian sysroot with libstdc++-14-dev (set SYSROOT=)"
mkdir -p "$(dirname "$OUTPUT")"

TMP="$OUTPUT.tmp"
trap 'rm -f "$TMP"' EXIT
"$CLANG" --target=aarch64-linux-gnu --sysroot="$SYSROOT" -fuse-ld=lld \
    -shared -fPIC -O2 -std=c++17 -DQT_NO_VERSION_TAGGING \
    -I"$QT_HEADERS" -I"$QT_HEADERS/QtCore" -I"$QT_HEADERS/QtGui" \
    -I"$SYSROOT/usr/include/aarch64-linux-gnu" \
    -isystem "$SYSROOT/usr/include/c++/14" \
    -isystem "$SYSROOT/usr/include/aarch64-linux-gnu/c++/14" \
    "$ROOT/device/yunluo/kwin-qpainter-output-transform.cpp" \
    -o "$TMP" -ldl

fail() { echo "unexpected shim output for $OUTPUT: $1" >&2; exit 1; }
file "$TMP" | grep -q 'ELF 64-bit LSB shared object, ARM aarch64' || fail "not an AArch64 shared object"
SYMBOLS=$(readelf -Ws "$TMP")
for SYMBOL in _ZN8QPainter9setWindowERK5QRect \
              libinput_event_touch_get_x_transformed \
              libinput_event_touch_get_y_transformed; do
    printf '%s\n' "$SYMBOLS" | grep -q "$SYMBOL" || fail "symbol $SYMBOL not interposed"
done
mv -f "$TMP" "$OUTPUT"
sha256sum "$OUTPUT"
