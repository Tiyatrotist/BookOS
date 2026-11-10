# Yunluo display handoff

On 2026-09-02 the user reported a physically black screen while Xorg, KWin,
and Plasma were running. A captured X11 image showed a rendered desktop.
That image proves software rendering only, not physical scanout or visibility.

The LED sysfs requested brightness was 0. Setting it to 256 changed that
readback, but `mt_brightness_hw_changed` remained 0 and the user still saw a
black screen. The connector reported connected/enabled/DPMS On.

The source explains why stopping Android's `pq-2-2` service matters:

- `drivers/leds/leds-mtk.c`, `mtk_set_brightness`: once `aal_enable` is set,
  brightness changes notify AAL instead of directly programming the display.
- `mtk_disp_aal.c`, `led_brightness_changed_event_to_aal`: sets `aal_enable`.
  `disp_aal_notify_backlight_changed` may retain initialized AAL state even
  after its userspace consumer has been stopped. The exact runtime branch
  was not traced; the failed sysfs-only test is direct evidence of the gap.
- `mtk_debug.c`, `backlight:` command: calls `mtkfb_set_backlight_level`,
  then `mtk_drm_setbacklight`, using the existing display command queue.
- `panel-l83-36-02-0a-cphy-vdo.c`, `lcm_setbacklight_cmdq`: on a zero-to-nonzero
  transition disables black insertion and calls `ktz8866_brightness_set`.

The bounded `backlight:256` test reached the real callback: dmesg recorded
`ktz8866_brightness_set level = 256, tmp_bl = 1337`, followed by enable at
level 256. The user subsequently confirmed “Masa üstü göründü”. This confirms
physical desktop visibility for that test. A successful command or sysfs
readback alone must never be labelled visual success.

`bookos-backlight.sh` is now called after Xorg starts, before the BookOS splash
and Plasma session. It is scoped to
unlocked yunluo slot A with the BookOS runtime kernel. It uses the supported
driver command, not raw register access. No partition changes are needed.

Evidence is retained under ignored `work/userspace-rc3/`: X11 capture,
display-wake logs, and kernel logs. The earlier `bookos-gui.ready` marker
records process readiness; it does not establish physical usability.

## Modeset backlight restoration (2026-09-02)

A later reboot exposed two additional issues. A persisted `/tmp/.X0-lock`
contained PID 5035, reused by a kernel worker on the next boot. Xorg exited
with "Server is already active" although no Xorg process existed. The GUI
launcher now removes only its display-0 lock/socket after confirming the
previous Xorg has exited; a still-running Xorg stops startup instead.

The user then reported that light recovery briefly showed the image before
it disappeared again. In boot `<boot-id>`, the
backlight reached 256 at 165.000 seconds but Xorg's subsequent modeset invoked
`lcm_unprepare` and turned it off at 165.341 seconds. A manual restore at
260.053 seconds was followed by further modesets at 283 and 286 seconds,
matching sensor rotation records. X DPMS still reported Monitor On.
The panel driver's `lcm_unprepare` explicitly calls
`ktz8866_brightness_set(0)`, independently of the LED class brightness value.

`orientation.py` now calls the guarded helper after verifying both rotation
and the touch matrix. Its `restore` operation reads the retained brightness
and reapplies it, preserving zero as intentionally off. It does not poll or
disable screen locking/power management. The GUI launcher also restores once
after Plasma readiness to cover startup modesets. No new sudo policy is
installed: the existing development user already has passwordless sudo.

The deployed files were hash-verified and backed up under
`/var/backups/bookos-ui/panel-restore-20260902T123037`. The running sensor
process was reloaded without rebooting the device or the desktop. Controlled
portrait and landscape transitions both passed orientation/touch readback;
the hardware callback restored 256 at 414.945 and 423.196 seconds after the
respective modesets. These are driver-level results, not proof of persistent
physical visibility. Await physical tilt/visibility confirmation from the user.
Evidence and deployed hashes: ignored `work/ui-landscape/panel-fix-*`.
No kernel changes, partition writes, slot changes, or reboot in this fix.

After deployment and the transition checks, the user confirmed the visible
image is now "sabit" (stable). This confirms current physical visibility;
it does not establish a long-duration soak test or all physical orientations.

## DPMS wake repair and boot-path inspection

A later black-screen report occurred with the same boot ID and slot A;
BookOS runtime/GUI readiness matched that boot. Xorg and the DSI connector
reported DPMS Off, while LED requested brightness was still 256. Android's
zygote, SurfaceFlinger and bootanim were stopped. This was not evidence of a
fallback to stock B or an Android desktop taking over the live session.

A normal DPMS wake followed by the guarded backlight restore recovered the
hardware backlight path. `ui/display_power.py` now observes X DPMS state every
0.5 seconds through libXext, and restores retained brightness only on a wake
transition (also once at initial awake startup). It never forces DPMS on,
changes the idle timeout, disables locking, or enters authentication input.
A per-session flock prevents duplicate observers. The Plasma launcher starts
and cleans up this observer; the installer includes it.

Controlled off/on verification in the current session:
- 5978.093 s: physical backlight set to zero during DPMS off.
- 5983.829 s: panel prepare on explicit wake.
- 5984.457 s: observer restored physical backlight to 256.
- Observer log: awake=True -> False -> restore exit=0 -> True.
No reboot, partition write or slot change was performed. This demonstrates
the driver wake path; physical visibility still needs the user's confirmation.

Installed hashes:
- display_power.py: `3f404aa44772093624a17adb95d60171cf8e34cc991cb16072952485bcb483b1`
- bookos-plasma-session: `bed4a8c9987642e3b52b4dc47a4c1e3300a726ef30418f69594e24f6e7e0447c`
Backup: `/var/backups/bookos-ui/display-power-20260902T140350`.
Evidence: ignored `work/display-boot-fix/` and the shared device command log.

The current boot path remains hybrid. Kernel `kernel/bookos_runtime.c` waits
30 seconds before invoking `/data/local/tmp/bookos-start.sh`; Android provides
mounted/unlocked data and hardware services first. The launcher starts Debian
and then hands the display to Plasma. Consequently early Android visuals can
appear. This inspection did not replace that boot chain, change its delay,
flash a new image, or establish whether the user's reported Android visual
was a boot logo, animation, lockscreen or launcher. A native/direct boot change
requires separate image validation and cannot be claimed solved by the DPMS
repair. The next touch calibration is deferred until the screen is usable and
the user has authenticated normally.

## Wayland: screen stayed black after the display was turned off (2026-11-10)

Symptom: "the tablet does not turn on, no picture". BookOS was in fact running
(Plasma Wayland up, SSH up), but the connector was DPMS Off / disabled.
PowerDevil (installed since RC33) turns the display off after idle. This panel
keeps its hardware light at zero after a DPMS wake, and in the Wayland session
nothing restored it: `ui/display_power.py` does that only for X11.

- Recovered live with `kscreen-doctor --dpms on`, then `bookos-panel-restore`.
- Applied on the device: PowerDevil idle dim, display-off and auto-suspend
  disabled for `bookos` in all three profiles (`~/.config/powerdevilrc`).
- Fix in the repo: `dpms_wayland.py` watches
  `/sys/class/drm/card0-DSI-1/dpms` and calls the pinned panel-restore wrapper
  on every Off→On transition. `bookos-plasma-wayland-session.sh` starts it, and
  `install-ui.sh` installs it.
- Status: unit-tested (`tests/test_dpms_wayland.py`). Not yet run on the
  device (it was disconnected before the live test).
