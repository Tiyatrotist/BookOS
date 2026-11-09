#!/usr/bin/env bash
# Read-only yunluo bootloader inspection. It sends only fastboot getvar queries.
set -euo pipefail

FASTBOOT_BIN="${FASTBOOT_BIN:-fastboot}"
SERIAL_ARGS=()
if [[ -n "${ANDROID_SERIAL:-}" ]]; then
  SERIAL_ARGS=(-s "$ANDROID_SERIAL")
fi

# serialno must equal BOOKOS_DEVICE_SERIAL (config/device.local.conf) and
# is-userspace must not be "yes" before any later write step is considered.
queries=(
  serialno is-userspace product version-bootloader secure unlocked current-slot slot-count
  slot-successful:a slot-successful:b slot-unbootable:a slot-unbootable:b
  slot-retry-count:a slot-retry-count:b
  has-slot:boot has-slot:vendor_boot has-slot:vbmeta
  partition-size:boot_a partition-size:boot_b
  partition-size:vendor_boot_a partition-size:vendor_boot_b
  partition-size:vbmeta_a partition-size:vbmeta_b
)

for query in "${queries[@]}"; do
  printf '\n[%s]\n' "$query"
  "$FASTBOOT_BIN" "${SERIAL_ARGS[@]}" getvar "$query" 2>&1
done
