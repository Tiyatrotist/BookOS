#!/usr/bin/python3 -I
"""Loopback key injector for the BookOS on-screen keyboard.

Maliit can only commit text, so Esc/Tab/arrows/F-keys and Ctrl/Alt chords go
through a uinput keyboard.  The QML posts `ctrl+shift+c` style combos to
127.0.0.1:47311; only a fixed whitelist of keys is ever injected.
"""
import http.server
import os
import signal
import struct
import sys
import threading
import time

PORT = 47311
HOST_HEADER = "127.0.0.1:%d" % PORT
MAX_BODY = 64
MAX_EVENTS_PER_SEC = 200

UI_SET_EVBIT, UI_SET_KEYBIT = 0x40045564, 0x40045565
UI_DEV_SETUP, UI_DEV_CREATE, UI_DEV_DESTROY = 0x405C5503, 0x5501, 0x5502
EV_SYN, EV_KEY = 0, 1

MODS = {"ctrl": 29, "control": 29, "shift": 42, "alt": 56, "meta": 125, "super": 125}
KEYS = {"esc": 1, "minus": 12, "equal": 13, "backspace": 14, "tab": 15, "enter": 28,
        "return": 28, "space": 57, "f11": 87, "f12": 88, "home": 102, "up": 103,
        "pgup": 104, "left": 105, "right": 106, "end": 107, "down": 108,
        "pgdn": 109, "ins": 110, "del": 111}
for _i, _c in enumerate("1234567890"):
    KEYS[_c] = 2 + _i
for _row, _first in (("qwertyuiop", 16), ("asdfghjkl", 30), ("zxcvbnm", 44)):
    for _i, _c in enumerate(_row):
        KEYS[_c] = _first + _i
for _i in range(10):
    KEYS["f%d" % (_i + 1)] = 59 + _i
# Single punctuation characters; the shifted row is the US-layout partner.
US_BASE = "-=[]\\;',./`"
US_BASE_CODES = (12, 13, 26, 27, 43, 39, 40, 51, 52, 53, 41)
US_SHIFT_DIGITS = "!@#$%^&*()"
US_SHIFT_PUNCT = '_+{}|:"<>?~'
CHAR_CODE = {c: k for c, k in zip(US_BASE, US_BASE_CODES)}
SHIFTED = {c: ("shift", str((i + 1) % 10)) for i, c in enumerate(US_SHIFT_DIGITS)}
SHIFTED.update({s: ("shift", b) for s, b in zip(US_SHIFT_PUNCT, US_BASE)})
KEYCODES = sorted(set(KEYS.values()) | set(MODS.values()))
F_KEYS = set(range(59, 69)) | {87, 88}


def parse_combo(text):
    """'ctrl+shift+c' -> ([modifier codes], [key code]); ValueError if not whitelisted."""
    if not isinstance(text, str) or not text:
        raise ValueError("empty combo")
    key = None
    if text.endswith("+"):  # the key itself is '+', i.e. shift+equal
        text, key = text[:-1], "+"
    names = [p for p in text.split("+") if p]
    if key is None:
        if not names:
            raise ValueError("no key")
        key = names.pop()
    mods = []

    def add(code):
        if code not in mods:
            mods.append(code)

    for name in names:
        if name.lower() not in MODS:
            raise ValueError("unknown modifier %r" % name)
        add(MODS[name.lower()])
    if len(key) == 1 and key in SHIFTED:
        add(MODS["shift"])
        key = SHIFTED[key][1]
    elif len(key) == 1 and key.isascii() and key.isupper():
        add(MODS["shift"])
    if len(key) == 1 and key in CHAR_CODE:
        code = CHAR_CODE[key]
    elif key.lower() in KEYS:
        code = KEYS[key.lower()]
    else:
        raise ValueError("unknown key %r" % key)
    # Ctrl+Alt+F1..F12 would switch VT and Ctrl+Alt+Del can reboot.
    if MODS["ctrl"] in mods and MODS["alt"] in mods and (code in F_KEYS or code == KEYS["del"]):
        raise ValueError("blocked chord")
    return mods, [code]


class Osk:
    """Writes key events through `write(bytes)`; owns the pressed-key list."""

    def __init__(self, write):
        self.write = write
        self.down = []

    def _emit(self, code, value):
        self.write(struct.pack("llHHi", 0, 0, EV_KEY, code, value))
        self.write(struct.pack("llHHi", 0, 0, EV_SYN, 0, 0))

    def tap(self, mods, keys):
        try:
            for code in mods + keys:
                self._emit(code, 1)
                self.down.append(code)
            for code in reversed(mods + keys):
                self._emit(code, 0)
                self.down.remove(code)
        finally:
            self.release_all()

    def release_all(self):
        while self.down:
            self._emit(self.down.pop(), 0)


class RateLimit:
    def __init__(self, per_sec, clock=time.monotonic):
        self.per_sec, self.clock = per_sec, clock
        self.tokens, self.stamp = float(per_sec), clock()

    def take(self, n):
        now = self.clock()
        self.tokens = min(self.per_sec, self.tokens + (now - self.stamp) * self.per_sec)
        self.stamp = now
        if self.tokens < n:
            return False
        self.tokens -= n
        return True


def make_handler(osk, limit):
    class Handler(http.server.BaseHTTPRequestHandler):
        timeout = 2  # a stalled client must not block the single-threaded server
        server_version = "bookos-osk"

        def log_message(self, *args):
            pass

        def reply(self, code):
            self.send_response(code)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def not_allowed(self):
            self.reply(405)

        do_GET = do_PUT = do_DELETE = do_HEAD = do_OPTIONS = do_PATCH = not_allowed

        def do_POST(self):
            if self.headers.get("Host") != HOST_HEADER or self.headers.get("X-BookOS-Kbd") != "1":
                return self.reply(403)
            try:
                length = int(self.headers.get("Content-Length", "0"))  # Qt XHR may omit it for an empty body
            except ValueError:
                return self.reply(400)
            if length > MAX_BODY:
                return self.reply(413)
            if length < 0:
                return self.reply(400)
            body = self.rfile.read(length)
            if self.path == "/releaseall":
                osk.release_all()
                return self.reply(204)
            if self.path != "/k":
                return self.reply(404)
            try:
                mods, keys = parse_combo(body.decode("ascii"))
            except (ValueError, UnicodeDecodeError):
                return self.reply(400)
            if not limit.take(2 * (len(mods) + len(keys))):
                return self.reply(429)
            osk.tap(mods, keys)
            self.reply(204)

    return Handler


def open_uinput():
    import fcntl  # Unix-only; imported here so the tests also run elsewhere
    fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
    fcntl.ioctl(fd, UI_SET_EVBIT, EV_KEY)
    for code in range(1, 249):
        fcntl.ioctl(fd, UI_SET_KEYBIT, code)
    # bus 6 = BUS_VIRTUAL, vendor 0x1209 (pid.codes open-source range)
    fcntl.ioctl(fd, UI_DEV_SETUP, struct.pack("<HHHH80sI", 6, 0x1209, 1, 0, b"BookOS OSK", 0))
    fcntl.ioctl(fd, UI_DEV_CREATE)
    time.sleep(0.3)  # let the compositor see the new device before the first event
    return fd


def selftest():
    assert parse_combo("ctrl+shift+c") == ([29, 42], [46])
    assert parse_combo("ctrl++") == ([29, 42], [13])
    assert parse_combo("left") == ([], [105])
    for bad in ("", "ctrl", "ctrl+alt+f1", "ctrl+alt+del", "sysrq", "a+b", "ctrl+é"):
        try:
            parse_combo(bad)
        except ValueError:
            continue
        raise AssertionError("accepted %r" % bad)
    out = []
    Osk(out.append).tap([29], [46])
    assert len(out) == 8 and all(len(e) == struct.calcsize("llHHi") for e in out)
    return 0


def main():
    if "--selftest" in sys.argv:
        return selftest()
    import fcntl
    fd = open_uinput()
    osk = Osk(lambda data: os.write(fd, data))
    server = http.server.HTTPServer(("127.0.0.1", PORT), make_handler(osk, RateLimit(MAX_EVENTS_PER_SEC)))

    def stop(*_):
        threading.Thread(target=server.shutdown).start()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        server.serve_forever()
    finally:
        osk.release_all()
        fcntl.ioctl(fd, UI_DEV_DESTROY)
        os.close(fd)
    return 0


if __name__ == "__main__":
    sys.exit(main())
