#!/bin/sh
# Live, rollback-capable switch from LXQt to the standard Plasma session.

set -eu

BOOKOS_SERIAL=$(cat /data/local/tmp/bookos-device-serial 2>/dev/null || cat /mnt/android-data/local/tmp/bookos-device-serial 2>/dev/null || true)
case "$BOOKOS_SERIAL" in *[!A-Za-z0-9]*) BOOKOS_SERIAL= ;; esac
[ -n "$BOOKOS_SERIAL" ]
grep -qF "androidboot.serialno = \"$BOOKOS_SERIAL\"" /proc/bootconfig
grep -q 'androidboot.product.hardware.sku = "yunluo"' /proc/bootconfig
grep -q 'androidboot.slot_suffix = "_a"' /proc/bootconfig
grep -q 'androidboot.verifiedbootstate = "orange"' /proc/bootconfig
grep -q 'bookos.runtime=1' /proc/cmdline
pgrep -x Xorg >/dev/null
test -x /usr/bin/startplasma-x11
test -x /usr/local/bin/bookos-plasma-session

stop_names='lxqt-session lxqt-panel lxqt-globalkeysd lxqt-notificationd lxqt-policykit-agent lxqt-runner openbox pcmanfm-qt plasmashell plasma_session startplasma-x11 plasma_waitforname ksmserver kded6 kwin_x11 kaccess kglobalacceld kactivitymanagerd kscreenlocker_greet xembedsniproxy gmenudbusmenuproxy kioworker pipewire-pulse wireplumber pipewire'
for name in $stop_names; do
    pkill -TERM -x "$name" 2>/dev/null || true
done
pkill -TERM -f '/usr/local/bin/bookos-lxqt-session' 2>/dev/null || true
pkill -TERM -f '/usr/local/bin/bookos-plasma-session' 2>/dev/null || true
pkill -TERM -f 'dbus-daemon --nofork' 2>/dev/null || true
sleep 3

rm -f /run/user/1000/bookos-desktop-ready
# Earlier development sessions created these logs as root. Let the desktop
# helpers append to them without silently losing rotation or power handling.
for log in /tmp/bookos-ui.log /tmp/bookos-autorotate.log \
           /tmp/bookos-display-power.log /tmp/bookos-power-button.log \
           /tmp/bookos-pipewire.log /tmp/bookos-wireplumber.log \
           /tmp/bookos-pipewire-pulse.log; do
    touch "$log"
    chown 1000:1000 "$log"
done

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
        printf 'plasma\n' >/mnt/android-data/local/tmp/bookos-desktop-mode
        echo 'BookOS Plasma session ready'
        exit 0
    fi
    sleep 1
    count=$((count + 1))
done

echo 'Plasma readiness failed; leaving Xorg and SSH available'
exit 52
