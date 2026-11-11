# BookOS 1.0 product plan: from tech demo to complete OS

Status: plan, 2026-11-11. Nothing here is deployed. Owner's verdict: "we still
look like a tech demo; we must be a complete OS in everything: design, user
experience, brand palette, performance, customization, manageability."

Scope: BookOS Fusion on the Xiaomi Redmi Pad (`yunluo`, MT6789), Debian 13 +
KDE Plasma 6.3.6 Wayland on top of Android init. UI strings are Turkish first,
English second. Sizes: S = under 1 day, M = 1-3 days, L = 1-2 weeks, XL = more.
Priorities: P0 = blocks calling it 1.0, P1 = 1.0 if time allows, P2 = after 1.0.

"Acceptance" means a check someone can run on the tablet. Nothing is "done"
until it passes there (same rule as `docs/mobile-ux-plan.md`).

## 0. Honest baseline: why it is still a tech demo

| Symptom | Evidence |
|---|---|
| Looks like stock Breeze, no BookOS identity after the boot animation | On the installed RC3 only `device/yunluo/bootanim/`, `device/yunluo/plymouth/` and `device/yunluo/maliit/` carry brand cues. Desktop, lock screen, login, Firefox, Konsole are stock. Wave 1 added `device/yunluo/brand/` (tokens, `.colors` schemes, a look-and-feel package) in the repo; none of it is applied on the device yet. |
| Identifies as Debian | `/etc/os-release` is Debian's. `device/yunluo/rootfs-overlay/etc/bookos-release` says `VERSION=0.1-yunluo-rc3`; it is only written by the packager (`scripts/package-yunluo-ui.py`) and `scripts/build-rootfs-image.sh` (which stamps `0.1-yunluo`, a second source), and no UI reads it. |
| Every setting is a Plasma or SSH task | No BookOS settings surface. `device/yunluo/bookos-tablet-ux.sh` applies fixed values once; the owner cannot change them. |
| Updating means an engineer at a PC | `scripts/build.sh` builds an RC bundle; `device/yunluo/install-ui.sh` installs it as root over SSH/adb. No version the user can see, no rollback they can run. |
| Security is a plan | `docs/security-hardening-plan.md`: phase 2 done, phases 3-4 not. The desktop uid is still Android's `system` uid. |
| Reliability was found by accident | The 20-minute reboot loop (BootMonitor) and the never-committed slot A (`docs/slot-a-checkpoint.md`) were found by observing failures, not by a health check. |
| Numbers exist only as one-off measurements | Idle CPU about 0%, RAM 1.0 of 5.8 GB (plasmashell 200 MB, kwin 200 MB, maliit 159 MB), rootfs 3.5 of 7.8 GB. No budget, no regression check. |

What is already good and must not regress: touch bridge and sensor rotation,
power-button dialog (`device/yunluo/ui/power_button.py`,
`device/yunluo/libexec/bookos-power-helper`), Wi-Fi, Bluetooth over VHCI,
speaker audio bridge, slot-A commit fix, key-only SSH, break-glass recovery
from slot B, tablet-ux backup/rollback.

## 1. Design system and brand

**Current.** Brand cues exist in three places and disagree:
- Boot animation (`device/yunluo/bootanim/render_bootanim.py`): black, open-book
  emblem, cyan accent about `#4cc9f0`, wordmark "Book" white + "OS" cyan, Noto Sans.
- Keyboard (`device/yunluo/maliit/Keyboard.qml`, `device/yunluo/maliit/bookos/BKey.qml`): panel
  `#14161b`, keys `#2f333d`, and the accent tone already reads `#4cc9f0`.
  The old blue `#3d7bff` no longer appears anywhere in the tree (checked by grep
  in `device/` and `tests/`), so there is no accent to reconcile in code. The
  remaining problem is hand-copied hex literals in `Keyboard.qml`, `BKey.qml`,
  `render_bootanim.py` (`CYAN`) and `ksplash/.../Splash.qml`.
- Desktop: stock Breeze, Plasma default accent, default wallpaper.
- Old RC2 reveal used indigo/violet/coral (`device/yunluo/UI-BRINGUP.md`,
  history only; the code is no longer in the tree).

**Decision: one accent family, "Fusion Cyan" (hue about 195 degrees).** The boot
animation is the first thing every user sees and already carries it, and the
keyboard already uses it. The single source of truth is
`device/yunluo/brand/tokens.json` (renderers, `.colors` schemes and QML read it).
**Its values win over any hex in this plan**; this section lists the key ones only:

| Token (tokens.json name) | Dark | Light | Use |
|---|---|---|---|
| `bg.base` / `bg.window` | `#0b0d11` / `#14161b` | `#e8ebf0` / `#f4f6f9` | backdrop, boot / windows, keyboard body |
| `surface` | `#2f333d` | `#e4e8ee` | keys, buttons (today's key colour in dark) |
| `text.primary` | `#eef1f6` | `#14161b` | body text |
| `accent` | `#4cc9f0` | `#0a7ea4` | highlights, focus, selection |
| `accent.text` | `#4cc9f0` | `#086a8b` | accent-coloured text/links (light accent alone is too weak on `bg.window`) |
| `on.accent` | `#0b0d11` | `#ffffff` | text on accent fills |
| `success` / `warning` / `danger` / `info` | defined in the file | | status |

Rules: text on any fill >= 4.5:1, large text and icons >= 3:1. Reviewer
check (WCAG relative luminance): `#4cc9f0` on `#0b0d10` is 10.1:1, but with white
text only 1.9:1, so accent fills in dark use dark text. Light: `#0a7ea4` with
white is 4.6:1 (passes), but `#0a7ea4` on `#f4f6f9` is only 4.3:1 (fails for
text, hence `accent.text` `#086a8b`, 5.6:1). The earlier candidate `#0a6e92`
(5.7:1 on white) is superseded. A unittest must compute every text/fill pair
from the file; do not hand-check.

**What must change to reconcile (status as of this review):**
1. Replace hand-copied hexes with token reads: `device/yunluo/maliit/Keyboard.qml`, `device/yunluo/maliit/bookos/BKey.qml` (QML cannot read JSON at runtime, so generate a QML colour file from the tokens at build time, as `brand/gen_color_schemes.py` does for `.colors`), `device/yunluo/bootanim/render_bootanim.py`, `device/yunluo/bootanim/ksplash/contents/splash/Splash.qml`. Update `tests/test_osk_keys.py` and `tests/test_keyboard_overrides.py` only if they assert hex values.
2. Plasma colour scheme: `BookOSDark.colors` and `BookOSLight.colors` already exist in `device/yunluo/brand/color-schemes/` (generated). Still to do: install them and set `AccentColor` in `kdeglobals` from `device/yunluo/bookos-tablet-ux.sh` (which today sets none of this: it only touches `kwinrc breezerc dolphinrc konsolerc plasmanotifyrc powerdevilrc`), with backup.
3. Plymouth (`device/yunluo/plymouth/render-assets.py`, a PIL script, so host-side only) and KSplash (`Splash.qml` has a literal `#4cc9f0`): make both read the token. The Plymouth script contains no colour literal today; check where its colours come from before claiming it is on-token.
4. Wallpaper set (dark and light, rendered at 1200x2000 native and checked at 1600x960 logical): rendered on the tablet with PyQt6 offscreen, committed as PNG.
5. SDDM/lock screen background, cursor and icon theme choice (keep Breeze icons; recolour is P2), Firefox and Konsole profiles (Konsole colour scheme from tokens).
6. `/etc/os-release`: `NAME="BookOS"`, `ID=bookos`, `ID_LIKE=debian`, `VERSION_ID`, `PRETTY_NAME`, `HOME_URL`. `bookos-release` and `os-release` share one version source (test that they agree).
7. Typography: Noto Sans for UI and wordmark, Noto Sans Mono for Konsole. 11 pt base (mobile-ux-plan A6).

| Item | Target for 1.0 | Acceptance (on device) | Pri | Size |
|---|---|---|---|---|
| Token file (exists) + contrast unittest | One file; a unittest computes every text/fill pair >= 4.5:1 and large/icon >= 3:1 | unittest passes; a scan finds no `#4cc9f0`-family hex outside `brand/tokens.json` and generated files | P0 | S |
| Colour schemes dark/light | Applied by tablet-ux with backup | `kreadconfig6 --file kdeglobals --group General --key ColorScheme` prints `BookOSDark`; switching to light changes panel, windows and Konsole | P0 | M |
| Wallpapers | 2 shipped, default dark | Visible after first boot; a gradient strip at 1200x2000 shows no visible banding on the panel (dithered render); no seams at 1600x960 logical | P0 | S (needs device render) |
| os-release rebrand | BookOS identity | `. /etc/os-release; echo $PRETTY_NAME` shows BookOS; Plasma "About" shows BookOS; `apt` and `dpkg` still work (keep `ID_LIKE=debian`) | P0 | S |
| Wordmark/emblem asset set (about page, SDDM, favicon) | SVG source + PNG set | Same emblem in boot, login, about | P1 | S |
| Icon theme and cursor | Breeze with BookOS accent folders | Folder and cursor colours match the accent on the Dolphin and launcher screenshots | P2 | M |

## 2. First run and onboarding

**Current.** Boots straight to a Plasma desktop. The RC2 welcome/orientation screens were removed on purpose (`device/yunluo/UI-BRINGUP.md`). No language, Wi-Fi, account or privacy step. Wi-Fi credentials are not shipped (correct). The SSH password change is still an owner step (`docs/security-hardening-plan.md`, phase 2).

**Target.** A short first-run flow, shown once, skippable except the password:
1. Language (Turkish default) and keyboard layout (tr/en).
2. Wi-Fi.
3. Set the user password (and SSH key import if SSH stays on). This is where the fixed image password dies.
4. Time zone and clock (a wrong clock breaks TLS, see mobile-ux-plan A3).
5. Theme (dark/light) and accent preview.
6. Done: three touch tips (rotation lock, keyboard, power button).

Marker file under `~/.local/share/bookos/` so it runs once; re-run from Ayarlar. It never runs over a locked session and fails open (desktop usable) if it crashes.

| Item | Acceptance | Pri | Size |
|---|---|---|---|
| First-run flow (same Qt stack as `device/yunluo/ui/power_button.py`) | Fresh image: flow appears once, reboot does not show it again, password changed, `sshd` rejects the old one | P0 | L |
| Clock/time-zone step with NTP over Wi-Fi | Time synced after the step | P1 | S |
| Factory reset (wipe `/home/bookos` to skeleton, re-run first run) | Leaves OS intact, offers a backup first | P1 | M |

## 3. Settings: a BookOS "Ayarlar" surface

**Current.** KDE System Settings and Info Center are installed (`docs/daily-driver-rc.md`). Tablet-specific behaviour (rotation, scale, power button, backlight, OSK) lives in scripts and has no UI: `device/yunluo/orientation_wayland.py`, `device/yunluo/bookos-backlight.sh`, `device/yunluo/libexec/bookos-power-helper`, `device/yunluo/bookos-osk-keys.py`.

**Target.** One touch-first "BookOS Ayarlar" app (or a KCM set) with large rows (>= 48 px). It is a thin front end over a CLI (`bookos`) so the same actions work over SSH and are testable without Qt. Pages:

| Page | Controls | Backing mechanism |
|---|---|---|
| Ekran | brightness, auto-rotate, rotation lock, scale (1.25/1.5), screen timeout | `bookos-backlight.sh`, `orientation_wayland.py`, `powerdevilrc` |
| Klavye | layout tr/en, height (small/medium/large), key sound/haptic, terminal row | gsettings `org.maliit.keyboard.maliit` (`docs/keyboard-analysis.md`), OSK helper |
| Güç | power-button actions, auto screen-off, low-battery behaviour | `device/yunluo/ui/power_keys.py`, `bookos-power-helper` |
| Görünüm | dark/light, accent (from the tokens only), wallpaper, panel size, text size | colour schemes (section 1), tablet-ux |
| Ağ ve Bluetooth | link to the Plasma modules | existing |
| Güncellemeler | version, check, install, roll back | section 8 |
| Hakkında | version, codename, kernel, device model (no serial), storage, RAM, link to `bookos doktor` | `/etc/os-release`, `bookos doktor` |

Settings go to one versioned file (for example `~/.config/bookos/settings.toml`); the session step applies them. Every apply keeps a backup and is reversible (same pattern as `bookos-tablet-ux.sh --rollback`).

| Item | Acceptance | Pri | Size |
|---|---|---|---|
| `bookos` CLI: settings get/set/list with backup/rollback | unittest (no Qt) covers parse, validate, apply plan; device: set brightness changes the backlight | P0 | M |
| Ayarlar GUI: Ekran, Güç, Görünüm, Hakkında | Each control changes state and survives reboot; every row >= 48 px; opens in < 2 s | P0 | XL (new Qt app, touch layout, 4 pages, no GPU, device-only visual testing; L only if built as KCM/QML reusing the power-button stack) |
| Klavye page | Height change shows on next keyboard show | P1 | M |
| Güncellemeler page | See section 8 | P1 | M |

## 4. App ecosystem and defaults

**Current.** Firefox ESR, Kate, Plasma System Monitor, Okular, Gwenview, Ark, Spectacle, KCalc, Dolphin, Konsole, System Settings, Info Center (`docs/daily-driver-rc.md`). Offline package bundle in `work/apps/bundle-rc1`. Firefox shows a TLS/security error (`docs/mobile-ux-plan.md` A3, no fix recorded in the repo). A store and Waydroid are listed only as phase 4 (`docs/ARCHITECTURE.md`).

**Target.**
- Defaults pinned per file type and URL scheme (`mimeapps.list` in the skeleton): Firefox, Dolphin, Okular, Gwenview, Kate, Konsole. No "open with" chooser for common types.
- Offline-first: no BookOS feature may need a network. The app set stays installable from local media (the `work/apps/bundle-rc1` model); `apt` is the online update path.
- Store: **no custom store in 1.0.** Discover with the Debian repo only. Flatpak is P2: it needs user namespaces the Android kernel may not give, and it conflicts with the security work; decide after security phase 4.
- Curated launcher with Turkish names (Tarayıcı, Dosyalar, Terminal, Not Defteri, Hesap Makinesi, Belgeler, Resimler).
- Firefox: touch profile, `MOZ_ENABLE_WAYLAND=1`, TLS error fixed at the cause (clock, CA certificates, sandbox), never by disabling checks.

| Item | Acceptance | Pri | Size |
|---|---|---|---|
| Firefox TLS error root-caused and fixed | `https://` sites load; `about:support` shows sandbox state; clock correct | P0 | M (needs device) |
| Default apps / mimeapps | `xdg-mime query default` for 8 common types returns the chosen app | P0 | S |
| Turkish launcher names and categories | Launcher shows Turkish names | P1 | S |
| Offline app set reproducible from `scripts/install-rootfs-packages.sh` | Fresh rootfs gets the same set with no network | P1 | M |
| Flatpak/Waydroid evaluation | Written decision note | P2 | M |

## 5. Performance budgets

Budgets are for the Redmi Pad as it is (QPainter, no GPU, 5.8 GB RAM). Starting numbers are the measurements in section 0. **Measure with the `bookos performans` CLI (built in parallel; this plan assumes it reports boot time, CPU, per-process RSS and frame/latency samples; take exact subcommands from its own `--help`, not from this table).** Where it cannot measure something yet, a fallback is named.

| Metric | Today | 1.0 budget | How to measure | Pri |
|---|---|---|---|---|
| Boot to desktop usable (kernel start to `bookos-gui.ready`) | about 20 s to BookOS userspace in the 2026-11-09 rehearsal; GUI-ready time not logged as a number | <= 45 s; power-on to usable <= 75 s (includes Xiaomi bootloader stages) | `bookos-gui.ready` today holds status, boot_committed, display, resolution, touchscreen, desktop and boot_id but **no timestamp**: add `ready_uptime=` (from `/proc/uptime`) in `bookos-gui.sh`, then read it; `bookos performans` boot report; stopwatch from power-on for the second number | P0 |
| Idle CPU (screen on, 60 s average, no app) | about 0% | <= 2% total, no process > 1% | `bookos performans` idle sample; fallback `top -b -n 2 -d 60` | P0 |
| Idle RAM used | 1.0 GB | <= 1.2 GB | `free -m`, `bookos performans` | P0 |
| plasmashell / kwin / maliit RSS | 200 / 200 / 159 MB | <= 250 / 250 / 120 MB (maliit is the outlier; check the plugin or custom OSK) | per-process RSS | P1 |
| Touch-to-pixel latency | unmeasured | p95 <= 100 ms for tap feedback | high-speed camera is the real test; `bookos performans` input sample if present; else `evtest` timestamps vs a Qt test window | P1 |
| Frame pacing (scroll in Firefox/Dolphin on QPainter) | unmeasured | median >= 30 fps, < 5% of frames > 50 ms; animations stay off | `bookos performans` frame sample; fallback `QSG_RENDER_TIMING=1` | P1 |
| App cold start | unmeasured | Firefox <= 6 s, Dolphin/Konsole/Kate <= 2.5 s | scripted launch until the window is mapped | P1 |
| Rootfs free space | 3.5 of 7.8 GB used | >= 2 GB free after updates; warn at 1 GB | `df`, `bookos doktor` | P1 |
| Screen-off idle battery drain | unmeasured (BMS fix pending) | <= 2%/h | battery counter once percentage is valid | P2 |

Budgets are enforced by `bookos doktor` printing PASS/WARN against these numbers and by the release checklist (section 17) requiring a recorded run. Unit tests cannot enforce them off the device.

## 6. Customization

**Current.** None exposed. `bookos-tablet-ux.sh` fixes panel, window and scale policy.

**Target for 1.0** (all through section 3, all reversible):

| Setting | Options | Acceptance | Pri | Size |
|---|---|---|---|---|
| Light/dark | BookOS Dark (default), BookOS Light (auto by time is P2) | Applies to Plasma, Konsole, Firefox (follows system), OSK within 5 s and after reboot | P0 | M |
| Accent | Fusion Cyan default; 4-6 more from a fixed list that pass contrast | Selection and focus colours change; OSK follows | P1 | M |
| Wallpaper | 2 shipped + user image | Persists after reboot | P0 | S |
| Panel | size S/M/L (all >= 64 px), position bottom/top | Icons stay >= 48 px | P1 | M |
| Keyboard size | S/M/L (about 0.30/0.34/0.40 of height) | Visible change; focused field not covered | P1 | M |
| Text size | 10-14 pt | Applies to Qt and Firefox | P1 | S |
| Scale | 1.25 / 1.5 | Rotation, touch matrix and OSK still correct (mobile-ux-plan A6) | P1 | M |

Not in 1.0: arbitrary colour pickers, third-party Plasma themes, a widget store. They break the contrast and accessibility guarantees.

## 7. Manageability: diagnostics, logs, backup, remote admin

**Current.** Logs are scattered: `/data/local/tmp/bookos-power-actions.log`, the GUI log, the `bookos-gui.ready` marker. SSH on port 2222, key-only (security phase 2). `device/yunluo/bookos-drm-diagnose.sh` covers display only. Admin separation (`device/yunluo/hardening/bookos-add-admin`, `rootfs-overlay/etc/sudoers.d/bookosadm`) is written but phase 3 is not deployed.

**Target.**
- **`bookos doktor`** (built in parallel; assumed to run checks and print PASS/WARN/FAIL in Turkish). It must cover: boot committed (`boot_committed=` in `/data/local/tmp/bookos-gui.ready`: `committed`, `not-needed` or `failed`), BootMonitor satisfied (Android property `sys.boot_completed` = 1; it is not in the ready file), slot state, disk space, SSH config (no password login), sudoers pinned, Wi-Fi/BT/audio/backlight/sensor presence, time sync, last boot duration vs budget, dead helpers.
- **Logs:** one rotated directory (location to be agreed with the Android-side layout), `bookos log` to view, `bookos destek-paketi` to build a support bundle (doktor output, versions, recent logs; secrets stripped; the user chooses where it is saved).
- **Backup/restore of user data:** `bookos yedekle` / `bookos geri-yukle` for `/home/bookos` (caches excluded) to external storage or over SSH. Never touches Android partitions. Restore refuses a backup from a newer BookOS major version.
- **Remote admin:** SSH key-only on 2222; admin account separate from the desktop user (security phase 3); the `bookos` CLI works over SSH; an Ayarlar toggle with a visible indicator when SSH is on.
- **Version history:** `CHANGELOG.md` in Turkish and English; one version source for `bookos-release`, `os-release` and Hakkında.

| Item | Acceptance | Pri | Size |
|---|---|---|---|
| `bookos doktor` covering the list above | Healthy tablet: all PASS. Break one thing (stop the audio bridge): exact FAIL line | P0 | M |
| CHANGELOG + single version source | unittest: the three version strings agree | P0 | S |
| Support bundle with redaction | grep test: no keys or passwords in the bundle | P1 | M |
| Backup/restore | Restore on a fresh image reproduces files and permissions | P1 | M |
| Central log + `bookos log` | One command shows the last boot's logs | P1 | S |
| SSH toggle + indicator | Off: port closed (`ss -ltn`) | P1 | S |

## 8. Updates and rollback

**Current.** RC bundles built by `scripts/build.sh` (`scripts/package-yunluo-ui.py`), installed by `device/yunluo/install-ui.sh` as root with backups under `/var/backups/bookos-ui/<stamp>` (see `device/yunluo/UI-BRINGUP.md`). `install-ui.sh` refuses to run while the boot is uncommitted (`docs/slot-a-checkpoint.md`). Kernel and rootfs image are not updated this way. Bundles are not signed. Slot B is the last-resort recovery.

**Target.** Three update layers, kept separate:
1. Debian packages: `apt`, signed by Debian.
2. BookOS overlay bundle (UI, helpers, scripts): versioned, SHA-256 manifest, detached signature checked against a key shipped in the image, installed by `bookos güncelle` (wraps `install-ui.sh`), automatic backup, `bookos geri-al` restores the previous bundle. Refuses on an uncommitted boot or low disk. Manual check only in 1.0; no background phone-home.
3. Kernel/boot: stays manual and engineer-run in 1.0. It writes Android partitions and is out of scope for a user-facing updater.

No step of the user-facing updater writes Android partitions.

| Item | Acceptance | Pri | Size |
|---|---|---|---|
| Bundle manifest + signature verify (key generation, offline key storage, key rotation note; verifier tool must exist in the rootfs: openssl or minisign, check `config/desktop-packages.list`) | Tampered bundle and a bundle signed by another key are rejected (unittest with a test key); good bundle installs on the device | P0 | L |
| `bookos güncelle` / `geri-al` | Install RC N+1, roll back to N, hashes of `/usr/local/**` and the overlay match the backup; power cut mid-install (kill the process) leaves a bootable previous version | P0 | L |
| `apt` upgrade path tested | After `apt upgrade`, BookOS helpers, sudoers and overlay files are intact | P1 | S |
| Kernel update runbook (manual) | Written and rehearsed from slot B | P1 | S |
| A/B for the rootfs image | Evaluate only | P2 | L |

## 9. Security

**Current.** See `docs/security-hardening-plan.md`. Phase 0 (repo) done; phase 1 (inventory, rehearsal) done; phase 2 (key-only SSH) done on the tablet except the password change; phase 3 (admin vs desktop user, pinned sudo: `device/yunluo/hardening/*`, `device/yunluo/rootfs-overlay/etc/sudoers.d/bookos`) written, not deployed; phase 4 (desktop uid off 1000, private `/dev`, no `/data` bind mount) is design only; phase 5 later. The desktop group can still write raw disks until phase 4.

**Target for 1.0.**

| Phase | 1.0 requirement | Acceptance | Pri | Size |
|---|---|---|---|---|
| 2 | Password changed in first run (section 2) | Old default password rejected | P0 | S |
| 3 | Admin separate from desktop user; pinned sudo deployed | `sudo -n -l` as the desktop user lists only the pinned helpers | P0 | M |
| 4 | Desktop uid moved, private `/dev`, `/data` not bind-mounted | Phase-1 inventory shows nothing writable by the desktop uid | P1 (P0 if 1.0 is marketed as secure; otherwise a stated known limit in Hakkında and release notes) | XL |
| 5 | Seat broker uid check, polkit `subject.local` | Unit + device test | P2 | M |

Also: screen lock on by default with a PIN, lock after timeout, no secrets in the repo (`config/device.local.conf.example` keeps the serial out), signed updates (section 8).

## 10. Reliability

**Lessons already paid for.**
- **BootMonitor:** Xiaomi's `mqsasd` waits for `sys.boot_completed` and reboots after about 20 minutes. `device/yunluo/bookos-gui.sh` now sets it; `tests/test_boot_monitor.py` covers it. Rule: every Android-side watchdog we do not control is enumerated and satisfied explicitly.
- **Checkpoint:** `/data` writes are rolled back until `vdc checkpoint commitChanges` runs and slot A stays unmarked (`docs/slot-a-checkpoint.md`). Fixed in `bookos-gui.sh`; `install-ui.sh` refuses on an uncommitted boot.
- **Break-glass:** slot B and `scripts/make-breakglass.sh` are the recovery anchor.

**Target.**
- **Boot-health ledger:** each boot records committed / BootMonitor satisfied / GUI ready / duration; `bookos doktor` shows the last 10; a failure streak suggests a rollback.
- **Helper supervision** (no systemd): touch bridge, seat broker, autorotate, power listener, audio bridge and Bluetooth bridge are restarted on crash with backoff; a crash loop logs and stops instead of spinning.
- **Session crash recovery:** plasmashell or kwin dying restarts once; a second failure within 60 s falls back to the login screen, never a black screen. `device/yunluo/libexec/bookos-panel-restore` exists; extend it, do not duplicate it.
- Every overlay update leaves a bootable previous version (section 8).
- Failure paths are unit-tested the way `tests/test_boot_monitor.py` does.

| Item | Acceptance | Pri | Size |
|---|---|---|---|
| Boot-health ledger + doktor view | After 3 reboots doktor lists 3 healthy entries | P0 | M |
| Helper supervisor with backoff (no systemd, helpers start from Android-side `bookos-*.sh` scripts, six helpers) | `kill -9` each of the six helpers in turn: back within 5 s; crash-loop test stops after 5 tries in 60 s with a log line; backoff logic unit-tested without hardware | P0 | L |
| 24 h soak (screen on 8 h with scripted app launches, screen off 16 h) | No reboot, RAM growth < 10%, plasmashell and kwin RSS growth < 20%, doktor all PASS at the end | P0 | S (calendar time) |
| Session crash fallback | `kill -9 plasmashell`: panel returns; `kill -9 kwin_wayland` twice: login screen | P1 | M |
| Low-battery safe shutdown validated (needs BMS kernel fix) | Shutdown happens before cut-off | P1 | M |

## 11. Accessibility

**Current.** Plasma ships Orca, magnifier, high-contrast and sticky keys; none configured or tested on touch.

**Target.** Touch targets >= 48 px; text-size setting (section 6); contrast-checked tokens (section 1); magnifier and a high-contrast scheme reachable from Ayarlar; reduced motion (animations are already off on QPainter); OSK usable without precise touch; Orca starts and speaks Turkish (an offline Turkish voice may need extra packages; verify).

| Item | Acceptance | Pri | Size |
|---|---|---|---|
| Contrast and target-size audit of shipped UI | Token unittest; manual list of controls < 48 px is empty | P0 | M |
| High-contrast scheme + text-size slider | Apply and survive reboot | P1 | S |
| Screen reader smoke test (Turkish) | Orca reads the launcher and Ayarlar | P2 | M |

## 12. Turkish-first i18n with English

**Current.** The keyboard has tr and en. No system locale or translation packages are set in the repo (assume English Plasma).

**Target.** Locale `tr_TR.UTF-8` default, `en_US.UTF-8` available, switched in first run and Ayarlar (applies at re-login). Install the Plasma/KDE Turkish translation packages and `firefox-esr-l10n-tr` (exact trixie package names to verify). Noto Sans covers ç ğ ı İ ö ş ü. All BookOS strings live in one catalog with Turkish as the source and no concatenated plurals. Any code that changes case must handle dotted/dotless i (`str.upper()` is wrong for `i`).

| Item | Acceptance | Pri | Size |
|---|---|---|---|
| Locale and translation packages in the image | Settings, Dolphin, Firefox show Turkish with `LANG=tr_TR.UTF-8` | P0 | M |
| BookOS string catalog | unittest: every key has tr and en | P0 | S |
| Language switch in Ayarlar | Re-login shows the other language | P1 | S |
| Turkish predictive text in the OSK | Evaluate | P2 | M |

## 13. Hardware support matrix

Sources: `docs/daily-driver-rc.md`, `device/yunluo/*-BRINGUP.md`, `docs/yunluo-gpu.md`. "Unknown" means no evidence in the repo; verify before calling it supported.

| Area | State today | 1.0 target | Acceptance | Pri |
|---|---|---|---|---|
| Display | Works, 90.36 Hz, 1200x2000; MTK PQ blocks neutral (`device/yunluo/bookos-mtk-pq-bypass.c`) | Same + brightness slider | Slider changes the backlight in >= 10 distinct steps, minimum level still readable | P0 |
| GPU | None; software QPainter (`docs/yunluo-gpu.md`) | Stay software; document | Section 5 budgets met | P2 (accel) |
| Touch | Works (`device/yunluo/bookos-touch-bridge.c`) | + gestures, long-press (mobile-ux-plan B2/B3) | Edge swipe and long-press context menu | P1 |
| Rotation sensor | Works (bma4xy via `hf_manager`) | + rotation lock | Lock holds while tilting | P0 |
| Ambient light / proximity | Unknown | Optional | n/a | P2 |
| Wi-Fi | Works (`wlan0`, NetworkManager) | Reconnects reliably | Saved network reconnects after reboot | P0 |
| Bluetooth | Works over the VHCI bridge | Keyboard, mouse, headphones | Pair one of each | P1 |
| Audio out | Speaker works, starts at 35% | Volume keys, BT route, no pops | Play on speaker and on BT headphones | P0 |
| Audio in (mic) | Unknown | Verify | Record 5 s and play back | P2 |
| Camera | Unknown; no userspace stack | Not in 1.0 | Documented as unsupported | P2 |
| Battery percent | Wrong until the BMS kernel fix is booted (`docs/daily-driver-rc.md`) | Correct percent and remaining time | Within 5% of Android's reading | P0 |
| Charging | Unknown | Charging/full state, plug event | Plug/unplug changes the tray state | P1 |
| Suspend | Not implemented; only DPMS screen-off (`device/yunluo/dpms_wayland.py`, `device/yunluo/ui/display_power.py`); no systemd | Screen-off + idle policy; real suspend only if proven | Screen-off drain measured; wake by power button | P1 (suspend P2) |
| Power button | Long press dialog works; short press = screen off planned (mobile-ux-plan B5) | Both | Short press toggles the screen; long press shows the dialog | P0 |
| Volume keys | Unknown mapping | Map to audio | Keys change volume with an OSD | P1 |
| USB storage / OTG / DP-out | Unknown | Storage mount at least | USB stick appears in Dolphin | P2 |
| Cellular | **None (Wi-Fi tablet); not a target** | n/a | n/a | n/a |

## 14. Phase 2: PC / smart-board edition prerequisites

A different product: x86-64 (and maybe arm64 boards) with systemd and a normal bootloader. Most of `device/yunluo/` does not carry over. What carries over: brand and design system, Ayarlar and the `bookos` CLI, doktor, update/backup design, i18n catalogs, app defaults.

Comparison with **Pardus and ETAP** (Debian-based Turkish distribution and its education smart-board variant for schools). The statements below come from general knowledge, not from this repo, and must be re-verified against current releases before anything public:

| Aspect | Pardus / ETAP (as understood) | BookOS needs for the same ground |
|---|---|---|
| Base | Debian derivative; desktop environment chosen by that project (KDE Plasma not assumed) | Debian 13 + Plasma 6; keep upstream, no fork |
| Distribution | ISO installer, institutional deployment, own repositories | Installer ISO, own apt repository and signing key |
| Board features | Smart-board tools, pen annotation, school-network integration, institutional sign-in | Multi-touch and pen overlay, screen sharing, kiosk/locked profiles, central management |
| Language | Turkish first | Already a goal (section 12) |
| Support | Public institution, long support window | A stated support period and a security-update process |

Prerequisites before starting:
1. Product and update architecture finished on the tablet (waves 1-3).
2. Hardware-agnostic repo split (`device/<name>/` already isolates devices, `docs/ARCHITECTURE.md`).
3. systemd-based supervision (do not copy the tablet supervisor from section 10).
4. Installer, own apt repository and signing, ISO build in CI.
5. Mouse/keyboard-first layout profile (the tablet layout is touch-first).
6. Fleet management and update channels (a school cannot SSH into 200 boards by hand).
7. Trademark check: do not reuse Pardus/ETAP names or branding.

Priority P2 overall; size XL. Nothing here before 1.0 ships on the tablet.

## 14b. Areas the first draft missed (added in review)

| Area | Current state | 1.0 target and acceptance | Pri | Size |
|---|---|---|---|---|
| Quick settings and notifications | None beyond stock tray (`docs/mobile-ux-plan.md` B6; notification timeout only, B11 in `device/yunluo/bookos-tablet-ux.sh`) | Tray toggles for brightness, volume, Wi-Fi, Bluetooth, rotation lock; each >= 48 px and works with one tap | P0 | M |
| Lock screen and unlock | Stock; touch PIN pad unproven (mobile-ux-plan B8) | Lock on idle with PIN via the OSK; unlock works by touch only; proven before the password change | P0 | M |
| Install and flash story for an end user | Engineer flow only: `scripts/build-rootfs-image.sh`, fastboot, `scripts/make-breakglass.sh` | Written, rehearsed runbook from stock Xiaomi to BookOS in Turkish and English; recovery steps; no step writes a partition without a named backup | P0 | L |
| Help, support and documentation | Only engineering docs under `docs/` | In-OS help (a "BookOS Yardım" page: first steps, touch tips, how to get a support bundle); user guide in Turkish | P1 | M |
| Licensing and legal | Not in the repo | GPL source offer for kernel and Debian packages, third-party notices in Hakkında, trademark check for the BookOS name and emblem | P0 | S |
| Accounts, files and sync | Local user only | Decision note: no cloud account in 1.0; local and USB files only | P2 | S |
| Printing and multi-user | Not addressed | Explicitly out of 1.0; listed in known limits | P2 | S |

## 15. Roadmap in waves

| Wave | Theme | Contents | Exit criterion |
|---|---|---|---|
| **1 (this turn)** | Brand and management foundation | Token file and brand reconciliation (section 1); colour scheme definitions; os-release and a single version source; `bookos performans` and `bookos doktor` CLIs (built in parallel); this plan | Tokens and tests in the repo; doktor and performans run once on the tablet; wallpapers rendered on the device |
| 2 | Look and feel on the device | Apply brand: colour schemes, wallpapers, SDDM/lock, Konsole/Firefox profiles, OSK recolour; Turkish locale; Firefox TLS fix; default apps | A fresh boot looks like BookOS everywhere, in Turkish |
| 3 | Settings and lifecycle | `bookos` CLI, Ayarlar (Ekran, Güç, Görünüm, Hakkında), first run, update/rollback, backup/restore, helper supervisor, boot-health ledger | Fresh image goes first run, update, rollback with no engineer |
| 4 | Security and reliability | Security phase 3 deployed; phase 4 design and rehearsal; soak test; session crash fallback | Security phases 2-3 "done when" items; 24 h soak passes |
| 5 | Hardware completion and release | Battery/BMS validated, short-press power, gestures, rotation lock, Bluetooth peripherals, budgets met, accessibility pass | Release checklist (section 16) fully ticked |
| 6 | PC / smart-board edition | Section 14 | Separate plan |

## 16. 1.0 release checklist

- Every P0 row above passes its acceptance check on the tablet, recorded in a dated log.
- `bookos doktor` is all PASS on a fresh image; section 5 budgets recorded.
- Clean-image install, first run, update, rollback, backup and restore done once end to end.
- Known limits listed in Turkish and English in Hakkında and the changelog (security phase 4 status; no suspend, camera or GPU).

## 17. Top risks

1. **Android layer rolls back or interferes.** BootMonitor and checkpoint already bit once. Mitigation: boot-health ledger, doktor checks, every new Android-side dependency tested across a reboot.
2. **Security phase 4 is large and risky** (uid migration, private `/dev`, touching boot scripts the break-glass relies on). Mitigation: rehearse from slot B first, keep slot B untouched, do it after the UI waves.
3. **Software rendering limits polish.** QPainter without GPU may miss frame-pacing budgets with blur, shadows or large wallpapers. Mitigation: tokens with no blur or shadow, animations off, measure early (wave 1), lower the budget rather than hide it.
4. **Many items need the tablet** (rendering, colour checks, Firefox, battery). The owner or coordinator is the bottleneck. Mitigation: batch device sessions per wave.
5. **Scope creep** toward a store, Waydroid, Flatpak, cellular. Mitigation: 1.0 is Debian apt plus curated defaults.
6. **Unsigned or unsafe updates** if the updater ships before signing. Mitigation: signing is P0 in the same item as the updater.
7. **One device, one owner.** No second unit and no second tester; a bad update can brick the only tablet. Mitigation: backup/rollback plus break-glass before any new update path, and no 1.0 label before one clean-image install from scratch.
8. **Brand drift** (hand-copied hex values). Mitigation: token file plus a unittest that scans for stray accent hexes.
