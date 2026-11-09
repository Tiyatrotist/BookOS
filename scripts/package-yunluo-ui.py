#!/usr/bin/env python3
"""Create a deterministic userspace overlay bundle, never a flashable image."""
import argparse
import gzip
import hashlib
import io
import os
from pathlib import Path
import re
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


def package(destination):
    source = ROOT / 'device/yunluo'
    files = {str(p.relative_to(source)): p.read_bytes()
             for p in sorted(source.rglob('*'))
             if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc'}
    transform = ROOT / 'out/ui-shim/libbookos-kwin-transform.so'
    if not transform.is_file():
        raise SystemExit(
            'missing out/ui-shim/libbookos-kwin-transform.so; '
            'build the AArch64 QPainter transform shim first')
    files['lib/libbookos-kwin-transform.so'] = transform.read_bytes()
    audio_bridge = ROOT / 'out/ui-audio/bookos-audio-bridge'
    if not audio_bridge.is_file():
        raise SystemExit(
            'missing out/ui-audio/bookos-audio-bridge; '
            'build the yunluo tinyalsa FIFO bridge first')
    files['lib/bookos-audio-bridge'] = audio_bridge.read_bytes()
    pq_tool = ROOT / 'out/ui-tools/bookos-mtk-pq-bypass'
    if not pq_tool.is_file():
        raise SystemExit(
            'missing out/ui-tools/bookos-mtk-pq-bypass; '
            'run scripts/build-yunluo-pq-tool.sh first')
    files['lib/bookos-mtk-pq-bypass'] = pq_tool.read_bytes()
    vhci_module = ROOT / 'out/ui-modules/hci_vhci.ko'
    if not vhci_module.is_file():
        raise SystemExit(
            'missing out/ui-modules/hci_vhci.ko; '
            'run scripts/build-yunluo-vhci-module.sh first')
    files['lib/hci_vhci.ko'] = vhci_module.read_bytes()
    files['device-serial'] = (device_serial() + '\n').encode()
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
