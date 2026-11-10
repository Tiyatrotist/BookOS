# yunluo security hardening plan

Status: **plan only, nothing deployed.** Revision 2, 2026-11-09. Revision 1
was red-teamed from three angles (lock-out, residual root paths, command
correctness); 26 of 33 findings were confirmed and are folded in below.
Every device step needs the owner at the tablet and is done by hand.

## 1. Threat model and what is actually wrong

| # | Attacker | Today |
|---|----------|-------|
| T1 | Anyone on the same network | `ssh -p 2222 bookos@<tablet>` with the image's fixed default password (`bookos-start.sh` forces `PasswordAuthentication=yes`). |
| T2 | Code running as the desktop user (browser exploit, app, plugin) | Already `bookos`. |
| T3 | Physical / USB (adb) | Out of scope: an unlocked bootloader means physical access already wins. |

Once an attacker is `bookos`, there are **four independent ways to root**.
Restricting sudo closes only the first one:

1. **sudo:** the rootfs builder writes `bookos ALL=(ALL:ALL) NOPASSWD: ALL`.
   Then `chroot /proc/1/root /system/bin/sh` gives Android init-namespace root.
2. **uid 1000 is Android's `system` uid, and it owns `/data`.** All of `/data`
   is bind-mounted into the chroot (`bookos-start.sh:58-59`), so `bookos` can:
   - rename `/data/local` (directory owner) and plant its own
     `/data/local/tmp/bookos-start.sh`, which the kernel bridge
     (`bookos_runtime.c`, fixed path, uid 0) runs at the next boot;
   - open the **0666** rootfs image directly and patch any root-run file in it;
   - redirect every root wrapper that resolves a path through `/data`.
3. **All of Android `/dev` is bind-mounted, and SELinux is globally permissive**
   (kernel cmdline). Every Debian process runs as `u:r:kernel:s0`.
   - `bookos` can reach `property_service` (`sys.powerctl`, `ctl.start` and
     `ctl.stop`, `persist.*`) and the binder nodes.
   - `bookos` can write `/data/misc/adb/adb_keys` (system-owned), which gives a
     local `adb shell` as `shell`, which owns `/data/local/tmp`.
4. **Device nodes owned by system** (DRM, ALSA, `ttyGS*`, `hf_manager`, possibly
   MTK `nvram`/`nvdata` block nodes) are `bookos`'s own files.

**Consequence:** today T1 equals full device compromise, including the slot-B
recovery anchor. The cheapest high-value fix is to shut T1 (phase 2). T2 needs
the architectural work in phase 4. Pinned sudo (phase 3) only helps after phase 4.

## 1a. Phase-1 inventory results (2026-11-09, read-only over adb as `shell`)

The tablet was running **stock Android on slot B**: SELinux enforcing, the
framework up, about 2 days of uptime. The last BookOS boot (slot A) was
2026-10-28. No sshd was listening. These facts hold for slot A too, because
`/data` is shared and the `/dev` ownership comes from the same vendor ueventd:

| Fact | Value | Effect |
|---|---|---|
| `/data` | `1000:1000 0771` | Confirms root path 2: the desktop uid owns `/data`. |
| `/data/local`, `/data/local/tmp` | `0:0 0751`, `2000:2000 0771` | Rename of `/data/local` by uid 1000 is possible. |
| `bookos-start.sh` | **`2000:2000 0755`** (shell-owned; the root-owned copies are old backups) | adb `shell` can edit it in place, which makes break-glass simpler (see §2). |
| Rootfs images (`rc13-8g.ext4` and older) | `2000:2000 **0666**` | Any uid can write them. |
| Block devices `sda` `sdb` `sdc` (whole UFS LUNs), `nvram`, `proinfo`, `para`, `otp`, `seccfg`, `frp` | **`brw-rw---- root:1000`** | **The desktop user's own group (gid 1000) can write the raw disks, including slot B, with no sudo at all.** |
| Other `/dev` nodes with uid or gid 1000 | 138, among them `mali0`, `dri/card0`, `uinput`, `rpmb0`, TEE and keymaster nodes, camera, `ttyGS*` | — |
| Network | `wlan0` up with a LAN address | — |

Applied 2026-11-09 (the only device change so far): the six `bookos-rootfs-*`
images were changed from 0666 to **0600** (owner unchanged, `shell`). The image
is mounted by `bookos-start.sh` running as uid 0, which DAC override covers;
this is not yet confirmed by a BookOS boot.
Rollback: `adb shell chmod 666 /data/local/tmp/bookos-rootfs-*`.

Consequence: **phase 4 (desktop uid/gid away from 1000, private `/dev`) is the
decisive fix.** Phase 2 (key-only SSH) stays first because it is cheap and
removes the remote entry. Until phase 4 is done, treat any code running as the
desktop user as able to brick the tablet.

## 1b. Phase-1 rehearsal results (2026-11-09)

| Step | Result |
|---|---|
| On slot B, adb `shell` replaces `bookos-start.sh` with a copy that has `echo BREAKGLASS-TEST` after the `/data` bind mount | OK |
| Bootloader gate | Passed: yunluo, unlocked, not fastbootd, slot-count 2, slot A bootable |
| `fastboot --set-active=a`, reboot | BookOS booted from slot A in about 20 s with no unlock wait. The 0600 rootfs image mounted. The log shows `BREAKGLASS-TEST`, and Plasma Wayland reached ready. **Break-glass works end to end.** |
| `--set-active=b`, reboot | Stock Android on slot B, boot completed. |

**New finding: slot A boots are not marked successful.**
- After the BookOS boot, the bootloader reported `slot-successful:a=no` with `retry:a=5`.
- The original start script was restored *during* the BookOS session, but it **reverted** after the reboot to B. The deleted backup reappeared as well.
- The most likely cause is Android's userdata checkpointing: after a slot switch, `/data` writes are rolled back unless the new slot's boot is marked successful.

Consequences, to confirm from Android root on the next BookOS boot (`vdc checkpoint needsCheckpoint`, `bootctl`):
- **`/data` changes made while BookOS runs may be lost.** That includes the Debian rootfs image itself.
- **Every BookOS boot uses one of slot A's retries.** When they run out, the bootloader marks A unbootable and falls back to B, which may be why the tablet was found on B.
- Changes that must persist should be made from slot B, or only after a decision on marking A successful.

**Verified on the device** (rollback without a commit; persistence and
`slot-successful:a=yes` with `vdc checkpoint commitChanges`). The fix is in
the repo; it is not yet deployed.
Diagnosis and design: [`docs/slot-a-checkpoint.md`](slot-a-checkpoint.md).
Summary: `/data` is f2fs with `checkpoint=fs`. vold commits (and marks the slot
successful) only through `cp_commitChanges`, which nothing calls while BookOS
replaces the framework. Proposal: commit after a healthy BookOS boot.

## 2. Recovery facts (verified from logs, source and the inventory; rehearse in phase 1)

- `/data/local/tmp/bookos-start.sh` is **shell-owned (2000:2000 0755)** on this
  unit, so adb `shell` can edit it in place. If a later install makes it
  root-owned, `shell` can still **replace** it, because the directory is shell-owned:
  `adb push x /data/local/tmp/bookos-start.sh.new`, then
  `adb shell 'chmod 0755 …new && mv -f …new /data/local/tmp/bookos-start.sh'`.
  The bridge runs it at the next boot as uid 0 (retrying up to 60× on a
  non-zero exit). A restore line must sit **after** the mounts (after line 59)
  and **before** `ssh-keygen`/sshd (line 89); otherwise it never runs or never matters.
- adb only accepts a PC whose key is already authorized. While the BookOS GUI
  runs, zygote and SurfaceFlinger are stopped, so the "Allow USB debugging?"
  prompt cannot appear.
- **SSH and adb are not independent.** Every logged SSH session went through
  `adb forward tcp:2222 tcp:2222`. Wi-Fi SSH starts only after sshd
  (`bookos-start.sh:124`).
- `bookos-start.sh` exits 30 if sshd fails, **before** the GUI and network
  start. A bad sshd setting therefore costs SSH, GUI and Wi-Fi together.
- Slot B (stock) is the last resort, but no procedure exists yet (phase 1 writes and rehearses one).

## 3. Rules for every device phase

- Before changing anything, open a **root shell** (`sudo -i`) in a session
  started *after* any group change, ideally under `tmux`. Keep it until the
  post-reboot checks pass, and do every rollback from it.
- Run root scripts only from a **root-only staging directory**:
  1. `sudo install -d -m 0700 /root/bookos-stage`
  2. extract the bundle there, after checking the tarball's SHA-256 against the value printed on the PC
  3. run the scripts by absolute path.

  Never run root scripts from `~bookos` or `/tmp`.
- Each phase ends with its checks. If one fails, roll back, then stop.

## 4. Phases

### Phase 0 — offline, in the repo (no device)

**Status (2026-11-09): implemented and reviewed, not yet on the device.**

| Item | Where |
|---|---|
| Hardening scripts | `device/yunluo/hardening/` |
| UI wrappers | `device/yunluo/libexec/` |
| Pinned sudoers and admin rule, key-only sshd drop-in | `device/yunluo/rootfs-overlay/etc/` |
| Rootfs builder | `scripts/build-rootfs-image.sh` |
| Break-glass generator | `scripts/make-breakglass.sh`, writes to `out/breakglass/` |
| Tests | `tests/test_hardening.py` |

Behaviour fixed during review:
- Rollback always returns to a **write-once** pre-hardening record (`sudo-original`, `ssh-original`).
- `bookos-harden-ssh` refuses while the deployed start script still passes auth flags.
- The admin uid must be in 4000-4999.
- `install-ui.sh` refuses untrusted staging paths, bundle entries, and redirected `/data` paths.
- The power action log moved to `/var/log` in the rootfs.

Still open (phase 4): the Android helpers read the serial file and the GUI
flag through `/data`.

1. `scripts/build-rootfs-image.sh`, replacing the unreviewed `work/userspace-rc2/build-image.sh`.
   - **Refuse to build** without `BOOKOS_USER_PASSWORD_HASH`, which is created
     on the PC with `mkpasswd -m yescrypt` (interactive) and read from
     `config/device.local.conf` with the existing sed reader, never by sourcing
     the file. Optionally also bake `BOOKOS_AUTHORIZED_KEYS` (0700/0600, 1000:1000).
   - Create `/etc/shadow` and `/etc/gshadow` as root:shadow 0640 (or run
     `grpconv`), and set `unix_chkpwd` to root:shadow 2755.
   - Ship no `NOPASSWD: ALL`. Validate with `chroot "$PREP" visudo -c` under
     qemu, not `visudo -cf` alone, which follows the *host's* `@includedir`
     and ignores owner and mode.
2. sshd policy lives in **one place**: `/etc/ssh/sshd_config.d/10-bookos.conf`.
   ```
   PasswordAuthentication no
   KbdInteractiveAuthentication no
   PermitRootLogin no
   AuthenticationMethods publickey
   ```
   - `bookos-start.sh` keeps only `-p 2222 -o PidFile=…` and no other `-o`
     flags, so `install-ui.sh` can never silently re-enable passwords.
   - Make an sshd failure in `bookos-start.sh` log and continue, instead of
     `exit 30` before the GUI.
3. Break-glass variants of `bookos-start.sh` prepared and checksummed in
   advance: restore sudoers, restore sshd drop-in. No hand edits during an
   incident.
4. Hardening scripts: `bookos-harden-ssh`, `bookos-harden-sudo`, `bookos-add-admin`.
   - Installed root:root 0755 under `/usr/local/sbin` by `install-ui.sh`.
   - Each one validates, backs up to `/var/backups/bookos-hardening/<ts>/`
     (root 0700, outside `sudoers.d`), installs atomically, and has `--rollback`.
   - sudoers staging name: `/etc/sudoers.d/.bookos.new`. Files containing `.`
     are ignored by `@includedir`, so the staged file has no effect until it is
     renamed. Then `visudo -c` (whole tree, owner and mode), then `stat`.
5. Tests:
   - A guard test that no build or device file contains `NOPASSWD:[[:space:]]*ALL`, `openssl passwd` or a password `-o` flag on sshd.
   - A test that the bundled `bookos-start.sh` has no `PasswordAuthentication`.
   - Stub-chroot tests for wrapper argument validation.
6. Adversarial review, then a local commit.

### Phase 1 — device: inventory and recovery rehearsal (changes nothing)

1. Read-only inventory (from the existing root path):
   - `tr '\0' ' ' < /proc/$(cat /run/sshd-bookos.pid)/cmdline`
   - `sshd -T -p 2222 -o PermitRootLogin=no -o PasswordAuthentication=yes | grep -Ei '^(passwordauth|kbdinteractive|permitroot|pubkey|usepam)'`
   - `getent group sudo`, `grpck -r`, `id -nG`
   - `sh -c 'ls -ln /mnt/android-data/local/tmp/bookos-*'`
   - `ls -ldn /mnt/android-data /mnt/android-data/local /mnt/android-data/local/tmp`
   - `stat -c '%U:%G %a' /usr/bin/passwd /usr/bin/sudo /usr/sbin/unix_chkpwd /etc/shadow`
   - `cat /proc/sys/kernel/yama/ptrace_scope /proc/sys/fs/protected_symlinks /proc/sys/fs/protected_hardlinks`
   - From Android root, first stage of the phase 4 inventory: `find /dev /sys -xdev \( -uid 1000 -o -gid 1000 \) -ls` and `ls -lLn /dev/block/by-name/`
2. adb hygiene. Boot once with the GUI disabled (Android UI up), then:
   - enable *Disable adb authorization timeout*
   - confirm *Always allow* for this PC
   - back up `%USERPROFILE%\.android\adbkey*` to the password manager.
3. Rehearse break-glass end to end:
   - push a `bookos-start.sh` copy with one `echo BREAKGLASS-TEST` after line 59, using the replace sequence in §2
   - reboot and find the line in `bookos-runtime.log`
   - restore the original the same way.
4. Write down and, if possible, rehearse the slot-B procedure:
   1. `fastboot --set-active=b`
   2. boot stock
   3. authorize adb in the Android UI
   4. replace the start script
   5. `fastboot --set-active=a`

### Phase 2 — close the network door (fixes T1; highest value)

**Status (2026-11-10): done on the tablet**, except the password change, which
is the owner's step.

1. An ed25519 key (`%USERPROFILE%\.ssh\bookos_yunluo`, no passphrase yet) was
   provisioned to `~bookos/.ssh/authorized_keys` by a one-shot start-script
   block, installed from slot B with the owner's approval.
2. The RC34 bundle (`a2801a60…`) was installed with `install-ui.sh` from a
   root-only stage. Backup: `/var/backups/bookos-ui/20261110T135833`. The
   deployed `bookos-network.sh` differs from the bundle and was kept, as
   designed.
3. `bookos-harden-ssh check`: on the 2223 test sshd, key login worked and the
   password was refused with `Permission denied (publickey)`. Then `apply`,
   then reload.
4. On 2222, before and after a reboot: key login OK; password login refused
   (`publickey` only); Plasma Wayland ready; `ssh=started`.

Rollback: `sudo bookos-harden-ssh --rollback`, or the restore-ssh break-glass
variant.

Still open:
- `passwd` (the image password still guards the lock screen and console).
- A passphrase on the key (`ssh-keygen -p -f …\bookos_yunluo`).
- Phase 3 needs the owner to set the `bookosadm` password.

1. Switch PC tooling to a key **before** changing the password. The old
   tooling logs in with the fixed password through `SSH_ASKPASS`; retire it.
   In PowerShell:
   ```powershell
   New-Item -ItemType Directory -Force "$env:USERPROFILE\.ssh" | Out-Null
   ssh-keygen -t ed25519 -C bookos-yunluo -f "$env:USERPROFILE\.ssh\bookos_yunluo"   # set a passphrase
   scp -P 2222 "$env:USERPROFILE\.ssh\bookos_yunluo.pub" bookos@127.0.0.1:/tmp/k.pub
   ```
   On the tablet:
   `umask 077; mkdir -p ~/.ssh; cat /tmp/k.pub >> ~/.ssh/authorized_keys; rm /tmp/k.pub`
2. Prove the key, over adb forward **and** over Wi-Fi:
   `ssh -i "$env:USERPROFILE\.ssh\bookos_yunluo" -o IdentitiesOnly=yes -o PreferredAuthentications=publickey -p 2222 bookos@<addr> true`
3. `passwd`: set a strong password and store it in the password manager.
   Then lock the screen and **unlock it physically with the on-screen keyboard**.
   The repo records that real lock-screen unlocks failed once (`TOUCH-BRINGUP.md`).
   If unlocking fails, recover over SSH, for example by setting
   `kscreenlockerrc` `Autolock=false` until the greeter is fixed.
4. `bookos-harden-ssh`:
   - installs the drop-in and the `bookos-start.sh` without `-o` flags
   - runs `sshd -t` and `sshd -T` **with the exact boot command line**, and
     asserts passwordauthentication no, kbdinteractiveauthentication no,
     permitrootlogin no
   - runs `/system/bin/sh -n` on the new start script
   - starts a throwaway `sshd -p 2223` with the new policy. Log in with the key
     on 2223, then kill it.
5. Reboot. Then:
   - key login works
   - `ssh -o PubkeyAuthentication=no -o PreferredAuthentications=password,keyboard-interactive -p 2222 bookos@<addr>` is refused with `Permission denied (publickey)`
   - the GUI and Wi-Fi came up.

Rollback: `bookos-harden-ssh --rollback` from the root shell. Otherwise use
adb break-glass with the prepared variant.

### Phase 3 — separate admin from the desktop user, pin desktop sudo

Rationale: password sudo for `bookos` does not protect anything. Code already
running as `bookos` can capture the password (shell rc, fake dialogs, ptrace,
TIOCSTI on kernel 5.10). The red team confirmed this.

1. `bookos-add-admin`:
   - creates `bookosadm`, with a uid verified unused on the Android side (`find /data /dev /sys -uid N -o -gid N` is empty)
   - adds `bookosadm` to `sudo`, with a key-only SSH login and its own key
   - sets `Defaults:bookosadm timestamp_timeout=0, use_pty`
   - no autologin and no desktop session for `bookosadm`.
2. In a **new** `bookosadm` session: `sudo -k; sudo true` prompts and succeeds.
   Keep a `sudo -i` root shell from here on.
3. Deploy the UI wrappers.
   - `bookos-panel-restore` (no arguments) and `bookos-power-helper ACTION BOOTID`
     (whitelisted action, UUID check). PQ stays `bookos-mtk-pq-bypass neutral`.
   - Each wrapper feeds its Android helper **on stdin from a root-owned file in
     the Debian namespace**:
     `chroot /proc/1/root /system/bin/sh -s -- ARGS < /usr/local/libexec/bookos/android/X.sh`
   - No root-run path resolves through `/data` or `/mnt/android-data`: those
     paths are attacker-controlled while `bookos` is uid 1000.
   - Check the installed callers: `grep -r 'sudo.*chroot'` finds nothing.
     Run the negative tests with the `check` action only.
4. `bookos-harden-sudo` replaces the bookos rule with:
   ```
   Cmnd_Alias BOOKOS_UI = /usr/local/libexec/bookos/bookos-panel-restore "", \
                          /usr/local/libexec/bookos/bookos-power-helper, \
                          /usr/local/sbin/bookos-mtk-pq-bypass neutral
   bookos ALL=(root) NOPASSWD: BOOKOS_UI
   ```
   `bookos` is **not** in group `sudo`.
5. Checks:
   - as bookos, `sudo -n -l` shows exactly the `(root) NOPASSWD:` entry with the three commands
   - `sudo -k; sudo -n true` fails
   - as bookosadm, `sudo true` works
   - after a reboot, `/data/local/tmp/bookos-desktop-mode` is `plasma-wayland`, and rotation, DPMS wake, the power dialog (Cancel) and PQ neutral all work.

Never remove `bookosadm` from `sudo` while the pinned rule is active.

### Phase 4 — isolate the desktop from Android (fixes T2; design and device work)

Root-cause fixes; each needs its own design note and device testing:

1. Change the desktop uid and gid away from 1000 to a number Android never
   uses (verified with the find above). Migrate `/home/bookos`, the polkit rule
   and the SDDM user, and keep a rollback.
2. Replace the full `/data` bind mount with only what the desktop needs, or nothing.
3. Give the chroot a private `/dev` (a tmpfs with only `dri/card0`, the needed
   `input/event*`, `snd/*`, `hf_manager`, `vhci`, `stpbt`, null, zero,
   urandom, tty, pts and shm). No `/dev/socket`, `binder*`, `block` or `kmsg`.
4. Rootfs image: root:root 0600, ideally outside `/data/local/tmp`.
5. Re-check the inventory from phase 1: no node or partition writable by the desktop uid.

### Phase 5 — later

- The kernel bridge path is hard-coded (`bookos_runtime.c`). Moving boot scripts
  out of `/data/local/tmp` needs a kernel change and a `boot_a` flash. It also
  removes the break-glass, so first add the bridge to `kernel/patches` and
  rehearse a replacement recovery path.
- An enforcing SELinux policy for the Debian userspace.
- The seat broker should check the caller's uid.
- The NetworkManager polkit rule should require `subject.local`.
- Decide: Wi-Fi SSH (key-only) vs USB-only; whether to keep SDDM autologin.

## 5. Done when

- No password SSH login is possible (phase 2).
- No account that runs the desktop can reach root through sudo, `/data`,
  `/dev` or Android IPC (phases 3 and 4). The phase-1 inventory shows nothing
  writable by the desktop uid.
- No repo file contains a fixed password, `NOPASSWD: ALL` or a sshd password flag; tests enforce it.
- GUI, Wi-Fi, rotation, DPMS wake, the power dialog and PQ neutral work after a cold boot.
