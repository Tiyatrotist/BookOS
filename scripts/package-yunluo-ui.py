#!/usr/bin/env python3
"""Create a deterministic userspace overlay bundle, never a flashable image."""
import argparse
import gzip
import hashlib
import io
import os
from pathlib import Path
import re
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parents[1]
SERIAL_PATTERN = re.compile(r'[A-Za-z0-9]{8,32}')


def device_serial(root=ROOT):
    """Expected unit serial for the install gate, kept out of Git.

    Read from BOOKOS_DEVICE_SERIAL or the gitignored config/device.local.conf;
    a missing or malformed value aborts, so a bundle never ships without it.
    """
    serial = os.environ.get('BOOKOS_DEVICE_SERIAL', '').strip()
    local = root / 'config/device.local.conf'
    if not serial and local.is_file():
        for line in local.read_text().splitlines():
            key, sep, value = line.partition('=')
            if sep and key.strip() == 'BOOKOS_DEVICE_SERIAL':
                serial = value.strip().strip('"\'')
    if not SERIAL_PATTERN.fullmatch(serial):
        raise SystemExit(
            'missing or malformed device serial; set BOOKOS_DEVICE_SERIAL or '
            'create config/device.local.conf from config/device.local.conf.example')
    return serial


def build_version(root=ROOT):
    """Version stamp installed as VERSION in /etc/bookos-release.

    git describe plus the commit date (not the wall clock) keeps the bundle
    byte-identical for one commit. BOOKOS_VERSION overrides; 'unknown' without git.
    """
    forced = os.environ.get('BOOKOS_VERSION', '').strip()
    if forced:
        version = forced
    else:
        def git(*args):
            return subprocess.run(['git', '-C', str(root), *args], capture_output=True,
                                  text=True, check=True).stdout.strip()
        try:
            version = f"{git('describe', '--always', '--dirty')}-{git('log', '-1', '--format=%cd', '--date=format:%Y%m%d')}"
        except (OSError, subprocess.CalledProcessError):
            version = 'unknown'
    # The value lands in a shell-sourced key=value file: keep it inert.
    if not re.fullmatch(r'[A-Za-z0-9._+~-]{1,64}', version):
        raise SystemExit(f'refusing odd version string {version!r}')
    return version


# Bundle path -> (artefact under the repo root, script that produces it).
ARTEFACTS = {
    'lib/libbookos-kwin-transform.so': ('out/ui-shim/libbookos-kwin-transform.so',
                                        'scripts/build-yunluo-ui-shim.sh'),
    'lib/bookos-audio-bridge': ('out/ui-audio/bookos-audio-bridge',
                                'scripts/build-yunluo-audio-bridge.sh'),
    'lib/bookos-mtk-pq-bypass': ('out/ui-tools/bookos-mtk-pq-bypass',
                                 'scripts/build-yunluo-pq-tool.sh'),
    'lib/bookos-touch-bridge': ('out/ui-tools/bookos-touch-bridge',
                                'scripts/build-yunluo-touch-bridge.sh'),
    'lib/hci_vhci.ko': ('out/ui-modules/hci_vhci.ko',
                        'scripts/build-yunluo-vhci-module.sh'),
}


def package(destination, root=ROOT):
    source = root / 'device/yunluo'
    files = {p.relative_to(source).as_posix(): p.read_bytes()
             for p in sorted(source.rglob('*'))
             if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc'}
    for name, (artefact, builder) in ARTEFACTS.items():
        path = root / artefact
        if not path.is_file():
            raise SystemExit(f'missing {artefact}; run {builder} first')
        files[name] = path.read_bytes()
    files['VERSION'] = (build_version(root) + '\n').encode()
    files['device-serial'] = (device_serial(root) + '\n').encode()
    files['SHA256SUMS'] = ''.join(
        f'{hashlib.sha256(data).hexdigest()}  {name}\n'
        for name, data in files.items()).encode()
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open('wb') as output:
        with gzip.GzipFile(fileobj=output, mode='wb', filename='', mtime=0) as compressed:
            with tarfile.open(fileobj=compressed, mode='w') as archive:
                for name, data in sorted(files.items()):
                    entry = tarfile.TarInfo('yunluo-ui/' + name)
                    entry.size = len(data)
                    entry.mode = 0o755 if name.endswith('.sh') or '/bin/' in name or name.startswith('lib/bookos-') else 0o644
                    entry.mtime = entry.uid = entry.gid = 0
                    archive.addfile(entry, io.BytesIO(data))
    digest = hashlib.sha256(destination.read_bytes()).hexdigest()
    destination.with_suffix(destination.suffix + '.sha256').write_text(
        f'{digest}  {destination.name}\n')
    print(f'{digest}  {destination}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    package(parser.parse_args().output)
