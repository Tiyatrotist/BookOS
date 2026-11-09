#!/bin/sh
set -eu

pkill -TERM -f '/usr/local/lib/bookos/bookos-seat-broker.py' 2>/dev/null || true
sleep 1
rm -f /run/bookos-seat-broker.pid
: > /tmp/bookos-seat-broker.log
/usr/bin/nohup /usr/bin/python3 /usr/local/lib/bookos/bookos-seat-broker.py \
    >>/tmp/bookos-seat-broker.log 2>&1 &
pid=$!
echo "$pid" >/run/bookos-seat-broker.pid

count=0
while [ "$count" -lt 30 ]; do
    if /usr/bin/busctl --system list 2>/dev/null | \
       /usr/bin/grep -q '^org.freedesktop.login1 '; then
        echo "BookOS seat broker ready pid=$pid"
        exit 0
    fi
    kill -0 "$pid" 2>/dev/null || break
    sleep 0.2
    count=$((count + 1))
done

cat /tmp/bookos-seat-broker.log >&2 || true
exit 81
