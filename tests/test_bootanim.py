import importlib.util
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BOOTANIM = ROOT / 'device/yunluo/bootanim'
# PyQt6 is only imported inside the render functions, so this works without it.
spec = importlib.util.spec_from_file_location('render_bootanim', BOOTANIM / 'render_bootanim.py')
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)

PNG = r.PNG_MAGIC + b'rest'


def make_zip(path, compression=zipfile.ZIP_STORED, desc='8 8 30\np 1 0 part0\np 0 0 part1\n',
             frames=('part0/00000.png', 'part1/00000.png', 'part1/00001.png')):
    with zipfile.ZipFile(path, 'w') as zf:
        if desc is not None:
            zf.writestr(zipfile.ZipInfo('desc.txt', r.ZIP_DATE), desc, zipfile.ZIP_STORED)
        for name in frames:
            zf.writestr(zipfile.ZipInfo(name, r.ZIP_DATE), PNG, compression)
    return path


class CheckZipTests(unittest.TestCase):
    def check(self, **kw):
        with tempfile.TemporaryDirectory() as tmp:
            return r.check_zip(make_zip(Path(tmp) / 'b.zip', **kw))

    def test_valid_stored_zip_passes(self):
        self.assertEqual(self.check(), [])

    def test_deflated_zip_fails(self):
        self.assertTrue(any('STORED' in e for e in self.check(compression=zipfile.ZIP_DEFLATED)))

    def test_missing_desc_fails(self):
        self.assertIn('desc.txt missing', self.check(desc=None))

    def test_bad_desc_and_gaps_fail(self):
        self.assertTrue(self.check(desc='8 8\np 1 0 part0\n'))
        self.assertTrue(self.check(frames=('part0/00000.png', 'part1/00001.png')))
        self.assertTrue(self.check(frames=('part0/00000.png',)))   # part1 has no frames

    def test_unreadable_file_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / 'x.zip'
            bad.write_bytes(b'not a zip')
            self.assertTrue(r.check_zip(bad))


class InstallScriptTests(unittest.TestCase):
    def setUp(self):
        self.script = (BOOTANIM / 'install.sh').read_text()

    def test_has_rollback_and_symlink_guard(self):
        self.assertIn('--rollback', self.script)
        self.assertIn('[ -L "$P" ]', self.script)
        self.assertIn('--check', self.script)

    def test_install_ui_calls_it_non_fatally(self):
        ui = (ROOT / 'device/yunluo/install-ui.sh').read_text()
        self.assertIn('bootanim/install.sh" ||', ui)


if __name__ == '__main__':
    unittest.main()
