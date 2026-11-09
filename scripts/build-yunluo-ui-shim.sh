#!/bin/sh
# Cross-build the small AArch64 KWin/QPainter output-transform shim.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
SYSROOT=${SYSROOT:-"$ROOT/build/rootfs"}
CLANG=${CLANG:-"$ROOT/kernel/android-build/prebuilts-master/clang/host/linux-x86/clang-r416183b/bin/clang++"}
QT_HEADERS=${QT_HEADERS:-"$ROOT/work/qt6-dev-arm64/root/usr/include/aarch64-linux-gnu/qt6"}
OUTPUT=${OUTPUT:-"$ROOT/out/ui-shim/libbookos-kwin-transform.so"}

test -x "$CLANG"
test -f "$QT_HEADERS/QtGui/qpainter.h"
test -f "$SYSROOT/usr/include/aarch64-linux-gnu/c++/14/bits/c++config.h"
mkdir -p "$(dirname "$OUTPUT")"

"$CLANG" --target=aarch64-linux-gnu --sysroot="$SYSROOT" -fuse-ld=lld \
    -shared -fPIC -O2 -std=c++17 -DQT_NO_VERSION_TAGGING \
    -I"$QT_HEADERS" -I"$QT_HEADERS/QtCore" -I"$QT_HEADERS/QtGui" \
    -I"$SYSROOT/usr/include/aarch64-linux-gnu" \
    -isystem "$SYSROOT/usr/include/c++/14" \
    -isystem "$SYSROOT/usr/include/aarch64-linux-gnu/c++/14" \
    "$ROOT/device/yunluo/kwin-qpainter-output-transform.cpp" \
    -o "$OUTPUT" -ldl

file "$OUTPUT" | grep -q 'ELF 64-bit LSB shared object, ARM aarch64'
readelf -Ws "$OUTPUT" | grep -q '_ZN8QPainter9setWindowERK5QRect'
readelf -Ws "$OUTPUT" | grep -q 'libinput_event_touch_get_x_transformed'
readelf -Ws "$OUTPUT" | grep -q 'libinput_event_touch_get_y_transformed'
sha256sum "$OUTPUT"
