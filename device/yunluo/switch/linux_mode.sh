# Android -> Linux, first half: quiesce Android's framework in an orderly way.
# libexec/bookos-switch then runs bookos-gui.sh (display, touch, desktop),
# bookos-network.sh and the Bluetooth starter, the same as at boot.
log "android->linux: syncing and stopping the framework"
sync
setprop ctl.stop zygote
svc_wait zygote stopped 20 || log "zygote did not stop in 20 s; bookos-gui.sh will retry"
sync
exit 0
