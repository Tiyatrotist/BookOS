#!/bin/sh
# Run as root inside the BookOS Debian chroot, with an unpacked device/yunluo
# directory as argument. Never mounts or writes a boot partition.
set -eu
SOURCE=$(CDPATH= cd -- "$1" && pwd -P)
# Everything below runs as root from $SOURCE, so the desktop user must not be
# able to swap files under it: every path component must be root-owned and not
# group/other-writable (stage in e.g. /root/bookos-stage, never ~bookos or /tmp).
DIR=$SOURCE
while :; do
    case "$(stat -c '%u %A' "$DIR")" in
        "0 "?????w????|"0 "????????w?) OK=no ;;
        "0 "*) OK=yes ;;
        *) OK=no ;;
    esac
    [ "$OK" = yes ] || { echo "refusing: $DIR must be root-owned and not group/other-writable" >&2; exit 78; }
    [ "$DIR" = / ] && break
    DIR=$(dirname "$DIR")
done
# ...and so must everything inside the bundle (extract it as root, e.g.
# tar -C /root/bookos-stage -xzf bundle.tar.gz).
if [ -n "$(find "$SOURCE" \( ! -user 0 -o -perm /022 -o -type l \) -print 2>/dev/null | head -n 1)" ]; then
    echo "refusing: bundle entries must be root-owned, not group/other-writable, and contain no symlinks" >&2
    exit 78
fi
# Root writes below go through /mnt/android-data, which the desktop uid (=
# Android system, owner of /data) could redirect by renaming /data/local.
# Require the expected real directories before writing anything there.
[ ! -L /mnt/android-data/local ] && [ "$(stat -c '%u' /mnt/android-data/local)" = 0 ] && \
[ ! -L /mnt/android-data/local/tmp ] && [ "$(stat -c '%u' /mnt/android-data/local/tmp)" = 2000 ] || {
    echo "refusing: /mnt/android-data/local or local/tmp is not the expected root/shell-owned directory" >&2
    exit 78
}
# An uncommitted boot (Android userdata checkpoint still active) rolls back
# every /data write at the next reboot, including this installation. Refuse
# instead of reporting a success that vanishes. See docs/slot-a-checkpoint.md.
if grep -Eq '^[^ ]+ /mnt/android-data f2fs [^ ]*checkpoint=disable' /proc/mounts; then
    echo "refusing: this boot is not committed (/data checkpoint active), so the install would be rolled back at the next reboot." >&2
    echo "If the desktop is still starting, wait for boot_committed=committed in /data/local/tmp/bookos-gui.ready. If the deployed scripts predate the commit fix, or the GUI failed, deploy from slot B: see the deployment note in docs/slot-a-checkpoint.md." >&2
    exit 79
fi
grep -q 'bookos.runtime=1' /proc/cmdline
[ "$(chroot /proc/1/root /system/bin/getprop ro.product.vendor.device)" = yunluo ]
[ "$(chroot /proc/1/root /system/bin/getprop ro.boot.slot_suffix)" = _a ]
[ "$(chroot /proc/1/root /system/bin/getprop ro.boot.flash.locked)" = 0 ]
(cd "$SOURCE" && sha256sum -c SHA256SUMS)
# The expected serial travels in the checksummed bundle, never in Git. It must
# match this unit before anything is written; runtime gates read the copy below.
EXPECTED_SERIAL=$(cat "$SOURCE/device-serial")
[ -n "$EXPECTED_SERIAL" ]
[ "$(chroot /proc/1/root /system/bin/getprop ro.serialno)" = "$EXPECTED_SERIAL" ]
install -m 0644 "$SOURCE/device-serial" /mnt/android-data/local/tmp/bookos-device-serial
# Refuse a partial installation when the local seat broker dependency is
# absent. Clean rootfs builds install it through desktop-packages.list.
/usr/bin/python3 -c 'import dbus_next'
# The original image import lost the PAM helper's group; the rootfs builder
# also created shadow as root-only. Restore Debian metadata, never passwords.
/usr/bin/python3 "$SOURCE/repair-auth.py"
# Android mounts procfs with hidepid=invisible,gid=3009. PolicyKit drops to
# its service user, so without this standard Android readproc group it cannot
# inspect a desktop caller and denies every authorization before evaluating
# our narrow NetworkManager rule.
if ! getent group 3009 >/dev/null; then
    groupadd --gid 3009 android_readproc
fi
if [ "$(getent group 3009 | cut -d: -f1)" != android_readproc ]; then
    echo "GID 3009 is not the expected android_readproc group" >&2
    exit 77
fi
usermod --append --groups android_readproc polkitd
BACKUP="/var/backups/bookos-ui/$(date +%Y%m%dT%H%M%S)"
mkdir -p "$BACKUP" /usr/local/lib/bookos
for FILE in /usr/local/bin/bookos-plasma-session /usr/local/bin/bookos-lxqt-session \
            /usr/local/sbin/bookos-switch-to-lxqt \
            /usr/local/bin/bookos-welcome \
            /mnt/android-data/local/tmp/bookos-start.sh \
            /mnt/android-data/local/tmp/bookos-gui.sh \
            /mnt/android-data/local/tmp/bookos-backlight.sh \
            /home/bookos/.config/ksplashrc /home/bookos/.config/kwinrc \
            /home/bookos/.config/kdeglobals /home/bookos/.config/breezerc \
            /etc/UPower/UPower.conf; do
    if [ -f "$FILE" ]; then
        cp -p "$FILE" "$BACKUP/$(basename "$FILE")"
    fi
done
MALIIT_KEYBOARD_QML=/usr/lib/aarch64-linux-gnu/maliit/keyboard2/qml/Keyboard.qml
if [ -f "$MALIIT_KEYBOARD_QML" ]; then
    mkdir -p "$BACKUP/maliit"
    cp -p "$MALIIT_KEYBOARD_QML" "$BACKUP/maliit/Keyboard.qml"
    install -m 0644 "$SOURCE/maliit/Keyboard.qml" "$MALIIT_KEYBOARD_QML"
    # The replacement Keyboard.qml imports these; rollback-osk.sh removes them.
    install -d -m 0755 "$(dirname "$MALIIT_KEYBOARD_QML")/bookos"
    install -m 0644 "$SOURCE/maliit/bookos/BKey.qml" "$SOURCE/maliit/bookos/Glyphs.qml" \
        "$SOURCE/maliit/bookos/Pages.js" "$SOURCE/maliit/bookos/OskBridge.js" \
        "$(dirname "$MALIIT_KEYBOARD_QML")/bookos/"
fi
MALIIT_TABLET_JSON=/usr/share/maliit/keyboard2/devices/tablet.json
if [ -f "$MALIIT_TABLET_JSON" ]; then
    mkdir -p "$BACKUP/maliit"
    cp -p "$MALIIT_TABLET_JSON" "$BACKUP/maliit/tablet.json"
    install -m 0644 "$SOURCE/maliit/tablet.json" "$MALIIT_TABLET_JSON"
fi
MALIIT_KEYBOARD_TR_QML=/usr/lib/aarch64-linux-gnu/maliit/keyboard2/languages/tr/Keyboard_tr.qml
if [ -f "$MALIIT_KEYBOARD_TR_QML" ]; then
    mkdir -p "$BACKUP/maliit"
    cp -p "$MALIIT_KEYBOARD_TR_QML" "$BACKUP/maliit/Keyboard_tr.qml"
    install -m 0644 "$SOURCE/maliit/Keyboard_tr.qml" "$MALIIT_KEYBOARD_TR_QML"
fi
if [ -d /usr/local/lib/bookos ]; then
    cp -a /usr/local/lib/bookos "$BACKUP/ui"
fi
if [ -d /home/bookos/.config/lxqt ]; then
    cp -a /home/bookos/.config/lxqt "$BACKUP/lxqt"
fi
install -m 0644 "$SOURCE/ui/orientation.py" "$SOURCE/ui/autorotate.py" \
    "$SOURCE/ui/display_power.py" "$SOURCE/ui/power_button.py" "$SOURCE/ui/power_keys.py" /usr/local/lib/bookos/
install -m 0644 "$SOURCE/orientation_wayland.py" "$SOURCE/autorotate-wayland.py" "$SOURCE/dpms_wayland.py" \
    "$SOURCE/bookos-seat-broker.py" "$SOURCE/bookos-bt-bridge.py" \
    /usr/local/lib/bookos/
install -m 0755 "$SOURCE/force-full-repaint.py" "$SOURCE/bookos-osk-keys.py" /usr/local/lib/bookos/
install -m 0755 "$SOURCE/bookos-upower-yunluo.sh" \
    "$SOURCE/bookos-upower-yunluo-namespace.sh" /usr/local/lib/bookos/
install -m 0755 "$SOURCE/lib/libbookos-kwin-transform.so" \
    /usr/local/lib/bookos/libbookos-kwin-transform.so
install -m 0755 "$SOURCE/lib/bookos-audio-bridge" \
    /mnt/android-data/local/tmp/bookos-audio-bridge
install -m 0755 "$SOURCE/lib/bookos-mtk-pq-bypass" \
    /usr/local/sbin/bookos-mtk-pq-bypass
# Root wrappers for the desktop's three sudo actions, the root-owned Android
# helper copies they feed on stdin, and the hardening tools. This never changes
# sudoers or sshd policy: only bookos-harden-sudo and bookos-harden-ssh do.
install -d -o root -g root -m 0755 /usr/local/libexec/bookos \
    /usr/local/libexec/bookos/android /usr/local/share/bookos/hardening
install -o root -g root -m 0755 "$SOURCE/libexec/bookos-panel-restore" "$SOURCE/libexec/bookos-osk-udev" \
    "$SOURCE/libexec/bookos-power-helper" "$SOURCE/libexec/bookos-sysinfo" \
    "$SOURCE/libexec/bookos-switch" /usr/local/libexec/bookos/
# The management CLI (`bookos durum|doktor|...`), python3 stdlib only.
install -o root -g root -m 0755 "$SOURCE/bookos-cli.py" /usr/local/bin/bookos
install -o root -g root -m 0755 "$SOURCE/bookos-backlight.sh" \
    "$SOURCE/bookos-power.sh" "$SOURCE/bookos-gui.sh" "$SOURCE/bookos-network.sh" \
    "$SOURCE/switch/common.sh" "$SOURCE/switch/android_mode.sh" "$SOURCE/switch/linux_mode.sh" \
    /usr/local/libexec/bookos/android/
# Android <-> Linux live switch: chord daemon (started by bookos-start.sh) and launcher.
install -o root -g root -m 0755 "$SOURCE/switch/bookos-switchd.py" /usr/local/sbin/bookos-switchd
install -Dm 0644 "$SOURCE/rootfs-overlay/usr/share/applications/bookos-android-gec.desktop" \
    /usr/share/applications/bookos-android-gec.desktop
install -o root -g root -m 0755 "$SOURCE/hardening/bookos-harden-sudo" \
    "$SOURCE/hardening/bookos-harden-ssh" "$SOURCE/hardening/bookos-add-admin" \
    /usr/local/sbin/
install -o root -g root -m 0644 "$SOURCE/rootfs-overlay/etc/sudoers.d/bookos" \
    /usr/local/share/bookos/hardening/sudoers-bookos
install -o root -g root -m 0644 "$SOURCE/rootfs-overlay/etc/sudoers.d/bookosadm" \
    /usr/local/share/bookos/hardening/sudoers-bookosadm
install -o root -g root -m 0644 "$SOURCE/rootfs-overlay/etc/ssh/sshd_config.d/10-bookos.conf" \
    /usr/local/share/bookos/hardening/sshd-10-bookos.conf
# bookos-gui.sh refuses to start without the touch bridge. Provide it on fresh
# rootfs images, but never replace a binary already validated on this unit.
TOUCH_BRIDGE=/usr/local/sbin/bookos-touch-bridge
if [ -x "$TOUCH_BRIDGE" ]; then
    echo "Keeping existing $TOUCH_BRIDGE"
else
    if [ -e "$TOUCH_BRIDGE" ]; then
        cp -p "$TOUCH_BRIDGE" "$BACKUP/bookos-touch-bridge"
    fi
    install -m 0755 "$SOURCE/lib/bookos-touch-bridge" "$TOUCH_BRIDGE"
fi
install -Dm 0644 "$SOURCE/audio/volume-prime.wav" \
    /usr/local/share/bookos/volume-prime.wav
# The old Plymouth "infinity" splash is retired: bootanim (Android stage) and the
# KSplash theme now cover boot, and the splash cost up to 14 s before the desktop.
# bookos-gui.sh only runs it when boot-splash.py exists, so removing the file and
# theme (backed up) is enough on devices that still have them.
if [ -e /usr/local/lib/bookos/boot-splash.py ] || [ -d /usr/share/plymouth/themes/bookos ]; then
    mkdir -p "$BACKUP/plymouth"
    [ -e /usr/local/lib/bookos/boot-splash.py ] && \
        mv -f /usr/local/lib/bookos/boot-splash.py "$BACKUP/plymouth/"
    [ -d /usr/share/plymouth/themes/bookos ] && \
        mv -f /usr/share/plymouth/themes/bookos "$BACKUP/plymouth/theme-bookos"
    echo "Old Plymouth splash removed; backup in $BACKUP/plymouth"
fi
# Cosmetic only: a boot-animation failure must not abort the UI install.
/bin/sh "$SOURCE/bootanim/install.sh" || echo "WARNING: bootanim install failed, continuing" >&2
# Cosmetic only, like the boot animation: colour schemes, wallpaper, Look-and-Feel.
/bin/sh "$SOURCE/brand/install.sh" || echo "WARNING: brand install failed, continuing" >&2
install -m 0755 "$SOURCE/bookos-plasma-session.sh" /usr/local/bin/bookos-plasma-session
install -m 0755 "$SOURCE/bookos-plasma-wayland-session.sh" \
    /usr/local/bin/bookos-plasma-wayland-session
install -m 0755 "$SOURCE/bookos-start-seat-broker.sh" \
    /usr/local/sbin/bookos-start-seat-broker
install -m 0755 "$SOURCE/bookos-start-bluetooth.sh" \
    /usr/local/sbin/bookos-start-bluetooth
KERNEL_RELEASE=$(uname -r)
install -Dm 0644 "$SOURCE/lib/hci_vhci.ko" \
    "/usr/local/lib/bookos/modules/$KERNEL_RELEASE/hci_vhci.ko"
test "$(/usr/sbin/modinfo -F vermagic "$SOURCE/lib/hci_vhci.ko")" = \
    "$KERNEL_RELEASE SMP preempt mod_unload modversions aarch64"
install -m 0755 "$SOURCE/bookos-prepare-wayland-input.py" \
    /usr/local/sbin/bookos-prepare-wayland-input
install -m 0755 "$SOURCE/bookos-test-plasma-wayland.sh" \
    /usr/local/sbin/bookos-test-plasma-wayland
# Remove only BookOS's obsolete LXQt launchers/configuration. Package removal
# is intentionally left to a later, separately validated rootfs rebuild.
rm -f /usr/local/bin/bookos-lxqt-session /usr/local/sbin/bookos-switch-to-lxqt
rm -rf /home/bookos/.config/lxqt
if [ -f /etc/X11/xorg.conf.d/20-bookos-cursor.conf ]; then
    cp -p /etc/X11/xorg.conf.d/20-bookos-cursor.conf "$BACKUP/20-bookos-cursor.conf"
fi
install -Dm 0644 "$SOURCE/xorg/20-bookos-cursor.conf" /etc/X11/xorg.conf.d/20-bookos-cursor.conf
if [ -f /etc/X11/xorg.conf.d/90-bookos-touch.conf ]; then
    cp -p /etc/X11/xorg.conf.d/90-bookos-touch.conf "$BACKUP/90-bookos-touch.conf"
fi
install -Dm 0644 "$SOURCE/xorg/90-bookos-touch.conf" /etc/X11/xorg.conf.d/90-bookos-touch.conf
# The user wants the desktop's native UI, without a BookOS welcome overlay.
# Retain backups of our old files before removing only those known additions.
for FILE in /usr/local/bin/bookos-welcome /usr/local/lib/bookos/bookos_ui.py \
            /usr/share/applications/bookos-welcome.desktop \
            /home/bookos/Desktop/bookos-welcome.desktop \
            /usr/share/icons/hicolor/scalable/apps/bookos.svg; do
    if [ -f "$FILE" ]; then
        mkdir -p "$BACKUP/removed$(dirname "$FILE")"
        cp -p "$FILE" "$BACKUP/removed$FILE"
        rm -f "$FILE"
    fi
done
install -Dm 0644 "$SOURCE/rootfs-overlay/etc/xdg/ksplashrc" /etc/xdg/ksplashrc
install -Dm 0644 "$SOURCE/rootfs-overlay/etc/UPower/UPower.conf" \
    /etc/UPower/UPower.conf
install -Dm 0644 \
    "$SOURCE/rootfs-overlay/etc/polkit-1/rules.d/49-bookos-network.rules" \
    /etc/polkit-1/rules.d/49-bookos-network.rules
install -Dm 0644 \
    "$SOURCE/rootfs-overlay/etc/pipewire/pipewire.conf.d/20-bookos-yunluo-speakers.conf" \
    /etc/pipewire/pipewire.conf.d/20-bookos-yunluo-speakers.conf
install -Dm 0644 \
    "$SOURCE/rootfs-overlay/etc/pipewire/pipewire-pulse.conf.d/20-bookos-yunluo-speakers.conf" \
    /etc/pipewire/pipewire-pulse.conf.d/20-bookos-yunluo-speakers.conf
# The ext4 rootfs import also lost this package-owned directory's polkitd
# group. Without execute permission the dropped daemon cannot load any local
# rule, including the narrow NetworkManager allowlist above.
chown root:polkitd /etc/polkit-1/rules.d
chmod 0750 /etc/polkit-1/rules.d
# Use the light BookOS splash (static images, one animator) when bootanim
# installed it; otherwise skip KSplash on the software-rendered desktop.
# Change only these keys; the original is retained in BACKUP.
if [ -f /usr/share/plasma/look-and-feel/org.bookos.splash/contents/splash/Splash.qml ]; then
    KSPLASH_ENGINE=KSplashQML; KSPLASH_THEME=org.bookos.splash
else
    KSPLASH_ENGINE=none; KSPLASH_THEME=None
fi
runuser -u bookos -- /usr/bin/kwriteconfig6 --file ksplashrc --group KSplash --key Engine "$KSPLASH_ENGINE"
runuser -u bookos -- /usr/bin/kwriteconfig6 --file ksplashrc --group KSplash --key Theme "$KSPLASH_THEME"
runuser -u bookos -- /usr/bin/kwriteconfig6 --file kwinrc --group Compositing --key Enabled false
# Select Debian's real Wayland input-method server. KWin launches this desktop
# entry on its private input-method socket; the Qt Virtual Keyboard plugin by
# itself cannot provide a system-wide keyboard to Plasma applications.
if [ -x /usr/bin/maliit-keyboard ] && \
   [ -f /usr/share/applications/com.github.maliit.keyboard.desktop ]; then
    runuser -u bookos -- /usr/bin/kwriteconfig6 --file kwinrc \
        --group Wayland --key InputMethod \
        /usr/share/applications/com.github.maliit.keyboard.desktop
    runuser -u bookos -- /usr/bin/kwriteconfig6 --file kwinrc \
        --group Wayland --key VirtualKeyboardEnabled true
    # Prefer the tablet-sized Turkish layout while retaining English in the
    # language switcher. Disable haptics until Linux owns a safe vibrator path.
    runuser -u bookos -- /usr/bin/dbus-run-session /usr/bin/gsettings set \
        org.maliit.keyboard.maliit device tablet
    runuser -u bookos -- /usr/bin/dbus-run-session /usr/bin/gsettings set \
        org.maliit.keyboard.maliit enabled-languages "['tr', 'en']"
    runuser -u bookos -- /usr/bin/dbus-run-session /usr/bin/gsettings set \
        org.maliit.keyboard.maliit active-language tr
    runuser -u bookos -- /usr/bin/dbus-run-session /usr/bin/gsettings set \
        org.maliit.keyboard.maliit key-press-haptic-feedback false
    # The custom keyboard has no suggestion/magnifier UI worth the CPU on this
    # software-rendered panel.
    for KEY in predictive-text auto-completion enable-magnifier; do
        runuser -u bookos -- /usr/bin/dbus-run-session /usr/bin/gsettings set \
            org.maliit.keyboard.maliit "$KEY" false
    done
fi
runuser -u bookos -- /usr/bin/kwriteconfig6 --file kdeglobals --group KDE --key AnimationDurationFactor 0
runuser -u bookos -- /usr/bin/kwriteconfig6 --file kdeglobals --group KDE --key SingleClick true
runuser -u bookos -- /usr/bin/kwriteconfig6 --file kdeglobals --group General --key font 'Noto Sans,12,-1,5,50,0,0,0,0,0'
runuser -u bookos -- /usr/bin/kwriteconfig6 --file kdeglobals --group General --key menuFont 'Noto Sans,12,-1,5,50,0,0,0,0,0'
runuser -u bookos -- /usr/bin/kwriteconfig6 --file kdeglobals --group General --key toolBarFont 'Noto Sans,12,-1,5,50,0,0,0,0,0'
runuser -u bookos -- /usr/bin/kwriteconfig6 --file kdeglobals --group ToolbarIcons --key Size 32
runuser -u bookos -- /usr/bin/kwriteconfig6 --file kdeglobals --group WM --key activeFont 'Noto Sans,11,-1,5,50,0,0,0,0,0'
runuser -u bookos -- /usr/bin/kwriteconfig6 --file breezerc --group Windeco --key ButtonSize 4
# Touch UX (title-bar buttons, maximized placement, tablet mode, panel helper).
# Runs after the keys above so both agree; has its own user-config backup.
if install -m 0755 "$SOURCE/bookos-tablet-ux.sh" /usr/local/lib/bookos/bookos-tablet-ux.sh; then
    runuser -u bookos -- /bin/sh /usr/local/lib/bookos/bookos-tablet-ux.sh || \
        echo "warning: bookos-tablet-ux.sh failed; continuing" >&2
else
    echo "warning: bookos-tablet-ux.sh missing from the bundle; touch settings skipped" >&2
fi
# The initial rootfs import lost this package-owned group. Restore only the
# exact Debian statoverride already recorded by dbus.postinst; do not grant
# world execute or relax the D-Bus activation policy.
HELPER=/usr/lib/dbus-1.0/dbus-daemon-launch-helper
if [ "$(dpkg-statoverride --list "$HELPER")" = "root messagebus 4754 $HELPER" ]; then
    stat -c '%u %g %a %n' "$HELPER" >"$BACKUP/dbus-helper-metadata.txt"
    chown root:messagebus "$HELPER"
    chmod 4754 "$HELPER"
fi
for NAME in bookos-start.sh bookos-gui.sh bookos-backlight.sh bookos-power.sh \
            bookos-audio-route.sh; do
    if [ -f "/mnt/android-data/local/tmp/$NAME" ]; then
        cp -p "/mnt/android-data/local/tmp/$NAME" "$BACKUP/$NAME"
    fi
    install -m 0755 "$SOURCE/$NAME" "/mnt/android-data/local/tmp/$NAME"
done
# bookos-start.sh launches bookos-network.sh at boot. Earlier units received it
# by hand, so never swap a deployed copy silently: install it only when absent
# and report a difference for a deliberate, separately tested update.
NETWORK_SCRIPT=/mnt/android-data/local/tmp/bookos-network.sh
if [ ! -e "$NETWORK_SCRIPT" ]; then
    install -m 0755 "$SOURCE/bookos-network.sh" "$NETWORK_SCRIPT"
elif ! cmp -s "$NETWORK_SCRIPT" "$SOURCE/bookos-network.sh"; then
    echo "Note: deployed bookos-network.sh differs from the bundle and was kept;"
    echo "      review the diff and update it deliberately after a tested reboot."
fi
# Stamp the real build version (VERSION, and PRETTY_NAME when the brand package
# already wrote one). NAME and CODENAME are left alone.
if [ -f "$SOURCE/VERSION" ]; then
    STAMP=$(cat "$SOURCE/VERSION")
    case "$STAMP" in
        ""|*[!A-Za-z0-9._+~-]*) echo "refusing: malformed bundle VERSION" >&2; exit 78 ;;
    esac
    if [ -f /etc/bookos-release ]; then
        cp -p /etc/bookos-release "$BACKUP/bookos-release"
    else
        printf '%s\n' NAME=BookOS CODENAME=Fusion >/etc/bookos-release
    fi
    REL_TMP=$(mktemp /etc/.bookos-release.XXXXXX)
    # brand/install.sh ran earlier with the old VERSION: refresh PRETTY_NAME too.
    HAD_PRETTY=0
    ! grep -q '^PRETTY_NAME=' /etc/bookos-release || HAD_PRETTY=1
    {
        grep -Ev '^(VERSION|PRETTY_NAME)=' /etc/bookos-release || true
        echo "VERSION=$STAMP"
        if [ "$HAD_PRETTY" = 1 ]; then echo "PRETTY_NAME=\"BookOS $STAMP (Debian 13 tabanlı)\""; fi
    } >"$REL_TMP"
    chmod 0644 "$REL_TMP"
    mv -f "$REL_TMP" /etc/bookos-release
fi
python3 -m py_compile /usr/local/lib/bookos/*.py
echo "BookOS UI installed. Backup: $BACKUP"
