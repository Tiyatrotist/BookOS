#!/bin/sh
# Desktop services normally launched by systemd --user in a regular Debian
# boot. BookOS uses Android as PID 1 during bring-up, so launch them in the
# Plasma session bus explicitly.

export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export LANG=C.UTF-8
# The Mali Android stack is not an accelerated Mesa desktop driver. Avoid
# continuous llvmpipe compositing; retain locking and use Qt's 2D renderer.
export QT_QUICK_BACKEND=software
export QT_SCALE_FACTOR=1.5
export QT_AUTO_SCREEN_SCALE_FACTOR=0
export QT_ENABLE_HIGHDPI_SCALING=1
export QT_QUICK_CONTROLS_MOBILE=1

READY="$XDG_RUNTIME_DIR/bookos-desktop-ready"
rm -f "$READY"
xrandr --output DSI-1 --mode 1200x2000 --rate 60.26 >>/tmp/bookos-ui.log 2>&1
# Apply the last confirmed rotation before starting the desktop. Both screen
# rotation and the touch transformation are verified by the same helper.
if ! /usr/bin/python3 /usr/local/lib/bookos/orientation.py startup \
    >>/tmp/bookos-ui.log 2>&1; then
    echo 'Saved display orientation could not be applied' >>/tmp/bookos-ui.log
fi
# Plymouth has already released DRM before Xorg started. No desktop overlay.
/usr/bin/python3 /usr/local/lib/bookos/autorotate.py >>/tmp/bookos-autorotate.log 2>&1 &
ROTATE_PID=$!
/usr/bin/python3 /usr/local/lib/bookos/display_power.py >>/tmp/bookos-display-power.log 2>&1 &
DISPLAY_POWER_PID=$!
/usr/bin/python3 /usr/local/lib/bookos/power_button.py >>/tmp/bookos-power-button.log 2>&1 &
POWER_BUTTON_PID=$!

pipewire >>/tmp/bookos-pipewire.log 2>&1 &
PIPEWIRE_PID=$!
sleep 1
if kill -0 "$PIPEWIRE_PID" 2>/dev/null; then
    wireplumber >>/tmp/bookos-wireplumber.log 2>&1 &
    if command -v pipewire-pulse >/dev/null 2>&1; then
        pipewire-pulse >>/tmp/bookos-pipewire-pulse.log 2>&1 &
    fi
fi

/usr/bin/startplasma-x11 &
PLASMA_PID=$!
(
    count=0
    while [ "$count" -lt 60 ]; do
        if pgrep -u 1000 -x plasmashell >/dev/null && \
           xprop -root _NET_SUPPORTING_WM_CHECK 2>/dev/null | grep -q 'window id'; then
            # This marker represents software readiness, not physical panel proof.
            date -Iseconds >"$READY"
            exit
        fi
        kill -0 "$PLASMA_PID" 2>/dev/null || exit
        sleep 1
        count=$((count + 1))
    done
) &
READY_PID=$!
trap 'kill "$READY_PID" "$PLASMA_PID" "$ROTATE_PID" "$DISPLAY_POWER_PID" "$POWER_BUTTON_PID" 2>/dev/null; rm -f "$READY"' EXIT HUP INT TERM
wait "$PLASMA_PID"
