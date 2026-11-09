# BookOS Maliit overlay

`Keyboard.qml` is Debian's Maliit keyboard shell with one BookOS tablet
integration change: a visible, touch-sized hide button shares the suggestion
strip.  It invokes Maliit's existing `Keyboard.hide()` operation, so it works
for every language and content layout without changing key maps.

Upstream source SHA-256 before this change:
`f194095e043173e69e0831bff46d41b5e2638ae04990dbc92aa2960b3a364fc0`.
