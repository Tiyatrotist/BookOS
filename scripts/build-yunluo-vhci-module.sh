#!/usr/bin/env bash
# Build the VHCI transport module against the exact validated BookOS kernel.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
KERNEL_DIR="${BOOKOS_KERNEL_DIR:-$ROOT_DIR/kernel/upstream/kernel_xiaomi-yunluo}"
KERNEL_OUT="${BOOKOS_KERNEL_OUT:-$ROOT_DIR/kernel/android-build/out/bookos-target-validation}"
MODULE_OUT="${BOOKOS_VHCI_OUT:-$ROOT_DIR/out/ui-modules/kbuild}"
DESTINATION="$ROOT_DIR/out/ui-modules/hci_vhci.ko"
TOOLCHAIN="${BOOKOS_TOOLCHAIN:-$ROOT_DIR/kernel/android-build/prebuilts-master/clang/host/linux-x86/clang-r416183b/bin}"
JOBS="${JOBS:-8}"

need() { [ -e "$1" ] || { echo "missing $2: $1" >&2; exit 1; }; }
need "$KERNEL_DIR/scripts/config" "yunluo kernel source (set BOOKOS_KERNEL_DIR=)"
need "$KERNEL_OUT/.config" "validated kernel build output (set BOOKOS_KERNEL_OUT= or run scripts/build-kernel.sh build)"
need "$KERNEL_OUT/Module.symvers" "Module.symvers of the validated kernel build"
need "$TOOLCHAIN/clang" "Android clang r416183b toolchain directory (set BOOKOS_TOOLCHAIN=)"
export PATH="$TOOLCHAIN:$PATH"
"$TOOLCHAIN/clang" --version | grep -q 'based on r416183b) clang version 12.0.5' || {
    echo "clang in $TOOLCHAIN is not Android clang 12.0.5 r416183b; the module ABI would not match" >&2
    exit 1
}

rm -rf "$MODULE_OUT"
mkdir -p "$MODULE_OUT" "$(dirname "$DESTINATION")"
cp "$KERNEL_OUT/.config" "$MODULE_OUT/.config"
"$KERNEL_DIR/scripts/config" --file "$MODULE_OUT/.config" \
    --module BT_HCIVHCI

MAKE_ARGS=(
  -C "$KERNEL_DIR" "O=$MODULE_OUT" ARCH=arm64
  CROSS_COMPILE=aarch64-linux-gnu- CROSS_COMPILE_COMPAT=arm-linux-gnueabi-
  LLVM=1 LLVM_IAS=1 HOSTCC=gcc HOSTCXX=g++
  BRANCH=android12-5.10 KMI_GENERATION=9
  PYTHON=python3 PYTHON3=python3
  HOSTCFLAGS= HOSTCXXFLAGS= HOSTLDFLAGS=
  KCFLAGS=-D__ANDROID_COMMON_KERNEL__
)

make "${MAKE_ARGS[@]}" olddefconfig modules_prepare
cp "$KERNEL_OUT/Module.symvers" "$MODULE_OUT/Module.symvers"
make "${MAKE_ARGS[@]}" -j"$JOBS" M=drivers/bluetooth modules

MODULE="$MODULE_OUT/drivers/bluetooth/hci_vhci.ko"
test -s "$MODULE"
EXPECTED_RELEASE="$(make -s "${MAKE_ARGS[@]}" kernelrelease)"
ACTUAL_VERMAGIC="$(modinfo -F vermagic "$MODULE")"
case "$ACTUAL_VERMAGIC" in
  "$EXPECTED_RELEASE "*) ;;
  *)
    echo "VHCI vermagic mismatch: $ACTUAL_VERMAGIC" >&2
    exit 1
    ;;
esac
cp "$MODULE" "$DESTINATION"
sha256sum "$DESTINATION"
modinfo -F vermagic "$DESTINATION"
