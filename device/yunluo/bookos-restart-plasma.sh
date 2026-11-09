#!/system/bin/sh
# Restart the Plasma X11 session after Xorg has acquired the yunluo DSI panel.

ROOTFS_MOUNT=/data/local/bookos-root
LOG=/data/local/tmp/bookos-gui.log

for NAME in plasmashell plasma_session startplasma-x11 ksmserver kded6; do
    for PID in $(pidof "$NAME" 2>/dev/null); do
        kill "$PID" 2>/dev/null || true
    done
done
sleep 2

chroot "$ROOTFS_MOUNT" /usr/sbin/runuser -u bookos -- \
    env DISPLAY=:0 XDG_RUNTIME_DIR=/run/user/1000 \
    DBUS_SESSION_BUS_ADDRESS= LANG=C.UTF-8 \
    /usr/bin/nohup /usr/bin/dbus-run-session /usr/bin/startplasma-x11 \
    >>"$LOG" 2>&1 &

echo "BookOS Plasma X11 session restarted" >>"$LOG"
exit 0
