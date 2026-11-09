#!/bin/sh
# Generate the checksummed break-glass variants of bookos-start.sh, prepared in
# advance so nobody hand-edits a boot script during an incident. Each variant
# undoes one hardening step once, right after the rootfs and /data are mounted
# (before sshd, so it also helps when sshd itself is the problem).
# Use (adb, the start script is shell-owned on this unit):
#   adb push out/breakglass/bookos-start.restore-sudo.sh /data/local/tmp/bookos-start.sh.new
#   adb shell 'chmod 0755 /data/local/tmp/bookos-start.sh.new && mv -f /data/local/tmp/bookos-start.sh.new /data/local/tmp/bookos-start.sh'
#   reboot into BookOS, confirm, then put the normal bookos-start.sh back the same way.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
SRC="$ROOT/device/yunluo/bookos-start.sh"
OUT=${OUTPUT_DIR:-"$ROOT/out/breakglass"}
ANCHOR='bind_mount /data "$ROOTFS_MOUNT/mnt/android-data" || exit 27'
[ "$(grep -cxF "$ANCHOR" "$SRC")" = 1 ] || { echo "anchor line not found exactly once in $SRC" >&2; exit 1; }
mkdir -p "$OUT"

variant() { # NAME, then the restore snippet on stdin
    # The snippet goes through a file: awk -v would interpret its backslashes.
    cat > "$OUT/.snippet"
    awk -v anchor="$ANCHOR" -v snippet="$OUT/.snippet" \
        '{ print } $0 == anchor { while ((getline line < snippet) > 0) print line; close(snippet) }' \
        "$SRC" > "$OUT/bookos-start.$1.sh.tmp"
    rm -f "$OUT/.snippet"
    sh -n "$OUT/bookos-start.$1.sh.tmp"
    mv -f "$OUT/bookos-start.$1.sh.tmp" "$OUT/bookos-start.$1.sh"
}

variant restore-sudo <<'EOF'
# BREAK-GLASS (one boot only): put back the pre-hardening desktop sudo rule.
BG_BACKUP="$ROOTFS_MOUNT/var/backups/bookos-hardening/sudo-original/bookos"
if [ -f "$BG_BACKUP" ]; then
    cp "$BG_BACKUP" "$ROOTFS_MOUNT/etc/sudoers.d/bookos" && \
        chown 0:0 "$ROOTFS_MOUNT/etc/sudoers.d/bookos" && \
        chmod 0440 "$ROOTFS_MOUNT/etc/sudoers.d/bookos" && \
        echo "BREAKGLASS: desktop sudo rule restored from backup"
else
    echo "BREAKGLASS: no sudoers backup found; nothing changed"
fi
EOF

variant restore-ssh <<'EOF'
# BREAK-GLASS (one boot only): disable the key-only SSH drop-in (password
# login with the current account password works again until it is re-applied).
BG_DROPIN="$ROOTFS_MOUNT/etc/ssh/sshd_config.d/10-bookos.conf"
if [ -f "$BG_DROPIN" ]; then
    mv -f "$BG_DROPIN" "$BG_DROPIN.breakglass-disabled" && \
        echo "BREAKGLASS: key-only SSH drop-in disabled"
else
    echo "BREAKGLASS: no SSH drop-in present; nothing changed"
fi
EOF

(cd "$OUT" && sha256sum bookos-start.restore-sudo.sh bookos-start.restore-ssh.sh > SHA256SUMS && cat SHA256SUMS)
