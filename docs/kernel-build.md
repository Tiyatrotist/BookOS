# Redmi Pad kernel build on WSL

Run from the BookOS checkout:

```sh
./scripts/build-kernel.sh configure
./scripts/build-kernel.sh build
```

The script uses `kernel/upstream/kernel_xiaomi-yunluo` and the existing Android
`clang-r416183b` (12.0.5) under `kernel/android-build/prebuilts-master`. Debian GCC
and G++ build host utilities. The default parallelism is eight jobs; override it
with `JOBS=4 ./scripts/build-kernel.sh build` if necessary.
If Debian has no `xz`, the script uses the existing Linux Android build-tools
prebuilt for kernel header compression; no system package installation is needed.
The legacy `PYTHON` make variable is explicitly set to `python3`, including the
ThinLTO initcall-order helper, so Debian does not need a `python` alias.

Output is isolated in `kernel/android-build/out/bookos-target-validation`.
Set `BOOKOS_KERNEL_OUT` to use another output directory. `configure` merges the
current `gki_defconfig` and `yunluo_gki.fragment`, backing up any existing config
in that output directory. `build` configures automatically if no config exists;
otherwise it resolves and checks the existing config. Run `configure` again after
changing either input fragment. Existing Android build outputs are untouched.

The build produces `arch/arm64/boot/Image`, `Image.gz`, DTBs and in-tree `.ko`
modules. It does not install modules, create or flash Android boot images, access
ADB/fastboot, change partitions, or reboot any device.

## Target triple and Kconfig

This kernel's top-level Makefile derives Clang's `--target` from
`CROSS_COMPILE`. `ARCH=arm64` selects kernel sources but does not by itself select
the Clang target in this tree. `CLANG_TRIPLE` is not consumed by that Makefile.
The build script supplies these arguments to both configuration and compilation:

```text
ARCH=arm64
CROSS_COMPILE=aarch64-linux-gnu-
CROSS_COMPILE_COMPAT=arm-linux-gnueabi-
LLVM=1
LLVM_IAS=1
HOSTCC=gcc
HOSTCXX=g++
KCFLAGS=-D__ANDROID_COMMON_KERNEL__
BRANCH=android12-5.10
KMI_GENERATION=9
```

With Android Clang 12.0.5, the assembler probe
`.arch armv8.5-a+memtag; stgm xzr,[x0]` fails for the default x86 target and passes
with `--target=aarch64-linux-gnu`. This determines `ARM64_AS_HAS_MTE`, which gates
`ARM64_MTE` together with the other ARM64 prerequisites. MTE makes hardware-tag
KASAN available. When KASAN is enabled, `HAS_LTO_CLANG` requires `KASAN_HW_TAGS`;
generic and software-tag KASAN do not satisfy that condition in this tree.

`HAS_LTO_CLANG` also explicitly requires `LLVM=1`, `LLVM_IAS=1`, compatible LLVM
tools and the other conditions in `arch/Kconfig`. Unsetting `LLVM` to fix host
compilation therefore disables LTO even when target Clang is selected manually.
Command-line `HOSTCC=gcc HOSTCXX=g++` solves the host issue without disabling LLVM.

The script checks that MTE, hardware-tag KASAN, ThinLTO and CFI all remain enabled,
and stops rather than silently building a weakened configuration. No kernel
Makefile or Kconfig dependency is patched or bypassed.

The legacy Android `build.config.yunluo.bookos` also keeps LLVM enabled. If using
Android's `build/build.sh` directly, supply `HOSTCC=gcc HOSTCXX=g++` as command-line
arguments: its LLVM branch overwrites the host compiler shell variables. Prefer
the BookOS script above for this build-only validation.

Reference: [Linux 5.10 Clang/LLVM build documentation](https://www.kernel.org/doc/html/v5.10/kbuild/llvm.html).

## Limits

The external `mediatek-modules` source tree referenced by the vendor Android
configuration is absent from the current checkout. GPU, Wi-Fi and other external
vendor modules are not covered by this build. A successful compile does not
establish device bootability, stock module ABI compatibility or working hardware.
Enabled MTE/KASAN configuration also does not establish that the target CPU has
hardware MTE support. Device validation requires a separate, explicitly approved
procedure.
