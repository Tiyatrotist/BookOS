#!/system/bin/sh
# Transfer the slot-A display from Android SurfaceFlinger to BookOS Plasma.

set -u

ROOTFS_MOUNT=/data/local/bookos-root
LOG=/data/local/tmp/bookos-gui.log
TOUCH_LINK=/dev/input/bookos-touch
exec >>"$LOG" 2>&1

echo "$(date '+%Y-%m-%dT%H:%M:%S%z') BookOS GUI start"
BOOKOS_SERIAL=$(cat /data/local/tmp/bookos-device-serial 2>/dev/null || cat /mnt/android-data/local/tmp/bookos-device-serial 2>/dev/null || true)
case "$BOOKOS_SERIAL" in *[!A-Za-z0-9]*) BOOKOS_SERIAL= ;; esac
if [ -z "$BOOKOS_SERIAL" ] || \
   [ "$(getprop ro.serialno)" != "$BOOKOS_SERIAL" ] || \
   [ "$(getprop ro.product.vendor.device)" != yunluo ] || \
   [ "$(getprop ro.boot.slot_suffix)" != _a ] || \
   [ "$(getprop ro.boot.flash.locked)" != 0 ] || \
   ! grep -q 'bookos.runtime=1' /proc/cmdline; then
    echo "BookOS GUI device/slot gate failed; display services unchanged"
    exit 47
fi
rm -f /data/local/tmp/bookos-gui.ready
if [ ! -x "$ROOTFS_MOUNT/usr/lib/xorg/Xorg" ]; then
    echo "BookOS rootfs is not mounted or Xorg is missing"
    exit 40
fi

if [ ! -x "$ROOTFS_MOUNT/usr/local/sbin/bookos-touch-bridge" ]; then
    echo "BookOS touch bridge is missing"
    exit 42
fi

for PID in $(pidof bookos-touch 2>/dev/null) \
           $(pidof bookos-touch-bridge 2>/dev/null); do
    kill -9 "$PID" 2>/dev/null || true
done
rm -f "$TOUCH_LINK"
chroot "$ROOTFS_MOUNT" /usr/local/sbin/bookos-touch-bridge \
    /dev/input/event4 >>"$LOG" 2>&1 &
TOUCH_PID=$!

i=0
while [ "$i" -lt 30 ]; do
    EVENT=$(sed -n '/BookOS Yunluo Touch Bridge/,/^$/p' \
        /proc/bus/input/devices | grep -o 'event[0-9]*' | head -n 1)
    if [ -n "$EVENT" ] && [ -e "/dev/input/$EVENT" ]; then
        ln -s "/dev/input/$EVENT" "$TOUCH_LINK"
        break
    fi
    kill -0 "$TOUCH_PID" 2>/dev/null || break
    i=$((i + 1))
    sleep 0.2
done
if [ ! -e "$TOUCH_LINK" ]; then
    echo "BookOS touch bridge did not create an input node"
    exit 43
fi

# Keep adbd and the kernel bridge alive, but release the display stack.
setprop ctl.stop zygote
setprop ctl.stop surfaceflinger
setprop ctl.stop bootanim
setprop ctl.stop pq-2-2
setprop ctl.stop vendor.hwcomposer-2-3

i=0
while [ "$i" -lt 20 ]; do
    SF=$(getprop init.svc.surfaceflinger)
    ZY=$(getprop init.svc.zygote)
    PQ=$(getprop init.svc.pq-2-2)
    HWC=$(getprop init.svc.vendor.hwcomposer-2-3)
    [ "$SF" = stopped ] && [ "$ZY" = stopped ] && [ "$PQ" = stopped ] && \
        [ "$HWC" = stopped ] && break
    i=$((i + 1))
    sleep 1
done

# Dispose of an earlier development session before taking DRM master again.
for NAME in plasmashell plasma_session startplasma-x11 startplasma-wayland \
            ksmserver kded6 kwin_x11 kwin_wayland Xwayland \
            lxqt-session lxqt-panel openbox pcmanfm-qt \
            pipewire-pulse wireplumber pipewire Xorg; do
    for PID in $(pidof "$NAME" 2>/dev/null); do
        kill "$PID" 2>/dev/null || true
    done
done
for MATCH in /usr/bin/kwin_wayland /usr/bin/kwin_wayland_wrapper \
             /usr/local/bin/bookos-plasma-wayland-session; do
    for PID in $(pgrep -f "$MATCH" 2>/dev/null); do
        kill "$PID" 2>/dev/null || true
    done
done
for PID in $(pgrep -f '/data/local/tmp/bookos-audio-route.sh' 2>/dev/null); do
    kill "$PID" 2>/dev/null || true
done
# Its trap restarts the audio services; wait for it so the new route cannot
# race that restart (matters for a live switch, a no-op at boot).
i=0
while [ "$i" -lt 8 ] && [ -n "$(pgrep -f '/data/local/tmp/bookos-audio-route.sh' 2>/dev/null)" ]; do
    i=$((i + 1))
    sleep 1
done
sleep 2

# /tmp persists in this chroot across device reboots. A stale X lock can
# reference a reused PID (even a kernel worker) and prevent the next startup.
# Never remove the display lock/socket while an Xorg process is still alive.
if pidof Xorg >/dev/null 2>&1; then
    echo "Previous Xorg is still running; leaving display lock intact"
    exit 48
fi
rm -f "$ROOTFS_MOUNT/tmp/.X0-lock" "$ROOTFS_MOUNT/tmp/.X11-unix/X0"

mkdir -p "$ROOTFS_MOUNT/tmp/.X11-unix" "$ROOTFS_MOUNT/run/user/1000"
chmod 1777 "$ROOTFS_MOUNT/tmp" "$ROOTFS_MOUNT/tmp/.X11-unix"
chown 1000:1000 "$ROOTFS_MOUNT/run/user/1000"
chmod 0700 "$ROOTFS_MOUNT/run/user/1000"

DESKTOP_READY="$ROOTFS_MOUNT/run/user/1000/bookos-desktop-ready"
WAYLAND_READY="$ROOTFS_MOUNT/run/user/1000/bookos-wayland-ready"
rm -f "$DESKTOP_READY"
rm -f "$WAYLAND_READY"

# Real Plymouth owns DRM only before the desktop. A failure must not prevent the
# desktop or SSH from starting. The outer timeout also bounds driver stalls.
if [ -f "$ROOTFS_MOUNT/usr/local/lib/bookos/boot-splash.py" ]; then
    chroot "$ROOTFS_MOUNT" /usr/bin/timeout -k 2s 14s \
        /usr/bin/python3 /usr/local/lib/bookos/boot-splash.py || \
        echo "Plymouth stage skipped/failed; continuing to the desktop"
    if pidof plymouthd >/dev/null 2>&1; then
        echo "Plymouth did not release DRM; not starting a competing desktop. SSH remains available"
        exit 49
    fi
fi

# The AAL/PQ userspace service is no longer driving this panel. A sysfs value
# alone leaves it in black insertion; use the guarded driver handoff helper.
if ! /system/bin/sh /data/local/tmp/bookos-backlight.sh; then
    echo "BookOS panel handoff failed; SSH remains available"
    exit 46
fi

# Android's audio HAL has no desktop UCM representation and competes for the
# same PCM. The guarded route monitor hands DL1 to PipeWire and powers the four
# smart amplifiers only while audio is actually running.
if [ -x /data/local/tmp/bookos-audio-route.sh ]; then
    /system/bin/sh /data/local/tmp/bookos-audio-route.sh &
    AUDIO_ROUTE_PID=$!
    sleep 1
    if ! kill -0 "$AUDIO_ROUTE_PID" 2>/dev/null; then
        echo "BookOS audio route monitor failed; continuing without speakers"
    fi
fi

# The vendor kernel exposes one physical cell twice: `battery` contains the
# real percentage while `bms` has no current charge.  Unmodified UPower adds
# both and reports roughly one third of the real charge.  Start it in a private
# mount namespace where only the duplicate has the standard BMS type.  The
# Android/kernel view remains untouched.
if [ -x "$ROOTFS_MOUNT/usr/local/lib/bookos/bookos-upower-yunluo.sh" ]; then
    for PID in $(pidof upowerd 2>/dev/null); do
        kill "$PID" 2>/dev/null || true
    done
    chroot "$ROOTFS_MOUNT" /usr/local/lib/bookos/bookos-upower-yunluo.sh \
        >>"$ROOTFS_MOUNT/tmp/bookos-upower.log" 2>&1 &
    UPOWER_PID=$!
    sleep 1
    if ! kill -0 "$UPOWER_PID" 2>/dev/null; then
        echo "BookOS battery service failed; continuing without a battery indicator"
    fi
fi

# Plasma Wayland avoids Xorg's unaccelerated 90-degree RandR transform. The
# guarded launcher automatically restores the proven Plasma X11 session if
# KWin cannot acquire DRM, rotate the panel, or reach a stable desktop.
wayland_ready() {
    [ -s "$WAYLAND_READY" ] && pidof kwin_wayland >/dev/null 2>&1 && \
        pidof plasmashell >/dev/null 2>&1
}

xorg_fallback_ready() {
    [ -s "$DESKTOP_READY" ] && pidof Xorg >/dev/null 2>&1 && \
        pidof kwin_x11 >/dev/null 2>&1 && pidof plasmashell >/dev/null 2>&1
}

run_wayland_attempt() {
    WAYLAND_RC=0
    chroot "$ROOTFS_MOUNT" /usr/local/sbin/bookos-test-plasma-wayland \
        >>"$LOG" 2>&1 || WAYLAND_RC=$?
}

run_wayland_attempt
# A cold start has once exposed a transient Plasma/D-Bus race while an
# immediate guarded retry succeeded. Retry exactly once after the launcher has
# restored Xorg; never loop indefinitely and retain the proven X11 fallback.
if ! wayland_ready && xorg_fallback_ready; then
    FIRST_WAYLAND_RC=$WAYLAND_RC
    echo "Wayland startup returned $FIRST_WAYLAND_RC; retrying once from the stable X11 fallback"
    run_wayland_attempt
fi

if wayland_ready; then
    DESKTOP_LABEL=plasma-wayland-qpainter
    DISPLAY_LABEL=wayland-0
    RESOLUTION_LABEL=1600x960-logical-1200x2000-native
    MODE_LABEL=plasma-wayland
elif xorg_fallback_ready; then
    DESKTOP_LABEL=plasma-x11-fallback
    DISPLAY_LABEL=:0
    RESOLUTION_LABEL=see-xrandr-saved-orientation
    MODE_LABEL=plasma-x11-fallback
    echo "Wayland startup returned $WAYLAND_RC; Plasma X11 fallback is active"
else
    echo "Both Plasma Wayland and X11 fallback failed; restoring Android display services"
    setprop ctl.start vendor.hwcomposer-2-3
    setprop ctl.start pq-2-2
    setprop ctl.start surfaceflinger
    setprop ctl.start zygote
    exit 45
fi

# Plasma startup may perform another modeset after the session's orientation
# setup. Restore the retained brightness once the desktop has started too.
if ! /system/bin/sh /data/local/tmp/bookos-backlight.sh restore; then
    echo "BookOS panel restore after desktop startup failed"
    exit 46
fi

# The desktop is up and the panel restored, so this boot is healthy: commit it
# BEFORE announcing ready. vold cp_commitChanges makes the session's /data
# writes permanent and marks the slot as successful. Without it, Android's
# userdata checkpoint rolls back everything written while BookOS ran, and slot
# A uses up a boot retry on every boot. See docs/slot-a-checkpoint.md.
BOOT_COMMIT=not-needed
if grep -Eq '^[^ ]+ /data f2fs [^ ]*checkpoint=disable' /proc/mounts; then
    if COMMIT_OUT=$(/system/bin/timeout 60 /system/bin/vdc checkpoint commitChanges 2>&1); then
        BOOT_COMMIT=committed
        echo "BookOS boot committed: /data checkpoint ended, slot $(getprop ro.boot.slot_suffix) marked successful"
    else
        BOOT_COMMIT=failed
        echo "BookOS boot commit FAILED; /data writes of this session will be rolled back: $(echo "$COMMIT_OUT" | tail -n 2 | tr '\n' ' ')"
    fi
fi

# Xiaomi's mqsasd BootMonitor waits for sys.boot_completed, which only
# system_server sets, and zygote is stopped. Without it, BootMonitor reboots
# the device 20 min after boot, and after 5 such boots it sends the device to
# recovery ("BootFailure"). Tell it this boot is healthy. If the desktop never
# gets here, that watchdog is left in place as the fallback.
if [ "$(getprop sys.boot_completed)" != 1 ]; then
    if setprop sys.boot_completed 1; then
        echo "BookOS boot marked completed for BootMonitor"
    else
        echo "BookOS could not set sys.boot_completed; BootMonitor will reboot in 20 min"
    fi
fi

{
    echo "status=ready"
    echo "boot_committed=$BOOT_COMMIT"
    echo "display=$DISPLAY_LABEL"
    echo "resolution=$RESOLUTION_LABEL"
    echo "touchscreen=/dev/input/event4"
    echo "desktop=$DESKTOP_LABEL"
    echo "boot_id=$(cat /proc/sys/kernel/random/boot_id)"
} >/data/local/tmp/bookos-gui.ready
chmod 0644 /data/local/tmp/bookos-gui.ready
printf '%s\n' "$MODE_LABEL" >/data/local/tmp/bookos-desktop-mode
echo "BookOS $DESKTOP_LABEL and touchscreen ready on $DISPLAY_LABEL"
exit 0
