# BookOS Plasma Wayland acceptance

The current release candidate is prepared offline. These checks are deferred
until the yunluo tablet is connected again. They do not require rebuilding or
changing the kernel, boot image, vendor_boot image, AVB metadata, or slot B.

## Before starting

- Confirm the device is `<DEVICE_SERIAL>`, product `yunluo`, unlocked, and
  running BookOS from slot A.
- Verify the transferred UI bundle against its adjacent SHA-256 file before
  installing it.
- Keep slot B as the untouched stock recovery anchor.

## Cold-start acceptance

1. Start BookOS normally and observe the real Plymouth animation.
2. Confirm that the desktop settles in landscape at 1600x960 logical size
   (1200x2000 native panel, scale 1.25).
3. Confirm `/data/local/tmp/bookos-gui.ready` reports
   `desktop=plasma-wayland-qpainter` and the mode marker reports
   `plasma-wayland`.
4. If the first Wayland launch fails, confirm there is only one automatic
   retry. If both attempts fail, confirm native Plasma X11 remains usable and
   the mode marker says `plasma-x11-fallback`.

## Physical usability acceptance

- Tap the four corners, center, panel launcher, close buttons, and virtual
  keyboard using the physical Novatek touchscreen. The cursor/touch-point
  marker must appear under the finger and the intended control must activate.
- Rotate the tablet through landscape and portrait in both directions. The
  Bosch sensor must rotate the desktop only after a stable pose, keep touch
  aligned, and keep the backlight on.
- Leave the tablet idle, open several Plasma applications, move and resize
  windows, scroll, and type. Check for top-to-bottom tearing, one-frame-per-
  second updates, prolonged stalls, or unexpected X11 fallback.
- Test the power-button long press only after the desktop is unlocked. The
  dialog must appear without forcing an action; Cancel must remain the default.

## Acceptance boundary

Do not call this build usable until the physical touch mapping, virtual
keyboard, sensor rotation, backlight retention, cold startup, and interactive
smoothness checks all pass. Failure of any check leaves the device on slot A
for diagnosis; it does not authorize writing BookOS artifacts to slot B.
