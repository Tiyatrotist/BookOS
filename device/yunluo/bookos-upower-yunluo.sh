#!/bin/sh
# Present yunluo's single physical battery once to UPower.

set -eu

BMS_TYPE=/sys/class/power_supply/bms/type
BATTERY_CAPACITY=/sys/class/power_supply/battery/capacity

if [ -r "$BMS_TYPE" ] && [ -r "$BATTERY_CAPACITY" ] && \
   [ "$(/usr/bin/cat "$BMS_TYPE")" = Battery ]; then
    /usr/bin/mkdir -p /run/bookos
    printf 'BMS\n' >/run/bookos/upower-bms-type
    exec /usr/bin/unshare --mount \
        /usr/local/lib/bookos/bookos-upower-yunluo-namespace.sh "$@"
fi

exec /usr/libexec/upowerd "$@"
