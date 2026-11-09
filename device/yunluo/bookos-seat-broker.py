#!/usr/bin/python3
"""Minimal logind-compatible device broker for the BookOS Android PID-1 runtime.

This implements only the API KWin 6.3 uses to acquire the already allowlisted
DRM and input devices. It does not emulate user management, suspend, VT
switching, or any other logind functionality.
"""

import asyncio
import logging
import os
import re
import signal
from pathlib import Path

from dbus_next import BusType
from dbus_next.aio import MessageBus
from dbus_next.constants import PropertyAccess
from dbus_next.errors import DBusError
from dbus_next.service import ServiceInterface, dbus_property, method


SERVICE = "org.freedesktop.login1"
MANAGER_PATH = "/org/freedesktop/login1"
SESSION_PATH = "/org/freedesktop/login1/session/bookos"
SEAT_PATH = "/org/freedesktop/login1/seat/seat0"
BOOTCONFIG = Path("/proc/bootconfig")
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
    data = BOOTCONFIG.read_text()
    required = (
        f'androidboot.serialno = "{expected_serial()}"',
        'androidboot.product.hardware.sku = "yunluo"',
        'androidboot.slot_suffix = "_a"',
        'androidboot.verifiedbootstate = "orange"',
    )
    if any(item not in data for item in required):
        raise SystemExit("BookOS seat broker device/slot gate failed")
    if "bookos.runtime=1" not in Path("/proc/cmdline").read_text():
        raise SystemExit("BookOS runtime marker is missing")


def path_for_device(major: int, minor: int) -> str:
    uevent = Path(f"/sys/dev/char/{major}:{minor}/uevent")
    if not uevent.is_file():
        raise DBusError("org.freedesktop.login1.NoSuchDevice", "Unknown device")
    values = {}
    for line in uevent.read_text().splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            values[key] = value
    devname = values.get("DEVNAME", "")
    path = os.path.realpath("/dev/" + devname)
    allowed = path == "/dev/dri/card0" or path.startswith("/dev/input/event")
    if not allowed:
        raise DBusError("org.freedesktop.login1.AccessDenied", "Device is not allowlisted")
    return path


class Manager(ServiceInterface):
    def __init__(self) -> None:
        super().__init__("org.freedesktop.login1.Manager")

    @method()
    def GetSession(self, session_id: "s") -> "o":
        return SESSION_PATH


class Session(ServiceInterface):
    def __init__(self) -> None:
        super().__init__("org.freedesktop.login1.Session")
        self._fds = {}

    @method()
    def Activate(self):
        return None

    @method()
    def TakeControl(self, force: "b"):
        logging.info("TakeControl(force=%s)", force)
        return None

    @method()
    def ReleaseControl(self):
        self.close_all()
        return None

    @method()
    def TakeDevice(self, major: "u", minor: "u") -> "hb":
        key = (major, minor)
        fd = self._fds.get(key)
        if fd is None:
            path = path_for_device(major, minor)
            flags = os.O_CLOEXEC | os.O_NONBLOCK
            flags |= os.O_RDWR if path == "/dev/dri/card0" else os.O_RDONLY
            try:
                fd = os.open(path, flags)
            except OSError as exc:
                raise DBusError(
                    "org.freedesktop.login1.DeviceOpenFailed",
                    f"Could not open {path}: {exc}",
                ) from exc
            self._fds[key] = fd
            logging.info("TakeDevice(%s, %s) opened %s as fd %s", major, minor, path, fd)
        else:
            logging.info("TakeDevice(%s, %s) reused fd %s", major, minor, fd)
        return [fd, False]

    @method()
    def ReleaseDevice(self, major: "u", minor: "u"):
        fd = self._fds.pop((major, minor), None)
        if fd is not None:
            logging.info("ReleaseDevice(%s, %s) closed fd %s", major, minor, fd)
            os.close(fd)
        return None

    @method()
    def PauseDeviceComplete(self, major: "u", minor: "u"):
        return None

    @dbus_property(access=PropertyAccess.READ)
    def Active(self) -> "b":
        return True

    @dbus_property(access=PropertyAccess.READ)
    def Seat(self) -> "(so)":
        return ["seat0", SEAT_PATH]

    @dbus_property(access=PropertyAccess.READ)
    def VTNr(self) -> "u":
        return 0

    @dbus_property(access=PropertyAccess.READ)
    def LockedHint(self) -> "b":
        return False

    @dbus_property(access=PropertyAccess.READ)
    def IdleHint(self) -> "b":
        return False

    def close_all(self) -> None:
        for fd in self._fds.values():
            try:
                os.close(fd)
            except OSError:
                pass
        self._fds.clear()


class Seat(ServiceInterface):
    def __init__(self) -> None:
        super().__init__("org.freedesktop.login1.Seat")

    @method()
    def SwitchTo(self, terminal: "u"):
        return None


async def main() -> None:
    verify_device()
    bus = await MessageBus(bus_type=BusType.SYSTEM, negotiate_unix_fd=True).connect()
    session = Session()
    bus.export(MANAGER_PATH, Manager())
    bus.export(SESSION_PATH, session)
    bus.export(SEAT_PATH, Seat())
    await bus.request_name(SERVICE)

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)
    await stop.wait()
    session.close_all()
    bus.disconnect()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    asyncio.run(main())
