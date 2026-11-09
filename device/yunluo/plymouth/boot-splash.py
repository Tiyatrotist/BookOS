#!/usr/bin/env python3
"""Bounded native DRM Plymouth stage, inside the slot-A Debian chroot.

Android ueventd owns /dev. Register only its existing, verified DRM card in
the chroot's transient libudev database, without running a second udev daemon
or changing device permissions. No console emulation and no X11 renderer.
"""
from pathlib import Path
import hashlib
import os
import re
import signal
import stat
import subprocess
import sys
import time
import traceback

ROOT = Path('/usr/share/plymouth/themes/bookos')
LOG = Path('/var/log/bookos-plymouth')
CHROOT = '/usr/sbin/chroot'
PLYMOUTH = '/usr/bin/plymouth'
PLYMOUTHD = '/usr/sbin/plymouthd'


def run(args, timeout=3, check=True, log_output=True):
    result = subprocess.run(args, timeout=timeout, check=check,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True)
    # log_output=False keeps identifiers such as the serial out of shared logs.
    print('COMMAND', args, 'EXIT', result.returncode,
          result.stdout if log_output else '<redacted>', flush=True)
    return result


SERIAL_FILES = (Path('/data/local/tmp/bookos-device-serial'),
                Path('/mnt/android-data/local/tmp/bookos-device-serial'))


def expected_serial():
    """Installed by install-ui.sh from the verified bundle; never stored in Git."""
    for path in SERIAL_FILES:
        try:
            serial = path.read_text().strip()
        except OSError:
            continue
        if serial:
            if not re.fullmatch(r'[A-Za-z0-9]{8,32}', serial):
                raise SystemExit('BookOS device serial file is malformed')
            return serial
    raise SystemExit('BookOS device serial file is missing')


def gate():
    # Device gates use SystemExit, not assert, so python3 -O cannot skip them.
    if os.geteuid() != 0:
        raise SystemExit('boot splash must run as root')
    for key, expected in [('ro.serialno', expected_serial()),
                          ('ro.product.vendor.device', 'yunluo'),
                          ('ro.boot.slot_suffix', '_a'),
                          ('ro.boot.flash.locked', '0')]:
        if run([CHROOT, '/proc/1/root', '/system/bin/getprop', key],
               log_output=key != 'ro.serialno').stdout.strip() != expected:
            raise SystemExit(f'BookOS device gate failed: {key}')
    if 'bookos.runtime=1' not in Path('/proc/cmdline').read_text():
        raise SystemExit('BookOS runtime marker is missing')
    for comm in Path('/proc').glob('[0-9]*/comm'):
        try:
            name = comm.read_text().strip()
        except (OSError, ProcessLookupError):
            continue
        assert name not in ('Xorg', 'surfaceflinger', 'plymouthd'), 'display already owned: ' + name
    for line in (ROOT / 'assets.sha256').read_text().splitlines():
        digest, name = line.split()
        assert Path(name).name == name
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest
    assert Path('/sys/class/drm/card0-DSI-1/status').read_text().strip() == 'connected'


def main():
    gate()
    if sys.argv[1:] == ['--check']:
        print('Plymouth device/assets gate PASS')
        return
    assert not sys.argv[1:]
    boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    LOG.mkdir(parents=True, exist_ok=True)
    debug = LOG / (boot + '.debug')
    pidfile = Path('/run/plymouth/bookos.pid')
    node = Path('/dev/dri/card0')
    info = node.stat()
    assert stat.S_ISCHR(info.st_mode)
    major, minor = os.major(info.st_rdev), os.minor(info.st_rdev)
    assert (major, minor) == (226, 0)
    assert Path('/sys/class/drm/card0/dev').read_text().strip() == f'{major}:{minor}'
    fd = os.open(node, os.O_RDWR | os.O_CLOEXEC)
    os.close(fd)
    database = Path('/run/udev/data') / f'c{major}:{minor}'
    database.parent.mkdir(parents=True, exist_ok=True)
    owned = None
    if not database.exists():
        # ueventd already initialized the DRM node and loaded its panel. This
        # entry exposes that fact to libudev; it does not simulate a renderer.
        content = f'I:{int(time.monotonic() * 1000000)}\nE:BOOKOS_PLYMOUTH_BRIDGE=1\n'
        with database.open('x') as stream:
            stream.write(content)
        owned = content
    child = None
    try:
        with (LOG / (boot + '.stderr')).open('a') as err:
            daemon_args = [PLYMOUTHD, '--no-daemon',
                '--mode=boot', '--graphical-boot', '--no-boot-log',
                '--ignore-serial-consoles', '--debug',
                '--debug-file=' + str(debug), '--pid-file=' + str(pidfile)]
            # Android's ueventd setup has no Linux VT nodes. If no explicit TTY
            # is supplied, Plymouth falls back to ttyS0 and blocks opening the
            # disabled MediaTek UART. The real /dev/console node is safe for
            # this DRM-only stage and does not require manufacturing a VT.
            if Path('/dev/tty0').exists():
                daemon_args.append('--tty=/dev/tty0')
            else:
                assert Path('/dev/console').is_char_device()
                daemon_args.append('--tty=/dev/console')
            child = subprocess.Popen(daemon_args, stdout=err, stderr=err,
                env={k: v for k, v in os.environ.items()
                                             if k not in ('DISPLAY', 'WAYLAND_DISPLAY')})
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                assert child.poll() is None, 'Plymouth daemon exited'
                try:
                    if run([PLYMOUTH, '--ping'], timeout=.4,
                           check=False).returncode == 0:
                        break
                except subprocess.TimeoutExpired:
                    pass
                time.sleep(.1)
            else:
                raise RuntimeError('Plymouth did not become ready')
            run([PLYMOUTH, 'show-splash'])
            time.sleep(.5)
            run([CHROOT, '/proc/1/root', '/system/bin/sh',
                 '/data/local/tmp/bookos-backlight.sh', 'restore'])
            # One short logo cycle, independent of fictional progress/readiness.
            # Never wait on desktop readiness: Xorg must acquire DRM afterwards.
            time.sleep(3)
            run([PLYMOUTH, 'quit'])
            child.wait(timeout=3)
            assert child.returncode == 0
        print('PLYMOUTH_STAGE_COMPLETED', boot, flush=True)
    finally:
        if child is not None and child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=2)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=2)
        if owned is not None and database.exists() and database.read_text() == owned:
            database.unlink()
        assert node.stat().st_uid == info.st_uid and node.stat().st_gid == info.st_gid
        assert stat.S_IMODE(node.stat().st_mode) == stat.S_IMODE(info.st_mode)


if __name__ == '__main__':
    def interrupted(signum, frame):
        raise RuntimeError(f'interrupted by signal {signum}')
    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    try:
        main()
    except Exception as error:
        print('PLYMOUTH_STAGE_FAILED', repr(error), flush=True)
        traceback.print_exc()
        sys.exit(1)
