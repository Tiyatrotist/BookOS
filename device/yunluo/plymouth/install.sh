#!/bin/sh
# Install a genuine Plymouth script theme; no initramfs rebuild or flash.
set -eu
SOURCE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
[ "$(id -u)" = 0 ]
BOOKOS_SERIAL=$(cat /data/local/tmp/bookos-device-serial 2>/dev/null || cat /mnt/android-data/local/tmp/bookos-device-serial 2>/dev/null || true)
case "$BOOKOS_SERIAL" in *[!A-Za-z0-9]*) BOOKOS_SERIAL= ;; esac
[ -n "$BOOKOS_SERIAL" ]
[ "$(chroot /proc/1/root /system/bin/getprop ro.serialno)" = "$BOOKOS_SERIAL" ]
[ "$(chroot /proc/1/root /system/bin/getprop ro.product.vendor.device)" = yunluo ]
[ "$(chroot /proc/1/root /system/bin/getprop ro.boot.slot_suffix)" = _a ]
[ "$(chroot /proc/1/root /system/bin/getprop ro.boot.flash.locked)" = 0 ]
grep -q 'bookos.runtime=1' /proc/cmdline
dpkg-query -W -f='${Status}\n' plymouth | grep -qx 'install ok installed'
[ -f /usr/lib/aarch64-linux-gnu/plymouth/script.so ]
[ -f /usr/lib/aarch64-linux-gnu/plymouth/renderers/drm.so ]
(cd "$SOURCE/bookos" && sha256sum -c assets.sha256 >/dev/null)
BACKUP="/var/backups/bookos-ui/plymouth-theme-$(date +%Y%m%dT%H%M%S)"
mkdir -p "$BACKUP" /usr/share/plymouth/themes/bookos /etc/plymouth /usr/local/lib/bookos
for FILE in /etc/plymouth/plymouthd.conf /usr/local/lib/bookos/boot_animation.py \
            /usr/local/lib/bookos/boot-splash.py; do
    if [ -f "$FILE" ]; then cp -p "$FILE" "$BACKUP/$(basename "$FILE")"; fi
done
if [ -d /usr/share/plymouth/themes/bookos ]; then
    cp -a /usr/share/plymouth/themes/bookos "$BACKUP/theme"
fi
install -m 0644 "$SOURCE"/bookos/* /usr/share/plymouth/themes/bookos/
install -m 0644 "$SOURCE/plymouthd.conf" /etc/plymouth/plymouthd.conf
install -m 0644 "$SOURCE/boot-splash.py" /usr/local/lib/bookos/boot-splash.py
rm -f /usr/local/lib/bookos/boot_animation.py
python3 -m py_compile /usr/local/lib/bookos/boot-splash.py
echo "Plymouth theme installed; backup: $BACKUP"
