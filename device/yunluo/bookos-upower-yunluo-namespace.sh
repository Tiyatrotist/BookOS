#!/bin/sh
# Executed in a private mount namespace created by bookos-upower-yunluo.sh.

set -eu

/usr/bin/mount --make-rprivate /
/usr/bin/mount --bind /run/bookos/upower-bms-type \
    /sys/class/power_supply/bms/type
exec /usr/libexec/upowerd "$@"
