# Android-context helpers, prepended to android_mode.sh / linux_mode.sh by
# libexec/bookos-switch. Runs as root in /system/bin/sh; output goes to the
# switch log. Exit 47 = gate failed, 4 = boot not finished: nothing was touched.
ROOTFS=/data/local/bookos-root

log() { echo "$(date '+%Y-%m-%dT%H:%M:%S%z') $*"; }

BOOKOS_SERIAL=$(cat /data/local/tmp/bookos-device-serial 2>/dev/null || true)
case "$BOOKOS_SERIAL" in *[!A-Za-z0-9]*) BOOKOS_SERIAL= ;; esac
if [ -z "$BOOKOS_SERIAL" ] || \
   [ "$(getprop ro.serialno)" != "$BOOKOS_SERIAL" ] || \
   [ "$(getprop ro.product.vendor.device)" != yunluo ] || \
   [ "$(getprop ro.boot.slot_suffix)" != _a ] || \
   [ "$(getprop ro.boot.flash.locked)" != 0 ] || \
   ! grep -q 'bookos.runtime=1' /proc/cmdline; then
    log "device/slot gate failed; nothing changed"
    exit 47
fi
# Never act before the normal boot path set it: BootMonitor must already be satisfied.
if [ "$(getprop sys.boot_completed)" != 1 ]; then
    log "sys.boot_completed is not 1; refusing to switch"
    exit 4
fi

# A dead FUSE mount (system_server crashed mid-start) can block sync in
# uninterruptible sleep, where no signal or timeout gets it back. Run it in the
# background and wait at most 10 s; a stuck sync must not stall the switch.
safe_sync() {
    sync &
    SP=$!; i=0
    while [ "$i" -lt 10 ] && kill -0 "$SP" 2>/dev/null; do i=$((i + 1)); sleep 1; done
    kill -0 "$SP" 2>/dev/null && log "sync still running after 10 s; continuing"
    return 0
}

svc_wait() { # service state seconds
    i=0
    while [ "$i" -lt "$3" ]; do
        [ "$(getprop init.svc.$1)" = "$2" ] && return 0
        i=$((i + 1))
        sleep 1
    done
    return 1
}
