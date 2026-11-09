#!/usr/bin/python3
"""Use yunluo's Bosch accelerometer to rotate KWin/KScreen at 5 Hz."""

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

import orientation_wayland as orientation


RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR", "/run/user/1000"))
TOUCH = "/dev/input/event4"
BTN_TOUCH = 330


def candidate(x, y, z):
    if not 7 < math.sqrt(x*x + y*y + z*z) < 13:
        return None
    # The cyberdeck normally lies nearly flat. Requiring 5.5 m/s² on a
    # horizontal axis meant it had to be lifted beyond roughly 34 degrees
    # before rotation could start. A 2.5 threshold responds near 15 degrees;
    # the stability timer, diagonal dead zone and touch deferral below still
    # prevent accidental flips. A perfectly flat tablet retains landscape.
    if max(abs(x), abs(y)) < 2.5 or abs(abs(x)-abs(y)) < 1.2:
        return None
    if abs(y) > abs(x):
        return "portrait" if y > 0 else "portrait-inverted"
    return "landscape" if x > 0 else "landscape-left"


def board_to_android(x, y, z):
    """Map yunluo's sensor-board axes into display coordinates."""
    return -x, -y, z


def pressed(fd):
    keys = bytearray(96)
    fcntl.ioctl(fd, 0x80604518, keys, True)  # EVIOCGKEY(96)
    return bool(keys[BTN_TOUCH // 8] & (1 << (BTN_TOUCH % 8)))


def publish(value):
    temp = RUNTIME / "bookos-sensor.tmp"
    temp.write_text(json.dumps(value) + "\n")
    temp.replace(RUNTIME / "bookos-sensor.json")


def main():
    RUNTIME.mkdir(parents=True, exist_ok=True)
    lock = (RUNTIME / "bookos-autorotate.lock").open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(SystemExit(0)))
    sensor_fd = os.open("/dev/hf_manager", os.O_RDWR | os.O_CLOEXEC)
    touch_fd = os.open(TOUCH, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        if not stat.S_ISCHR(os.fstat(sensor_fd).st_mode):
            raise RuntimeError("HF endpoint is not a character device")
        packet = bytearray(68)
        packet[0] = 1
        fcntl.ioctl(sensor_fd, 0xc0446106, packet, True)
        kind, gain, raw_name, raw_vendor = struct.unpack_from("<B3xI16s16s", packet, 4)
        name = raw_name.split(b"\0")[0].decode()
        vendor = raw_vendor.split(b"\0")[0].decode()
        if kind != 1 or gain != 1000 or name != "bma4xy_acc" or vendor != "bosch":
            raise RuntimeError(f"Unexpected accelerometer: {kind} {gain} {name} {vendor}")
        if os.write(sensor_fd, struct.pack("<BBBBqq32x", 1, 1, 16, 0, 200_000_000, 0)) != 0:
            raise RuntimeError("Unexpected HF enable result")
        poller = select.poll()
        poller.register(sensor_fd, select.POLLIN)
        mode = orientation.current()
        pending, since, last_change, last_report = None, 0, 0, 0
        print(f"Wayland automatic rotation: {vendor} {name}, gain={gain}, 5 Hz", flush=True)
        while True:
            if not poller.poll(2000):
                publish({"status": "no-data", "mode": mode, "sensor": name})
                continue
            data = os.read(sensor_fd, 76 * 64)
            if len(data) % 76:
                raise RuntimeError("Invalid HF event size")
            for offset in range(0, len(data), 76):
                event = struct.unpack_from("<qBBBB16i", data, offset)
                if event[1] != 1 or event[3] != 0:
                    continue
                now = time.monotonic()
                if abs(time.clock_gettime(time.CLOCK_BOOTTIME) - event[0]/1e9) > 1:
                    continue
                raw_vector = [value / gain for value in event[5:8]]
                vector = list(board_to_android(*raw_vector))
                desired = candidate(*vector)
                if desired != pending:
                    pending, since = desired, now
                error = None
                if desired and desired != mode and now-since >= .8 and now-last_change > 2:
                    if not pressed(touch_fd):
                        last_change = now
                        try:
                            orientation.action("automatic", desired)
                            mode = desired
                            print(f"rotation={mode} acceleration={vector}", flush=True)
                        except Exception as exc:
                            error = str(exc)
                            print(f"rotation failed; rollback requested: {exc}", flush=True)
                if now-last_report >= 1:
                    publish({"status": "error" if error else "active", "sensor": name,
                             "mode": mode, "acceleration": vector,
                             "raw_acceleration": raw_vector, "error": error})
                    last_report = now
    finally:
        os.close(touch_fd)
        os.close(sensor_fd)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        publish({"status": "error", "error": str(exc)})
        raise
