#!/usr/bin/python3
"""Read Bosch acceleration via the shipped MediaTek HF ABI, at 5 Hz.

ABI: drivers/misc/mediatek/sensor/2.0/core/hf_sensor_io.h. Only sensor 1
INFO and ENABLE are used. Closing this client's fd releases its request;
the HF core keeps other clients' requests. No calibration/custom commands.
"""
import fcntl
import json
import math
import os
from pathlib import Path
import select
import signal
import stat
import struct
import time

import orientation

RUNTIME = Path(os.environ.get('XDG_RUNTIME_DIR', '/run/user/1000'))


def candidate(x, y, z):
    # Values are m/s² in Android's natural-display sensor coordinate system.
    # Retain direction while flat, moving violently or near a diagonal.
    if not 7 < math.sqrt(x*x + y*y + z*z) < 13:
        return None
    if max(abs(x), abs(y)) < 5.5 or abs(abs(x)-abs(y)) < 2.0:
        return None
    if abs(y) > abs(x):
        return 'portrait' if y > 0 else 'portrait-inverted'
    return 'landscape' if x > 0 else 'landscape-left'


def board_to_android(x, y, z):
    return -x, -y, z


def pressed():
    # The existing bridge produces a core pointer. Never turn while a finger
    # is held down: changing its transform mid-gesture causes stray activation.
    return 'button[1]=down' in orientation.run('xinput', 'query-state', orientation.TOUCH)


def publish(value):
    temp = RUNTIME / 'bookos-sensor.tmp'
    temp.write_text(json.dumps(value) + '\n')
    temp.replace(RUNTIME / 'bookos-sensor.json')


def main():
    RUNTIME.mkdir(parents=True, exist_ok=True)
    lock = (RUNTIME / 'bookos-autorotate.lock').open('w')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(SystemExit(0)))
    fd = os.open('/dev/hf_manager', os.O_RDWR | os.O_CLOEXEC)
    try:
        if not stat.S_ISCHR(os.fstat(fd).st_mode):
            raise RuntimeError('HF endpoint is not a character device')
        packet = bytearray(68)
        packet[0] = 1
        fcntl.ioctl(fd, 0xc0446106, packet, True)
        kind, gain, raw_name, raw_vendor = struct.unpack_from('<B3xI16s16s', packet, 4)
        name = raw_name.split(b'\0')[0].decode()
        vendor = raw_vendor.split(b'\0')[0].decode()
        if kind != 1 or gain != 1000 or name != 'bma4xy_acc' or vendor != 'bosch':
            raise RuntimeError(f'Unexpected accelerometer: {kind} {gain} {name} {vendor}')
        # This kernel's write handler returns 0, not count, on success.
        result = os.write(fd, struct.pack('<BBBBqq32x', 1, 1, 16, 0, 200_000_000, 0))
        if result != 0:
            raise RuntimeError(f'Unexpected HF enable result: {result}')
        poller = select.poll()
        poller.register(fd, select.POLLIN)
        mode = orientation.current()
        pending, since, last_change, last_report = None, 0, 0, 0
        print(f'Automatic rotation: {vendor} {name}, gain={gain}, 5 Hz', flush=True)
        while True:
            if not poller.poll(2000):
                publish({'status': 'no-data', 'mode': mode, 'sensor': name})
                continue
            data = os.read(fd, 76 * 64)
            if len(data) % 76:
                raise RuntimeError('Invalid HF event size')
            for offset in range(0, len(data), 76):
                event = struct.unpack_from('<qBBBB16i', data, offset)
                if event[1] != 1 or event[3] != 0:
                    continue
                now = time.monotonic()
                # Discard queued old samples rather than rotating repeatedly
                # through positions traversed while the display was busy.
                if abs(time.clock_gettime(time.CLOCK_BOOTTIME) - event[0]/1e9) > 1:
                    continue
                raw_vector = [v / gain for v in event[5:8]]
                vector = list(board_to_android(*raw_vector))
                desired = candidate(*vector)
                if desired != pending:
                    pending, since = desired, now
                error = None
                if desired and desired != mode and now-since >= .8 and now-last_change > 2:
                    if not pressed():
                        last_change = now
                        try:
                            orientation.action('automatic', desired)
                            mode = desired
                            print(f'rotation={mode} acceleration={vector}', flush=True)
                        except Exception as exc:
                            error = str(exc)
                            print(f'rotation failed; rollback requested: {exc}', flush=True)
                if now-last_report >= 1:
                    publish({'status': 'error' if error else 'active', 'sensor': name,
                             'mode': mode, 'acceleration': vector,
                             'raw_acceleration': raw_vector, 'error': error})
                    last_report = now
    finally:
        os.close(fd)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        publish({'status': 'error', 'error': str(exc)})
        raise
