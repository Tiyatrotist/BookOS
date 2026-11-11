#!/bin/sh
# Run as root in the chroot: restores the stock Maliit Keyboard.qml/tablet.json
# saved by install-ui.sh and removes the BookOS keyboard helper. Optional
# argument: a /var/backups/bookos-ui/<stamp> directory (default: oldest one that
# holds maliit/Keyboard.qml, the only backup made before the custom UI).
set -eu
QML_DIR=/usr/lib/aarch64-linux-gnu/maliit/keyboard2/qml
if [ $# -ge 1 ]; then
    BACKUP=$1
else
    BACKUP=
    for D in /var/backups/bookos-ui/*; do
        [ -f "$D/maliit/Keyboard.qml" ] && { BACKUP=$D; break; }
    done
fi
[ -n "$BACKUP" ] && [ -f "$BACKUP/maliit/Keyboard.qml" ] || { echo "no maliit backup found" >&2; exit 1; }
# A repeated install backs up the already-custom file, so refuse that one.
if grep -q 'bookos/OskBridge.js' "$BACKUP/maliit/Keyboard.qml"; then
    echo "$BACKUP holds the BookOS keyboard, not the stock one; pick an older backup" >&2
    exit 1
fi
install -m 0644 "$BACKUP/maliit/Keyboard.qml" "$QML_DIR/Keyboard.qml"
[ -f "$BACKUP/maliit/tablet.json" ] && install -m 0644 "$BACKUP/maliit/tablet.json" /usr/share/maliit/keyboard2/devices/tablet.json
rm -rf "$QML_DIR/bookos"
# The session script starts the helper only while this file exists.
pkill -TERM -f bookos-osk-keys.py 2>/dev/null || true
rm -f /usr/local/lib/bookos/bookos-osk-keys.py
for KEY in predictive-text auto-completion enable-magnifier; do
    runuser -u bookos -- /usr/bin/dbus-run-session /usr/bin/gsettings reset \
        org.maliit.keyboard.maliit "$KEY" || true
done
echo "stock keyboard restored from $BACKUP; restart the Plasma session"
