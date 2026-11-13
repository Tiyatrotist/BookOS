#!/system/bin/sh
# Start the BookOS Debian userspace after Android has mounted and unlocked
# /data.  This runs only from the experimental slot-A kernel bridge.

set -u

LEGACY_ROOTFS_IMAGE=/data/local/tmp/bookos-rootfs-rc3-final.ext4
APP_ROOTFS_IMAGE=/data/local/tmp/bookos-rootfs-rc13-8g.ext4
APP_ROOTFS_MARKER=/data/local/tmp/bookos-use-rootfs-rc13
ROOTFS_IMAGE=$LEGACY_ROOTFS_IMAGE
ROOTFS_MOUNT=/data/local/bookos-root
LOG=/data/local/tmp/bookos-runtime.log
READY=/data/local/tmp/bookos-runtime.ready

exec >>"$LOG" 2>&1
echo "$(date '+%Y-%m-%dT%H:%M:%S%z') BookOS launcher start"

# The Android 5.10 usermode-helper workqueue runs as SCHED_RR/48 on yunluo.
# call_usermodehelper() resets niceness but leaves that real-time policy in
# place, so the shell and every Debian desktop process used to inherit it.
# Return the launcher to the normal scheduler before creating any children.
# Android's Toybox syntax is `-p PID [PRIORITY]` (util-linux uses the
# opposite argument order). This launcher executes outside the Debian chroot.
if ! chrt -o -p $$ 0; then
    echo "failed to reset inherited real-time scheduling policy"
    exit 32
fi

if [ -f "$APP_ROOTFS_MARKER" ]; then
    ROOTFS_IMAGE=$APP_ROOTFS_IMAGE
fi

if [ ! -f "$ROOTFS_IMAGE" ]; then
    echo "rootfs image missing: $ROOTFS_IMAGE"
    exit 20
fi

mkdir -p "$ROOTFS_MOUNT"
if ! grep -q " $ROOTFS_MOUNT " /proc/mounts; then
    LOOP_DEVICE=$(losetup -f) || exit 21
    losetup "$LOOP_DEVICE" "$ROOTFS_IMAGE" || exit 22
    mount -t ext4 -o rw,noatime "$LOOP_DEVICE" "$ROOTFS_MOUNT" || exit 23
    echo "mounted $ROOTFS_IMAGE on $ROOTFS_MOUNT using $LOOP_DEVICE"
fi

bind_mount() {
    SOURCE=$1
    TARGET=$2
    mkdir -p "$TARGET"
    if ! grep -q " $TARGET " /proc/mounts; then
        mount -o bind "$SOURCE" "$TARGET" || return 1
    fi
}

bind_mount /dev "$ROOTFS_MOUNT/dev" || exit 24
bind_mount /proc "$ROOTFS_MOUNT/proc" || exit 25
bind_mount /sys "$ROOTFS_MOUNT/sys" || exit 26
mkdir -p "$ROOTFS_MOUNT/mnt/android-data"
bind_mount /data "$ROOTFS_MOUNT/mnt/android-data" || exit 27

mkdir -p "$ROOTFS_MOUNT/run"
if ! grep -q " $ROOTFS_MOUNT/run " /proc/mounts; then
    mount -t tmpfs -o mode=0755,nosuid,nodev tmpfs "$ROOTFS_MOUNT/run" || exit 28
fi
mkdir -p "$ROOTFS_MOUNT/run/sshd"

# Desktop components expect a system bus even though Android remains PID 1.
# Start the Debian bus directly; no systemd instance is required for bring-up.
mkdir -p "$ROOTFS_MOUNT/run/dbus"
rm -f "$ROOTFS_MOUNT/run/dbus/pid"
if [ ! -S "$ROOTFS_MOUNT/run/dbus/system_bus_socket" ]; then
    chroot "$ROOTFS_MOUNT" /usr/bin/dbus-daemon \
        --system --fork --nopidfile || exit 31
fi

# Bring up yunluo's stock MediaTek controller through Linux VHCI. This is
# isolated from Android's binder services and writes no partition or firmware.
if [ -x "$ROOTFS_MOUNT/usr/local/sbin/bookos-start-bluetooth" ]; then
    # The kernel usermode-helper exits as soon as this launcher returns. Keep
    # the controller bring-up independent of that parent session; otherwise a
    # cold boot can leave the VHCI bridge alive but terminate the helper before
    # bluetoothd is started.
    chroot "$ROOTFS_MOUNT" /usr/bin/nohup \
        /usr/local/sbin/bookos-start-bluetooth --cold-boot \
        </dev/null >/dev/null 2>&1 &
fi

# The image is built offline, so generate per-device host keys on first start.
# SSH problems must not keep the GUI and network from starting; log and go on.
SSH_STATUS=started
chroot "$ROOTFS_MOUNT" /usr/bin/ssh-keygen -A || SSH_STATUS=hostkey-failed

# Authentication policy lives only in the rootfs (/etc/ssh/sshd_config.d/
# 10-bookos.conf, managed by bookos-harden-ssh). No -o flag here may set it:
# command-line values would override that file on every boot.
if [ "$SSH_STATUS" = started ] && { [ ! -s "$ROOTFS_MOUNT/run/sshd-bookos.pid" ] || \
   ! kill -0 "$(cat "$ROOTFS_MOUNT/run/sshd-bookos.pid" 2>/dev/null)" 2>/dev/null; }; then
    chroot "$ROOTFS_MOUNT" /usr/sbin/sshd \
        -p 2222 \
        -o PidFile=/run/sshd-bookos.pid \
        -o PermitRootLogin=no || SSH_STATUS=sshd-failed
fi
# Volume Up + Down chord daemon for the Android <-> Linux switch. Started after
# sshd so a bug in it can never cost the recovery path; failure is not fatal.
if [ -x "$ROOTFS_MOUNT/usr/local/sbin/bookos-switchd" ]; then
    chroot "$ROOTFS_MOUNT" /usr/bin/nohup /usr/local/sbin/bookos-switchd \
        </dev/null >/dev/null 2>&1 &
fi
[ "$SSH_STATUS" = started ] || echo "BookOS SSH unavailable ($SSH_STATUS); continuing without it"

{
    echo "status=ready"
    echo "slot=$(getprop ro.boot.slot_suffix)"
    echo "kernel=$(uname -r)"
    echo "boot_id=$(cat /proc/sys/kernel/random/boot_id)"
    echo "rootfs_image=$ROOTFS_IMAGE"
    echo "ssh_port=2222"
    echo "ssh=$SSH_STATUS"
    if [ -f /data/local/tmp/bookos-enable-gui ]; then
        echo "gui=enabled"
    else
        echo "gui=disabled"
    fi
} >"$READY"
chmod 0644 "$READY" "$LOG"
echo "BookOS Debian userspace ready"

# GUI activation is deliberately separate.  The marker is added only after
# SSH/chroot validation, so a display failure cannot remove the recovery path.
GUI_WILL_START=no
if [ -f /data/local/tmp/bookos-enable-gui ] && \
   [ -x /data/local/tmp/bookos-gui.sh ]; then
    GUI_WILL_START=yes
    rm -f /data/local/tmp/bookos-gui.ready
    /data/local/tmp/bookos-gui.sh >>"$LOG" 2>&1 &
fi

if [ -x /data/local/tmp/bookos-network.sh ]; then
    /data/local/tmp/bookos-network.sh >>"$LOG" 2>&1 &
fi

# When no GUI starts, a healthy boot means userspace plus SSH are up: commit it
# here (with the GUI, bookos-gui.sh commits once the desktop is ready).
# Uncommitted, Android's userdata checkpoint rolls back every /data write from
# this session, and slot A uses up a boot retry. See docs/slot-a-checkpoint.md.
# shortcut: this no-GUI path has not been run on the device yet (the GUI path
# has); test it once before relying on it.
if [ "$GUI_WILL_START" = no ] && [ "$SSH_STATUS" = started ] && \
   grep -Eq '^[^ ]+ /data f2fs [^ ]*checkpoint=disable' /proc/mounts; then
    if COMMIT_OUT=$(/system/bin/timeout 60 /system/bin/vdc checkpoint commitChanges 2>&1); then
        echo "BookOS boot committed: /data checkpoint ended, slot $(getprop ro.boot.slot_suffix) marked successful"
    else
        echo "BookOS boot commit FAILED; /data writes of this session will be rolled back: $(echo "$COMMIT_OUT" | tail -n 2 | tr '\n' ' ')"
    fi
fi

exit 0
