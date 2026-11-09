#!/bin/sh
# Build the Android-side (Bionic) PipeWire FIFO -> tinyalsa speaker bridge.
#
# It runs outside the Debian chroot and links the device's own libtinyalsa.so,
# so it needs inputs that are not in this repository:
#   ANDROID_NDK_ROOT  Linux Android NDK r26d (26.3.11579264); the shipped
#                     binary was built with it, API level 29.
#   TINYALSA_DIR      include/tinyalsa/asoundlib.h from AOSP external/tinyalsa
#                     matching the device, plus lib/libtinyalsa.so pulled from
#                     the tablet (/system/lib64/libtinyalsa.so) for linking.
# shortcut: not yet built end-to-end on this host (no Linux NDK or tinyalsa
# inputs here); out/ui-audio/bookos-audio-bridge is the earlier manual build.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
NDK=${ANDROID_NDK_ROOT:-}
TINYALSA_DIR=${TINYALSA_DIR:-}
API=${ANDROID_API:-29}
OUTPUT=${OUTPUT:-"$ROOT/out/ui-audio/bookos-audio-bridge"}

[ -n "$NDK" ] || { echo "set ANDROID_NDK_ROOT to a Linux NDK r26d" >&2; exit 1; }
[ -n "$TINYALSA_DIR" ] || { echo "set TINYALSA_DIR (see the header of this script)" >&2; exit 1; }
CC="$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android$API-clang"
need() { [ -e "$1" ] || { echo "missing $2: $1" >&2; exit 1; }; }
need "$CC" "NDK clang for API $API (a Windows-only NDK cannot be used from WSL)"
grep -qs 'Pkg.Revision = 26.3.11579264' "$NDK/source.properties" || \
    echo "warning: NDK is not r26d; the binary will differ from the shipped one" >&2
need "$TINYALSA_DIR/include/tinyalsa/asoundlib.h" "tinyalsa header"
need "$TINYALSA_DIR/lib/libtinyalsa.so" "device libtinyalsa.so"
command -v file >/dev/null || { echo "missing host tool: file" >&2; exit 1; }
mkdir -p "$(dirname "$OUTPUT")"

TMP="$OUTPUT.tmp"
trap 'rm -f "$TMP"' EXIT
"$CC" -O2 -Wall -Wextra -Werror -I"$TINYALSA_DIR/include" \
    "$ROOT/device/yunluo/audio/bookos-audio-bridge.c" \
    -L"$TINYALSA_DIR/lib" -ltinyalsa -o "$TMP"

TYPE=$(file -b "$TMP")
case "$TYPE" in
    *'ARM aarch64'*'interpreter /system/bin/linker64'*) ;;
    *) echo "unexpected output type for $OUTPUT: $TYPE" >&2; exit 1 ;;
esac
mv -f "$TMP" "$OUTPUT"
sha256sum "$OUTPUT"
