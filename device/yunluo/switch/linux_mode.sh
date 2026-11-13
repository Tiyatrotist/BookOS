# Android -> Linux: reboot into BookOS. Every boot starts the BookOS desktop, so
# this is the reliable way back (see libexec/bookos-switch for why the desktop
# is not restarted on the live system). The led-backlight driver binds again at
# boot, so nothing else needs undoing.
log "android->linux: rebooting into BookOS"
safe_sync
if pidof system_server >/dev/null 2>&1; then
    # Orderly framework shutdown first: apps are stopped and their data flushed.
    # On the device it returned 0 without rebooting when run from this root
    # (kernel-domain) shell, so success is judged by still being alive.
    /system/bin/timeout 30 /system/bin/svc power reboot bookos-linux
    sleep 20
    log "framework reboot did not happen; asking init directly"
fi
setprop sys.powerctl reboot,bookos-linux
exit 0
