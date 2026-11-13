# Linux -> Android, live. Exit 0 = Android is up and stable; anything else
# makes the wrapper roll back to Linux (exit 3 = system_server crash loop).
# Order follows bookos-gui.sh's restore path: hwc, pq, surfaceflinger, zygote.
# Never writes sys.boot_completed and never touches slots or partitions.

NAMES="plasmashell plasma_session startplasma-wayland ksmserver kded6 kwin_wayland
 Xwayland Xorg maliit-keyboard pipewire-pulse wireplumber pipewire kscreenlocker_greet
 kglobalacceld upowerd bookos-touch bookos-touch-bridge NetworkManager"
MATCHES="/usr/bin/kwin_wayland bookos-plasma-wayland-session bookos-seat-broker.py
 bookos-osk-keys.py autorotate-wayland.py dpms_wayland.py power_button.py
 bookos-tablet-ux.sh boot-splash.py bookos-upower-yunluo
 bookos-bt-bridge.py [/]usr/libexec/bluetooth/bluetoothd"

pids_of() {
    for N in $NAMES; do pidof "$N"; done
    for M in $MATCHES; do pgrep -f "$M"; done
}
reap() {
    for SIG in TERM KILL; do
        PIDS=$(pids_of)
        [ -z "$PIDS" ] && return 0
        kill -$SIG $PIDS 2>/dev/null
        i=0
        while [ "$i" -lt 6 ] && [ -n "$(pids_of)" ]; do i=$((i + 1)); sleep 1; done
    done
    [ -z "$(pids_of)" ]
}
drm_holders() {
    for P in /proc/[0-9]*; do
        ls -l "$P/fd" 2>/dev/null | grep -q 'dri/card0' && echo "${P#/proc/}"
    done
}

log "linux->android: stopping the BookOS desktop and its takeovers"
reap || log "warning: some desktop processes survived SIGKILL"
rm -f /dev/input/bookos-touch "$ROOTFS"/run/user/1000/bookos-*-ready \
    "$ROOTFS"/run/bookos-bt-bridge.pid "$ROOTFS"/run/bookos-bluetoothd.pid \
    "$ROOTFS"/run/bookos-bt-hci-setup "$ROOTFS"/run/bookos-seat-broker.pid

# A surviving fd to card0 (broker, KWin, splash) would keep DRM master from hwc.
HELD=$(drm_holders)
if [ -n "$HELD" ]; then
    log "card0 still held by: $HELD; killing"
    kill -9 $HELD 2>/dev/null
    sleep 1
    HELD=$(drm_holders)
    if [ -n "$HELD" ]; then log "card0 still held by: $HELD"; exit 5; fi
fi
# Undo the PQ bypass the neutral relay left behind before hwc takes the panel.
chroot "$ROOTFS" /usr/local/sbin/bookos-mtk-pq-bypass vendor || log "pq-bypass vendor failed; continuing"

# Audio: the route monitor's trap powers the amps off and restarts audio-hal + audioserver.
for PID in $(pgrep -f '/data/local/tmp/bookos-audio-route.sh'); do kill -TERM "$PID" 2>/dev/null; done
i=0
while [ "$i" -lt 8 ] && [ -n "$(pgrep -f '/data/local/tmp/bookos-audio-route.sh')" ]; do i=$((i + 1)); sleep 1; done
for PID in $(pgrep -f '/data/local/tmp/bookos-audio-route.sh'); do kill -9 "$PID" 2>/dev/null; done
rm -f /data/local/tmp/bookos-audio-active
setprop ctl.start vendor.audio-hal
setprop ctl.start audioserver

# Wi-Fi: Linux's stack is already reaped; hand the radio back.
WPA=$(pidof wpa_supplicant)
[ -n "$WPA" ] && kill -9 $WPA 2>/dev/null
ip addr flush dev wlan0 2>/dev/null
ip link set wlan0 down 2>/dev/null
rm -rf "$ROOTFS"/run/NetworkManager
rm -f "$ROOTFS"/run/udev/data/n*
printf 0 >/dev/wmtWifi 2>/dev/null || log "wmtWifi 0 not accepted; Android's HAL must power Wi-Fi itself"

# Bluetooth: WMT powers down asynchronously once /dev/stpbt is closed.
i=0
while [ "$i" -lt 15 ] && [ -e /sys/class/bluetooth/hci0 ]; do i=$((i + 1)); sleep 1; done

# Backlight: the BookOS kernel's led-backlight driver calls led_sysfs_disable()
# on lcd-backlight, so Android's lights HAL gets EBUSY and system_server dies
# in setBrightness. Unbinding hands the LED back; linux_mode.sh rebinds it.
BL_DRV=/sys/bus/platform/drivers/led-backlight
if [ -e "$BL_DRV/bookos-backlight" ]; then
    echo -n bookos-backlight >"$BL_DRV/unbind" || log "led-backlight unbind failed"
fi
[ -e "$BL_DRV/bookos-backlight" ] && log "warning: led-backlight still bound; Android brightness will fail"
setprop ctl.restart vendor.light-default

safe_sync
log "linux->android: starting Android display stack"
setprop ctl.start vendor.hwcomposer-2-3
svc_wait vendor.hwcomposer-2-3 running 10 || { log "hwcomposer did not start"; exit 6; }
setprop ctl.start pq-2-2
setprop ctl.start surfaceflinger
svc_wait surfaceflinger running 15 || { log "surfaceflinger did not start"; exit 6; }
setprop ctl.start vendor.wifi_hal_legacy
# ctl.stop/ctl.start skip zygote's "onrestart" actions (init.zygote64.rc), which
# Android relies on after system_server dies. Without the netd restart the new
# system_server crashes in DnsManager. Do them by hand, as init would.
/system/bin/vdc volume abort_fuse >/dev/null 2>&1 &
for SVC in audioserver cameraserver media media.tuner netd wificond; do
    setprop ctl.restart "$SVC"
done
sleep 2
# zygote_secondary was left running since boot; a stop (unlike a crash) runs no
# onrestart, so restart it cleanly next to the new zygote.
setprop ctl.stop zygote_secondary
svc_wait zygote_secondary stopped 10 || log "zygote_secondary did not stop"
log "linux->android: starting zygote"
setprop ctl.start zygote
setprop ctl.start zygote_secondary

# sys.boot_completed is already 1, so it proves nothing: require one stable
# system_server. Two PID changes mean a crash loop, which can end in RescueParty.
last=; stable=0; changes=0; i=0
while [ "$i" -lt 150 ]; do
    P=$(pidof system_server | cut -d' ' -f1)
    if [ -n "$P" ]; then
        if [ "$P" = "$last" ]; then
            stable=$((stable + 1))
        else
            [ -n "$last" ] && changes=$((changes + 1))
            last=$P; stable=0
        fi
    fi
    if [ "$changes" -ge 2 ]; then log "system_server crash loop"; exit 3; fi
    if [ "$stable" -ge 15 ] && [ "$(getprop init.svc.zygote)" = running ] && \
       [ "$(getprop init.svc.surfaceflinger)" = running ]; then
        log "linux->android: Android is up (system_server $last)"
        exit 0
    fi
    i=$((i + 1))
    sleep 1
done
log "Android did not come up within the timeout"
exit 7
