import gzip
import hashlib
import importlib.util
import io
import os
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('package_yunluo_ui', ROOT / 'scripts/package-yunluo-ui.py')
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)


def fake_root(tmp):
    root = Path(tmp)
    (root / 'device/yunluo/ui').mkdir(parents=True)
    (root / 'device/yunluo/install-ui.sh').write_text('#!/bin/sh\n')
    (root / 'device/yunluo/ui/orientation.py').write_text('print(1)\n')
    (root / 'device/yunluo/rootfs-overlay/usr/bin').mkdir(parents=True)
    (root / 'device/yunluo/rootfs-overlay/usr/bin/tool').write_text('x\n')
    (root / 'device/yunluo/__pycache__').mkdir()
    (root / 'device/yunluo/__pycache__/x.pyc').write_bytes(b'junk')
    for artefact, _ in p.ARTEFACTS.values():
        (root / artefact).parent.mkdir(parents=True, exist_ok=True)
        (root / artefact).write_bytes(artefact.encode())
    return root


def members(bundle):
    with tarfile.open(fileobj=io.BytesIO(gzip.decompress(bundle.read_bytes()))) as archive:
        return {m.name: (m.mode, archive.extractfile(m).read()) for m in archive.getmembers()}


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {'BOOKOS_DEVICE_SERIAL': 'TESTSERIAL123'})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_bundle_is_deterministic_and_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = fake_root(tmp)
            first, second = root / 'a.tar.gz', root / 'b.tar.gz'
            with mock.patch('builtins.print'):
                p.package(first, root)
                p.package(second, root)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            # Same-second runs would match anyway; pin the gzip header MTIME too.
            self.assertEqual(first.read_bytes()[4:8], b'\0\0\0\0')
            with tarfile.open(fileobj=io.BytesIO(gzip.decompress(first.read_bytes()))) as archive:
                for member in archive.getmembers():
                    self.assertEqual((member.mtime, member.uid, member.gid), (0, 0, 0), member.name)
            files = members(first)
            self.assertEqual(files['yunluo-ui/device-serial'][1], b'TESTSERIAL123\n')
            self.assertNotIn('yunluo-ui/__pycache__/x.pyc', files)
            for name in p.ARTEFACTS:
                self.assertIn('yunluo-ui/' + name, files)
            self.assertEqual(files['yunluo-ui/lib/bookos-touch-bridge'][0], 0o755)
            self.assertEqual(files['yunluo-ui/install-ui.sh'][0], 0o755)
            self.assertEqual(files['yunluo-ui/ui/orientation.py'][0], 0o644)
            self.assertEqual(files['yunluo-ui/rootfs-overlay/usr/bin/tool'][0], 0o755)
            self.assertEqual(files['yunluo-ui/lib/hci_vhci.ko'][0], 0o644)
            self.assertEqual(files['yunluo-ui/lib/libbookos-kwin-transform.so'][0], 0o644)
            sums = dict(reversed(line.split('  ')) for line in
                        files['yunluo-ui/SHA256SUMS'][1].decode().splitlines())
            for name, (_, data) in files.items():
                short = name.removeprefix('yunluo-ui/')
                if short != 'SHA256SUMS':
                    self.assertEqual(sums[short], hashlib.sha256(data).hexdigest(), short)

    def test_missing_artefact_names_its_build_script(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = fake_root(tmp)
            (root / 'out/ui-tools/bookos-touch-bridge').unlink()
            with self.assertRaisesRegex(SystemExit, 'build-yunluo-touch-bridge.sh'):
                p.package(root / 'x.tar.gz', root)


if __name__ == '__main__':
    unittest.main()
