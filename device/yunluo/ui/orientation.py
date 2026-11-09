#!/usr/bin/python3
"""Single-panel rotation with matching touch transform and timed rollback."""
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid

STATE = Path.home() / '.config/bookos'
OUTPUT = 'DSI-1'
TOUCH = 'BookOS Touchscreen'
MODES = {'portrait': ('normal', '1200x2000', [1,0,0,0,1,0,0,0,1]),
         'portrait-inverted': ('inverted', '1200x2000', [-1,0,1,0,-1,1,0,0,1]),
         'landscape': ('right', '2000x1200', [0,1,0,-1,0,1,0,0,1]),
         'landscape-left': ('left', '2000x1200', [0,-1,1,1,0,0,0,0,1])}


def run(*args):
    return subprocess.check_output(args, text=True, stderr=subprocess.STDOUT,
                                   timeout=10, env={**os.environ, 'LC_ALL': 'C'})


def read(name, default=None):
    try:
        return json.loads((STATE / name).read_text())
    except (FileNotFoundError, ValueError):
        return default


def write(name, value):
    target = STATE / name
    temporary = target.with_suffix('.tmp')
    temporary.write_text(json.dumps(value) + '\n')
    temporary.replace(target)


def current():
    line = next(s for s in run('xrandr', '--query').splitlines()
                if s.startswith(OUTPUT + ' connected'))
    if '2000x1200+' in line and re.search(r'\bright\b', line.split('(')[0]):
        return 'landscape'
    if '2000x1200+' in line and re.search(r'\bleft\b', line.split('(')[0]):
        return 'landscape-left'
    if '1200x2000+' in line and re.search(r'\binverted\b', line.split('(')[0]):
        return 'portrait-inverted'
    if '1200x2000+' in line:
        return 'portrait'
    raise RuntimeError('Panel is not in a supported orientation: ' + line)


def apply(mode):
    rotation, size, matrix = MODES[mode]
    # Resolve input before changing the screen so a missing bridge is harmless.
    run('xinput', 'list', '--id-only', TOUCH)
    run('xrandr', '--output', OUTPUT, '--rotate', rotation)
    run('xinput', 'map-to-output', TOUCH, OUTPUT)
    if current() != mode:
        raise RuntimeError('Display rotation readback failed')
    props = run('xinput', 'list-props', TOUCH)
    line = next(s for s in props.splitlines() if 'Coordinate Transformation Matrix' in s)
    actual = [float(v) for v in line.split(':', 1)[1].split(',')]
    if len(actual) != 9 or any(abs(a-b) > 0.0001 for a,b in zip(actual, matrix)):
        raise RuntimeError('Touch transform readback failed')
    # The vendor panel unprepare callback turns the hardware light off during
    # modesets without clearing the LED class request. Reapply only that request
    # after X has completed rotation, using the device/slot-guarded helper.
    run('sudo', '-n', '/usr/sbin/chroot', '/proc/1/root', '/system/bin/sh',
        '/data/local/tmp/bookos-backlight.sh', 'restore')
    return {'mode': mode, 'resolution': size, 'touch_matrix': actual}


def action(command, argument=None):
    STATE.mkdir(parents=True, exist_ok=True)
    with (STATE / 'orientation.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        pending = read('orientation-pending.json')
        if command == 'status':
            return {'mode': current(), 'pending': pending}
        if command == 'startup':
            mode = read('orientation.json', {}).get('mode', 'landscape')
            result = apply(mode if mode in MODES else 'landscape')
            (STATE / 'orientation-pending.json').unlink(missing_ok=True)
            return result
        if command == 'automatic':
            if pending:
                raise RuntimeError('Manual preview is still active')
            previous = current()
            try:
                return apply(argument)
            except Exception:
                apply(previous)
                raise
        if command == 'preview':
            if pending:
                raise RuntimeError('Confirm or cancel the previous orientation first')
            if argument not in MODES:
                raise ValueError('Unsupported orientation')
            previous = current()
            token = uuid.uuid4().hex
            write('orientation-pending.json', {'token': token, 'previous': previous,
                  'mode': argument, 'deadline': time.time() + 25})
            subprocess.Popen([sys.executable, __file__, 'watchdog', token],
                             start_new_session=True, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                result = apply(argument)
            except Exception:
                apply(previous)
                (STATE / 'orientation-pending.json').unlink(missing_ok=True)
                raise
            return {**result, 'token': token}
        if command in ('confirm', 'cancel', 'expire'):
            if not pending or pending['token'] != argument:
                raise RuntimeError('Orientation preview already expired')
            if command == 'confirm' and time.time() < pending['deadline']:
                result = apply(pending['mode'])
                write('orientation.json', {'mode': pending['mode']})
            else:
                result = apply(pending['previous'])
            (STATE / 'orientation-pending.json').unlink(missing_ok=True)
            return result
        raise ValueError(command)


if __name__ == '__main__':
    command, *args = sys.argv[1:]
    if command == 'watchdog':
        time.sleep(25)
        command = 'expire'
    try:
        print(json.dumps(action(command, args[0] if args else None)))
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
