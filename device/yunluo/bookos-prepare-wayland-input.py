#!/usr/bin/python3
"""Publish yunluo's physical touchscreen to libinput without running udevd.

Android init owns /dev and does not run Debian's udev daemon, so libinput's
udev backend otherwise sees no ID_INPUT metadata.  This writes one ephemeral
/run database record for the physical Novatek touchscreen.  The X11-only
uinput bridge is deliberately not advertised to avoid duplicate touches.
"""

import os
from pathlib import Path
import re
import stat
import time


EVENT = Path("/dev/input/event4")
SYS_INPUT = Path("/sys/class/input/event4/device")
DB_DIR = Path("/run/udev/data")
SERIAL_FILES = (Path("/data/local/tmp/bookos-device-serial"),
                Path("/mnt/android-data/local/tmp/bookos-device-serial"))


def expected_serial() -> str:
    """Installed by install-ui.sh from the verified bundle; never stored in Git."""
    for path in SERIAL_FILES:
        try:
            serial = path.read_text().strip()
        except OSError:
            continue
        if serial:
            if not re.fullmatch(r"[A-Za-z0-9]{8,32}", serial):
                raise SystemExit("BookOS device serial file is malformed")
            return serial
    raise SystemExit("BookOS device serial file is missing")


def verify_device() -> None:
    bootconfig = Path("/proc/bootconfig").read_text()
    required = (
        f'androidboot.serialno = "{expected_serial()}"',
        'androidboot.product.hardware.sku = "yunluo"',
        'androidboot.slot_suffix = "_a"',
        'androidboot.verifiedbootstate = "orange"',
    )
    if any(item not in bootconfig for item in required):
        raise SystemExit("BookOS Wayland input device/slot gate failed")
    if "bookos.runtime=1" not in Path("/proc/cmdline").read_text():
        raise SystemExit("BookOS runtime marker is missing")


def main() -> None:
    verify_device()
    if (SYS_INPUT / "name").read_text().strip() != "NVTCapacitiveTouchScreen":
        raise SystemExit("Unexpected event4 input device")
    capabilities = (SYS_INPUT / "capabilities/abs").read_text().strip()
    if capabilities != "661800000000000":
        raise SystemExit(f"Unexpected touchscreen capabilities: {capabilities}")
    info = EVENT.stat()
    if not stat.S_ISCHR(info.st_mode):
        raise SystemExit("Touchscreen endpoint is not a character device")
    major, minor = os.major(info.st_rdev), os.minor(info.st_rdev)
    if (major, minor) != (13, 68):
        raise SystemExit(f"Unexpected touchscreen device number: {major}:{minor}")

    DB_DIR.mkdir(parents=True, exist_ok=True)
    record = DB_DIR / f"c{major}:{minor}"
    temp = record.with_suffix(".tmp")
    temp.write_text(
        f"I:{time.clock_gettime_ns(time.CLOCK_BOOTTIME) // 1000}\n"
        "E:ID_INPUT=1\n"
        "E:ID_INPUT_TOUCHSCREEN=1\n"
        "E:ID_SEAT=seat0\n"
        "E:WL_OUTPUT=DSI-1\n"
        "G:seat\n"
        "Q:seat\n"
        "V:1\n"
    )
    os.chmod(temp, 0o644)
    temp.replace(record)
    # The X11 compatibility bridge may have a stale record from development;
    # never expose both physical and synthetic touch devices to KWin.
    (DB_DIR / "c13:69").unlink(missing_ok=True)
    print(f"BookOS Wayland touchscreen metadata ready: {record}")


if __name__ == "__main__":
    main()
