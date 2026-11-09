#!/system/bin/sh
# Power the yunluo smart speakers only while the verified DL1 PCM is running.

set -u

LOG=/data/local/tmp/bookos-audio-route.log
T=/system_ext/bin/tinymix
PCM_STATUS=/proc/asound/card0/pcm0p/sub0/status
ACTIVE_MARKER=/data/local/tmp/bookos-audio-active
ACTIVE=unknown
BRIDGE=/data/local/tmp/bookos-audio-bridge
FIFO=/data/local/bookos-root/run/user/1000/bookos-speakers.fifo

exec >>"$LOG" 2>&1

route_off() {
    "$T" -D 0 'I2S3_CH1 DL1_CH1' 0
    "$T" -D 0 'I2S3_CH2 DL1_CH2' 0
    "$T" -D 0 'SpkrRight Two Sipa Power' Off
    "$T" -D 0 'SpkrRight One Sipa Power' Off
    "$T" -D 0 'SpkrLeft Two Sipa Power' Off
    "$T" -D 0 'SpkrLeft One Sipa Power' Off
    ACTIVE=0
}

route_on() {
    "$T" -D 0 'I2S3_CH1 DL1_CH1' 1
    "$T" -D 0 'I2S3_CH2 DL1_CH2' 1
    "$T" -D 0 'SpkrRight Two Sipa Audio Scene' Playback
    "$T" -D 0 'SpkrRight One Sipa Audio Scene' Playback
    "$T" -D 0 'SpkrLeft Two Sipa Audio Scene' Playback
    "$T" -D 0 'SpkrLeft One Sipa Audio Scene' Playback
    "$T" -D 0 'SpkrRight Two Sipa Power' On
    "$T" -D 0 'SpkrRight One Sipa Power' On
    "$T" -D 0 'SpkrLeft Two Sipa Power' On
    "$T" -D 0 'SpkrLeft One Sipa Power' On
    ACTIVE=1
}

cleanup() {
    [ -n "${BRIDGE_PID:-}" ] && kill "$BRIDGE_PID" 2>/dev/null || true
    route_off
    setprop ctl.start vendor.audio-hal
    setprop ctl.start audioserver
}
trap cleanup EXIT HUP INT TERM

BOOKOS_SERIAL=$(cat /data/local/tmp/bookos-device-serial 2>/dev/null || cat /mnt/android-data/local/tmp/bookos-device-serial 2>/dev/null || true)
case "$BOOKOS_SERIAL" in *[!A-Za-z0-9]*) BOOKOS_SERIAL= ;; esac
if [ -z "$BOOKOS_SERIAL" ] || \
   [ "$(getprop ro.serialno)" != "$BOOKOS_SERIAL" ] || \
   [ "$(getprop ro.product.vendor.device)" != yunluo ] || \
   [ "$(getprop ro.boot.slot_suffix)" != _a ] || \
   [ "$(getprop ro.boot.flash.locked)" != 0 ] || \
   ! grep -q 'bookos.runtime=1' /proc/cmdline; then
    echo "BookOS audio route device/slot gate failed"
    exit 47
fi

setprop ctl.stop audioserver
setprop ctl.stop vendor.audio-hal
sleep 1
route_off
if [ ! -x "$BRIDGE" ]; then
    echo "BookOS tinyalsa audio bridge is missing"
    exit 44
fi
"$BRIDGE" "$FIFO" >>"$LOG" 2>&1 &
BRIDGE_PID=$!
echo "$(date '+%Y-%m-%dT%H:%M:%S%z') BookOS audio route ready"

while true; do
    kill -0 "$BRIDGE_PID" 2>/dev/null || exit 45
    if [ -f "$ACTIVE_MARKER" ]; then
        [ "$ACTIVE" = 1 ] || route_on
    else
        [ "$ACTIVE" = 0 ] || route_off
    fi
    sleep 0.05
done
