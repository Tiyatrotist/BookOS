# BookOS offline boot integration

This workflow analyzes the pinned Xiaomi `yunluo` stock image set and the
already validated BookOS kernel build. It never communicates with a device,
loads a module, mounts an image, modifies a stock file, or creates AVB-disable
metadata.

## Prerequisites

- the stock `OS1.0.8.0.ULYTRXM` images under `stock/`;
- the kernel output under `kernel/android-build/out/bookos-target-validation`;
- Python 3, `lz4`, `fdtoverlay`, and `fsck.erofs` from `erofs-utils`;
- the existing AOSP `avbtool` under `kernel/android-build/prebuilts`.

Debian package example:

```sh
sudo apt install erofs-utils lz4 device-tree-compiler
```

`BOOKOS_FSCK_EROFS=/path/to/fsck.erofs` can select another read-only EROFS
checker. The current workstation also has an ignored local copy in
`kernel/android-build/host-tools`; this is not committed.

## Run

Use a new output directory every time. Inputs are checked against
`config/boot-inputs.lock.json` before output is created.

```sh
./scripts/bookos_boot.py inspect --out kernel/android-build/out/boot-offline-001
```

`inspect` produces evidence and analysis images and returns success if the
pipeline ran. It does not mean that the image is safe to use on a device.

For automation, `gate` performs the same work but returns a nonzero status while
any blocker remains:

```sh
./scripts/bookos_boot.py gate --out kernel/android-build/out/boot-gate-001
```

The current result is expected to fail the gate. Do not turn this into a green
check by suppressing blockers.

## What the pipeline checks

- stock boot and vendor_boot header-v4 layout and bounds;
- stock ramdisk compression and traversal-safe `newc` CPIO parsing;
- embedded AVB signatures and top-level chained public-key relationships;
- scatter-file A/B partition sizes;
- primary/backup liblp geometry and slot-0 metadata checksums;
- read-only extraction and integrity checking of vendor_dlkm and odm_dlkm;
- stock vendor module architecture, vermagic flags, imported symbol CRCs,
  namespaces, unresolved symbols, duplicate built-in exports, dependencies, and
  module-load lists against the new kernel;
- Android DT-table bounds, raw FDT bounds, and application of the stock DTBO to
  both the stock and new base DTBs;
- ARM64 kernel magic, component byte identity after repacking, partition size,
  and absence of copied stale signatures.

Module CRC checks are necessary but are not a complete runtime ABI proof. They
cannot establish CFI type compatibility, unchanged semantics, hardware behavior,
or the result of loading modules on the device.

## Analysis artifacts

`boot-analysis-UNSIGNED.img` uses the new Image.gz and byte-identical stock boot
ramdisk. It has header v4 but deliberately has no copied GKI boot signature and
no AVB footer.

`vendor_boot-new-dtb-analysis-UNSIGNED.img` uses the byte-identical stock vendor
ramdisk/table/bootconfig and a newly wrapped Android DT-table containing the new
DTB. It deliberately has no copied AVB footer.

Both files are for offline inspection. Their names, report status, and nonzero
gate result are intentional. They are not boot-approved or flash-approved.

The baseline A/B partition sizes are 64 MiB for both boot and vendor_boot and
32 MiB for dtbo. The stock top-level vbmeta chains boot, vbmeta_system, and
vbmeta_vendor. It also tracks vendor_boot and the DLKM logical partitions. A
changed boot or vendor_boot therefore needs a signing/trust policy appropriate
for the device state; reusing a stock digest or signature is invalid.

References:

- [Android boot image header](https://source.android.com/docs/core/architecture/bootloader/boot-image-header)
- [Android vendor boot partitions](https://source.android.com/docs/core/architecture/partitions/vendor-boot-partitions)
- [Android vendor module guidelines](https://source.android.com/docs/core/architecture/kernel/vendor-module-guidelines)
- [Android Verified Boot](https://android.googlesource.com/platform/external/avb/+/master/README.md)
- [AOSP liblp metadata format](https://android.googlesource.com/platform/system/core/+/refs/heads/main/fs_mgr/liblp/include/liblp/metadata_format.h)
