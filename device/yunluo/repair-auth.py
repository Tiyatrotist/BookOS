#!/usr/bin/python3
"""Restore Debian PAM helper metadata lost in the development rootfs import.

Never changes passwords, PAM policy, group membership or desktop lock state.
"""
import datetime
import grp
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess


SERIAL_FILES = (Path('/data/local/tmp/bookos-device-serial'),
                Path('/mnt/android-data/local/tmp/bookos-device-serial'))


def expected_serial():
    """Installed by install-ui.sh from the verified bundle; never stored in Git."""
    for path in SERIAL_FILES:
        try:
            serial = path.read_text().strip()
        except OSError:
            continue
        if serial:
            if not re.fullmatch(r'[A-Za-z0-9]{8,32}', serial):
                raise SystemExit('BookOS device serial file is malformed')
            return serial
    raise SystemExit('BookOS device serial file is missing')


def main():
    # Device gates use SystemExit, not assert, so python3 -O cannot skip them.
    if os.geteuid() != 0:
        raise SystemExit('repair-auth must run as root')
    for key,value in {'ro.serialno':expected_serial(),
                      'ro.product.vendor.device':'yunluo',
                      'ro.boot.slot_suffix':'_a', 'ro.boot.flash.locked':'0'}.items():
        if subprocess.check_output(['/usr/sbin/chroot','/proc/1/root','/system/bin/getprop',key],text=True).strip() != value:
            raise SystemExit(f'BookOS device gate failed: {key}')
    if 'bookos.runtime=1' not in Path('/proc/cmdline').read_text():
        raise SystemExit('BookOS runtime marker is missing')
    shadow_group=grp.getgrnam('shadow')
    assert shadow_group.gr_gid == 42 and not shadow_group.gr_mem
    version=subprocess.check_output(['dpkg-query','-W','-f=${Version}','libpam-modules-bin'],text=True).strip()
    assert version == '1.7.0-5', 'Revalidate package metadata for a different PAM version'
    helper=Path('/usr/sbin/unix_chkpwd')
    checksums=Path('/var/lib/dpkg/info/libpam-modules-bin.md5sums').read_text().splitlines()
    checksum=next(line.split()[0] for line in checksums if line.split()[-1] == 'usr/sbin/unix_chkpwd')
    assert hashlib.md5(helper.read_bytes()).hexdigest() == checksum, 'PAM helper differs from package'
    shadow=Path('/etc/shadow')
    desired={helper:(0,42,0o2755),shadow:(0,42,0o640)}
    before={p:(p.stat().st_uid,p.stat().st_gid,p.stat().st_mode&0o7777) for p in desired}
    assert before[helper] in ((0,0,0o2755),(0,42,0o2755))
    assert before[shadow] in ((0,0,0o600),(0,42,0o640))
    if before == desired:
        print('Debian PAM ownership and modes already correct');return
    # Preserve metadata, not extra copies of account/password records.
    backup=Path('/var/backups/bookos-ui')/('pam-metadata-'+datetime.datetime.now().strftime('%Y%m%dT%H%M%S'))
    backup.mkdir(mode=0o700,parents=True)
    (backup/'before.json').write_text(json.dumps({str(p):v for p,v in before.items()},indent=2)+'\n')
    hashes={p:hashlib.sha256(p.read_bytes()).digest() for p in desired}
    try:
        for path,(uid,gid,mode) in desired.items():
            os.chown(path,uid,gid)
            path.chmod(mode)  # chown may clear the helper's setgid bit
        for path,state in desired.items():
            stat=path.stat()
            assert (stat.st_uid,stat.st_gid,stat.st_mode&0o7777) == state
            assert hashlib.sha256(path.read_bytes()).digest() == hashes[path]
    except Exception:
        for path,(uid,gid,mode) in before.items():
            os.chown(path,uid,gid);path.chmod(mode)
        raise
    print('Restored root:shadow 2755 PAM helper and root:shadow 0640 password database; contents unchanged.')
    print('Metadata rollback record:',backup)


if __name__ == '__main__':main()
