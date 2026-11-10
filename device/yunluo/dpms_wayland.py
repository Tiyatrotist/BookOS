#!/usr/bin/python3
"""Restore the yunluo panel backlight after every DPMS wake in Plasma Wayland.

The vendor display driver sets the hardware light to zero while DPMS is off
and does not restore it on wake, so the screen stays black although KWin
reports it on (DISPLAY-BRINGUP.md). The X11 session handles this in
ui/display_power.py; this is the Wayland equivalent. It only reads the
connector state from sysfs and calls the guarded root wrapper on an Off->On
transition. It never forces DPMS on or off itself.
"""
from pathlib import Path
import subprocess
import time

DPMS = Path('/sys/class/drm/card0-DSI-1/dpms')
RESTORE = ['sudo', '-n', '/usr/local/libexec/bookos/bookos-panel-restore']
POLL_SECONDS = 0.5
SETTLE_SECONDS = 0.3


def read_state():
    try:
        return DPMS.read_text().strip()
    except OSError:
        return None


def restore():
    time.sleep(SETTLE_SECONDS)  # let KWin finish the wake modeset first
    try:
        result = subprocess.run(RESTORE, timeout=10, text=True, capture_output=True)
        print(f'DPMS wake: panel restore exit={result.returncode} {result.stdout.strip()}', flush=True)
    except subprocess.TimeoutExpired:
        print('DPMS wake: panel restore timed out', flush=True)


def main():
    previous = read_state()
    print(f'DPMS watcher ready, state={previous}', flush=True)
    while True:
        time.sleep(POLL_SECONDS)
        state = read_state()
        if state is None or state == previous:
            continue
        print(f'DPMS {previous} -> {state}', flush=True)
        if previous == 'Off' and state == 'On':
            restore()
        previous = state


if __name__ == '__main__':
    main()
