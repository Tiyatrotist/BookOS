# Yunluo controlled boot release candidate

The offline gate result is **READY FOR CONTROLLED BOOT TEST**. This means the RC
and rollback inputs are internally complete. It does not authorize a write. A
future test must begin with the separate read-only inspection phase and must
abort unless the serial equals `BOOKOS_DEVICE_SERIAL` (gitignored
`config/device.local.conf`), the product is `yunluo`, the bootloader reports
`unlocked: yes` and is not in userspace fastbootd, and both A/B slots and
recovery inputs match this report.

No device operation was performed while producing this result.

## Three distinct signature layers

The version-4 boot header's `signature_size` field only locates the optional GKI
`boot_signature` blob. The stock value is 4096 bytes. AOSP `avbtool info_image`
parses that blob as an AVB-formatted SHA256_RSA4096 signature with a hash
descriptor covering 20,996,096 bytes of the GKI boot payload.

This GKI signature is a certification artifact for the kernel and generic
ramdisk. AOSP explicitly says it is checked by `VtsSecurityAvbTest` and is not
part of device-specific Verified Boot. It does not authorize the boot partition
to the yunluo bootloader. The RC intentionally has `signature_size = 0`; this
loses GKI/VTS certification but is not, by itself, a bootloader rejection.

The stock boot partition separately has an AVB footer. It uses SHA256_RSA2048,
covers the complete 21,000,192-byte v4 payload including the GKI signature, and
is authorized through the top-level `vbmeta` chain descriptor for `boot` at
rollback location 3. This is the device-specific boot authorization layer.

Finally, MediaTek secure boot authenticates earlier boot stages such as LK. It
is separate from both the GKI signature and Android partition AVB. The stock LK
contains the MediaTek AVB integration path `app/mt_boot/avb/load_vfy_boot.c`,
the four verified-boot states, and libavb error handling. It contains no GKI
`boot_signature` parser identifier.

Primary references:

- <https://source.android.com/docs/core/architecture/bootloader/boot-image-header>
- <https://source.android.com/docs/core/architecture/partitions/generic-boot>
- <https://android.googlesource.com/platform/external/avb/+/master/README.md>

## Exact AVB failures for the RC

All stock vbmeta image flags and all hash/hashtree descriptor flags are zero.
Top-level `vbmeta` chains `vbmeta_system`, `boot`, and `vbmeta_vendor` at rollback
locations 2, 3, and 4 respectively. It also directly contains the signed
`vendor_boot` hash descriptor.

The gate recalculates the stock descriptors against the RC bytes. Both expected
failures are saved in `candidate-avb-failures.json`:

- Boot RC has no AVB footer, so the chained `boot` public key cannot authorize
  it. Its padded candidate digest also differs from the stock boot descriptor.
- Vendor_boot RC differs in both DTB and vendor ramdisk. Its calculated digest
  differs from the vendor_boot digest embedded in signed top-level `vbmeta`.
  The algorithm-`NONE` footer in stock vendor_boot is irrelevant to this result;
  top-level vbmeta still fixes the payload digest.

Changing only boot requires a new boot AVB footer signed by the private key for
the already chained boot public key if the device is locked. A fresh GKI
signature is additionally needed for GKI certification, not for device AVB.
Changing vendor_boot, including either its DTB or ramdisk, requires changing the
top-level descriptor and signing top-level vbmeta with the OEM root key. Changing
vendor or other partitions protected by child vbmeta requires updating and
signing the corresponding child vbmeta. Changing a chain public key or any
top-level descriptor always requires a new OEM-root signature.

No stock signature was copied and no fake-valid metadata was generated.

## Unlocked behavior

The stock yunluo LK identifies product `yunluo`, embeds libavb, exposes
`unlocked`, and contains orange/yellow/red/green verified-boot states. Android's
libavb contract requires an unlocked integration to pass
`AVB_SLOT_VERIFY_FLAGS_ALLOW_VERIFICATION_ERROR`. Signature, public-key, and
rollback errors then remain reported but are non-fatal, and the kernel receives
the orange/unlocked verified-boot state. Locked mode treats these errors as
fatal.

The controlled strategy therefore keeps stock vbmeta unchanged and is valid
only when the read-only phase reports `unlocked: yes`. A locked result is an
immediate stop; this project has no OEM keys and will not disable verification.

## Integrated vendor RC

The RC is rebuilt from stock vendor_boot in memory. The stock CPIO is never
extracted onto a filesystem. Three narrowly scoped modules are replaced before
the archive is deterministically repacked as legacy LZ4:

- `lib/modules/leds-mtk-disp.ko` removes the unavailable hard gateic metadata
  edge while retaining the source-level weak fallback;
- `lib/modules/leds-mtk.ko` sends standard desktop brightness writes directly
  to the panel while retaining the vendor notification path;
- `lib/modules/mt6358_battery.ko` keeps the real `battery` supply and all BMS
  properties, but stops advertising the fuel-gauge-only `bms` endpoint as a
  second system battery.

The stock module metadata files are preserved because their existing dependency
closure already contains every direct dependency. The replacement BMS module
adds no imports; every retained imported symbol CRC and its dependency list are
identical to stock.

The replacement module SHA-256 values are
`335c46996a3cc4b564c93b393daa8edc13df8e61999cc53da942fb722417dd4f`
for the display LED driver,
`49c7bf5388adfbdf3d07b32823be5e2754ffed7323d1fc6c1d7deb99b834f20d`
for the standard brightness path, and
`2e2580ab2eaa410e9ac4665ec1d76adc2805885c14f682032798402ae9587125`
for the BMS driver. After parsing the finished vendor_boot RC again and
combining it with freshly extracted stock vendor_dlkm, the gate reports 343/343
direct checks and 343/343 dependency-closure checks.

## Minimum-write comparison

| Candidate set | Broken verification | Decision |
|---|---|---|
| boot only | boot footer/signature | Rejected: leaves all required vendor module replacements behind and cannot pass the module gate |
| boot + vendor_boot | boot authorization and top-level vendor_boot hash | Selected: two payload partitions, stock vbmeta unchanged, unlocked-only orange boot |
| boot + vendor_boot + vbmeta | OEM top-level signature/root of trust | Rejected: adds a critical write and provides no benefit while unlocked; impossible to make locked-valid without OEM key |

The selected strategy changes only boot and vendor_boot on one later test slot.
It preserves the other known-good slot and all stock vbmeta images. Because the
yunluo boot command is unavailable, there is no RAM-boot shortcut.

## Non-writing boot capability

The stock `lk.img` fastboot command registry contains `getvar:`, `continue`,
`set_active:`, `download:`, and `erase:` plus its `unknown command` handler. It
does not contain or register a `boot` command token. This is device-specific
static evidence that `fastboot boot` is unsupported; an earlier unknown-command
response would be consistent with this registry and is treated as a final
capability result. The RAM-boot route is closed and must not be retried.

## Safe device inspection phase

`scripts/inspect-yunluo-fastboot-readonly.sh` contains only explicit `getvar`
queries. It reads serial, is-userspace, product, lock/security state, current slot, both slots' success,
unbootable and retry values, slot support, and exact boot/vendor_boot/vbmeta
partition sizes. It does not use the broad `getvar all` query and contains no
write, slot-change, boot, continue, or reboot operation. Stored rollback indexes
are not exposed by this yunluo getvar table and cannot be claimed as inspected.

The future phase must abort unless the serial matches `BOOKOS_DEVICE_SERIAL`,
is-userspace is not `yes`, product is yunluo, unlocked is yes, slot count
is two, one slot is currently successful, and all partition sizes match the
offline scatter values. The script was prepared but was not run in this task.

## Recovery boundary

Before any later write, verify the hashes of stock boot, vendor_boot, dtbo,
vbmeta, vbmeta_system, vbmeta_vendor, super, rescue, and the stock scatter file.
Preserve one successful stock slot. On a failed trial, stop after bootloader
fallback to that slot. If fallback does not occur, use the separately authorized
stock rescue/bootloader recovery path and restore the exact stock boot and
vendor_boot pair. No preloader or LK change belongs in this kernel test.

Run the offline gate with:

```text
scripts/bookos_preflight.py gate --offline <offline-analysis> --out <new-output-directory>
```

Exit status 0 now means the RC, module integration, validation model, inspection
plan, minimum-write strategy, hashes, and recovery inputs are complete. It does
not perform or authorize device operations.
