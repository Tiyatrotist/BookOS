#!/bin/sh
# Switch to Plasma Wayland for a guarded live performance test. If readiness
# fails, restore the already proven Xorg/Plasma session automatically.

set -eu

export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export LANG=C.UTF-8

BOOKOS_SERIAL=$(cat /data/local/tmp/bookos-device-serial 2>/dev/null || cat /mnt/android-data/local/tmp/bookos-device-serial 2>/dev/null || true)
case "$BOOKOS_SERIAL" in *[!A-Za-z0-9]*) BOOKOS_SERIAL= ;; esac
[ -n "$BOOKOS_SERIAL" ]
grep -qF "androidboot.serialno = \"$BOOKOS_SERIAL\"" /proc/bootconfig
grep -q 'androidboot.product.hardware.sku = "yunluo"' /proc/bootconfig
grep -q 'androidboot.slot_suffix = "_a"' /proc/bootconfig
grep -q 'androidboot.verifiedbootstate = "orange"' /proc/bootconfig
grep -q 'bookos.runtime=1' /proc/cmdline
test -x /usr/bin/kwin_wayland
test -x /usr/bin/startplasma-wayland
test -x /usr/local/bin/bookos-plasma-wayland-session
test -x /usr/local/sbin/bookos-prepare-wayland-input

stop_desktops() {
    names='lxqt-session lxqt-panel openbox pcmanfm-qt plasmashell plasma_session startplasma-x11 startplasma-wayland plasma_waitforname ksmserver kded6 kwin_x11 kwin_wayland Xwayland kaccess kglobalacceld kactivitymanagerd kscreenlocker_greet xembedsniproxy gmenudbusmenuproxy kioworker pipewire-pulse wireplumber pipewire'
    for name in $names; do
        pkill -TERM -x "$name" 2>/dev/null || true
    done
    pkill -TERM -f '/usr/local/bin/bookos-plasma-session' 2>/dev/null || true
    pkill -TERM -f '/usr/local/bin/bookos-plasma-wayland-session' 2>/dev/null || true
    pkill -TERM -f '/usr/bin/kwin_wayland' 2>/dev/null || true
    pkill -TERM -f '/usr/bin/kwin_wayland_wrapper' 2>/dev/null || true
    pkill -TERM -f 'startplasma-wayland' 2>/dev/null || true
    pkill -TERM -f '/usr/bin/Xwayland' 2>/dev/null || true
    pkill -TERM -f 'kscreen-doctor' 2>/dev/null || true
    pkill -TERM -f '/usr/local/lib/bookos/autorotate-wayland.py' 2>/dev/null || true
    pkill -TERM -f '/usr/local/lib/bookos/power_button.py' 2>/dev/null || true
    pkill -TERM -f 'dbus-daemon --nofork' 2>/dev/null || true
    sleep 4
    pkill -KILL -f '/usr/bin/kwin_wayland' 2>/dev/null || true
    pkill -KILL -f '/usr/bin/kwin_wayland_wrapper' 2>/dev/null || true
    pkill -KILL -f 'startplasma-wayland' 2>/dev/null || true
    pkill -KILL -f '/usr/bin/Xwayland' 2>/dev/null || true
    pkill -KILL -f 'kscreen-doctor' 2>/dev/null || true
    sleep 2
}

prepare_runtime() {
    mkdir -p /run/user/1000 /tmp/.X11-unix
    chown 1000:1000 /run/user/1000
    chmod 0700 /run/user/1000
    chmod 1777 /tmp /tmp/.X11-unix
    rm -f /run/user/1000/wayland-0 /run/user/1000/wayland-0.lock
    rm -f /run/user/1000/bookos-wayland-ready /run/user/1000/bookos-desktop-ready
    logs='/tmp/bookos-wayland.log /tmp/bookos-wayland-outputs-before.log /tmp/bookos-wayland-outputs-after.log /tmp/bookos-wayland-rotation.log /tmp/bookos-pipewire.log /tmp/bookos-wireplumber.log /tmp/bookos-pipewire-pulse.log'
    for log in $logs; do
        touch "$log"
        chown 1000:1000 "$log"
    done
}

restore_xorg() {
    stop_desktops
    pkill -TERM -f '/usr/local/lib/bookos/bookos-seat-broker.py' 2>/dev/null || true
    sleep 1
    rm -f /run/user/1000/wayland-0 /run/user/1000/wayland-0.lock
    rm -f /tmp/.X0-lock /tmp/.X11-unix/X0
    /usr/lib/xorg/Xorg :0 -noreset -nolisten tcp -novtswitch -sharevts \
        -logfile /var/log/Xorg.bookos.log >>/tmp/bookos-wayland-fallback.log 2>&1 &
    xpid=$!
    sleep 8
    if ! kill -0 "$xpid" 2>/dev/null; then
        echo 'Wayland failed and Xorg fallback could not start'
        return 71
    fi
    /usr/sbin/chroot /proc/1/root /system/bin/sh \
        /data/local/tmp/bookos-backlight.sh restore || true
    /usr/sbin/runuser -u bookos -- /usr/bin/env \
        PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
        LANG=C.UTF-8 DISPLAY=:0 XDG_RUNTIME_DIR=/run/user/1000 \
        DBUS_SESSION_BUS_ADDRESS= \
        /usr/bin/nohup /usr/bin/dbus-run-session \
        /usr/local/bin/bookos-plasma-session \
        >>/mnt/android-data/local/tmp/bookos-gui.log 2>&1 &
    count=0
    while [ "$count" -lt 60 ]; do
        if [ -s /run/user/1000/bookos-desktop-ready ] && \
           pgrep -u 1000 -x plasmashell >/dev/null && \
           pgrep -u 1000 -x kwin_x11 >/dev/null; then
            echo 'Xorg Plasma fallback restored'
            return 0
        fi
        sleep 1
        count=$((count + 1))
    done
    return 72
}

# KWin 6.3 otherwise falls back to NoopSession, whose openRestricted()
# deliberately returns -1. The guarded local broker supplies only card0 and
# event device descriptors through the logind-compatible API.
# The system bus advertises org.freedesktop.login1 as activatable even though
# systemd-logind cannot run when Android init is PID 1. Always replace any
# stale broker and acquire the well-known name before KWin starts.
/usr/local/sbin/bookos-start-seat-broker
/usr/local/sbin/bookos-prepare-wayland-input

stop_desktops
for pid in $(pgrep -x Xorg 2>/dev/null); do
    kill -TERM "$pid" 2>/dev/null || true
done
sleep 3
if pgrep -x Xorg >/dev/null; then
    echo 'Xorg did not release DRM; restoring Plasma X11'
    restore_xorg
    exit 73
fi

prepare_runtime
/usr/sbin/runuser -u bookos -- /usr/bin/env \
    PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    LANG=C.UTF-8 XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS= \
    /usr/bin/nohup /usr/bin/dbus-run-session \
    /usr/local/bin/bookos-plasma-wayland-session \
    >>/tmp/bookos-wayland.log 2>&1 &

count=0
while [ "$count" -lt 65 ]; do
    if [ -s /run/user/1000/bookos-wayland-ready ] && \
       pgrep -f '(^|/)plasmashell([[:space:]]|$)' >/dev/null && \
       pgrep -f '/usr/bin/kwin_wayland' >/dev/null; then
        echo 'BookOS Plasma Wayland QPainter test ready'
        exit 0
    fi
    sleep 1
    count=$((count + 1))
done

echo 'Wayland readiness failed; starting automatic Xorg fallback'
restore_xorg
exit 74
