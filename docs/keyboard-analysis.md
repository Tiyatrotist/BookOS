# On-screen keyboard (Maliit) analysis

Status: analysis only, nothing here was run on the device.
Sources: stock `maliit-keyboard_2.3.1-6+b2_arm64.deb` and `maliit-framework_2.3.0-5+b1`
(both in `work/input-method-rc1/archives/`; already unpacked in
`work/input-method-rc1/schema/`). Stock `Keyboard.qml` there is byte-identical to the deb's.

## 1. Stock vs. custom `device/yunluo/maliit/Keyboard.qml`

`diff -u stock custom` has exactly three hunks, all in `keyboardSurface`:

1. `WordRibbon.width: parent.width` -> `parent.width - hideKeyboardButton.width`.
   Leaves room for the hide button at the right end of the ribbon. Needed.
2. `WordRibbon.height: visible ? keyHeight*0.5 : 0` ->
   `max(Device.wordRibbonHeight, keyHeight*0.5)`. Stock collapses the ribbon to 0
   when predictive text is off. The ribbon sits *above* `keyboardComp` (outside the
   canvas); `reportKeyboardVisibleRect()` only reports `wordRibbon.y` .. bottom as the
   input region, so a 0-height strip would leave the hide button outside the touchable
   surface. Needed for the hide button to be reachable. Side effect: the keyboard is
   one strip (~48 px at gu=8, tablet `wordRibbonHeight` 6) taller even with prediction off.
3. New `ToolButton hideKeyboardButton` (7 gu wide, ribbon height, icon
   `input-keyboard-virtual-hide`, calls `Keyboard.hide()`). This is the wanted feature.

Conclusion: the custom file is already "stock + hide button". There is no gratuitous
change, so the QML is not the reason the keyboard looks/feels bad. I did **not** write a
separate `Keyboard.stock-hide.qml` since it would be identical to the current file.
Possible small QML improvements (not applied): a wider hide button (`Device.gu(9)`),
because 7 gu = 56 px at gu=8 is only just a comfortable target at scale 1.25.

## 2. Why it probably looks and feels bad (hypotheses, need the device)

- Size and look come from `/usr/share/maliit/keyboard2/devices/tablet.json` and the
  compiled theme (`org.maliit.keyboard.maliit theme`, default `Ambiance`; no theme
  files ship in the deb, so colours are in the plugin binary). QML cannot restyle keys
  without editing `keys/*.qml`.
- `tablet.json` values (stock): `keyboardHeightLandscape 0.34`, `keyboardHeightPortrait 0.31`,
  `fontSize 2.5`, `keyMargins 0.5`, `wordRibbonHeight 6`, `rowMarginLandscape/Portrait 1`,
  `defaultGridUnitPx 8`. At 1600x960 logical: canvas = 326 px, 4 rows -> ~81 px per
  row, key width = 1600/12 ~ 133 px. Keys are therefore not tiny on paper; the problem
  is more likely the flat/pale Ambiance look, the small 20 px font, and the ribbon strip.
- Key height is `keypad.height / numberOfRows` (`KeyPad.calculateKeyHeight`), key width
  is `width / (widest non-last row)` (`calculateKeyWidth`). So making keys bigger means
  raising `keyboardHeight*` or removing rows; there is no per-key size property.
- `Device.gu(n)` = n * grid unit (`defaultGridUnitPx`, may be overridden by the plugin
  from the environment; not verified which). All sizes in QML are in gu.

## 3. How to control size/behaviour

gsettings schema `org.maliit.keyboard.maliit` (from the deb):
`device` ('default'|'tablet', already set to tablet by install-ui.sh), `theme`,
`active-language`, `enabled-languages`, `predictive-text`, `auto-completion`,
`auto-capitalization`, `spell-checking`, `double-space-full-stop`, `enable-magnifier`,
`key-press-feedback`, `key-press-haptic-feedback`, `opacity` (0.5..1.0),
`stay-hidden`, `disable-height`, `plugin-paths`. **There is no height key.**

Height/key size is only in the device JSON. Recommended: ship an edited copy of
`tablet.json` (install-ui.sh already backs up and installs the QML; do the same with
`install -m 0644`), e.g. `keyboardHeightLandscape 0.42`, `keyboardHeightPortrait 0.34`,
`fontSize 3`, `keyMargins 0.4`. Alternative without touching `/usr`: not found; the
plugin looks in the data dir only (unverified whether `MALIIT_...` env overrides exist).
Turning `predictive-text` off removes suggestions but, with our QML, the strip stays.

## 4. Terminal key row (Esc, Tab, Ctrl, Alt, arrows)

Layout selection (`KeyboardContainer.loadLayout`): content type -> file:
number `languages/Keyboard_numbers.qml`, phone `Keyboard_telephone.qml`, email
`<pluginPath>/Keyboard_<lang>_email.qml`, url `Keyboard_<lang>_url_search.qml`,
else `<pluginPath>/Keyboard_<lang>.qml`. Language layouts live in
`/usr/lib/aarch64-linux-gnu/maliit/keyboard2/languages/<lang>/` (tr: `Keyboard_tr.qml`,
`_email`, `_url`, `_url_search`). There is **no** terminal content type, so Konsole gets
the freetext layout. A `Column` of `Row`s of `CharKey`; the last row is an `Item` with
anchored keys. Rows are sized equally: adding a row shrinks the others unless
`keyboardHeight*` is raised.

What the event handler accepts as `action` (strings in `libmaliit-keyboard-plugin.so`):
`backspace return space shift left right up down home end keysequence language symbols`.
There is **no** escape/tab/ctrl/alt action, and no modifier state. So via QML only:

- Arrows/Home/End: `CharKey { label: "<"; action: "left" }` etc. (the same mechanism
  as the cursor-swipe `sendLeftKey()` in `Keyboard.qml`: `event_handler.onKeyReleased("", "left")`).
- Tab/Esc: could be sent as plain committed text (`CharKey { label: "Tab"; valueToSubmit: "\t" }`,
  Esc = `"\u001b"`). Whether KWin's text-input-v3 path delivers a control character to
  Konsole as Tab/Esc is untested and may be dropped. Likely unreliable.
- Ctrl/Alt: not possible in QML (no key-modifier channel). Needs a C++ patch to the
  plugin, or a different keyboard.

Design if we go ahead: copy `languages/tr/Keyboard_tr.qml` (and `en`) to a BookOS plugin
path, add a leading `Row` (Esc, Tab, Ctrl, Alt, left, down, up, right, Home, End) using
`action`s above, install over `/usr/lib/aarch64-linux-gnu/maliit/keyboard2/languages/tr/Keyboard_tr.qml`
from install-ui.sh (backup first, like Keyboard.qml), and raise `keyboardHeightLandscape`
by about one row (0.34 -> ~0.42). Make it appear only for terminals is not possible
(no content hint), so it would show for every freetext field; make it a toggle key in the
bottom row instead. Realistic recommendation: ship arrows/Home/End row now (works),
and treat Esc/Tab/Ctrl/Alt as needing either a plugin patch or an alternative.

## 5. Alternatives present under `work/`

- `qt6-virtualkeyboard-plugin_6.8.2+dfsg-3_arm64.deb` (`work/input-login-fix/`) and
  the unpacked `QtQuick/VirtualKeyboard` module in `work/userspace-rc2/rootfs-prepared`.
  Qt Virtual Keyboard is only a per-Qt-app input context (`QT_IM_MODULE=qtvirtualkeyboard`),
  not a Wayland input-method server for all apps (see comment in install-ui.sh); it has
  styles with larger keys but no Firefox/GTK coverage.
- No `plasma-keyboard` deb or tree was found anywhere under `work/`.

## 6. Not verifiable without the device

Real key sizes at scale 1.25, whether `GRID_UNIT_PX` changes `Device.gu`, whether the
hide button is hit-testable outside the canvas on KWin (the stock ribbon relies on the
same behaviour), text-injected Tab/Esc in Konsole, and theme appearance.

## 7. Implemented (plan A2, steps 2-3)

- `device/yunluo/maliit/tablet.json`: stock tablet.json with only `keyboardHeightLandscape` 0.40,
  `keyboardHeightPortrait` 0.33 and `fontSize` 3 (+20%) changed.
- `device/yunluo/maliit/Keyboard_tr.qml`: stock tr layout plus one top row of arrow/Home/End keys
  (`CharKey` with `action` left/right/up/down/home/end). Esc/Tab/Ctrl/Alt are not included (see section 4).
- `install-ui.sh` backs up and installs both (only if the target exists), like Keyboard.qml.
- `tests/test_keyboard_overrides.py` checks the diffs against the stock deb.
- Not verified on the device: key sizes, whether the empty `valueToSubmit` plus action reaches Konsole
  as cursor keys, label glyph rendering of the arrows, and that the extra row fits within 0.40 height.

Known limits of this first version (review, 2026-11-10):
- Only `Keyboard_tr.qml` has the navigation row; tr email/URL layouts and en do not.
- The 0.40 height applies to every layout, so 4-row layouts get taller keys than the 5-row tr layout.
- Whether `up` and `end` reach Konsole as cursor keys must be checked on the device.

## 8. BookOS keyboard (replacement UI)

`device/yunluo/maliit/Keyboard.qml` no longer wraps stock `KeyboardContainer`; it is a new
full-width UI (`maliit/bookos/{BKey.qml,Glyphs.qml,Pages.js,OskBridge.js}`) that still talks to
Maliit exactly like stock: `event_handler.onKeyPressed/onKeyReleased(text, action)` for text
(`""`/`backspace`/`return`/`space`), `Keyboard.selectNextLanguage()`, `Keyboard.hide()`,
`MaliitGeometry.shown/visibleRect`, and the `activateAutocaps`/`deactivateAutocaps`/`keyboardReset`
connections. Pages: Turkish-Q ABC, `?123` symbols, Fn (F1-F12, Home/End/PgUp/PgDn/Ins/Del).
Shift is explicit (`i`->`İ`, `ı`->`I`); tap = one-shot, double tap = caps.

Esc/Tab/arrows/F-keys/Home..Del and Ctrl/Alt chords cannot be committed as text, so they POST to
`bookos-osk-keys.py` (uinput device "BookOS OSK", HTTP on 127.0.0.1:47311, header `X-BookOS-Kbd: 1`,
Host must match, 64-byte body, key whitelist, ~200 events/s, Ctrl+Alt+F1-F12 and Ctrl+Alt+Del refused).
It is started and killed by `bookos-plasma-wayland-session.sh`; `KWIN_IM_SHOW_ALWAYS=1` was already
exported there. Ctrl/Alt are sticky (tap = one-shot, second tap = locked); with one armed an ASCII
key sends a chord instead of text.

Install: `install-ui.sh` copies the QML tree and helper (backing up stock `Keyboard.qml`/`tablet.json`),
and sets `predictive-text`, `auto-completion`, `enable-magnifier` to false. `maliit/rollback-osk.sh`
restores stock and removes the helper (the session then simply skips it).
Sizes: `keyboardHeightLandscape 0.455`, `keyboardHeightPortrait 0.34`.

Not verified on the device (no Qt or hardware here): QML load, Canvas glyphs on the software backend
(Text fallback exists), multi-touch with `MultiPointTouchArea`, XHR to loopback, the Wayland
focus path of uinput keys. `Keyboard_tr.qml` is still installed but no longer used.
