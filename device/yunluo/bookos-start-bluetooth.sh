#!/bin/sh
# Run as root inside the BookOS rootfs after the system D-Bus is available.
set -eu
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export PATH

MODULE=/usr/local/lib/bookos/modules/$(uname -r)/hci_vhci.ko
LOG=/var/log/bookos-bluetooth.log

exec >>"$LOG" 2>&1
echo "$(date -Iseconds) Bluetooth startup"

# Android starts the stock connectivity stack in parallel with BookOS. On a
# cold boot, opening STP while that initialization is still settling can make
# the first Linux management request wait forever. Manual restarts happen
# after this window and therefore do not need the delay.
if [ "${1:-}" = "--cold-boot" ]; then
    echo "Waiting for MediaTek connectivity cold-boot initialization"
    sleep 30
fi

# A launcher retry must not power-cycle a healthy controller.
if pgrep -f '[b]ookos-bt-bridge.py' >/dev/null 2>&1 && \
   pgrep -f '[/]usr/libexec/bluetooth/bluetoothd' >/dev/null 2>&1 && \
   /usr/bin/timeout 3 /usr/bin/bluetoothctl list 2>/dev/null | grep -q '^Controller '; then
    echo "Bluetooth already ready"
    exit 0
fi

if [ ! -e /dev/vhci ]; then
    test -f "$MODULE"
    /usr/sbin/insmod "$MODULE"
fi

pkill -f '[b]ookos-bt-bridge.py' 2>/dev/null || true
pkill -f '[/]usr/libexec/bluetooth/bluetoothd' 2>/dev/null || true
rm -f /run/bookos-bt-bridge.pid /run/bookos-bluetoothd.pid
rm -f /run/bookos-bt-hci-setup

# Closing /dev/stpbt asynchronously powers down WMT. Do not mistake the old
# VHCI index for the new controller while that teardown is still in flight.
count=0
while [ "$count" -lt 15 ] && [ -e /sys/class/bluetooth/hci0 ]; do
    sleep 1
    count=$((count + 1))
done
sleep 2

attempt=1
controller_ready=false
while [ "$attempt" -le 3 ]; do
    echo "Starting Bluetooth bridge attempt $attempt"
    nohup /usr/bin/python3 /usr/local/lib/bookos/bookos-bt-bridge.py \
        >>"$LOG" 2>&1 &
    echo $! >/run/bookos-bt-bridge.pid

    count=0
    while [ "$count" -lt 20 ]; do
        if kill -0 "$(cat /run/bookos-bt-bridge.pid)" 2>/dev/null && \
           [ -s /run/bookos-bt-hci-setup ]; then
            sleep 2
            controller_ready=true
            break
        fi
        sleep 1
        count=$((count + 1))
    done
    if [ "$controller_ready" = true ]; then
        break
    fi

    echo "Controller did not initialize; recycling the bridge"
    kill "$(cat /run/bookos-bt-bridge.pid)" 2>/dev/null || true
    count=0
    while [ "$count" -lt 10 ] && [ -e /sys/class/bluetooth/hci0 ]; do
        sleep 1
        count=$((count + 1))
    done
    sleep 5
    attempt=$((attempt + 1))
done
[ "$controller_ready" = true ]

nohup /usr/libexec/bluetooth/bluetoothd --nodetach \
    >>"$LOG" 2>&1 &
echo $! >/run/bookos-bluetoothd.pid

count=0
while [ "$count" -lt 15 ]; do
    if /usr/bin/timeout 3 /usr/bin/bluetoothctl list 2>/dev/null | \
       grep -q '^Controller '; then
        /usr/bin/timeout 3 /usr/bin/bluetoothctl system-alias BookOS >/dev/null
        echo "Bluetooth ready"
        exit 0
    fi
    sleep 1
    count=$((count + 1))
done
echo "Bluetooth daemon did not publish a controller" >&2
exit 1
