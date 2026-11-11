# BookOS design system (Fusion)

Single source of truth: `device/yunluo/brand/tokens.json`. This document explains
it; `tests/test_brand_tokens.py` enforces it (contrast of every listed pair,
colours in the keyboard QML, boot animation and splash, Plasma schemes in sync).

## 1. Principles

- **Calm.** Dark, low-glare surfaces, one accent, no decoration that does not carry meaning.
- **Readable.** Every text pair below meets WCAG AA (4.5:1). Body text is 16 px on a 1600x960 logical screen.
- **Touch first.** Nothing the user must hit is smaller than 56 px; the keyboard, panels and window buttons follow.
- **Cyberdeck, but friendly.** Terminal-adjacent precision (monospace for code, a cyan accent, flat panels) with plain Turkish wording and rounded corners. Never hostile or jargon-first.
- **Cheap to draw.** Compositing is off and KWin uses QPainter: no shadows, blur, transparency tricks or gradients in UI chrome.

## 2. One accent family: cyan

The boot animation (`#4cc9f0`) and the keyboard (`#3d7bff`) used two different accents.
The OS accent is **cyan**, because it is already the brand mark and the first thing
the user sees at boot. Blue is retired.

| Where | Change |
| --- | --- |
| Keyboard `BKey.qml` | accent and latched keys `#3d7bff` -> `#4cc9f0`; label/glyph/lock bar on accent `#ffffff` -> `on.accent` `#0b0d11` (white on cyan is only 1.9:1) |
| Keyboard hint text and space-bar label | `#8a91a0` -> `text.secondary` `#a9b0be` (old value was 3.9:1 on keys) |
| Boot animation wordmark and page lines | `(240,244,248)`, `(200,208,216)` -> `text.primary`, `text.secondary` |
| KSplash `Splash.qml` | background `black` -> `boot.black` `#000000` (kept pure black to match the Android boot animation) |
| Plasma | `BookOSDark/Light.colors` with the same accent; Selection uses accent with dark text |

Still to do outside this package (not changed here): Plymouth theme colours, SDDM theme, any Konsole profile colours.

## 3. Palette tokens

Roles, not names of colours: UI code asks for `bg.window`, never a hex.

| Token | Dark | Light | Use |
| --- | --- | --- | --- |
| `bg.base` | `#0b0d11` | `#e8ebf0` | Deepest layer, view/content areas, wallpaper base |
| `bg.window` | `#14161b` | `#f4f6f9` | Window and keyboard panel |
| `bg.raised` | `#1a1e25` | `#ffffff` | Headers, tooltips, strips, cards |
| `surface` | `#2f333d` | `#e4e8ee` | Buttons, keys |
| `surface.high` | `#3e4350` | `#d5dae2` | Special keys, alternate rows |
| `surface.pressed` | `#4b5463` | `#c5ccd7` | Pressed state |
| `border` | `#2a303a` | `#cfd5de` | Hairlines (not a text background) |
| `handle` | `#444a58` | `#9aa1ad` | Popups such as the key bubble |
| `text.primary` | `#eef1f6` | `#14161b` | Body and titles |
| `text.secondary` | `#a9b0be` | `#4a5160` | Hints, captions |
| `text.disabled` | `#6b7280` | `#9aa1ad` | Disabled only (WCAG exempts it; never for anything the user must read) |
| `accent` | `#4cc9f0` | `#0a7ea4` | Fills, focus, active keys |
| `accent.hover` | `#7ad9f5` | `#086a8b` | Hover |
| `accent.pressed` | `#2fa9d1` | `#065a76` | Pressed |
| `accent.text` | `#4cc9f0` | `#086a8b` | Links and accent-coloured text (light needs the darker cyan) |
| `on.accent` | `#0b0d11` | `#ffffff` | Text on accent fills |
| `success` | `#5bd58a` | `#1a7f48` | |
| `warning` | `#f5b84a` | `#8a5a00` | |
| `danger` | `#ff6b6b` | `#c62828` | |
| `info` | `#6fb7ff` | `#1d5fb8` | Also visited links |
| `focus` | `#7ad9f5` | `#086a8b` | Focus ring: 3 px, outside the element |
| `selection` / `selection.text` | `#4cc9f0` / `#0b0d11` | `#0a7ea4` / `#ffffff` | Text and list selection |

Fixed colours outside the themes: `boot.black #000000` (Android boot animation and splash
must be pure black) and `white #ffffff` (emblem highlight only).

Status colours are never the only signal: pair them with an icon or a word.

### Contrast (WCAG 2.x relative luminance, computed by the test)

Dark theme:

| Text | On | Ratio |
| --- | --- | --- |
| `text.primary` | `bg.base` | 17.18 |
| `text.primary` | `bg.window` | 15.99 |
| `text.primary` | `bg.raised` | 14.76 |
| `text.primary` | `surface` | 11.16 |
| `text.primary` | `surface.high` | 8.73 |
| `text.primary` | `surface.pressed` | 6.75 |
| `text.primary` | `handle` | 7.84 |
| `text.secondary` | `bg.base` | 8.93 |
| `text.secondary` | `bg.window` | 8.31 |
| `text.secondary` | `bg.raised` | 7.67 |
| `text.secondary` | `surface` | 5.80 |
| `text.secondary` | `surface.high` | 4.54 |
| `accent.text` | `bg.base` / `bg.window` / `bg.raised` / `surface` | 10.11 / 9.41 / 8.69 / 6.57 |
| `success`, `warning`, `danger`, `info` | `bg.window` | 9.76, 10.20, 6.52, 8.53 |
| `success`, `warning`, `danger`, `info` | `bg.raised` | 9.02, 9.42, 6.02, 7.87 |
| `on.accent` | `accent` / `accent.hover` / `accent.pressed` | 10.11 / 12.10 / 7.15 |
| `selection.text` | `selection` | 10.11 |

Light theme:

| Text | On | Ratio |
| --- | --- | --- |
| `text.primary` | `bg.base` / `bg.window` / `bg.raised` | 15.14 / 16.72 / 18.10 |
| `text.primary` | `surface` / `surface.high` / `surface.pressed` | 14.72 / 12.89 / 11.20 |
| `text.secondary` | `bg.base` / `bg.window` / `bg.raised` | 6.66 / 7.36 / 7.96 |
| `text.secondary` | `surface` / `surface.high` | 6.48 / 5.67 |
| `accent.text` | `bg.base` / `bg.window` / `bg.raised` / `surface` | 5.10 / 5.63 / 6.10 / 4.96 |
| `success`, `warning`, `danger`, `info` | `bg.window` | 4.65, 5.47, 5.19, 5.74 |
| `success`, `warning`, `danger`, `info` | `bg.raised` | 5.03, 5.93, 5.62, 6.21 |
| `on.accent` | `accent` / `accent.hover` / `accent.pressed` | 4.63 / 6.10 / 7.69 |
| `selection.text` | `selection` | 4.63 |

Adding a pair to the `pairs` list in `tokens.json` is how a new combination becomes "documented"; the test then holds it to 4.5.

## 4. Typography

Font: **Noto Sans** (UI), **Noto Sans Mono** (terminal, code). Both ship with Debian and cover ç ğ ı İ ö ş ü.
Sizes are logical px on the 1600x960 (scale 1.25) desktop. The existing `kdeglobals` setting `Noto Sans,12` is 12 pt = 16 px = `body`.

| Role | px | Weight | Use |
| --- | --- | --- | --- |
| caption | 13 | 400 | Key hints, secondary labels, timestamps |
| body | 16 | 400 | Everything by default |
| bodyLarge | 18 | 400 | Launcher entries, list primary lines |
| title | 20 | 500 | Dialog and section titles |
| headline | 24 | 500 | Settings page headers |
| display | 32 | 700 | Lock screen clock, onboarding |

Line height 1.4 for body text. No size below 13 px. Keyboard key labels are 30 px by design (existing `labelSize`).

## 5. Spacing, radius, elevation

- Spacing scale (px): 4, 8, 12, 16, 24, 32, 48. Gap between touch targets: at least 8.
- Radius: `sm` 6 (inputs, chips), `md` 10 (keys, buttons), `lg` 16 (cards, dialogs), `full` for pills and the spark dot.
- **Elevation without shadows or blur.** Depth is expressed by layer colour: `bg.base` < `bg.window` < `bg.raised` < `surface`, plus a 1 px `border` hairline for separation. Modal dialogs sit on `bg.raised` with a `border` outline.

## 6. Touch targets

Panel: 224 ppi, scale 1.25, so 56 logical px is about 7.9 mm.

- Minimum interactive target: **56 px** (comfortable: 64 px; existing bottom panel 68 px, keys larger).
- Minimum gap between adjacent targets: 8 px, or the targets' hit areas touch without overlapping.
- Targets may be visually smaller than their hit area but never the reverse.
- No hover-only functions, no double-tap-only functions, no drag-only functions without an alternative.

## 7. Iconography

- Breeze icons, `breeze-dark` with the dark scheme (Plasma switches to `breeze` for the light one).
- Toolbar and panel icon sizes: 32 px (already set), list icons 32 or 48, launcher/file icons 64.
- Monochrome symbolic icons for actions, full-colour only for apps. One metaphor per action across the OS.
- Icons on `accent` fills use `on.accent`. The keyboard draws its own vector glyphs (`Glyphs.qml`) in `text.primary` / `on.accent`.
- Do not mix icon sets and do not recolour app icons.

## 8. Motion

Compositing is off, so motion is mostly a cost. Policy: **animations off by default** (`AnimationDurationFactor=0` stays).

| Token | ms | Allowed use |
| --- | --- | --- |
| `instant` | 0 | All window and panel transitions |
| `fast` | 120 | Press feedback colour change only |
| `normal` | 200 | Splash fade-in |
| `slow` | 300 | Splash fade-out |

Allowed exceptions: the boot animation and splash progress bar (cheap, one animator). Nothing loops once the desktop is up. No parallax, springs or blur-in.

## 9. Voice and tone (Turkish)

- Address the user with "sen" (informal-polite, no "siz" formality). Short, active, positive sentences.
- Say what happened and what to do next. No error codes in the first line; put them in a details view.
- Buttons are verbs: "Kaydet", "Vazgeç", "Yeniden başlat". Not "Tamam" for destructive confirmations.
- Correct characters always: ç ğ ı İ ö ş ü. Never ASCII-fy ("Acik" is wrong). Capital dotted İ: "İptal", "İndir".
- Prefer Turkish terms where they are common ("Ayarlar", "Pil", "Ağ"), keep established loanwords ("Bluetooth", "Wi-Fi").
- Numbers and units: "%85", "1,2 GB", 24-hour clock.

| Instead of | Write |
| --- | --- |
| "Bağlantı başarısız oldu (hata 5)." | "Wi-Fi'ye bağlanamadık. Parolayı kontrol edip yeniden dene." |
| "Operation completed" | "Hazır." |
| "Silmek istediğinizden emin misiniz?" | "Bu dosya silinsin mi? Geri alınamaz." |

## 10. Logo usage

- Emblem: open book, cyan stroke with a white spark above the spine. Wordmark: "Book" in `text.primary`, "OS" in `accent`, Noto Sans.
- On dark only the supplied render (`bootanim/render_bootanim.py`) is used; on light surfaces use `accent` (`#0a7ea4`) for the stroke and `text.primary` for "Book".
- Clear space: the emblem's stroke width x 3 on all sides. Minimum emblem size 48 px.
- Do not stretch, outline, add shadows or place on busy backgrounds. The emblem on the wallpaper is only echoed (the fold motif), never reproduced.

## 11. Installation and removal

`device/yunluo/brand/install.sh` (run by `install-ui.sh`, non-fatal) installs
the colour schemes, wallpaper package (only when rendered into `brand/out/`) and the
Look-and-Feel package `org.bookos.desktop`. It also adds `PRETTY_NAME` and `BASE`
to `/etc/bookos-release`.

**Why `/etc/os-release` is untouched:** `ID=debian` is what apt helpers, dkms and
third-party scripts rely on to recognise the system, and `/usr/lib/os-release`
belongs to `base-files`, which restores it on upgrade. The cost is that
KDE's "About this System" still shows Debian; the later fix is an `/etc/os-release`
override with `ID=debian` kept and only `PRETTY_NAME`/`LOGO` changed, deliberately tested.

Per user, `bookos-tablet-ux.sh --session` runs once (marker `~/.local/share/bookos/brand-v1`):
backs up `kdeglobals` and the applets file, applies `BookOSDark`, sets the `breeze-dark` icons and the wallpaper.
It does not touch the panel layout. `bookos-tablet-ux.sh --rollback` restores them; `brand/install.sh --rollback` removes the system files.

Regenerate the schemes after editing `tokens.json`: `python3 device/yunluo/brand/gen_color_schemes.py`.
Render the wallpaper on the tablet (PyQt6): `python3 device/yunluo/brand/render_wallpaper.py` then `--check`.
