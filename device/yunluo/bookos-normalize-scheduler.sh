#!/bin/sh
# One-shot repair for BookOS processes started before the launcher fix.

set -u

BOOKOS_SERIAL=$(cat /data/local/tmp/bookos-device-serial 2>/dev/null || cat /mnt/android-data/local/tmp/bookos-device-serial 2>/dev/null || true)
case "$BOOKOS_SERIAL" in *[!A-Za-z0-9]*) BOOKOS_SERIAL= ;; esac
if command -v getprop >/dev/null 2>&1; then
    DEVICE_OK=$([ -n "$BOOKOS_SERIAL" ] && \
        [ "$(getprop ro.serialno)" = "$BOOKOS_SERIAL" ] && \
        [ "$(getprop ro.product.vendor.device)" = yunluo ] && \
        [ "$(getprop ro.boot.slot_suffix)" = _a ] && \
        [ "$(getprop ro.boot.flash.locked)" = 0 ] && echo yes)
else
    DEVICE_OK=$([ -n "$BOOKOS_SERIAL" ] && \
        grep -qF "androidboot.serialno = \"$BOOKOS_SERIAL\"" /proc/bootconfig && \
        grep -q 'androidboot.product.hardware.sku = "yunluo"' /proc/bootconfig && \
        grep -q 'androidboot.slot_suffix = "_a"' /proc/bootconfig && \
        grep -q 'androidboot.verifiedbootstate = "orange"' /proc/bootconfig && echo yes)
fi

if [ "$DEVICE_OK" != yes ] || ! grep -q 'bookos.runtime=1' /proc/cmdline; then
    echo "BookOS scheduler device/slot gate failed"
    exit 47
fi

# Every process created by bookos-start inherits the same policy, including
# SSH, D-Bus and network services. Identify Debian executables by path so no
# Android /system or /vendor real-time hardware thread is changed.
for proc in /proc/[0-9]*; do
    pid=${proc##*/}
    exe=$(readlink "$proc/exe" 2>/dev/null || true)
    case "$exe" in
        /bin/*|/sbin/*|/usr/*|/lib/*|/lib64/*)
            for task in "$proc"/task/*; do
                [ -d "$task" ] || continue
                chrt -o -p "${task##*/}" 0 || exit 48
            done
            ;;
    esac
done

for name in Xorg runuser dbus-run-session bookos-plasma-session \
            startplasma-x11 plasma_session kwin_x11 plasmashell kded6 \
            ksmserver pipewire pipewire-pulse wireplumber python3; do
    for pid in $(pidof "$name" 2>/dev/null); do
        for task in /proc/"$pid"/task/*; do
            [ -d "$task" ] || continue
            chrt -o -p "${task##*/}" 0 || exit 48
        done
    done
done

# Linux comm names are limited to 15 bytes, so pidof cannot reliably match
# the session wrapper's full filename.
for pid in $(pgrep -f '/usr/local/bin/bookos-plasma-session' 2>/dev/null); do
    for task in /proc/"$pid"/task/*; do
        [ -d "$task" ] || continue
        chrt -o -p "${task##*/}" 0 || exit 48
    done
done

echo "BookOS processes now use SCHED_OTHER"
