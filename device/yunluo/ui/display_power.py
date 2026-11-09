#!/usr/bin/python3
"""Restore retained panel brightness when X wakes; never force a wake or unlock."""
import ctypes as C
import fcntl
import os
from pathlib import Path
import signal
import subprocess
import time


def main():
    runtime = Path(os.environ['XDG_RUNTIME_DIR'])
    lock = (runtime / 'bookos-display-power.lock').open('w')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return
    x = C.CDLL('libX11.so.6')
    ext = C.CDLL('libXext.so.6')
    x.XOpenDisplay.argtypes = [C.c_char_p]
    x.XOpenDisplay.restype = C.c_void_p
    x.XCloseDisplay.argtypes = [C.c_void_p]
    ext.DPMSInfo.argtypes = [C.c_void_p, C.POINTER(C.c_ushort), C.POINTER(C.c_int)]
    ext.DPMSInfo.restype = C.c_int
    display = x.XOpenDisplay(os.environ.get('DISPLAY', ':0').encode())
    if not display:
        raise RuntimeError('Display connection unavailable')
    running = True

    def stop(*_):
        nonlocal running
        running = False

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    previous = None
    try:
        while running:
            level, enabled = C.c_ushort(), C.c_int()
            if not ext.DPMSInfo(display, C.byref(level), C.byref(enabled)):
                raise RuntimeError('DPMS state unavailable')
            awake = not enabled.value or level.value == 0
            if awake and previous is not True:
                # DPMS has already completed the wake/modeset. The vendor
                # panel reset the physical light, but retains the LED request.
                result = subprocess.run([
                    'sudo', '-n', '/usr/sbin/chroot', '/proc/1/root',
                    '/system/bin/sh', '/data/local/tmp/bookos-backlight.sh',
                    'restore'], timeout=10, text=True, capture_output=True)
                print(f'DPMS wake: panel restore exit={result.returncode}', flush=True)
                if result.returncode:
                    print(result.stdout + result.stderr, flush=True)
            if awake != previous:
                print(f'Display awake={awake}', flush=True)
            previous = awake
            time.sleep(0.5)
    finally:
        x.XCloseDisplay(display)
        lock.close()


if __name__ == '__main__':
    main()
