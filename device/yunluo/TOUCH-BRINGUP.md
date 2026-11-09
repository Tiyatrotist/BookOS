# Touch and pointer inspection — 2026-09-02

The user reported inaccurate touch locations and requested a visible pointer.
The live Novatek source is `/dev/input/event4`; the bridge emits ABS_X/Y and
BTN_TOUCH at `/dev/input/bookos-touch`. Xorg evdev exposes absolute pointer
motion and button 1. No calibration matrix or raw axis bounds were guessed or
changed during this inspection.

A read-only capture obtained three physical gestures. The first raw position
(465,1343) mapped to desktop (657,465) in landscape-left; later (539,882)
mapped to (1118,539). These agree with the active left-rotation matrix. The
capture contains no known physical target locations, so it cannot establish
absolute finger-to-screen accuracy. Earlier injected UI tests similarly do
not prove physical calibration. Some per-frame pointer snapshots lag queued
events; this capture is not a latency benchmark.

`xorg/20-bookos-cursor.conf` explicitly enables the modesetting driver's
standard software cursor (`SWcursor=true`), avoiding reliance on the vendor
DRM cursor plane. Xorg's new log confirms the option was loaded. The ordinary
root cursor is left_ptr; no custom screen, pointer overlay, or permanent
high-frequency tracking service was introduced. Physical visibility and
finger alignment still require the user's observation after this change.

The GUI session was restarted once, after checking that only Plasma's desktop
and panel windows were open. The tablet was not rebooted; the boot ID remained
`<boot-id>`, on slot A. Sensor rotation, the matching
input matrix and backlight restoration remain enabled. No partition writes,
boot artefact edits, kernel changes or B slot operations were performed.

Two nonfunctional taskbar launchers were also identified independently of
coordinate mapping: `systemsettings.desktop` and `org.kde.discover.desktop`
are absent from this rootfs. Only these missing launchers were removed using
Plasma's scripting API; the existing file-manager launcher was retained.
No application was uninstalled. Config backup:
`/var/backups/bookos-ui/invalid-launchers-20260902T125004`.

The cursor config SHA-256 is
`13001c46bab137c0607480b4efcfd2ad8903cc384e8d70444d16fd42b34eb01a`;
prior-presence metadata is backed up under
`/var/backups/bookos-ui/cursor-20260902T124710`.
Evidence and the device command transcript are in ignored `work/touch-fix/`
and `work/ui-landscape/device-commands.log`.

References:
- https://manpages.debian.org/trixie/xserver-xorg-core/modesetting.4.en.html
- https://www.x.org/releases/individual/driver/xf86-input-evdev-2.11.0.tar.xz
- https://develop.kde.org/docs/plasma/scripting/api/

## Native lockscreen keyboard repair

The user's later report confirms physical touch alignment is still unresolved.
Software-cursor activation must not be described as a calibration fix.

The live screen was KDE's `kscreenlocker_greet` (libkscreenlocker6 6.3.5-1),
not SDDM. Its QML virtual keyboard and shared library were installed, but
`qt6-virtualkeyboard-plugin` was missing, leaving no
`platforminputcontexts/libqtvirtualkeyboardplugin.so`. KDE 6.3.5's greeter
explicitly selects `QT_IM_MODULE=qtvirtualkeyboard` on X11.

Installed only `qt6-virtualkeyboard-plugin:arm64` version 6.8.2+dfsg-3 (8204
bytes). SHA-256:
`586622c5f6f4c2685b3db13097e5ac6b4d2c553165e16d9fe3f7b88afad86ddd`.
The existing Debian InRelease signature was verified using sqv and the Debian
archive keyring; the signed raw Packages checksum, package checksum and the
copy on the device matched. dpkg's dry run and actual installation succeeded.
The plugin and QML module are now explicit entries in desktop-packages.list.

An offscreen Qt test confirmed the plugin loaded but reported input-method
visibility false; it is not a passing keyboard visibility test. Verification
instead used the real native greeter: one SIGTERM caused its documented
exit(1)/fail-closed restart. The controller, Xorg and desktop were not stopped;
ScreenSaver.GetActive remained true, and the new greeter's maps confirmed the
plugin loaded. Old/new greeter PIDs: 13151 -> 15663. Clicking the visible
"Virtual Keyboard" control opened the native keyboard, captured in
`work/input-login-fix/keyboard-open.png`. No password or authentication input
was entered or recorded, and no unlock operation was invoked.

A temporary seven-target physical calibration tool is prepared under ignored
`work/input-login-fix/calibrate.py`. It refuses to run while the screen is
locked, does not change calibration, records only the dedicated measurement
screen's touch positions, and temporarily pauses/resumes automatic rotation.
It includes five fitting targets and two holdout targets. It has not yet run;
normal user login is required first. No assertion of calibrated physical touch
accuracy is made.

References (installed-version sources):
- https://github.com/KDE/kscreenlocker/blob/v6.3.5/greeter/main.cpp
- https://github.com/KDE/kscreenlocker/blob/v6.3.5/ksldapp.cpp
- https://doc.qt.io/qt-6/qtvirtualkeyboard-deployment-guide.html

A follow-up uses the existing native cursor as a target so physical measurement
can happen without unlocking or placing a test window above the lockscreen.
`work/input-login-fix/calibrate-pointer.py` temporarily grabs only the Novatek
event device, preventing calibration taps from activating authentication
controls, and pauses rotation. Seven pointer positions provide five fit and
two holdout samples. Cleanup releases the touch grab and resumes rotation on
completion, interruption, or a 180-second timeout. The first run timed out
with zero accepted targets; no calibration was calculated or applied. The
raw touch bounds remain 0..1199 and 0..1999. Physical interaction with the
measurement targets is still required; normal input was restored on exit.

## Opposite-point correction (physical confirmation pending)

The user subsequently clarified that no measurement target was visible and
touch activated the exact opposite point on the screen. The zero-sample
calibration is therefore not evidence for or against a particular transform.
Live inspection showed RandR `right`, 2000x1200, the matching rotation matrix,
and evdev axis inversion `0, 0`, with no axis swap or calibration range.

Applied evdev inversion `1, 1` to the existing touchscreen without restarting
X, changing the display mode, or unlocking the session. The evdev 2.11.0
`EvdevApplyCalibration` source implements each inversion as
`maximum - value + minimum`. Inverting both native axes corrects the reported
opposite-point mapping before the separate orientation matrix; sensor-based
rotation continues to manage that matrix. This is based on the user's spatial
observation, not a fitted seven-point calibration or proof of panel mounting.

Readback verified both inversion flags and an unchanged rotation matrix.
`90-bookos-touch.conf` now persists the two options, SHA-256
`679c44e11169c56d13e91af86acc8d2260d0ef9b47ef1950ae89120ce388b3b7`.
The previous config and before/after properties are backed up on-device under
`/var/backups/bookos-ui/touch-axis-20260902T160150`. To revert, restore that
config and set this device's `Evdev Axis Inversion` property back to `0, 0`.
Physical alignment remains pending user confirmation. No reboot, partition
write, kernel change, or slot change was performed.

## Native lockscreen password verification repair

The user reported the documented development password was rejected. A
root-only, in-memory comparison confirmed that the documented password
matches the existing record; the account is neither locked nor expired.
No password hashes were printed and no password was changed. KDE's packaged
PAM policy is `/usr/lib/pam.d/kde` (absence under `/etc/pam.d` is not a fault).

Two metadata errors caused the unprivileged authenticator to fail:
`/usr/sbin/unix_chkpwd` had mode 2755 but owner/group root:root, and
`/etc/shadow` had root:root 0600. The original rootfs build script explicitly
created shadow with 0600, and the imported helper lost its shadow group.
Debian's installed shadowconfig specifies root:shadow 0640 for shadow;
the PAM helper uses setgid shadow (2755). Its bytes matched the installed
libpam-modules-bin 1.7.0-5 package checksum before any permission repair.

`repair-auth.py` now restores only these two files' metadata and is called by
the UI installer. It verifies device/slot/runtime, package version/checksum,
empty shadow-group membership and the known metadata states before acting.
It does not add the desktop user to shadow, modify PAM policy, make shadow
world-readable, alter passwords, or unlock/restart the desktop. Both files'
contents were verified unchanged. Metadata rollback is recorded privately at
`/var/backups/bookos-ui/pam-metadata-20260902T191842`.

The real `kde` PAM stack was tested as UID 1000 using a standalone conversation
probe, without calling pam_open_session or any desktop-unlock method:

- Before: documented password -> pam_authenticate=7 (rejected).
- After: documented password -> pam_authenticate=0, pam_acct_mgmt=0.
- Negative control: deliberately wrong password -> pam_authenticate=7.
- Re-running the repair made no changes. Native ScreenSaver.GetActive remained
  true after all probes; the user must still enter the password normally.

The power listener recorded two long presses, both deferred because the
native session was locked. No reboot, shutdown, slot change or partition
write was performed. The animation therefore has not yet had a physical
reboot test. Probe scripts and transcript are under ignored work directories.

Reference: https://manpages.debian.org/bullseye/libpam-modules-bin/unix_chkpwd.8.en.html

### Real greeter retry remains under diagnosis

The user still reported `failed` after the successful standalone PAM probe.
Do not treat that probe as proof of successful physical login. The running
greeter was UID/GID 1000, with the correct USER/LOGNAME/HOME, NoNewPrivs=0 and
Seccomp=0. The repaired metadata remained intact. Its PID 15663 predated the
repair and retained its PAM worker. KDE 6.3.5 reuses that worker's PAM handle;
a stale interaction is a possibility, not an established second root cause.

Enabled only `kscreenlocker_greet.debug=true` in the previously absent
`/home/bookos/.config/QtProject/qtlogging.ini` (owned by bookos, mode 0600).
The reviewed v6.3.5 worker logs result codes and conversation state, not the
password response. Remove this exact temporary diagnostic file when the
real interaction is diagnosed. No keyboard/raw touch/password-field capture
is active.

One documented fail-closed SIGTERM refreshed only the greeter, 15663 -> 6616.
ScreenSaver.GetActive remained true and the virtual-keyboard plugin loaded.
The native keyboard was opened, without entering or submitting credentials.
New diagnostics show the `kde` worker waiting for a password response.
Unsupported optional smartcard/fingerprint workers report module-unknown;
the interactive password worker remains available. A user-submitted result
after the refresh is still needed. No reboot or desktop-controller restart
was performed.

Reviewed source: https://github.com/KDE/kscreenlocker/blob/v6.3.5/greeter/pamauthenticator.cpp

### Native authenticator isolation and subsequent restart

The refreshed live greeter subsequently received three password submissions
and returned PAM_AUTH_ERR (7) for each. It was not merely waiting for a submit
button. Their contents were not read or logged. A standalone probe reproducing
the greeter's UID, blocked-signal/thread context and PR_SET_DUMPABLE=0 still
authenticated the documented password successfully.

To go beyond that probe, `work/input-login-fix/test-native-auth.py` ran the
**installed KDE greeter executable** in `--testing` mode, with Qt's offscreen
platform, an isolated session bus, no DISPLAY/Wayland connection and no ksld
file descriptor. A disposable copy of the shell package supplied a known
development-password response via the ordinary authenticator conversation.
It reported `BOOKOS_NATIVE_AUTH_SUCCESS`, PAM result 0 and process exit 0.
The temporary package was deleted. No installed theme or real lock controller
was changed. This isolates the native PAM/Qt authenticator from touchscreen
and on-screen keyboard entry; it does not prove physical entry is correct.

During investigation the device restarted independently of agent commands.
The boot ID changed to `<boot-id>`; serial, product,
unlocked state and slot A were reverified. ADB remained available and the SSH
forward was restored. Native ScreenSaver.GetActive now reports false, and a
capture shows the Plasma desktop and panel. This is startup autologin, not
evidence of a successful password-based unlock. No agent reboot, slot change
or partition write occurred in this investigation.

The boot reveal ran and ended after 12.10 seconds with 85 painted frames,
before the desktop-ready marker appeared. Physical visibility was not observed.
The power helper, listener source, reveal source and touch config still match
canonical hashes, but no live power-button listener was found after this boot;
do not claim the hardware power menu has passed its restart test. Remaining
work includes physical keyboard/touch mapping and service startup robustness.
