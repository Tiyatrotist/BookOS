# Managing BookOS: the `bookos` command

`bookos` (`device/yunluo/bookos-cli.py`, installed as `/usr/local/bin/bookos` by
`install-ui.sh`) is the one user-facing management tool. Python 3 standard
library only. Output is Turkish; add `--json` (before or after the command) for
machine-readable output with stable English keys.

| Command | What it does |
|---|---|
| `bookos durum` | Version, slot, boot committed, BootMonitor, uptime, GUI ready, battery, hottest temperature, RAM/swap, free disk (rootfs and `/mnt/android-data`), Wi-Fi, helper processes |
| `bookos doktor` | PASS/WARN/FAIL checks, each failure with a Turkish fix hint. Exit code = number of FAILs, capped at 100 |
| `bookos performans [--sure N] [--kayit-yok]` | Boot timeline, idle CPU sampled over 3 s, load, top 10 RSS; appends a row to `~/.local/share/bookos/perf-history.csv` |
| `bookos surum` | Release name, version, kernel |
| `bookos gunluk [--kategori X] [--satir N]` | Tail of `/tmp/bookos-*.log` and `/data/local/tmp/bookos-*.log` (runtime, gui, ...). The category is the file name without `bookos-` and `.log` |
| `bookos guncelle BUNDLE SHA256 [--deneme]` | Install an RC bundle. Root only |
| `bookos geri-al` | Print the newest installer backup and the documented rollback commands |

## Where the data comes from

- `/etc/bookos-release` (VERSION is written by `install-ui.sh` from the bundle's
  `VERSION` file; `PRETTY_NAME` belongs to the brand package; each writer
  rewrites only its own key).
- `/proc`, `/sys` for uptime, memory, battery, thermal zones, Wi-Fi, helpers.
- `bookos-gui.ready` for GUI state. Boot commit is read from `/proc/mounts`
  (an active `checkpoint=disable` on `/mnt/android-data` means not committed).
- Slot and BootMonitor state need Android properties. The desktop user reads
  them through `sudo -n /usr/local/libexec/bookos/bookos-sysinfo`, a root
  helper that takes no arguments and prints a fixed `slot`, `boot_completed`,
  `checkpoint_committed`, `device` set. It is pinned in
  `rootfs-overlay/etc/sudoers.d/bookos`, so an existing device needs
  `sudo bookos-harden-sudo` run once to learn the new rule. Without it `durum`
  says "okunamadı" and `doktor` warns; nothing else breaks.
- BootMonitor is "completed" when `sys.boot_completed` is 1, the property
  `bookos-gui.sh` sets for it.

## doktor checks

Boot committed, BootMonitor, GUI ready, OSK device published to
`/run/udev/data`, the five helpers (`power_button`, `dpms_wayland`,
`autorotate`, `bookos-osk-keys`, `maliit-keyboard`), sudoers rules for every
pinned root helper (`sudo -n -l`) and root ownership of those files, disk
(FAIL below 10 %, WARN below 20 %), temperature (WARN above 60 °C, FAIL above
70 °C), memory, battery, Wi-Fi, splash/theme files, release VERSION.

## guncelle (update)

Run as the admin account: `sudo bookos guncelle /path/bundle.tar.gz <sha256>`.
The command never re-executes itself through sudo; as a normal user it prints
the exact command and exits 77. Steps and exit codes:

1. SHA-256 of the bundle must equal the argument (65 on mismatch, 64 on a
   malformed hash, 66 for a missing bundle). Compare against the value printed
   on the build PC.
2. Refuses while `/mnt/android-data` is mounted with `checkpoint=disable`
   (79): the install would be rolled back at the next reboot
   (`docs/slot-a-checkpoint.md`).
3. Extracts into `/root/bookos-stage` (0700, replaced each time), accepting only
   plain files and directories under `yunluo-ui/` (78 otherwise).
4. Runs `install-ui.sh`, which makes its own backup under
   `/var/backups/bookos-ui/<timestamp>/` (70 if it fails).
5. Appends `timestamp, OK|FAIL rc=N, version, sha256, backup` (tab separated)
   to `/var/lib/bookos/history.log`.

`--deneme` stops after step 3. The stage directory is kept so the rollback
scripts it contains stay available.

## geri-al (rollback)

Prints the newest `YYYYMMDDTHHMMSS` backup and the commands to run by hand:
`bookos-tablet-ux.sh --rollback`, `bootanim/install.sh --rollback`,
`maliit/rollback-osk.sh`, and file-by-file `cp -p` from the backup. It restores
nothing itself. No command touches Android partitions; `install-ui.sh` writes
only to the rootfs and `/data/local/tmp`.

## Version stamp

`scripts/package-yunluo-ui.py` (called by `build.sh ui`) writes `yunluo-ui/VERSION`
as `git describe --always --dirty` plus the commit date (`BOOKOS_VERSION`
overrides). The commit date, not the wall clock, keeps the bundle
byte-identical for one commit.

## Tests

`python3 -m unittest tests.test_bookos_cli` (no Qt, no hardware).
