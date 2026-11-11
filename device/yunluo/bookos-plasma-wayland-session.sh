#!/bin/sh
# Plasma Wayland session using KWin's CPU QPainter DRM swapchain.

set -eu

export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export LANG=C.UTF-8
export XDG_RUNTIME_DIR=/run/user/1000
export XDG_SESSION_ID=bookos
export KWIN_COMPOSE=Q
export LD_PRELOAD=/usr/local/lib/bookos/libbookos-kwin-transform.so
export KWIN_FORCE_SW_CURSOR=1
# The MTK primary plane advertises no 90-degree rotation. Force composition;
# the BookOS QPainter transform shim rotates into the native portrait buffer.
export KWIN_DRM_NO_DIRECT_SCANOUT=1
export QT_QUICK_BACKEND=software
export QT_AUTO_SCREEN_SCALE_FACTOR=0
export QT_ENABLE_HIGHDPI_SCALING=1
export QT_QUICK_CONTROLS_MOBILE=1
# This image is a touchscreen-first tablet. KWin otherwise refuses to expose
# its input panel unless the most recent event was classified as touch, which
# is racy while the bridged device appears during session startup. Users can
# still toggle the virtual keyboard from Plasma when a hardware keyboard is
# attached.
export KWIN_IM_SHOW_ALWAYS=1

# Keep the stock Plasma desktop while making physical taps visible. KWin's
# built-in effect follows compositor coordinates after calibration/rotation.
kwriteconfig6 --file kwinrc --group Plugins --key touchpointsEnabled true

READY="$XDG_RUNTIME_DIR/bookos-wayland-ready"
rm -f "$READY"

pipewire >>/tmp/bookos-pipewire.log 2>&1 &
PIPEWIRE_PID=$!
sleep 1
if kill -0 "$PIPEWIRE_PID" 2>/dev/null; then
    wireplumber >>/tmp/bookos-wireplumber.log 2>&1 &
    WIREPLUMBER_PID=$!
    if command -v pipewire-pulse >/dev/null 2>&1; then
        pipewire-pulse >>/tmp/bookos-pipewire-pulse.log 2>&1 &
        PIPEWIRE_PULSE_PID=$!
    fi
fi

# Do not expose WAYLAND_DISPLAY until KWin has selected its backend. With the
# variable set at startup KWin assumes it should nest in another compositor;
# with neither DISPLAY nor WAYLAND_DISPLAY it correctly selects DRM.
unset DISPLAY WAYLAND_DISPLAY
# uinput injector for the on-screen keyboard's Esc/Tab/arrows/Ctrl/Alt keys.
# Absent after maliit/rollback-osk.sh, so the session still starts without it.
OSK_KEYS=/usr/local/lib/bookos/bookos-osk-keys.py
OSK_KEYS_PID=
if [ -f "$OSK_KEYS" ]; then
    /usr/bin/python3 -I "$OSK_KEYS" >>/tmp/bookos-osk-keys.log 2>&1 &
    OSK_KEYS_PID=$!
    # No udevd and no hotplug here: the device must be published before KWin
    # enumerates input, or KWin never sees it.
    i=0
    while [ "$i" -lt 30 ] && ! grep -qx 'BookOS OSK' /sys/class/input/input*/name 2>/dev/null; do
        sleep 0.1; i=$((i + 1))
    done
    sudo -n /usr/local/libexec/bookos/bookos-osk-udev >>/tmp/bookos-osk-keys.log 2>&1 || \
        echo "BookOS OSK not published to libinput; Esc/Tab/Ctrl keys will not work" >>/tmp/bookos-osk-keys.log
fi
startplasma-wayland &
PLASMA_PID=$!

count=0
while [ "$count" -lt 50 ]; do
    if [ -S "$XDG_RUNTIME_DIR/wayland-0" ] && \
       pgrep -u 1000 -x kwin_wayland >/dev/null; then
        break
    fi
    kill -0 "$PLASMA_PID" 2>/dev/null || exit 61
    sleep 1
    count=$((count + 1))
done
if [ ! -S "$XDG_RUNTIME_DIR/wayland-0" ]; then
    exit 62
fi

export WAYLAND_DISPLAY=wayland-0

# Android HWC normally initializes MTK's picture-quality blocks. Direct DRM
# leaves their vendor LUT/matrix state active, which drops red/green primaries
# on yunluo. Select the driver's synchronized neutral relay path after KWin has
# activated the CRTC and before the first orientation/full repaint.
if ! sudo -n /usr/local/sbin/bookos-mtk-pq-bypass neutral \
    > /tmp/bookos-mtk-pq.log 2>&1; then
    exit 63
fi

kscreen-doctor -o > /tmp/bookos-wayland-outputs-before.log 2>&1
/usr/bin/python3 /usr/local/lib/bookos/orientation_wayland.py startup \
    > /tmp/bookos-wayland-rotation.log 2>&1
sleep 4
kscreen-doctor -o > /tmp/bookos-wayland-outputs-after.log 2>&1

/usr/bin/python3 /usr/local/lib/bookos/autorotate-wayland.py \
    >>/tmp/bookos-autorotate-wayland.log 2>&1 &
ROTATE_PID=$!
/usr/bin/python3 /usr/local/lib/bookos/power_button.py \
    >>/tmp/bookos-power-button.log 2>&1 &
POWER_BUTTON_PID=$!
# The panel stays black after a DPMS wake until the backlight is restored.
/usr/bin/python3 /usr/local/lib/bookos/dpms_wayland.py \
    >>/tmp/bookos-dpms-wayland.log 2>&1 &
DPMS_PID=$!

count=0
while [ "$count" -lt 30 ]; do
    if grep -q 'Output:.*DSI-1' /tmp/bookos-wayland-outputs-after.log && \
       grep -q 'enabled' /tmp/bookos-wayland-outputs-after.log && \
       grep -q 'connected' /tmp/bookos-wayland-outputs-after.log && \
       grep -q '0,0 1600x960' /tmp/bookos-wayland-outputs-after.log && \
       grep -q 'Scale:.*1.25' /tmp/bookos-wayland-outputs-after.log; then
        date -Iseconds > "$READY"
        break
    fi
    sleep 1
    kscreen-doctor -o > /tmp/bookos-wayland-outputs-after.log 2>&1 || true
    count=$((count + 1))
done

test -s "$READY"
# Panel size needs the live shell; wait for plasmashell, never block the session.
if [ -f /usr/local/lib/bookos/bookos-tablet-ux.sh ]; then
    ( /bin/sh /usr/local/lib/bookos/bookos-tablet-ux.sh --session \
        >>/tmp/bookos-tablet-ux.log 2>&1 || true ) &
fi
# The virtual yunluo speaker sink has no hardware volume control or persistent
# ALSA mixer state. The FIFO sink accepts software volume while active, so
# prime it with one second of silence before applying the conservative level.
# This powers the amplifier briefly without producing sound; users can change
# the level normally afterward from Plasma.
if command -v paplay >/dev/null 2>&1 && \
   [ -f /usr/local/share/bookos/volume-prime.wav ]; then
    paplay /usr/local/share/bookos/volume-prime.wav >/dev/null 2>&1 &
    VOLUME_PRIME_PID=$!
    sleep 0.2
    pactl set-sink-volume @DEFAULT_SINK@ 35% >/dev/null 2>&1 || true
    wait "$VOLUME_PRIME_PID" 2>/dev/null || true
fi
pgrep -f '/usr/bin/kwin_wayland' >/dev/null
pgrep -f '(^|/)plasmashell([[:space:]]|$)' >/dev/null
trap 'kill "$ROTATE_PID" "$POWER_BUTTON_PID" "$DPMS_PID" ${OSK_KEYS_PID:+"$OSK_KEYS_PID"} 2>/dev/null; rm -f "$READY"' EXIT HUP INT TERM
wait "$PLASMA_PID"
