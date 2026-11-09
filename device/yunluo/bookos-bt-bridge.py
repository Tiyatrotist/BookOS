#!/usr/bin/python3
"""Bridge yunluo's MediaTek H4 character device to Linux VHCI."""

import os
import select
import signal
import time

STP = "/dev/stpbt"
VHCI = "/dev/vhci"
READY = "/run/bookos-bt-hci-setup"
running = True


def stop(_signal, _frame):
    global running
    running = False


def write_all(fd, data):
    view = memoryview(data)
    while view:
        try:
            count = os.write(fd, view)
        except BlockingIOError:
            select.select([], [fd], [], 1)
            continue
        if count <= 0:
            raise OSError("short HCI write")
        view = view[count:]


signal.signal(signal.SIGTERM, stop)
signal.signal(signal.SIGINT, stop)

stp = None
for attempt in range(60):
    try:
        stp = os.open(STP, os.O_RDWR | os.O_NONBLOCK)
        break
    except OSError as exc:
        print(f"STP open retry {attempt + 1}: {exc}", flush=True)
        time.sleep(0.5)
if stp is None:
    raise RuntimeError(f"unable to open {STP}")

vhci = os.open(VHCI, os.O_RDWR | os.O_NONBLOCK)
try:
    os.unlink(READY)
except FileNotFoundError:
    pass
# HCI_VENDOR_PKT followed by opcode 0 creates a primary VHCI controller.
write_all(vhci, bytes((0xFF, 0x00)))
print("BookOS MediaTek Bluetooth bridge opened", flush=True)

poller = select.poll()
poller.register(stp, select.POLLIN | select.POLLERR | select.POLLHUP)
poller.register(vhci, select.POLLIN | select.POLLERR | select.POLLHUP)

try:
    while running:
        for fd, event in poller.poll(1000):
            if event & (select.POLLERR | select.POLLHUP):
                raise OSError(f"HCI poll error fd={fd} event={event:x}")
            if not event & select.POLLIN:
                continue
            try:
                data = os.read(fd, 4096)
            except BlockingIOError:
                continue
            if not data:
                raise EOFError(f"HCI EOF fd={fd}")
            if fd == vhci:
                # VHCI returns its private creation acknowledgement once.
                if data[0] != 0xFF:
                    write_all(stp, data)
                continue

            # MTK_SOC2_2 advertises LMP Synchronization Train on feature page
            # 2 but returns Unknown HCI Command for opcode 0x0c77. Clearing
            # only that inconsistent capability lets Linux finish HCI setup.
            if len(data) >= 10 and data[:9] == bytes.fromhex(
                    "040e0e010410000202"):
                patched = bytearray(data)
                patched[9] &= ~0x04
                data = bytes(patched)
                print("Applied MTK LMP_SYNC_TRAIN capability quirk", flush=True)
            write_all(vhci, data)
            # This feature-page response is the last controller-specific
            # obstacle in Linux HCI setup. Publish readiness only after the
            # corrected event has reached VHCI, then let the launcher give the
            # remaining generic setup commands a short quiet period.
            if len(data) >= 10 and data[:9] == bytes.fromhex(
                    "040e0e010410000202"):
                with open(READY, "w", encoding="ascii") as marker:
                    marker.write("feature-page-2-patched\n")
finally:
    os.close(vhci)
    os.close(stp)
    try:
        os.unlink(READY)
    except FileNotFoundError:
        pass
    print("BookOS MediaTek Bluetooth bridge stopped", flush=True)
