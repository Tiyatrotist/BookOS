# BookOS Maliit overlay

`Keyboard.qml` plus `bookos/` replace Maliit's keyboard UI (Maliit remains the input-method engine);
see `docs/keyboard-analysis.md` section 8. `bookos-osk-keys.py` (one directory up) injects
Esc/Tab/arrows/F-keys and Ctrl/Alt chords through uinput. `rollback-osk.sh` restores the stock files.
