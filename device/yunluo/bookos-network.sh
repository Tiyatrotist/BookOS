#!/system/bin/sh
# Hand the yunluo Wi-Fi interface to Debian NetworkManager.

set -u
ROOTFS_MOUNT=/data/local/bookos-root
LOG=/data/local/tmp/bookos-network.log
READY=/data/local/tmp/bookos-network.ready
exec >>"$LOG" 2>&1

echo "$(date '+%Y-%m-%dT%H:%M:%S%z') BookOS network start"
rm -f "$READY"
BOOKOS_SERIAL=$(cat /data/local/tmp/bookos-device-serial 2>/dev/null || cat /mnt/android-data/local/tmp/bookos-device-serial 2>/dev/null || true)
case "$BOOKOS_SERIAL" in *[!A-Za-z0-9]*) BOOKOS_SERIAL= ;; esac
if [ -z "$BOOKOS_SERIAL" ] || \
   [ "$(getprop ro.serialno)" != "$BOOKOS_SERIAL" ] || \
   [ "$(getprop ro.product.vendor.device)" != yunluo ] || \
   [ "$(getprop ro.boot.slot_suffix)" != _a ] || \
   [ "$(getprop ro.boot.flash.locked)" != 0 ] || \
   ! grep -q 'bookos.runtime=1' /proc/cmdline; then
    echo "BookOS network identity/runtime gate failed"
    exit 69
fi
if [ ! -x "$ROOTFS_MOUNT/usr/sbin/NetworkManager" ] || \
   [ ! -x "$ROOTFS_MOUNT/usr/sbin/wpa_supplicant" ]; then
    echo "NetworkManager or wpa_supplicant missing"
    exit 70
fi

# Android has no active connection in the BookOS session. Release its Wi-Fi
# control daemon before NetworkManager opens nl80211.
setprop ctl.stop wificond
setprop ctl.stop vendor.wifi_hal_legacy
sleep 2

# wlan_drv_gen4m is loaded by vendor_boot, but this MediaTek adaptor does not
# register wlan0 until its documented STA power-on command reaches /dev/wmtWifi.
# Android normally sends that command through its Wi-Fi HAL. The HAL is stopped
# above, so perform the same bounded runtime handoff before starting Debian's
# NetworkManager. This neither loads a new module nor changes NVRAM/firmware.
if [ ! -e /sys/class/net/wlan0 ]; then
    printf '1' >/dev/wmtWifi || exit 74
fi
i=0
while [ ! -e /sys/class/net/wlan0 ] && [ "$i" -lt 50 ]; do
    i=$((i + 1))
    sleep .1
done
if [ ! -e /sys/class/net/wlan0 ]; then
    echo "MediaTek Wi-Fi powered on but wlan0 did not appear"
    exit 75
fi

for PID in $(pidof NetworkManager 2>/dev/null) $(pidof wpa_supplicant 2>/dev/null); do
    kill -9 "$PID" 2>/dev/null || true
done
mkdir -p "$ROOTFS_MOUNT/run/NetworkManager"
# NetworkManager deliberately ignores links without an initialized udev
# record. Android's ueventd owns discovery here, so provide the small record
# libudev expects for the physical Wi-Fi interface.
IFINDEX=$(cat /sys/class/net/wlan0/ifindex)
mkdir -p "$ROOTFS_MOUNT/run/udev/data"
{
    echo "I:1"
    echo "E:ID_NET_DRIVER=wlan"
    echo "E:ID_NET_NAME=wlan0"
    echo "E:SYSTEMD_ALIAS=/sys/subsystem/net/devices/wlan0"
    echo "G:systemd"
    echo "Q:systemd"
    echo "V:1"
} >"$ROOTFS_MOUNT/run/udev/data/n$IFINDEX"
chroot "$ROOTFS_MOUNT" /usr/bin/env \
    PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    LANG=C.UTF-8 /usr/sbin/wpa_supplicant -u -s >>"$LOG" 2>&1 &
WPA_PID=$!
sleep 1
kill -0 "$WPA_PID" 2>/dev/null || exit 73
chroot "$ROOTFS_MOUNT" /usr/bin/env \
    PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    LANG=C.UTF-8 /usr/sbin/NetworkManager --no-daemon >>"$LOG" 2>&1 &
NM_PID=$!

i=0
while [ "$i" -lt 30 ]; do
    if chroot "$ROOTFS_MOUNT" /usr/bin/nmcli -t general status \
        >/data/local/tmp/bookos-nm-status 2>&1; then
        break
    fi
    kill -0 "$NM_PID" 2>/dev/null || exit 71
    i=$((i + 1))
    sleep 1
done
kill -0 "$NM_PID" 2>/dev/null || exit 72
if [ "$(chroot "$ROOTFS_MOUNT" /usr/bin/nmcli -g GENERAL.TYPE device show wlan0 2>/dev/null)" != wifi ]; then
    echo "NetworkManager did not recognize wlan0 as Wi-Fi"
    exit 76
fi
{
    echo "status=ready"
    echo "manager=NetworkManager"
    echo "boot_id=$(cat /proc/sys/kernel/random/boot_id)"
    cat /data/local/tmp/bookos-nm-status
} >"$READY"
chmod 0644 "$READY"
cat "$READY"
