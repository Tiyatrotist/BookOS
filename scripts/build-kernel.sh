#!/usr/bin/env bash
# Build only: never access a device or install a kernel on the host.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
KERNEL_DIR="$ROOT_DIR/kernel/upstream/kernel_xiaomi-yunluo"
TOOLCHAIN="$ROOT_DIR/kernel/android-build/prebuilts-master/clang/host/linux-x86/clang-r416183b/bin"
OUT_DIR="${BOOKOS_KERNEL_OUT:-$ROOT_DIR/kernel/android-build/out/bookos-target-validation}"
JOBS="${JOBS:-8}"
ACTION="${1:-build}"

case "$ACTION" in
  configure|build) ;;
  *) echo "Usage: $0 [configure|build]" >&2; exit 2 ;;
esac
[[ "$JOBS" =~ ^[1-9][0-9]*$ ]] || { echo 'JOBS must be a positive integer' >&2; exit 2; }
export PATH="$TOOLCHAIN:$PATH"
VERSION="$("$TOOLCHAIN/clang" --version)"
if [[ "$VERSION" != *"based on r416183b) clang version 12.0.5"* ]]; then
  echo "Expected Android clang-r416183b (12.0.5)" >&2
  exit 1
fi
printf '%s\n' "$VERSION"
XZ_TOOL="$(command -v xz || true)"
if [[ -z "$XZ_TOOL" ]]; then
  XZ_TOOL="$ROOT_DIR/kernel/android-build/prebuilts/build-tools/linux-x86/bin/xz"
fi
if [[ ! -x "$XZ_TOOL" ]]; then
  echo 'xz is required (install xz-utils or restore the Android build-tools prebuilt).' >&2
  exit 1
fi
mkdir -p "$OUT_DIR"
OUT_DIR="$(realpath "$OUT_DIR")"

# This 5.10 Kbuild derives --target from CROSS_COMPILE, not CLANG_TRIPLE.
# Pass the same arguments to Kconfig and compilation. HOSTCC/HOSTCXX must be
# command-line overrides because LLVM=1 otherwise selects Android host Clang.
MAKE_ARGS=(
  -C "$KERNEL_DIR" "O=$OUT_DIR" ARCH=arm64
  CROSS_COMPILE=aarch64-linux-gnu- CROSS_COMPILE_COMPAT=arm-linux-gnueabi-
  LLVM=1 LLVM_IAS=1 HOSTCC=gcc HOSTCXX=g++
  BRANCH=android12-5.10 KMI_GENERATION=9
  PYTHON=python3 PYTHON3=python3
  "XZ=$XZ_TOOL"
  HOSTCFLAGS= HOSTCXXFLAGS= HOSTLDFLAGS=
  KCFLAGS=-D__ANDROID_COMMON_KERNEL__
)

if [[ "$ACTION" == configure || ! -f "$OUT_DIR/.config" ]]; then
  if [[ -f "$OUT_DIR/.config" ]]; then
    cp -p "$OUT_DIR/.config" "$OUT_DIR/.config.before-configure.$(date +%s%N)"
  fi
  # Merge in the output directory; do not generate a defconfig in the source.
  (cd "$OUT_DIR" && KCONFIG_CONFIG="$OUT_DIR/.config" \
    "$KERNEL_DIR/scripts/kconfig/merge_config.sh" -m \
    "$KERNEL_DIR/arch/arm64/configs/gki_defconfig" \
    "$KERNEL_DIR/arch/arm64/configs/yunluo_gki.fragment")
fi
make "${MAKE_ARGS[@]}" olddefconfig

# Do not silently fall back to generic KASAN or disable LTO/CFI.
for symbol in ARM64_AS_HAS_MTE ARM64_MTE KASAN KASAN_HW_TAGS HAS_LTO_CLANG LTO_CLANG_THIN CFI_CLANG; do
  if ! grep -qx "CONFIG_${symbol}=y" "$OUT_DIR/.config"; then
    echo "Required CONFIG_${symbol}=y is missing in $OUT_DIR/.config" >&2
    exit 1
  fi
  echo "CONFIG_${symbol}=y"
done

if [[ "$ACTION" == build ]]; then
  make "${MAKE_ARGS[@]}" -j"$JOBS" Image Image.gz dtbs modules
  echo "Kernel, DTBs and in-tree modules built in $OUT_DIR"
  echo 'External MediaTek modules and device boot/flash testing are not included.'
fi
