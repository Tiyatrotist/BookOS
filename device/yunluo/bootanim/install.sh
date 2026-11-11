#!/bin/sh
# Install the BookOS KSplash theme and (if present and valid) the Android
# bootanimation.zip. Run as root; '--rollback' undoes the last install.
# The boot zip lives on /data, where a non-root uid can rename directories, so
# every path component is checked for symlinks before we write.
set -eu
SOURCE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
[ "$(id -u)" = 0 ] || { echo "bootanim: must run as root" >&2; exit 77; }
BOOKOS_HOME=/home/bookos
KSPLASHRC="$BOOKOS_HOME/.config/ksplashrc"
THEME_DIR=/usr/share/plasma/look-and-feel/org.bookos.splash
ANDROID_DATA=/mnt/android-data
BOOT_DIR="$ANDROID_DATA/system/theme/boots"
BOOT_ZIP="$BOOT_DIR/bootanimation.zip"
BACKUP_ROOT=/var/backups/bookos-ui
LATEST="$BACKUP_ROOT/bootanim-latest"

no_symlinks() {
    for P in "$ANDROID_DATA" "$ANDROID_DATA/system" "$ANDROID_DATA/system/theme" \
             "$BOOT_DIR" "$BOOT_ZIP"; do
        if [ -L "$P" ]; then echo "bootanim: refusing, $P is a symlink" >&2; return 1; fi
    done
}

if [ "${1:-}" = "--rollback" ]; then
    [ -f "$LATEST" ] || { echo "bootanim: no install to roll back"; exit 0; }
    BACKUP=$(cat "$LATEST")
    case "$BACKUP" in *..*) echo "bootanim: bad backup pointer" >&2; exit 1 ;; "$BACKUP_ROOT"/bootanim-*) ;; *) echo "bootanim: bad backup pointer" >&2; exit 1 ;; esac
    if [ -f "$BACKUP/zip-installed" ]; then
        no_symlinks
        if [ -f "$BACKUP/bootanimation.zip" ]; then
            install -m 0644 "$BACKUP/bootanimation.zip" "$BOOT_ZIP"
        else
            rm -f "$BOOT_ZIP"   # stock animation returns
        fi
    fi
    if [ -f "$BACKUP/ksplashrc" ]; then
        install -o bookos -g "$(id -gn bookos)" -m 0644 "$BACKUP/ksplashrc" "$KSPLASHRC"
    else
        rm -f "$KSPLASHRC"
    fi
    rm -rf "$THEME_DIR"
    if [ -d "$BACKUP/look-and-feel" ]; then cp -a "$BACKUP/look-and-feel" "$THEME_DIR"; fi
    rm -f "$LATEST"
    echo "bootanim rolled back from $BACKUP"
    exit 0
fi

BACKUP="$BACKUP_ROOT/bootanim-$(date +%Y%m%dT%H%M%S)"
mkdir -p "$BACKUP"

# --- KSplash theme (art PNGs come from out/ when it has been rendered)
if [ -d "$THEME_DIR" ]; then cp -a "$THEME_DIR" "$BACKUP/look-and-feel"; fi
rm -rf "$THEME_DIR"
mkdir -p "$THEME_DIR/contents/splash/images"
install -m 0644 "$SOURCE/ksplash/metadata.json" "$THEME_DIR/metadata.json"
install -m 0644 "$SOURCE/ksplash/contents/splash/Splash.qml" "$THEME_DIR/contents/splash/Splash.qml"
# Fallback geometry first (Splash.qml imports it); a rendered out/ copy replaces it below.
install -m 0644 "$SOURCE/ksplash/contents/splash/images/logo-geometry.js" "$THEME_DIR/contents/splash/images/logo-geometry.js"
for ART in logo.png logo-geometry.js; do
    if [ -f "$SOURCE/out/$ART" ]; then
        install -m 0644 "$SOURCE/out/$ART" "$THEME_DIR/contents/splash/images/$ART"
    else
        echo "bootanim: out/$ART missing, splash will lack it"
    fi
done

if [ -f "$KSPLASHRC" ]; then cp -p "$KSPLASHRC" "$BACKUP/ksplashrc"; fi
BGROUP=$(id -gn bookos)
install -d -o bookos -g "$BGROUP" -m 0755 "$BOOKOS_HOME/.config"
printf '[KSplash]\nEngine=KSplashQML\nTheme=org.bookos.splash\n' > "$BACKUP/ksplashrc.new"
install -o bookos -g "$BGROUP" -m 0644 "$BACKUP/ksplashrc.new" "$KSPLASHRC"
rm -f "$BACKUP/ksplashrc.new"

# --- boot animation
ZIP="$SOURCE/out/bootanimation.zip"
if [ ! -f "$ZIP" ]; then
    echo "bootanim: $ZIP missing, skipping boot animation"
elif ! python3 "$SOURCE/render_bootanim.py" --check "$ZIP"; then
    echo "bootanim: $ZIP failed validation, skipping boot animation" >&2
else
    no_symlinks
    mkdir -p "$BOOT_DIR"
    no_symlinks   # again: the mkdir must not have followed a swapped parent
    if [ -f "$BOOT_ZIP" ]; then cp -p "$BOOT_ZIP" "$BACKUP/bootanimation.zip"; fi
    : > "$BACKUP/zip-installed"
    install -m 0644 "$ZIP" "$BOOT_ZIP"
fi
echo "$BACKUP" > "$LATEST"
echo "bootanim installed; backup: $BACKUP"
