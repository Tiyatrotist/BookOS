# BookOS tablet (mobile) usability plan — yunluo

Status: plan; implementation started 2026-11-10. Owner's priorities come first.
The panel is 1200x2000 native, about 10.6", roughly 220 ppi. Today it runs at
scale 1.25 (1600x960 logical), which is far too dense for fingers.

## Principles

- **Touch targets ≥ 48 logical px** (about 7–9 mm). Spacing between targets ≥ 8 px.
- One configuration source: a versioned `device/yunluo/bookos-tablet-ux.sh`.
  It runs as `bookos` and is applied by `install-ui.sh`, so every setting is
  reproducible and reversible. It backs up the user's config files first.
- Settings use stock Plasma, KWin, Maliit and Firefox options. Forks only
  where no option exists.
- Each item has a check that can be run on the device. Nothing counts as done
  until it passes on the tablet.

## A. Owner's must-haves

| # | Problem (owner) | Plan | Check |
|---|---|---|---|
| A1 | Taskbar (bottom panel) far too small | Panel height 64–72 px; icon-only task manager with large icons; Kickoff, system tray and clock sized for touch; no auto-hide by default. Set in `plasma-org.kde.plasma.desktop-appletsrc` / panel config. | Panel ≥ 64 logical px; every icon ≥ 48 px |
| A2 | On-screen keyboard looks and works badly (custom `maliit/Keyboard.qml` from the ChatGPT era) | 1) Diff the custom QML against Debian's stock Maliit 2.3 QML; drop the custom hacks and keep only the hide button. 2) Use the stock tablet layout, at a sensible height (about 35–40 % of a landscape screen, larger key labels) with tr and en. 3) Add a terminal key row (Esc, Tab, Ctrl, Alt, arrows) for Konsole, which is essential for a cyberdeck. 4) If Maliit stays poor, evaluate Qt VirtualKeyboard / plasma-keyboard as the input method. | Types tr/en in Kate, Firefox and Konsole; Ctrl+C works in Konsole; shows and hides reliably on focus |
| A3 | Firefox shows a security-related error | Read the exact message and `about:support` on the device. Likely candidates: content-process sandbox failure in the chroot (seccomp / user namespaces under Android's kernel), or certificate errors (clock, `ca-certificates`). Fix the cause; never disable TLS checks. Sandbox: prefer kernel/namespace prerequisites, and only as a last resort a scoped `security.sandbox.content.level` that is documented. | The error is gone; a TLS site loads; `about:support` shows the sandbox state |
| A4 | Windows cannot be minimized, only closed | Breeze decoration with minimize, maximize and close buttons enabled (KWin `ButtonsOnRight=IAX`). Taskbar click minimizes and restores. | Minimize via title bar and via taskbar; restore via taskbar |
| A5 | Windows do not open full screen | KWin placement `Maximizing` (every new normal window opens maximized), plus a window rule for dialogs to stay centered. Optional: hide the title bar of maximized windows (`BorderlessMaximizedWindows`), with close and minimize reachable from the panel. | Firefox, Kate, Dolphin and Konsole open maximized |
| A6 | Elements, buttons and close buttons are small | Global scale 1.25 → **1.5** (1333x800 logical; set in `orientation_wayland.py`, which owns the output config), with the font at 11 pt. Breeze title-bar buttons "Very large", larger cursor, wider scroll bars. Firefox `layout.css.devPixelsPerPx` left at the system value with `browser.uidensity=2` (touch). GTK and Qt follow the Wayland scale. | Every title-bar button ≥ 48 px; text readable at arm's length |

## B. Also needed for real mobile use

| # | Item | Plan |
|---|---|---|
| B1 | Plasma tablet mode | Force `TabletMode=on` in `kwinrc [Input]`. Plasma 6 then gives touch-friendly spacing, bigger scroll bars and hides hover-only UI. |
| B2 | Touch gestures | KWin edge swipes: left edge = overview, top edge = close or minimize, bottom = show panel. Pinch and zoom in Firefox (Wayland native: `MOZ_ENABLE_WAYLAND=1`). Kinetic touch scrolling. |
| B3 | Right-click | Long-press = context menu (KWin/libinput have no native long-press; check the Plasma 6.3 touch long-press support, otherwise a small libinput-free helper in the touch bridge). |
| B4 | Keyboard auto-show | Show on text-field focus only (text-input-v3), never covering the focused field; check Firefox and Qt apps on native Wayland. |
| B5 | Power button | Short press = screen off/on (DPMS), together with `dpms_wayland.py` so the light returns. Long press = the existing reboot/power-off dialog. |
| B6 | Quick settings | Large brightness, volume, Wi-Fi, Bluetooth and rotation-lock toggles in the panel tray (Plasma applets). The battery percentage needs the BMS kernel fix (see the daily-driver RC notes). |
| B7 | Rotation | Already automatic; add a rotation-lock toggle and keep the panel and keyboard placement correct in portrait. |
| B8 | Lock screen | Touch-friendly unlock (large PIN pad or password with the OSK). It must be proven before any password change (security plan phase 2). |
| B9 | Konsole for a cyberdeck | Larger font (12–13 pt), touch scrolling, the extra-keys row from A2, and copy/paste with long-press. |
| B10 | App defaults | Dolphin in touch mode (large icons, single click; `SingleClick=true` already); Okular and Gwenview in touch mode; a Firefox touch-density profile. |
| B11 | Notifications and dialogs | Large OSD and notifications; dialogs centered, not maximized. |
| B12 | Performance | Software rendering (QPainter): keep animations off; measure frame time when scrolling Firefox; later GPU (Mali, Panfrost/Panthor research). |

## Work packages (in order)

1. **Read-only device survey** (needs the tablet on USB): current panel
   config, kwinrc, kdeglobals, powerdevilrc, the Maliit QML in use, the exact
   Firefox error and `about:support`, and installed packages
   (plasma-keyboard / qt6-virtualkeyboard availability).
2. **`bookos-tablet-ux.sh`**: A1, A4, A5, A6 (except scale), B1, B10, B11.
   Idempotent, with a backup and a `--rollback`. `install-ui.sh` runs it.
3. **Scale 1.5**: in `orientation_wayland.py` and the session script, with
   rotation, touch-matrix and keyboard-geometry checks.
4. **Keyboard (A2, B4, B9)**: a stock-QML diff and the new layout with the
   terminal row.
5. **Firefox (A3, B2)**: diagnose, then fix.
6. **Power short press (B5)**, gestures (B2/B3), quick settings (B6), lock screen (B8).

Each package: implement in the repo → unit or static tests → adversarial
review → RC bundle → `install-ui.sh` on the tablet (from a committed boot) →
device check → commit.

## Rollback

`bookos-tablet-ux.sh --rollback` restores the user config files it backed up
under `~/.local/share/bookos/ux-backup/<timestamp>/`. `install-ui.sh`
backups cover the system files. Slot B is the last resort.
