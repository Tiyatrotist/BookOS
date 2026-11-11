# BookOS design system (Fusion)

Single source of truth: `device/yunluo/brand/tokens.json`. This document explains
it; `tests/test_brand_tokens.py` enforces it (contrast of every listed pair,
colours in the keyboard QML, boot animation, splash and logo module, Plasma schemes in sync).

## 1. Principles

- **Calm.** Deep navy, low-glare surfaces, one orange accent, no decoration that does not carry meaning.
- **Readable.** Every text pair below meets WCAG AA (4.5:1). Body text is 16 px on a 1600x960 logical screen.
- **Touch first.** Nothing the user must hit is smaller than 56 px; the keyboard, panels and window buttons follow.
- **Cyberdeck, but friendly.** Terminal-adjacent precision (monospace for code, flat panels) with plain Turkish wording and rounded corners. Never hostile or jargon-first.
- **Cheap to draw.** Compositing is off and KWin uses QPainter: no shadows, blur, transparency tricks or gradients in UI chrome. (The logo gradient and the wallpaper are images, not UI chrome.)

## 2. Brand palette: orange, navy, white, black

The owner-defined identity is four colours. It replaces the cyan accent of the first Fusion pass.

| Colour | Hex | Role |
| --- | --- | --- |
| Navy | `#0a1128` | Window and splash background (`bg.window`, `brand.navy`) |
| Orange (light end) | `#ff8a1f` | Accent, infinity gradient start (`accent`, `brand.orange.light`) |
| Orange (deep end) | `#e8590c` | Infinity gradient end, pressed state (`brand.orange.deep`) |
| White | `#f1f3f5` | Wordmark letters and primary text (`logo.white`, `text.primary`) |
| Black | `#000000` | Boot animation background only (`boot.black`) |

Rules that follow from contrast:

- **Text on orange is navy, never white.** White on `#ff8a1f` is about 2.4:1; navy on it is 7.93:1. This is `on.accent` and `selection.text` in both themes.
- **Orange as text works on navy** (7.93:1 on `bg.window`) **but not on white.** The light theme therefore has a darker `accent.text` `#b03d00` (4.96 to 5.98:1 on the light layers). The bright orange stays a fill colour there (keys, selection, active states) with navy labels.
- Navy layers carry depth in the dark theme (`bg.base` < `bg.window` < `bg.raised` < `surface`), so no shadows are needed.

| Where | What changed from cyan |
| --- | --- |
| Keyboard `BKey.qml`, `Keyboard.qml` | Panel and keys are navy-greys from the tokens; Enter and latched modifiers are orange with navy labels and glyphs |
| Boot animation | Black background, orange gradient infinity, white letters, orange progress line |
| KSplash `Splash.qml` | Navy background (`brand.navy`), same logo as the boot animation |
| Plasma | `BookOSDark/Light.colors` regenerated from the tokens; Selection is orange with navy text |
| Wallpaper | Faint nested infinity lines on navy (dark) or near-white (light) |

Still to do outside this package: SDDM theme and Konsole profile colours (see section 10 for Plymouth).

## 3. Palette tokens

Roles, not names of colours: UI code asks for `bg.window`, never a hex.

| Token | Dark | Light | Use |
| --- | --- | --- | --- |
| `bg.base` | `#070c1d` | `#eef1f6` | Deepest layer, view/content areas, wallpaper base |
| `bg.window` | `#0a1128` | `#f6f8fb` | Window and keyboard panel |
| `bg.raised` | `#111a38` | `#ffffff` | Headers, tooltips, strips, cards |
| `surface` | `#1c2748` | `#e6eaf2` | Buttons, keys |
| `surface.high` | `#283559` | `#d6dce8` | Special keys, alternate rows |
| `surface.pressed` | `#34436b` | `#c4cddd` | Pressed state |
| `border` | `#1f2a4a` | `#d0d7e4` | Hairlines (not a text background) |
| `handle` | `#3a4770` | `#98a2b8` | Popups such as the key bubble |
| `text.primary` | `#f1f3f5` | `#0a1128` | Body and titles |
| `text.secondary` | `#aab3c8` | `#44506b` | Hints, captions |
| `text.disabled` | `#6c7592` | `#98a2b8` | Disabled only (WCAG exempts it; never for anything the user must read) |
| `accent` | `#ff8a1f` | `#ff8a1f` | Fills, active keys (always with `on.accent` labels) |
| `accent.hover` | `#ffa04d` | `#ffa04d` | Hover |
| `accent.pressed` | `#e8590c` | `#e8590c` | Pressed |
| `accent.text` | `#ff8a1f` | `#b03d00` | Links and accent-coloured text (light needs the darker orange) |
| `on.accent` | `#0a1128` | `#0a1128` | Text on accent fills |
| `success` | `#5bd58a` | `#1a7f48` | |
| `warning` | `#f5b84a` | `#8a5a00` | Amber; always with an icon or a word so it is not confused with the brand orange |
| `danger` | `#ff6b6b` | `#c62828` | |
| `info` | `#6fb7ff` | `#1d5fb8` | Also visited links |
| `focus` | `#ffa04d` | `#b03d00` | Focus ring: 3 px, outside the element |
| `selection` / `selection.text` | `#ff8a1f` / `#0a1128` | `#ff8a1f` / `#0a1128` | Text and list selection |

Fixed colours outside the themes: `boot.black #000000` (Android boot animation must be pure black),
`white #ffffff`, `brand.navy #0a1128`, `brand.orange.light #ff8a1f`, `brand.orange.deep #e8590c`
and `logo.white #f1f3f5` (the logo module and its SVGs).

Status colours are never the only signal: pair them with an icon or a word.

### Contrast (WCAG 2.x relative luminance, computed by the test)

Dark theme:

| Text | On | Ratio |
| --- | --- | --- |
| `text.primary` | `bg.base` / `bg.window` / `bg.raised` | 17.49 / 16.80 / 15.36 |
| `text.primary` | `surface` / `surface.high` / `surface.pressed` / `handle` | 13.17 / 10.83 / 8.74 / 8.15 |
| `text.secondary` | `bg.base` / `bg.window` / `bg.raised` | 9.26 / 8.89 / 8.13 |
| `text.secondary` | `surface` / `surface.high` | 6.97 / 5.73 |
| `accent.text` | `bg.base` / `bg.window` / `bg.raised` / `surface` | 8.25 / 7.93 / 7.25 / 6.22 |
| `success`, `warning`, `danger`, `info` | `bg.window` | 10.08, 10.53, 6.73, 8.80 |
| `success`, `warning`, `danger`, `info` | `bg.raised` | 9.22, 9.63, 6.16, 8.05 |
| `on.accent` | `accent` / `accent.hover` / `accent.pressed` | 7.93 / 9.24 / 5.22 |
| `selection.text` | `selection` | 7.93 |

Light theme:

| Text | On | Ratio |
| --- | --- | --- |
| `text.primary` | `bg.base` / `bg.window` / `bg.raised` | 16.51 / 17.57 / 18.69 |
| `text.primary` | `surface` / `surface.high` / `surface.pressed` | 15.50 / 13.58 / 11.68 |
| `text.secondary` | `bg.base` / `bg.window` / `bg.raised` | 7.12 / 7.58 / 8.06 |
| `text.secondary` | `surface` / `surface.high` | 6.68 / 5.86 |
| `accent.text` | `bg.base` / `bg.window` / `bg.raised` / `surface` | 5.28 / 5.62 / 5.98 / 4.96 |
| `success`, `warning`, `danger`, `info` | `bg.window` | 4.73, 5.57, 5.28, 5.84 |
| `success`, `warning`, `danger`, `info` | `bg.raised` | 5.03, 5.93, 5.62, 6.21 |
| `on.accent` | `accent` / `accent.hover` / `accent.pressed` | 7.93 / 9.24 / 5.22 |
| `selection.text` | `selection` | 7.93 |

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

Compositing is off, so UI motion is mostly a cost. Policy: **animations off by default** (`AnimationDurationFactor=0` stays).

| Token | ms | Allowed use |
| --- | --- | --- |
| `instant` | 0 | All window and panel transitions |
| `fast` | 120 | Press feedback colour change only |
| `normal` | 200 | Splash fade-in |
| `slow` | 300 | Splash fade-out |

### The renewing infinity

The logo's infinity is "always renewing", so in any animated brand context it is never a still shape:

- **Boot animation** (`bootanim/render_bootanim.py`, black background). Part 0 (1.2 s, plays once): the infinity draws itself as an orange gradient stroke whose leading edge is a bright head with a fading tail; then `B` and `kOS` fade and slide in a few pixels and the progress line appears. Part 1 (2 s loop, seamless): the complete logo stays while the same head keeps travelling around the infinity, one lap per loop; the thin orange progress line runs underneath. The head position at the end of part 0 equals the start of part 1, so there is no jump.
- **Splash** (`Splash.qml`, navy background). The static logo image plus a light dot with four fading orange followers on a `PathAnimation` along the infinity centre line (2.4 s per lap). No shaders, five items.
- **Wallpaper and other still uses** show the infinity as a quiet motif; a still image is not a motion context.

Allowed exceptions to "nothing loops": the boot animation and the splash. Nothing loops once the desktop is up. No parallax, springs or blur-in.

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

The logo is **B∞kOS**: the two o's of "BookOS" are replaced by one continuous orange infinity sign
(a lemniscate) that is as wide as 'oo' and as tall as the x-height, sitting on the baseline.
"B" and "kOS" are white, in a heavy geometric sans (Noto Sans Black; DejaVu Sans Bold where there is no Black face).
The infinity has an orange gradient from `#ff8a1f` (left) to `#e8590c` (right).

Files (all in `device/yunluo/brand/logo/`):

- `bookos_logo.py`: the one drawing module used by the boot animation and the wallpaper (lemniscate path, full logo, animated infinity, emblem).
- `bookos-logo.svg`: static full logo, transparent background, text as `<text>` with font fallbacks. Letter positions assume Noto Sans Black metrics; for exact kerning use the rendered PNG art.
- `bookos-mark.svg`: the infinity alone.

Usage:

- **Full logo** wherever there is room: boot, splash, about page, documents. **Mark (infinity only)** for small sizes and square spots (icons, the corner of a window).
- On navy or black the letters are `logo.white`. On light surfaces the letters are navy `#0a1128`; the infinity keeps its gradient (orange on white is fine for a large shape; it is not text).
- Clear space: the infinity's stroke width x 3 on all sides. Minimum size: full logo 120 px wide, mark 24 px wide.
- Do not: recolour (no other accents, no all-white or all-orange infinity), stretch or skew, add outlines or shadows, place on busy backgrounds, set the letters in another font, or swap the infinity for two separate o's.
- **Never show a static infinity in a motion context** (boot, splash, loading). It always carries the travelling highlight.

**Plymouth.** `device/yunluo/plymouth` still has the older infinity theme (its code is not changed here). When it is next regenerated it should adopt the same palette (navy or black background, orange gradient infinity, white wordmark) and the same moving highlight; until then it is the one place that does not match.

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
Render on the tablet (PyQt6, `QT_QPA_PLATFORM=offscreen`): `python3 device/yunluo/brand/render_wallpaper.py` then `--check`; `python3 device/yunluo/bootanim/render_bootanim.py device/yunluo/bootanim/out` then `render_bootanim.py --check out/bootanimation.zip` (it also writes `logo.png` and `logo-geometry.js` for the splash).
