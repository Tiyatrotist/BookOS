#!/bin/sh
# Build the Android-side (Bionic) PipeWire FIFO -> tinyalsa speaker bridge.
#
# It runs outside the Debian chroot and links the device's own libtinyalsa.so,
# so it needs inputs that are not in this repository. Set them in the
# environment or in the gitignored config/device.local.conf:
#   ANDROID_NDK_ROOT  Android NDK r26d (26.3.11579264). A Linux NDK, or the
#                     Windows NDK used through WSL interop (clang.exe).
#   TINYALSA_DIR      include/tinyalsa/asoundlib.h from AOSP external/tinyalsa
#                     plus libtinyalsa.so pulled from the tablet
#                     (/system/lib64/libtinyalsa.so), at lib/ or at the top.
# With the Windows NDK r26d this reproduces the shipped binary byte for byte.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
conf() { sed -n "s/^$1=//p" "$ROOT/config/device.local.conf" 2>/dev/null | tail -n 1 | tr -d "\"'"; }
NDK=${ANDROID_NDK_ROOT:-$(conf ANDROID_NDK_ROOT)}
TINYALSA_DIR=${TINYALSA_DIR:-$(conf TINYALSA_DIR)}
API=${ANDROID_API:-29}
OUTPUT=${OUTPUT:-"$ROOT/out/ui-audio/bookos-audio-bridge"}

fail() { echo "$*" >&2; exit 1; }
[ -n "$NDK" ] || fail "set ANDROID_NDK_ROOT (env or config/device.local.conf) to an NDK r26d"
[ -n "$TINYALSA_DIR" ] || fail "set TINYALSA_DIR (env or config/device.local.conf); see the header of this script"
CC="$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/clang"
[ -x "$CC" ] || CC="$NDK/toolchains/llvm/prebuilt/windows-x86_64/bin/clang.exe"
[ -e "$CC" ] || fail "no NDK clang under $NDK/toolchains/llvm/prebuilt/{linux,windows}-x86_64"
grep -qs 'Pkg.Revision = 26.3.11579264' "$NDK/source.properties" || \
    echo "warning: NDK is not r26d; the binary will differ from the shipped one" >&2
HEADER="$TINYALSA_DIR/include/tinyalsa/asoundlib.h"
LIB="$TINYALSA_DIR/lib/libtinyalsa.so"
[ -e "$LIB" ] || LIB="$TINYALSA_DIR/libtinyalsa.so"
[ -e "$HEADER" ] || fail "missing tinyalsa header: $HEADER"
[ -e "$LIB" ] || fail "missing device libtinyalsa.so under $TINYALSA_DIR"
command -v file >/dev/null || fail "missing host tool: file"
mkdir -p "$(dirname "$OUTPUT")"

# Build in a private staging directory with relative paths: clang records the
# source name in the symbol table, and clang.exe cannot take /home/... paths.
STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT
mkdir -p "$STAGE/include/tinyalsa"
cp "$HEADER" "$STAGE/include/tinyalsa/asoundlib.h"
cp "$LIB" "$STAGE/libtinyalsa.so"
cp "$ROOT/device/yunluo/audio/bookos-audio-bridge.c" "$STAGE/"
(cd "$STAGE" && "$CC" --target=aarch64-linux-android"$API" -O2 -Wall -Wextra -Werror \
    -Iinclude bookos-audio-bridge.c -L. -ltinyalsa -o bookos-audio-bridge)

TYPE=$(file -b "$STAGE/bookos-audio-bridge")
case "$TYPE" in
    *'ARM aarch64'*'interpreter /system/bin/linker64'*) ;;
    *) fail "unexpected output type for $OUTPUT: $TYPE" ;;
esac
cp "$STAGE/bookos-audio-bridge" "$OUTPUT.tmp"
mv -f "$OUTPUT.tmp" "$OUTPUT"
sha256sum "$OUTPUT"
