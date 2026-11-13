# Android -> Linux, first half: quiesce Android's framework in an orderly way.
# libexec/bookos-switch then runs bookos-gui.sh (display, touch, desktop),
# bookos-network.sh and the Bluetooth starter, the same as at boot.
log "android->linux: syncing and stopping the framework"
sync
setprop ctl.stop zygote
svc_wait zygote stopped 20 || log "zygote did not stop in 20 s; bookos-gui.sh will retry"
# KWin aborts if hwcomposer still owns DRM when the desktop starts, so release
# the display stack here and wait for it instead of relying on gui.sh alone.
for SVC in bootanim surfaceflinger pq-2-2 vendor.hwcomposer-2-3; do setprop ctl.stop "$SVC"; done
svc_wait surfaceflinger stopped 15 || log "surfaceflinger did not stop in 15 s"
svc_wait vendor.hwcomposer-2-3 stopped 15 || log "hwcomposer did not stop in 15 s"
i=0
while [ "$i" -lt 10 ]; do
    HELD=
    for P in /proc/[0-9]*; do
        ls -l "$P/fd" 2>/dev/null | grep -q 'dri/card0' && HELD="$HELD ${P#/proc/}"
    done
    [ -z "$HELD" ] && break
    i=$((i + 1)); sleep 1
done
[ -n "$HELD" ] && log "card0 still held by:$HELD"
# Take the panel LED back for the desktop (see android_mode.sh).
BL_DRV=/sys/bus/platform/drivers/led-backlight
if [ -d "$BL_DRV" ] && [ ! -e "$BL_DRV/bookos-backlight" ]; then
    printf bookos-backlight >"$BL_DRV/bind" || log "led-backlight bind failed"
fi
sync
exit 0
