#!/usr/bin/env bash
# Build the BookOS ext4 rootfs image from a prepared ARM64 rootfs tree.
# Replaces the unreviewed work/userspace-rc2/build-image.sh:
#   - no fixed password and no blanket passwordless sudo rule;
#   - the desktop user gets only the three pinned UI sudo commands;
#   - a separate admin account (bookosadm) with password sudo and key-only SSH;
#   - shadow files with Debian ownership/modes; the policy is validated.
# Inputs (environment or the gitignored config/device.local.conf, read with sed,
# never sourced, because yescrypt hashes contain '$'):
#   BOOKOS_USER_PASSWORD_HASH   mkpasswd -m yescrypt   (desktop / lock screen)
#   BOOKOS_ADMIN_PASSWORD_HASH  mkpasswd -m yescrypt   (sudo for bookosadm)
#   BOOKOS_ADMIN_UID            uid/gid for bookosadm, verified unused on Android
#   BOOKOS_ADMIN_KEY_FILE       public key file for bookosadm's SSH login
# Usage: sudo scripts/build-rootfs-image.sh PREP_DIR IMAGE EXCLUDES ROOTFS_DIR
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OVERLAY="$ROOT_DIR/device/yunluo/rootfs-overlay"
fail() { echo "build-rootfs-image: $*" >&2; exit 1; }
conf() { sed -n "s/^$1=//p" "$ROOT_DIR/config/device.local.conf" 2>/dev/null | tail -n 1; }
value() { local v="${!1:-}"; [[ -n "$v" ]] || v="$(conf "$1")"; printf '%s' "$v"; }

[[ $# -eq 4 ]] || fail "usage: build-rootfs-image.sh PREP_DIR IMAGE EXCLUDES ROOTFS_DIR"
# Absolute PREP: the visudo check rewrites @includedir to it, and a relative
# includedir would be resolved against the temp dir and silently match nothing.
PREP="$(realpath -m -- "$1")"; IMG="$2"; EX="$3"; ROOTFS="$4"
IMAGE_SIZE="$(value BOOKOS_IMAGE_SIZE)"; IMAGE_SIZE="${IMAGE_SIZE:-8G}"   # the running rc13 image is 8 GiB
USER_HASH="$(value BOOKOS_USER_PASSWORD_HASH)"
ADMIN_HASH="$(value BOOKOS_ADMIN_PASSWORD_HASH)"
ADMIN_UID="$(value BOOKOS_ADMIN_UID)"
ADMIN_KEY="$(value BOOKOS_ADMIN_KEY_FILE)"

# Configuration is checked before anything is touched, so a missing input never
# yields an image without a usable admin path or with a locked lock screen.
for NAME in BOOKOS_USER_PASSWORD_HASH BOOKOS_ADMIN_PASSWORD_HASH; do
  HASH="$(value "$NAME")"
  [[ "$HASH" =~ ^\$(y|gy|7|6)\$[^:[:space:]]+$ ]] || fail "$NAME missing or not a crypt hash (create with: mkpasswd -m yescrypt)"
done
# Debian and Android share one uid space: Android assigns 0-3999, 5000-9999 and
# 10000+, so the admin uid must come from 4000-4999 (verify on the device too:
# find /data /dev /sys -uid N -o -gid N must print nothing).
[[ "$ADMIN_UID" =~ ^[0-9]+$ ]] && (( ADMIN_UID >= 4000 && ADMIN_UID <= 4999 )) || fail "BOOKOS_ADMIN_UID missing or not in 4000-4999"
[[ "$IMAGE_SIZE" =~ ^[0-9]+[MG]$ ]] || fail "BOOKOS_IMAGE_SIZE must look like 8G or 6144M"
[[ -f "$ADMIN_KEY" ]] || fail "BOOKOS_ADMIN_KEY_FILE missing or not a file"
ssh-keygen -l -f "$ADMIN_KEY" >/dev/null 2>&1 || fail "BOOKOS_ADMIN_KEY_FILE is not a valid public key"
for F in etc/sudoers.d/bookos etc/sudoers.d/bookosadm etc/ssh/sshd_config.d/10-bookos.conf; do
  [[ -f "$OVERLAY/$F" ]] || fail "missing overlay file $F"
done
[[ "$(id -u)" -eq 0 ]] || fail "run with sudo (image files must be root-owned)"
[[ -d "$ROOTFS" && -f "$EX" ]] || fail "ROOTFS_DIR or EXCLUDES not found"

tar -C "$ROOTFS" --exclude-from="$EX" -cf - . | tar -C "$PREP" -xf -
install -d -m 0700 "$PREP/root" "$PREP/etc/ssl/private" "$PREP/var/cache/ldconfig" \
  "$PREP/var/cache/apt/archives/partial" "$PREP/var/lib/sddm" "$PREP/var/lib/NetworkManager"
install -d -m 0750 "$PREP/etc/polkit-1/rules.d"
install -d -m 0755 "$PREP/home/bookos" "$PREP/etc/sudoers.d" "$PREP/etc/sddm.conf.d" "$PREP/etc/ssh/sshd_config.d"
cp -a "$PREP/etc/skel/." "$PREP/home/bookos/" 2>/dev/null || true

grep -q '^bookos:' "$PREP/etc/passwd" || echo 'bookos:x:1000:1000:BookOS User:/home/bookos:/bin/bash' >> "$PREP/etc/passwd"
grep -q '^bookos:' "$PREP/etc/group" || echo 'bookos:x:1000:bookos' >> "$PREP/etc/group"
if grep -q "^[^:]*:[^:]*:$ADMIN_UID:" "$PREP/etc/passwd" "$PREP/etc/group"; then
  fail "BOOKOS_ADMIN_UID $ADMIN_UID is already used in the rootfs"
fi
grep -q '^bookosadm:' "$PREP/etc/passwd" || echo "bookosadm:x:$ADMIN_UID:$ADMIN_UID:BookOS admin:/home/bookosadm:/bin/bash" >> "$PREP/etc/passwd"
grep -q '^bookosadm:' "$PREP/etc/group" || echo "bookosadm:x:$ADMIN_UID:" >> "$PREP/etc/group"

# shadow/gshadow: Debian ownership root:shadow 0640; every group gets an entry.
SHADOW_GID="$(awk -F: '$1=="shadow"{print $3}' "$PREP/etc/group")"
[[ -n "$SHADOW_GID" ]] || fail "rootfs has no shadow group"
umask 077
# One entry per passwd account (system accounts locked with '*'): pam_unix
# account checks fail for users that have 'x' in passwd but no shadow entry.
awk -F: -v u="$USER_HASH" -v a="$ADMIN_HASH" \
  '{h="*"; if ($1=="bookos") h=u; if ($1=="bookosadm") h=a; print $1":"h":20000:0:99999:7:::"}' \
  "$PREP/etc/passwd" > "$PREP/etc/shadow"
awk -F: '{print $1":*::"$4}' "$PREP/etc/group" > "$PREP/etc/gshadow"
umask 022
chown "0:$SHADOW_GID" "$PREP/etc/shadow" "$PREP/etc/gshadow"
chmod 0640 "$PREP/etc/shadow" "$PREP/etc/gshadow"
if [[ -f "$PREP/usr/sbin/unix_chkpwd" ]]; then
  chown "0:$SHADOW_GID" "$PREP/usr/sbin/unix_chkpwd"; chmod 2755 "$PREP/usr/sbin/unix_chkpwd"
fi
chown -R 1000:1000 "$PREP/home/bookos"
install -d -o "$ADMIN_UID" -g "$ADMIN_UID" -m 0750 "$PREP/home/bookosadm"
install -d -o "$ADMIN_UID" -g "$ADMIN_UID" -m 0700 "$PREP/home/bookosadm/.ssh"
install -o "$ADMIN_UID" -g "$ADMIN_UID" -m 0600 "$ADMIN_KEY" "$PREP/home/bookosadm/.ssh/authorized_keys"

cat > "$PREP/etc/sudoers" <<'EOS'
Defaults env_reset
Defaults mail_badpass
Defaults secure_path="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
root ALL=(ALL:ALL) ALL
%sudo ALL=(ALL:ALL) ALL
@includedir /etc/sudoers.d
EOS
install -o root -g root -m 0440 "$OVERLAY/etc/sudoers.d/bookos" "$PREP/etc/sudoers.d/bookos"
install -o root -g root -m 0440 "$OVERLAY/etc/sudoers.d/bookosadm" "$PREP/etc/sudoers.d/bookosadm"
chmod 0440 "$PREP/etc/sudoers"; chown root:root "$PREP/etc/sudoers" "$PREP/etc/sudoers.d"
install -o root -g root -m 0644 "$OVERLAY/etc/ssh/sshd_config.d/10-bookos.conf" \
  "$PREP/etc/ssh/sshd_config.d/10-bookos.conf"

# Validate the policy as the image will see it: visudo -cf on the main file
# would follow the HOST's @includedir, so check a copy pointed at the image's.
if command -v visudo >/dev/null; then
  CHECK="$(mktemp -d)"
  sed "s#^@includedir /etc/sudoers.d#@includedir $PREP/etc/sudoers.d#" "$PREP/etc/sudoers" > "$CHECK/sudoers"
  visudo -cf "$CHECK/sudoers" >/dev/null || { rm -rf "$CHECK"; fail "sudoers policy invalid"; }
  rm -rf "$CHECK"
else
  echo "warning: no visudo on the host; sudoers not validated" >&2
fi
for F in etc/sudoers etc/sudoers.d/bookos etc/sudoers.d/bookosadm; do
  [[ "$(stat -c '%u %g %a' "$PREP/$F")" == "0 0 440" ]] || fail "unexpected owner/mode on $F"
done
if grep -rqE 'NOPASSWD:[[:space:]]*ALL' "$PREP/etc/sudoers" "$PREP/etc/sudoers.d"; then
  fail "blanket passwordless sudo rule found in the image policy"
fi

echo bookos-yunluo > "$PREP/etc/hostname"
cat > "$PREP/etc/bookos-release" <<'EOS'
NAME=BookOS
CODENAME=Fusion
VERSION=0.1-yunluo
EOS
cat > "$PREP/etc/sddm.conf.d/bookos.conf" <<'EOS'
[Autologin]
User=bookos
Session=plasma.desktop
Relogin=true
EOS
# No $PREP/var/run/sshd: var/run is an absolute symlink to /run, so creating it
# here would touch the build host; bookos-start.sh creates /run/sshd at boot.
install -d -m 0755 "$PREP/run" "$PREP/mnt/android"
truncate -s "$IMAGE_SIZE" "$IMG"
/usr/sbin/mke2fs -F -t ext4 -L BOOKOS_ROOTFS -m 0 -d "$PREP" "$IMG"
chmod 0600 "$IMG"
echo "BookOS rootfs image: $IMG (desktop uid 1000 is still Android's system uid; see docs/security-hardening-plan.md phase 4)"
