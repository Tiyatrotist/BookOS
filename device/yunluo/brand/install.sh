#!/bin/sh
# Install the BookOS brand: Plasma colour schemes, wallpaper package, Look-and-
# Feel package and the /etc/bookos-release branding keys. Run as root;
# '--rollback' undoes the last install. Never touches Android partitions.
#
# /etc/os-release and /usr/lib/os-release are left alone on purpose: apt, dpkg
# helpers and many scripts key off ID=debian, and base-files owns the file and
# would overwrite it on upgrade. Branding lives in /etc/bookos-release only.
#
# BOOKOS_BRAND_TEST_ROOT (tests only) prefixes every destination and skips the
# root check.
set -eu
SOURCE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
T=${BOOKOS_BRAND_TEST_ROOT:-}
[ -n "$T" ] || [ "$(id -u)" = 0 ] || { echo "brand: must run as root" >&2; exit 77; }
BACKUP_ROOT=$T/var/backups/bookos-ui
LATEST=$BACKUP_ROOT/brand-latest
RELEASE=$T/etc/bookos-release
SCHEMES=$T/usr/share/color-schemes
WALLPAPER=$T/usr/share/wallpapers/org.bookos.wallpaper
LNF=$T/usr/share/plasma/look-and-feel/org.bookos.desktop

# Manifest line "N path": did not exist before; "<n> path": saved as $BACKUP/<n>.
# Paths contain no spaces. Rollback removes each path and restores the copy.
save() {
    n=$(($(wc -l < "$BACKUP/manifest") + 1))
    if [ -e "$1" ]; then
        cp -a "$1" "$BACKUP/$n"
        echo "$n $1" >> "$BACKUP/manifest"
    else
        echo "N $1" >> "$BACKUP/manifest"
    fi
}

if [ "${1:-}" = "--rollback" ]; then
    [ -f "$LATEST" ] || { echo "brand: no install to roll back"; exit 0; }
    BACKUP=$(cat "$LATEST")
    case "$BACKUP" in *..*) echo "brand: bad backup pointer" >&2; exit 1 ;; "$BACKUP_ROOT"/brand-*) ;; *) echo "brand: bad backup pointer" >&2; exit 1 ;; esac
    while read -r n p; do
        rm -rf "$p"
        if [ "$n" != N ]; then cp -a "$BACKUP/$n" "$p"; fi
    done < "$BACKUP/manifest"
    rm -f "$LATEST"
    echo "brand rolled back from $BACKUP"
    exit 0
fi

BACKUP=$BACKUP_ROOT/brand-$(date +%Y%m%dT%H%M%S)
mkdir -p "$BACKUP"
: > "$BACKUP/manifest"

mkdir -p "$SCHEMES"
for F in "$SOURCE"/color-schemes/*.colors; do
    DEST=$SCHEMES/$(basename "$F")
    save "$DEST"
    install -m 0644 "$F" "$DEST"
done

# Wallpaper art is rendered on the device (PyQt6); install only a complete package.
PKG=$SOURCE/out/org.bookos.wallpaper
if python3 "$SOURCE/render_wallpaper.py" --check "$PKG"; then
    save "$WALLPAPER"
    rm -rf "$WALLPAPER"
    mkdir -p "$WALLPAPER"
    cp -R "$PKG"/. "$WALLPAPER"/
    chmod -R u=rwX,go=rX "$WALLPAPER"
else
    echo "brand: no valid rendered wallpaper in $PKG, wallpaper skipped"
fi

save "$LNF"
rm -rf "$LNF"
mkdir -p "$LNF"
cp -R "$SOURCE/lnf/org.bookos.desktop"/. "$LNF"/
chmod -R u=rwX,go=rX "$LNF"

# Keep NAME/CODENAME/VERSION as the image build wrote them; only (re)write the
# derived keys. grep, not sourcing: the value is data, never code.
VERSION=$(sed -n 's/^VERSION=//p' "$RELEASE" 2>/dev/null | head -n 1 | tr -cd 'A-Za-z0-9._+~-')
save "$RELEASE"
{
    grep -Ev '^(PRETTY_NAME|BASE)=' "$RELEASE" 2>/dev/null || printf 'NAME=BookOS\n'
    printf 'PRETTY_NAME="BookOS %s (Debian 13 tabanlı)"\nBASE="Debian 13"\n' "${VERSION:-0}"
} > "$RELEASE.new"
chmod 0644 "$RELEASE.new"
mv "$RELEASE.new" "$RELEASE"

echo "$BACKUP" > "$LATEST"
echo "brand installed; backup: $BACKUP"
