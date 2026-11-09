#!/system/bin/sh
# Read-only DRM ownership diagnosis with Android display temporarily stopped.

LOG=/data/local/tmp/bookos-drm-owners.log
exec >"$LOG" 2>&1

setprop ctl.stop zygote
setprop ctl.stop surfaceflinger
setprop ctl.stop bootanim

i=0
while [ "$i" -lt 20 ]; do
    SF=$(getprop init.svc.surfaceflinger)
    ZY=$(getprop init.svc.zygote)
    echo "wait=$i surfaceflinger=$SF zygote=$ZY"
    [ "$SF" = stopped ] && [ "$ZY" = stopped ] && break
    i=$((i + 1))
    sleep 1
done

echo "DRM file-descriptor owners:"
for PROC in /proc/[0-9]*; do
    PID=${PROC#/proc/}
    for FD in "$PROC"/fd/*; do
        TARGET=$(readlink "$FD" 2>/dev/null) || continue
        case "$TARGET" in
            /dev/dri/*)
                CMD=$(tr '\000' ' ' <"$PROC/cmdline" 2>/dev/null)
                echo "pid=$PID fd=${FD##*/} target=$TARGET cmd=$CMD"
                ;;
        esac
    done
done

if [ -r /sys/kernel/debug/dri/0/clients ]; then
    echo "DRM clients:"
    cat /sys/kernel/debug/dri/0/clients
fi

setprop ctl.start surfaceflinger
setprop ctl.start zygote
exit 0
