#!/system/bin/sh
# Only explicit UI confirmation invokes this helper. No force reboot/slot edit.
set -eu
ACTION=${1:-}
EXPECTED_BOOT=${2:-}
case "$ACTION" in check|reboot|poweroff) ;; *) exit 64 ;; esac
BOOKOS_SERIAL=$(cat /data/local/tmp/bookos-device-serial 2>/dev/null || cat /mnt/android-data/local/tmp/bookos-device-serial 2>/dev/null || true)
case "$BOOKOS_SERIAL" in *[!A-Za-z0-9]*) BOOKOS_SERIAL= ;; esac
[ -n "$BOOKOS_SERIAL" ]
[ "$(getprop ro.serialno)" = "$BOOKOS_SERIAL" ]
[ "$(getprop ro.product.vendor.device)" = yunluo ]
[ "$(getprop ro.boot.slot_suffix)" = _a ]
[ "$(getprop ro.boot.flash.locked)" = 0 ]
grep -q 'bookos.runtime=1' /proc/cmdline
[ "$(cat /proc/sys/kernel/random/boot_id)" = "$EXPECTED_BOOT" ]
[ -f /data/local/tmp/bookos-enable-gui ]
if [ "$ACTION" = check ]; then
    echo 'BookOS power identity and current boot gate passed'
    exit 0
fi
# The action is logged by the Debian wrapper (/var/log/bookos-power-actions.log):
# appending here as root through /data would follow a path the desktop uid owns.
# Android init remains PID 1 and owns the real mounts and shutdown lifecycle.
# Use its normal reboot interface; never syscall/force reboot or a chroot
# systemctl command that assumes Debian systemd is PID 1.
sync
case "$ACTION" in
    reboot) /system/bin/reboot ;;
    poweroff) /system/bin/reboot -p ;;
esac
