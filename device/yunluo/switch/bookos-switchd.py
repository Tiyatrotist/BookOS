#!/usr/bin/python3
"""bookos-switchd: hold Volume Up + Volume Down for 2 s to switch Android <-> Linux.

Runs as root in the Debian chroot (started by bookos-start.sh). Input devices are
opened read-only and never grabbed, so Android and Plasma see the keys as usual.
Volume Up and Down probably sit on different input nodes (pmic keys / keypad),
so devices are picked by capability and the chord state is merged across them.
python3 standard library only.
"""
import glob
import os
import select
import subprocess
import sys
import time

KEY_VOLUMEDOWN, KEY_VOLUMEUP = 114, 115
HOLD_S, COOLDOWN_S, RESCAN_S = 2.0, 30.0, 10.0
WRAPPER = '/usr/local/libexec/bookos/bookos-switch'
MODE = '/run/bookos-mode'


class Chord:
    """Both volume keys held for HOLD_S fires once; releasing either re-arms."""

    def __init__(self, hold=HOLD_S, cooldown=COOLDOWN_S):
        self.hold, self.cooldown = hold, cooldown
        self.down, self.fired, self.quiet_until = {}, False, 0.0

    def feed(self, etype, code, value, now):
        if etype == 0 and code == 3:  # SYN_DROPPED: key state is unknown
            self.down.clear()
        elif etype == 1 and code in (KEY_VOLUMEUP, KEY_VOLUMEDOWN):
            if value == 1:
                self.down[code] = now
            elif value == 0:
                self.down.pop(code, None)
        if len(self.down) < 2:
            self.fired = False

    def poll(self, now):
        if self.fired or len(self.down) < 2 or now < self.quiet_until:
            return False
        if now - max(self.down.values()) < self.hold:
            return False
        self.fired, self.quiet_until = True, now + self.cooldown
        return True


def _ioctl_read(fd, req, size):
    import fcntl  # Linux only; imported late so the chord logic stays testable elsewhere
    buf = bytearray(size)
    fcntl.ioctl(fd, req, buf)
    return bytes(buf)


def volume_device(path):
    """Open `path` read-only if it is a real (non-BookOS) device with a volume key."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    except OSError:
        return None
    try:
        name = _ioctl_read(fd, 0x81004506, 256).split(b'\0')[0].decode(errors='replace')  # EVIOCGNAME
        keys = _ioctl_read(fd, 0x80604521, 96)  # EVIOCGBIT(EV_KEY, 96)
        if not name.startswith('BookOS') and any(keys[k // 8] >> (k % 8) & 1
                                                 for k in (KEY_VOLUMEUP, KEY_VOLUMEDOWN)):
            return fd
    except OSError:
        pass
    os.close(fd)
    return None


def current_mode():
    try:
        with open(MODE) as f:
            return f.read().strip() or 'linux'
    except OSError:
        pass
    for comm in glob.glob('/proc/[0-9]*/comm'):
        try:
            with open(comm) as f:
                if f.read().strip() == 'kwin_wayland':
                    return 'linux'
        except OSError:
            pass
    return 'android'


def main():
    chord, fds, next_scan = Chord(), {}, 0.0
    while True:
        now = time.monotonic()
        if now >= next_scan:  # event numbers shift after a switch; rescan by capability
            for fd in fds:
                os.close(fd)
            fds = {fd: p for p in sorted(glob.glob('/dev/input/event*'))
                   if (fd := volume_device(p)) is not None}
            next_scan = now + RESCAN_S
        ready = select.select(list(fds), [], [], 0.2)[0] if fds else time.sleep(0.2) or []
        for fd in ready:
            try:
                data = os.read(fd, 24 * 32)
            except OSError:
                next_scan = 0.0
                continue
            for off in range(0, len(data) - 23, 24):  # struct input_event, 64-bit
                etype, code, value = int.from_bytes(data[off + 16:off + 18], 'little'), \
                    int.from_bytes(data[off + 18:off + 20], 'little'), \
                    int.from_bytes(data[off + 20:off + 24], 'little', signed=True)
                chord.feed(etype, code, value, time.monotonic())
        if chord.poll(time.monotonic()):
            target = 'linux' if current_mode() == 'android' else 'android'
            print('chord: switching to', target, flush=True)
            subprocess.Popen([WRAPPER, target], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == '__main__':
    if os.geteuid() != 0:
        sys.exit('bookos-switchd must run as root')
    main()
