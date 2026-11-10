# BookOS UI RC2 — 2026-09-02

## Later boot reveal and power-button integration

At the user's renewed request, a startup-only BookOS reveal is now installed.
The desktop, wallpaper, launcher and lock screen remain native Plasma. This
supersedes only the earlier decision to omit every startup splash; it does
not restore the old custom welcome screen or orientation menu.

`ui/boot_animation.py` draws vector particles and two orbiting rings, then
resolves them into the infinity mark replacing `oo` in `BookOS`. It uses
indigo/violet/coral, a local convergence glow and a small settling overshoot.
No music or audio is played; physical speaker routing is still unverified.
The timed sequence lasts 6.5 seconds, exits when the desktop is ready, and
has a 12-second internal limit plus a 15-second external timeout. It starts
after X11 and display orientation setup, in parallel with desktop startup.
It cannot replace the earlier Redmi/Android boot stages. Screen wake does not
replay it. A running locked session refuses the preview. Four offscreen
frames were rendered on the tablet and visually inspected locally; actual
next-boot visibility and frame rate still require physical observation.

Read-only inspection found no `org.kde.Solid.PowerManagement` session service;
`org.freedesktop.login1.Manager.CanReboot` also failed to activate. Android,
not Debian systemd, remains PID 1. The power-button listener reads only
KEY_POWER from the verified `mtk-pmic-keys` event endpoint, without grabbing
input. Holding for 1.2 seconds opens a standard Qt power dialog **only in an
unlocked Plasma session**. This is a BookOS hardware integration dialog, not
KDE's unavailable native shutdown backend. Cancel is the default, and a
second explicit confirmation warns about unsaved work. There is no automatic
shutdown countdown. Do not hold for the hardware's forced-reset interval.

`bookos-power.sh` accepts only check/reboot/poweroff, verifies the serial,
product, unlocked bootloader, slot A, runtime flag, GUI marker and boot ID,
then uses Android's normal reboot interface after syncing. It does not force
reboot, select slots, or write boot/AVB partitions. Power actions are logged
in `/data/local/tmp/bookos-power-actions.log`. Unlocking the desktop is never
automated, and the menu closes if the session locks.

Installed files were hash-verified, backed up at
`/var/backups/bookos-ui/boot-power-20260902T191316`, and the real helper's
read-only `check` passed. The listener reported ready in the existing session.
Offscreen tests mocked **all** subprocess power operations and verified that
locked sessions, cancellation and failed checks cannot send a reboot/shutdown;
explicit confirmation was tested for both allowed actions. These tests did
not reboot or power off the tablet. Source syntax checks also passed.

The current runtime GUI-enable marker was present. The session launcher now
starts the reveal and listener automatically. No actual reboot was performed
in this change; current boot ID remains
`<boot-id>`, slot A. Stock slot B is unchanged.
Evidence: ignored `work/boot-power-rc/` and the device command transcript.

KDE session-management background:
https://github.com/KDE/plasma-workspace/blob/v6.3.5/libkworkspace/sessionmanagement.cpp

RC2 supersedes the manual orientation menu below. The original RC1 notes are
retained as historical evidence, not current usage instructions.

## Current behavior

- Cyberdeck startup defaults to **landscape** (2000×1200). The current device's
  saved startup preference was migrated to landscape at the user's request.
  Sensor-based rotation remains enabled; a flat device keeps that startup view.
- The Bosch `bma4xy_acc` accelerometer drives automatic rotation through
  `/dev/hf_manager`. The device returned sensor type 1, gain 1000, vendor bosch.
  A 5 Hz client receives real acceleration; closing its descriptor removes
  only its request. No calibration, raw register writes, sensor resets or
  vendor HAL changes are performed. The original 5.5 m/s² horizontal threshold
  required about 34 degrees of tilt and did not react during ordinary tabletop
  turns. It is now 2.5 m/s² (about 15 degrees), with the existing 0.8-second
  stability requirement, diagonal dead zone, two-second transition spacing
  and touch-down deferral retained.
- Four display directions have matching X11 touchscreen matrices. Flat,
  diagonal and rapidly accelerating positions retain the existing direction.
  A new orientation must remain stable for 0.8 seconds; transitions are at
  least two seconds apart and are deferred while a finger is down.
- At the user's later request, the custom welcome/splash screens and their
  desktop/application shortcuts are removed. The session opens native KDE
  Plasma directly; sensor rotation and touch/display integration remain.
  Original UI source is retained only as history, not installed or launched.
- Qt applications, menu fonts, toolbars and titlebar controls were originally
  enlarged with a process-wide 150% environment override. Wayland
  now uses KWin's standard 125% output scale instead, providing a 1600x960
  landscape workspace over the native 1200x2000 panel. This avoids the former
  1333x800 effective workspace while retaining tablet-sized controls. The
  panel uses its preferred 90.36 Hz mode.
- KWin compositing is disabled because its actual renderer was CPU-based
  llvmpipe. Qt Quick uses its 2D software backend instead of software OpenGL.
  This does not claim working Mali GPU acceleration. Screen locking is retained.
- D-Bus's launch helper had group root despite the recorded Debian override
  `root messagebus 4754`. The installer restores precisely that existing
  ownership/mode; it does not make the helper world-executable or relax policy.

Evidence is in `work/ui-rc2/`. Before the change, process lifetime CPU usage
showed KWin around 71% and the lock greeter over 100%. After startup settled,
a five-second sample showed KWin 1.9%, Xorg 0.8%, Plasma 0%, and the sensor
reader 0.4%. These are different sampling windows, not a controlled benchmark.

Native desktop cleanup is recorded in `work/plain-desktop/`. The installed
session SHA-256 is `7c0e0fad05f892040803d4b54471420ceba37d8e7df4ecde8bbb88a15c682bf1`.
Removed additions and the prior launcher were backed up to
`/var/backups/bookos-ui/plain-desktop-20260902T124107`. The active welcome
process was closed without restarting Xorg or rebooting. KDE remains installed
and selected while the user evaluates its native interface. A 5-second idle
sample had KWin 2.3%, Xorg 0.8%, sensor 0.6%, and 4.3 GiB available memory;
this does not demonstrate smooth interaction or resolve GPU acceleration.

Synthetic input was delivered through the existing virtual evdev device,
Xorg and real Qt buttons at nine positions in each of four rotations:
**36/36 correct activations**. The Plasma launcher also opened through that
input path. This does not exercise the physical Novatek sensor or prove that
the reported missed finger taps are resolved. A bounded physical-input trace
and a physical tilt check remain necessary for acceptance. Do not describe
this RC as fully usable until those observations are obtained.

Packaging: `python3 scripts/package-yunluo-ui.py work/ui-rc2/bookos-ui-rc2.tar.gz`.
The installer backs up KWin, KDE, Breeze and splash configuration along with
the runtime scripts and Python UI. No boot image or slot change is needed.

References: [Qt software rendering](https://doc.qt.io/qt-6/qtquick-visualcanvas-adaptations.html),
[Qt X11 scaling](https://doc.qt.io/qt-6/highdpi.html),
[Android sensor coordinates](https://developer.android.com/develop/sensors-and-location/sensors/sensors_overview#sensors-coords).
The exact MediaTek ABI is in this kernel's
`drivers/misc/mediatek/sensor/2.0/core/hf_sensor_io.h` and `hf_manager.c`.

## Historical RC1 behavior

This change adds manual portrait/landscape selection, a Turkish first-run
welcome, and a BookOS userspace splash to the existing slot-A Debian/Plasma
session. It does not change the kernel, boot images, bootloader, AVB, or slot B.

## Use

Open **BookOS • Başlangıç** from the application menu or desktop shortcut.
Select **Dikey** (1200×2000) or **Yatay** (2000×1200, clockwise), then confirm
with **Bu yönü kullan**. The view and touch transformation change together.
Without confirmation, an independent process restores the previous direction
after 25 seconds, even if the welcome window is terminated. The visible
countdown expires slightly earlier to leave time for recovery.

Only a confirmed choice is stored in `~/.config/bookos/orientation.json`.
The session reapplies and verifies it on startup. This is manual selection;
accelerometer-driven automatic rotation is not implemented.

**Masaüstüne geç** records `~/.config/bookos/welcome-complete`, so the welcome
does not appear on every login. The menu shortcut remains available. Closing
the window without finishing leaves first-run enabled.

## Startup order

1. Existing Android bridge mounts the Debian rootfs and starts SSH.
2. The guarded GUI launcher starts the touch bridge and Xorg.
3. The guarded panel helper makes the direct backlight handoff at 256/2047.
4. The session restores the saved orientation and shows the BookOS splash.
5. Plasma starts. Its built-in KSplash is disabled to avoid covering BookOS.
6. The splash closes after desktop software readiness; the first-run welcome
   opens if onboarding has not been completed.

The splash starts after Xorg becomes available. It does **not** replace the
initial Redmi bootloader logo or show during kernel/decryption startup. It
contains no fabricated percentage. After 45 seconds without desktop readiness
it shows a failure message and a dismiss button. SSH is independent.

The readiness marker checks for Plasma and a registered X11 window manager.
It is a software check, not proof of touch accuracy or physical panel output.

## Installation and rollback

Dependencies are in `config/desktop-packages.list`: PyQt6, xinput, xrandr,
xprop plus the existing Plasma stack. Generate the deterministic overlay with
`./scripts/build.sh ui out/bookos-yunluo-ui.tar.gz`: it builds only missing
artefacts (PQ tool, touch bridge, KWin shim, audio bridge, VHCI module; set
`BOOKOS_REBUILD=1` to rebuild all) and then runs `scripts/package-yunluo-ui.py`.
The audio bridge needs Android NDK r26d (Linux, or the Windows NDK through WSL)
and the device's tinyalsa, configured in `config/device.local.conf` (see
`scripts/build-yunluo-audio-bridge.sh`). The PQ tool, KWin shim and audio bridge
rebuild byte-identical to the RC33 artefacts; the touch bridge is deterministic.
Verify the adjacent SHA-256 file after transferring it (compare with the value
printed on the PC, not with a file next to the bundle). Then, as root **inside
the Debian chroot**, unpack into a root-only staging directory and run the
installer from there:
`install -d -m 0700 /root/bookos-stage && tar -C /root/bookos-stage -xzf <bundle>`
then `/root/bookos-stage/yunluo-ui/install-ui.sh /root/bookos-stage/yunluo-ui`.
The installer refuses a staging path or bundle entries that are not root-owned,
or that are group- or other-writable. The installer also verifies the bundle's file manifest.
It checks the serial carried in the bundle's `device-serial` file (from
`config/device.local.conf`), product yunluo,
unlocked state, slot A, and BookOS runtime before making changes.

### Device serial (runtime dependency)

The unit serial is never stored in Git. Before packaging, copy
`config/device.local.conf.example` to the gitignored `config/device.local.conf`
(or export `BOOKOS_DEVICE_SERIAL`); the packager refuses to build without it.
`install-ui.sh` verifies the bundled value against `ro.serialno` and writes it to
`/data/local/tmp/bookos-device-serial` before replacing any script. From then on
the GUI, backlight, power, audio, network, Plymouth, seat-broker and Wayland-input
gates read that file and refuse to run if it is missing or malformed.

- Deploy new scripts only through `install-ui.sh`. It installs
  `bookos-network.sh` and `/usr/local/sbin/bookos-touch-bridge` only when they
  are absent, and reports when the deployed network script differs from the
  bundle; such an update must be done deliberately and tested with a reboot.
  Never copy a single new gated script (for example `bookos-backlight.sh`) onto
  a device that has no serial file: it stops fail-closed, and a stopped
  backlight helper leaves the panel dark.
- Before rebooting, confirm over SSH (port 2222, which has no serial gate) that
  `/data/local/tmp/bookos-device-serial` equals `getprop ro.serialno`.
- UI bundles in `out/` contain `device-serial`; keep them local and never attach
  them to public releases.

Existing launchers, UI code, and user splash settings are saved below
`/var/backups/bookos-ui/<timestamp>/`. Restore those files to roll back the UI.
No boot partition needs to be flashed. Installer changes are limited to the
Debian rootfs and its existing Android-side runtime helper directory.

## Validation and limits

Evidence and command logs: ignored `work/ui-rc1/`.

- Real device rotation: both resolutions and all nine touch matrix entries
  verified; confirmed preference reapplies on session startup.
- Independent 25-second rollback verified after the command process exits.
- Qt button tests: rotation, confirmation, persistence, cancellation, and
  splash readiness transition passed. These are not physical finger tests.
- Welcome and splash captured from the actual X11 display and visually reviewed.
- GUI-session restart tested without a device reboot; first-run welcome
  opened automatically and the panel handoff helper ran.
- Initial testing exposed KDE's overlapping splash; configuration now disables
  it, and the BookOS splash bypasses early window-manager focus prevention.

Physical rotation/touch usability and a full power-on sequence still require
the first user acceptance test. The user confirmed desktop visibility before
these UI changes. Cold boot of this UI release has not been claimed tested.

The live rootfs is mutable. The older complete rootfs image hash does **not**
cover this installed UI or recently added packages. The UI source bundle and
installed file manifest are hashed separately; they are not a new complete
bootable rootfs release image.

## Plasma Wayland software-compositor path — 2026-09-20

The visible top-to-bottom repaint problem was isolated to Xorg's software
90-degree RandR transform. At native portrait orientation, 30 full-screen
repaints completed at 44.47/s. In 2000x1200 landscape, the same Xorg test fell
to 2.02/s while Xorg saturated one CPU. The Mediatek OVL driver exposes only
0/180-degree rotation and reflection, so a 90-degree hardware-plane solution
is unavailable on this kernel.

KWin 6.3's DRM QPainter backend now provides the standard Plasma Wayland
session. Android is PID 1, so KWin otherwise selects NoopSession and refuses
to open card0. `bookos-seat-broker.py` supplies the small login1 subset KWin
uses and passes only `/dev/dri/card0` and allowlisted input descriptors. It is
guarded by serial, product, slot A, orange verified-boot state and the BookOS
runtime marker. It does not implement suspend, user management or VT changes.

Android also does not run Debian udev. `bookos-prepare-wayland-input.py`
therefore publishes one ephemeral `/run/udev` record for the verified Novatek
event4 touchscreen. The X11 compatibility bridge is excluded to prevent
duplicate input. KWin readback confirms event4 is enabled as a touchscreen.
The Novatek controller reports both native axes from the opposite physical
corner. A libinput calibration property made the live device stop delivering
usable touches and was removed. The same narrowly scoped KWin interposer now
mirrors only event4's transformed X/Y values before KWin applies its output
mapping. The raw device and its identity calibration stay unchanged. The
built-in KWin touch-points effect is enabled so taps have visible feedback.

The live Plasma Wayland session passed these software checks:

- KWin acquired card0 and event4 through the broker.
- DSI-1 runs at 1200x2000@90 with logical geometry 1600x960 at scale 1.25 (1.5 is planned, see docs/mobile-ux-plan.md A6),
  rotation right.
- A six-second 2000x1200 full-surface raster workload processed 191.24 paint
  events/s; this is an application paint throughput check, not panel FPS.
- Idle total CPU was 0.7–1.1 percent during five-second samples.
- The Bosch bma4xy accelerometer publishes at 5 Hz; the Wayland orientation
  helper keeps landscape as the startup default and restores the vendor
  backlight after every KScreen modeset.
- The guarded startup retains Plasma X11 as an automatic fallback if the
  broker, DRM acquisition, rotation, or desktop-readiness checks fail.

Physical testing exposed two KWin/DRM constraints. Yunluo's MTK primary plane
does not provide 90-degree rotation, so direct scanout is disabled. KWin 6.3's
DRM QPainter layer then creates a QImage render target without carrying the
output transform into `ItemRendererQPainter`; it stretches the 1600x960
workspace into the native 1200x2000 buffer. The narrowly scoped AArch64
`libbookos-kwin-transform.so` interposer corrects only that main-scene
1200x2000 QPainter call. Portrait, inverted portrait, right landscape and left
landscape transforms are performed in software. OpenGL was rejected because
this DRM device exposes no render node and its atomic test buffer failed.

The Bosch stream's face-up Z sign is already correct. Its two display-plane
axes are mounted opposite Android display coordinates, so both X and Y are
inverted once before orientation classification while Z remains unchanged.
Published sensor state contains both corrected `acceleration` and
`raw_acceleration` for diagnosis.

KWin retains its native 1200x2000 QPainter swapchain across transform-only
modesets. Reusing the old partial-damage journal after a rotation can mix old
and new orientation frames or leave a noisy edge. `force-full-repaint.py` maps
and removes a short-lived output-sized surface after each accepted KScreen
transaction. Its unmap invalidates the complete logical output, repainting
both swapchain buffers before normal partial damage resumes.

That damage issue was separate from the later physical colour failure. A
native portrait test chart showed red and green primaries nearly black, blue
present, and white/gray shifted toward cyan/green, so neither the QPainter
rotation transform nor stale landscape damage could be the cause. Android's
composer normally initializes the MediaTek COLOR, CCORR, GAMMA, DITHER, AAL,
C3D and TDSHP blocks; direct DRM starts after the Android PQ service has been
stopped. `bookos-mtk-pq-bypass` uses the vendor's public
`DRM_IOCTL_MTK_PQ_PERSIST_PROPERTY` interface to place exactly those seven
blocks in their neutral relay state. It changes runtime display registers
only. The launcher applies it after the Wayland socket appears and the
orientation helper reapplies it after every successful modeset. The user
physically confirmed the full colour chart is now correct.

Maliit keeps the stock Turkish and English layouts. BookOS reserves the
suggestion-strip height and adds one themed `input-keyboard-virtual-hide`
button that calls Maliit's existing `Keyboard.hide()` path. Because the
control lives in the shared keyboard shell, it also works in numeric, symbol,
emoji and application-specific layouts without modifying their key maps.

The production launcher now selects `plasma-wayland-qpainter`; LXQt is no
longer in the rootfs package list. The already installed live LXQt packages
are inert and may be removed later. Physical touch alignment, real sensor
rotation, long-press power UI and a complete cold boot still need observation
on the tablet before this path is called fully validated.

The launcher makes at most two guarded Wayland attempts. A cold start once
hit a transient Plasma/D-Bus failure and the immediate retry succeeded, so a
single bounded retry now runs only after the first attempt has restored the
known X11 fallback. If the retry also fails, Plasma X11 remains available and
is recorded accurately as `plasma-x11-fallback`; there is no retry loop.
Obsolete BookOS LXQt launchers and per-user LXQt configuration are no longer
shipped or installed.

## Implementation sources

- Xorg `xinput` [`transform.c`](https://cgit.freedesktop.org/xorg/app/xinput/tree/src/transform.c)
  maps the touchscreen using the RandR output's rotation and geometry. The
  helper verifies the resulting matrix, rather than relying on command success.
- KDE Plasma 6.3 [`setupKSplash`](https://github.com/KDE/plasma-workspace/blob/Plasma/6.3/startkde/startplasma.cpp)
  starts KSplashQML only for that engine value. `Engine=none` disables the
  competing splash while retaining unrelated user configuration.

No commit or push is performed by the installer or UI tools.
