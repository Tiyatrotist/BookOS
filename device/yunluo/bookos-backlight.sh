#!/system/bin/sh
# Bring-up display handoff after stopping Android's PQ/AAL service.
# A sysfs brightness readback alone does not prove that the panel received it.
set -eu
BOOKOS_SERIAL=$(cat /data/local/tmp/bookos-device-serial 2>/dev/null || cat /mnt/android-data/local/tmp/bookos-device-serial 2>/dev/null || true)
case "$BOOKOS_SERIAL" in *[!A-Za-z0-9]*) BOOKOS_SERIAL= ;; esac
[ -n "$BOOKOS_SERIAL" ]
[ "$(getprop ro.serialno)" = "$BOOKOS_SERIAL" ]
[ "$(getprop ro.product.vendor.device)" = yunluo ]
[ "$(getprop ro.boot.slot_suffix)" = _a ]
[ "$(getprop ro.boot.flash.locked)" = 0 ]
grep -q 'bookos.runtime=1' /proc/cmdline
if [ -e /sys/class/backlight/bookos-backlight/max_brightness ]; then
    CONTROL=/sys/class/backlight/bookos-backlight
else
    CONTROL=/sys/class/leds/lcd-backlight
fi
[ "$(cat "$CONTROL/max_brightness")" = 2047 ]

# Keep this first bring-up level conservative. The driver's own command calls
# mtk_drm_setbacklight and the panel's supported backlight callback; it also
# exits the panel's black-insertion mode. Do not substitute raw I2C writes.
LEVEL=256
case "${1:-initial}" in
    initial) echo "$LEVEL" >"$CONTROL/brightness" ;;
    restore)
        # Modesets unprepare the panel and set the hardware light to zero,
        # while the LED class still retains the user's requested brightness.
        LEVEL=$(cat "$CONTROL/brightness")
        case "$LEVEL" in ''|*[!0-9]*) exit 49 ;; esac
        [ "$LEVEL" -le 2047 ] || exit 49
        # Respect an intentional brightness-off request.
        [ "$LEVEL" -gt 0 ] || exit 0
        ;;
    *) exit 49 ;;
esac
echo "backlight:$LEVEL" >/proc/mtkfb
echo "BookOS: direct panel backlight request submitted ($LEVEL/2047)"
