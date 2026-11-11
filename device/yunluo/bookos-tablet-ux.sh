#!/bin/sh
# Touch-friendly Plasma settings for the BookOS tablet (plan items A1, A4, A5,
# B1, B10, B11). Runs as the desktop user, idempotent.
#   (no flag)    offline config via kwriteconfig6, no session needed
#   --session    panel/task manager tweaks in the live Wayland session
#   --rollback   restore the newest backup, only files that were backed up
set -eu

CFG=${XDG_CONFIG_HOME:-$HOME/.config}
DATA=${XDG_DATA_HOME:-$HOME/.local/share}
ROOT=$DATA/bookos/ux-backup
APPLETS=$CFG/plasma-org.kde.plasma.desktop-appletsrc
BK=
CHANGED=0

log() { echo "bookos-tablet-ux: $*" >&2; }

# Offline backups are named <timestamp>-<pid>; the one-time panel backup is s-<...>,
# the brand backup b-<...>.
newest() { ls -1 "$ROOT" 2>/dev/null | grep -v '^[sb]-' | sort | tail -n 1; }
newest_session() { ls -1 "$ROOT" 2>/dev/null | grep '^s-' | sort | tail -n 1; }
newest_brand() { ls -1 "$ROOT" 2>/dev/null | grep '^b-' | sort | tail -n 1; }
SESSION_MARK=$DATA/bookos/ux-session-v2
# v2: the orange/navy rebrand; kdeglobals holds a copy of the old scheme.
BRAND_MARK=$DATA/bookos/brand-v2
SCHEME=${BOOKOS_BRAND_SCHEME:-/usr/share/color-schemes/BookOSDark.colors}
WALLPAPER=${BOOKOS_BRAND_WALLPAPER:-/usr/share/wallpapers/org.bookos.wallpaper}

in_manifest() {
    while read -r _ p; do
        [ "$p" = "$1" ] && return 0
    done < "$BK/manifest"
    return 1
}

# "N path" in the manifest means: the file did not exist before our first write.
add_backup() {
    if in_manifest "$1"; then return 0; fi
    n=$(($(wc -l < "$BK/manifest") + 1))
    if [ -f "$1" ]; then
        cp -p "$1" "$BK/$n"
        echo "$n $1" >> "$BK/manifest"
    elif [ "${2:-}" = missing-ok ]; then
        echo "N $1" >> "$BK/manifest"
    fi
}

# Must run before the first write; later runs that change nothing make no
# backup, so --rollback always points at the pre-change state.
begin_backup() {
    [ -z "$BK" ] || return 0
    BK=$ROOT/$(date -u +%Y%m%dT%H%M%SZ)-$$
    mkdir -p "$BK"
    : > "$BK/manifest"
    for f in kwinrc breezerc dolphinrc konsolerc plasmanotifyrc powerdevilrc; do
        add_backup "$CFG/$f" missing-ok
    done
    [ -z "$PROFILE" ] || add_backup "$PROFILE"
}

set_cfg() { # file group key value [subgroup]
    sub=${5:+--group $5}
    # shellcheck disable=SC2086
    cur=$(kreadconfig6 --file "$1" --group "$2" $sub --key "$3" 2>/dev/null || true)
    if [ "$cur" = "$4" ]; then return 0; fi
    begin_backup
    # shellcheck disable=SC2086
    kwriteconfig6 --file "$1" --group "$2" $sub --key "$3" "$4"
    CHANGED=1
}

reload_kwin() {
    command -v qdbus6 >/dev/null 2>&1 || return 0
    qdbus6 org.kde.KWin /KWin reconfigure >/dev/null 2>&1 || log "KWin reconfigure failed (no session?)"
}

offline() {
    PROFILE=
    name=$(kreadconfig6 --file konsolerc --group "Desktop Entry" --key DefaultProfile 2>/dev/null || true)
    if [ -n "$name" ] && [ -f "$DATA/konsole/$name" ]; then
        PROFILE=$DATA/konsole/$name
    fi

    # A4: minimize, maximize (A) and close; M keeps the app menu on the left.
    set_cfg kwinrc org.kde.kdecoration2 ButtonsOnRight IAX
    set_cfg kwinrc org.kde.kdecoration2 ButtonsOnLeft M
    # Breeze ButtonSize enum: 0 Tiny, 1 Small, 2 Default, 3 Large, 4 Very Large.
    set_cfg breezerc Windeco ButtonSize 4
    # A5 / B1
    set_cfg kwinrc Windows Placement Maximizing
    set_cfg kwinrc Input TabletMode on
    # B10: Dolphin opens in Details mode by default, so size every view mode.
    set_cfg dolphinrc IconsMode IconSize 64
    set_cfg dolphinrc DetailsMode IconSize 48
    set_cfg dolphinrc CompactMode IconSize 48
    # B11: notifications stay up long enough to hit with a finger.
    set_cfg plasmanotifyrc Notifications PopupTimeout 10000
    # B5: power_button.py owns the key; PowerDevil's action (0 = do nothing)
    # would toggle/lock the screen a second time. Unverified on Plasma 6.3.
    for p in AC Battery LowBattery; do
        set_cfg powerdevilrc "$p" PowerButtonAction 0 SuspendAndShutdown
    done
    # B9 (font only): never create a profile, only resize an existing one.
    if [ -n "$PROFILE" ]; then
        font=$(kreadconfig6 --file "$PROFILE" --group Appearance --key Font 2>/dev/null || true)
        if [ -n "$font" ]; then
            new=$(printf '%s' "$font" | awk -F, 'BEGIN{OFS=","} {$2=13; print}')
            set_cfg "$PROFILE" Appearance Font "$new"
        fi
    fi

    if [ "$CHANGED" = 1 ]; then reload_kwin; fi
    log "offline settings applied (changed=$CHANGED)${BK:+, backup $BK}"
}

# plasmashell can take a while on this tablet: wait for its D-Bus service.
wait_plasmashell() {
    i=0
    while ! qdbus6 org.kde.plasmashell /PlasmaShell >/dev/null 2>&1; do
        i=$((i + 1))
        if [ "$i" -ge 90 ]; then log "plasmashell not on D-Bus after 90 s, skipping"; return 1; fi
        sleep 1
    done
}

# Once per user: dark colour scheme, BookOS icon theme and wallpaper. The panel
# layout is not touched. Only a colour-scheme success sets the marker, so a
# missing package (brand not installed yet) is retried next session.
brand_session() {
    if [ -f "$BRAND_MARK" ]; then return 0; fi
    if [ ! -f "$SCHEME" ] || ! command -v plasma-apply-colorscheme >/dev/null 2>&1; then
        log "brand scheme or plasma-apply-colorscheme missing, skipping"; return 0
    fi
    if command -v qdbus6 >/dev/null 2>&1; then wait_plasmashell || return 0; fi
    BK=$ROOT/b-$(date -u +%Y%m%dT%H%M%SZ)-$$
    mkdir -p "$BK"; : > "$BK/manifest"
    add_backup "$CFG/kdeglobals" missing-ok
    add_backup "$APPLETS"
    if plasma-apply-colorscheme BookOSDark >/dev/null 2>&1; then
        kwriteconfig6 --file kdeglobals --group Icons --key Theme breeze-dark || log "icon theme not set"
        if [ -d "$WALLPAPER" ] && command -v plasma-apply-wallpaperimage >/dev/null 2>&1; then
            # Unverified that the tool takes a package dir; fall back to the dark image.
            plasma-apply-wallpaperimage "$WALLPAPER" >/dev/null 2>&1                 || plasma-apply-wallpaperimage "$WALLPAPER/contents/images_dark/1600x960.png" >/dev/null 2>&1                 || log "wallpaper apply failed"
        fi
        mkdir -p "$(dirname "$BRAND_MARK")"; : > "$BRAND_MARK"
        log "brand applied"
    else
        log "plasma-apply-colorscheme failed, will retry next session"
    fi
}

session() {
    if ! command -v qdbus6 >/dev/null 2>&1; then
        log "qdbus6 missing, skipping session part"; return 0
    fi
    # Applied once, so later panel changes made by the user are kept.
    if [ -f "$SESSION_MARK" ]; then log "panel layout already applied"; return 0; fi
    wait_plasmashell || return 0
    # Plasma rewrites the applets file itself; keep a best-effort copy of the
    # pre-change layout in its own backup.
    if [ -f "$APPLETS" ]; then
        BK=$ROOT/s-$(date -u +%Y%m%dT%H%M%SZ)-$$
        mkdir -p "$BK"; : > "$BK/manifest"
        add_backup "$APPLETS"
    fi
    # Only the bottom task bar needs thumb-sized targets; a 68 px top bar just
    # costs screen height (v1 made every panel 68 px, v2 corrects that).
    js='panels().forEach(function (p) {
  p.height = (p.location === "bottom") ? 68 : 44;
  p.hiding = "none";
  p.widgets().forEach(function (w) {
    if (w.type === "org.kde.plasma.icontasks") {
      w.currentConfigGroup = ["General"];
      w.writeConfig("iconSpacing", 2);
    }
  });
});'
    t=
    if command -v timeout >/dev/null 2>&1; then t="timeout 30"; fi
    # shellcheck disable=SC2086
    if $t qdbus6 org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell.evaluateScript "$js" >/dev/null 2>&1; then
        mkdir -p "$(dirname "$SESSION_MARK")"; : > "$SESSION_MARK"
        log "panel layout applied"
    else
        log "plasmashell scripting failed, will retry next session"
    fi
    reload_kwin
}

restore_dir() {
    while read -r n p; do
        if [ "$n" = N ]; then rm -f "$p"; else cp -p "$1/$n" "$p"; fi
    done < "$1/manifest"
    log "restored $1"
}

# Restores whole files: changes made to them after the backup are lost too.
rollback() {
    last=$(newest); last_s=$(newest_session); last_b=$(newest_brand)
    if [ -z "$last" ] && [ -z "$last_s" ] && [ -z "$last_b" ]; then log "no backup found"; exit 1; fi
    [ -z "$last" ] || restore_dir "$ROOT/$last"
    [ -z "$last_s" ] || restore_dir "$ROOT/$last_s"
    [ -z "$last_b" ] || restore_dir "$ROOT/$last_b"
    rm -f "$SESSION_MARK" "$BRAND_MARK"
    reload_kwin
}

case "${1:-}" in
    "") offline ;;
    --session) session; brand_session ;;
    --rollback) rollback ;;
    *) echo "usage: $0 [--session|--rollback]" >&2; exit 2 ;;
esac
