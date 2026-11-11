# Slot A boots are never committed (userdata checkpoint)

Status: **verified on the device; fix in the repo (not yet deployed).** 2026-11-09.

## Verification on the tablet (2026-11-09, two BookOS boots, back to slot B each time)

| Run | During the BookOS session (slot A) | After rebooting to B |
|---|---|---|
| 1, no commit | `/data` mount option `checkpoint=disable:2812670`; `vold.checkpoint_committed` empty; probe file present | Probe file **and** the log lines are **gone**: rollback confirmed |
| 2, `vdc checkpoint commitChanges` 32 s after the GUI was ready | commit `rc=0`; `committed=1`; `checkpoint=disable` gone from the mount | Probe file and log lines **kept**; bootloader shows **`slot-successful:a=yes`** |

The diagnostic start-script variants were installed and removed from slot B
(the script is shell-owned). The original script was put back and verified by
SHA-256. Slot A is now marked successful (the same state as before today's
`--set-active=a`).

Fix in the repo:
- `bookos-gui.sh` commits once the desktop is up and the panel is restored, just before it writes `bookos-gui.ready`. The ready file records `boot_committed=committed|failed|not-needed`, so `status=ready` implies the commit already ran.
- When no GUI starts, `bookos-start.sh` commits once userspace and SSH are up, after launching the background helpers. This path has not been run on the device yet.
- Both calls use `timeout 60`, and log vdc's output on failure.
- `install-ui.sh` refuses to run while the boot is uncommitted.
- The Plasma X11 fallback also commits: a working desktop plus SSH counts as a healthy boot.

Deployment note: the fixed scripts must be installed from slot B, or from a
committed BookOS boot. Otherwise the install itself is rolled back.

**Deployed 2026-11-10 (interim):**
- The tablet's existing `bookos-gui.sh` received only the commit block,
  installed from slot B. The repo version cannot be copied on its own: it
  needs the serial file that only `install-ui.sh` installs.
- Backup on the device: `/data/local/tmp/bookos-gui.sh.pre-commit-fix`
  (sha256 `917fa9be…`).
- First BookOS boot with it, 2026-11-10 16:44: `boot_committed=committed`,
  log line "BookOS boot committed … slot _a marked successful". Both survived
  the reboot to slot B, which confirms the commit.

## Symptom

- After a BookOS boot (slot A), the bootloader reports `slot-successful:a=no`,
  and `slot-retry-count:a` goes down by one per boot.
- A change made under `/data` during the BookOS session was gone after the next
  boot. During the phase-1 rehearsal, a restored `bookos-start.sh` reverted, and
  a deleted backup reappeared (`docs/security-hardening-plan.md` §1b).
- The tablet had been found on slot B. That fits slot A running out of retries.

## Cause

On the device (read-only, from slot B):
- `/vendor/etc/fstab.mt6789` mounts `/data` as **f2fs with `checkpoint=fs`**.
  The device is Virtual A/B (`ro.virtual_ab.enabled=true`).
- Android's init runs `vdc checkpoint markBootAttempt` after `/metadata`, and
  `vdc checkpoint prepareCheckpoint` before `/data` is used.

In AOSP (`android14-release`):
- `system/vold/Checkpoint.cpp` `cp_needsCheckpoint()` returns true when the
  current slot is **not marked successful** (`IsSlotMarkedSuccessful`). Every
  `fastboot --set-active` leaves the target slot unmarked.
- While checkpointing, f2fs runs with checkpoints disabled. Writes become
  permanent only when `cp_commitChanges()` runs. That function:
  - calls `MarkBootSuccessful()` on the boot HAL,
  - remounts `/data` with `checkpoint=enable`,
  - deletes `/metadata/vold/checkpoint`,
  - sets `vold.checkpoint_committed=1`.

  Without the commit, the next boot discards the session's writes.
  `cp_markBootAttempt()` counts boots down until a rollback.
- `bootable/recovery/update_verifier/update_verifier.cpp`: with checkpoint
  support it does **not** mark the slot itself ("Deferred marking slot as booted
  successfully"); it leaves that to vold's commit.
- In a normal Android boot, the framework commits after boot completes. The
  exact caller in `StorageManagerService` / system_server was not verified.

BookOS stops zygote and SurfaceFlinger about 20 s into the boot
(`bookos-gui.sh`), before Android completes booting. Nothing ever calls the
commit, so:

1. **Every `/data` write made during a BookOS session is temporary**, including
   writes inside the Debian rootfs image (an ext4 file on `/data`), package
   installs and settings.
2. **Slot A is never marked successful.** Each boot uses up one retry. At zero,
   the bootloader marks A unbootable and boots B.

Earlier sessions did keep changes (`successful:a=yes` was seen before
today's `--set-active=a`), so some boot must have committed. A plausible
reason is that Android reached boot-completed before the GUI took over.
This is not verified.

## Options

| Option | How | Pro | Con |
|---|---|---|---|
| **A. Commit after a healthy BookOS boot (recommended)** | As root (Android side), run `/system/bin/vdc checkpoint commitChanges` once the boot has proven itself: `bookos-gui.ready` says `status=ready`, or, with the GUI disabled, the userspace ready file plus SSH. Log the result to `bookos-runtime.log` and the ready file. | Standard A/B semantics: mark a slot good once it booted properly. Persistence and the retry counter both fixed. One line, no kernel change. | A broken BookOS **userspace** that still reaches "ready" is committed. Acceptable: Android on slot A still works, and the GUI failure path already restores Android. |
| B. Let Android finish booting before the GUI takes over | `bookos-gui.sh` waits for `sys.boot_completed=1` (and `vold.checkpoint_committed=1`) before stopping zygote. | No new privileged call; Android commits itself. | Slower GUI start (Android lock screen shows first). Relies on an unverified framework trigger. Needs the device unlocked once per boot. |
| C. Disable checkpointing | Change the fstab or properties. | — | Vendor partition change; removes a safety net. **Rejected.** |
| D. Move the rootfs image off `/data` | Dedicated partition. | Survives `/data` issues. | Does not fix the retry counter or other `/data` writes; big change. Later (phase 4/5). |

**Kernel experiments are unaffected by A.** Flashing a new `boot_a` and running
`fastboot --set-active=a` resets the flag again, so a kernel that never reaches
"ready" still falls back to B after its retries. That is the anchor we rely on.

## Proposed change (option A), not yet applied

In `device/yunluo/bookos-gui.sh`, after `bookos-gui.ready` is written, and
equivalently in `bookos-start.sh` when the GUI is disabled:

```sh
# Commit this boot: makes the session's /data writes permanent and marks
# slot A successful (vold cp_commitChanges). Only after a healthy boot.
if [ "$(getprop vold.checkpoint_committed)" != 1 ]; then
    if /system/bin/vdc checkpoint commitChanges; then
        echo "boot committed (slot $(getprop ro.boot.slot_suffix))"
    else
        echo "boot commit FAILED; /data writes of this session will be rolled back"
    fi
fi
```

Also: record `committed=$(getprop vold.checkpoint_committed)` in the ready
files, and add a check that refuses `install-ui.sh` while uncommitted, so an
install that would silently vanish is never started.

## Device verification (needs one BookOS boot; ask first)

This is non-destructive and uses the break-glass technique that was already
rehearsed (an adb-replaced start script with logging only):

1. On B, put the original `bookos-start.sh` back, with a diagnostic block after
   the mounts. It logs `/data` mount options (expect `checkpoint=disable`),
   `vold.checkpoint_committed`, and whether `/system/bin/vdc` is executable for
   root, and touches `/data/local/tmp/bookos-cp-probe`.
2. `--set-active=a`, reboot, wait for ready, read the log.
3. Back to B. The probe file should be **gone**, which confirms the rollback.
4. Then, with approval, the same with `vdc checkpoint commitChanges` after
   ready. Expect `checkpoint=enable` and `committed=1` in the log,
   `slot-successful:a=yes` in fastboot, and a probe file that **survives** the
   reboot to B.
5. Put the original start script back (from B) and verify its checksum.

## Xiaomi BootMonitor (found 2026-11-11)

HyperOS runs `mqsasd` (`/system_ext/etc/init/init.miui.ext.rc`), whose
BootMonitor waits for `sys.boot_completed`. Only system_server sets it, and
BookOS stops zygote, so it never came. BootMonitor then:

- reboots the device about 1200 s after boot (`BootMonitor: Wait boot completed
  timeout, so reboot system!`), which gave the ~20 min reboot loop;
- counts unfinished boots in `/mnt/rescue/boot_flag`, and after 5 it reboots into
  recovery with `BootFailure --reason=BootMonitor` (`bm_rcy_5_*` in
  `/mnt/rescue/mqsas/UnhealthyBootLog`). Recovery waits 120 s for a key and boots
  again. An older RescueParty entry asked recovery for `--prompt_and_wipe_data`,
  so these prompts must not be answered on the device.

`bookos-gui.sh` now sets `sys.boot_completed=1` once the desktop is ready, after
the checkpoint commit. BootMonitor logs `Boot successfully, so BootMonitor
exiting.`, removes `boot_flag` and sets `sys.boot_monitor_completed=1`. If the
desktop never comes up, the watchdog stays in place as the fallback.
