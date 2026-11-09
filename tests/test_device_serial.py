import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('package_yunluo_ui', ROOT / 'scripts/package-yunluo-ui.py')
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)


def env_without_serial():
    return {k: v for k, v in os.environ.items() if k != 'BOOKOS_DEVICE_SERIAL'}


class DeviceSerialGateTests(unittest.TestCase):
    def test_env_value_is_used(self):
        with mock.patch.dict(os.environ, {'BOOKOS_DEVICE_SERIAL': 'TESTSERIAL123'}):
            self.assertEqual(p.device_serial(Path('/nonexistent')), 'TESTSERIAL123')

    def test_placeholder_and_malformed_values_fail_closed(self):
        for bad in ('<DEVICE_SERIAL>', 'short', 'A B C D E F G H', 'x' * 33, '"; reboot'):
            with mock.patch.dict(os.environ, {'BOOKOS_DEVICE_SERIAL': bad}):
                with self.assertRaises(SystemExit, msg=bad):
                    p.device_serial(Path('/nonexistent'))

    def test_local_conf_is_read_when_env_unset(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, env_without_serial(), clear=True):
            (Path(tmp) / 'config').mkdir()
            (Path(tmp) / 'config/device.local.conf').write_text('# c\nBOOKOS_DEVICE_SERIAL="ABCD1234EF"\n')
            self.assertEqual(p.device_serial(Path(tmp)), 'ABCD1234EF')

    def test_missing_serial_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, env_without_serial(), clear=True):
            with self.assertRaises(SystemExit):
                p.device_serial(Path(tmp))


class SerialLeakGuardTests(unittest.TestCase):
    """The real serial lives only in the gitignored local config."""

    def test_no_committable_file_contains_the_local_serial(self):
        local = ROOT / 'config/device.local.conf'
        if not local.is_file():
            self.skipTest('no config/device.local.conf on this machine')
        with mock.patch.dict(os.environ, env_without_serial(), clear=True):
            serial = p.device_serial(ROOT).encode()
        try:
            listing = subprocess.run(['git', 'ls-files', '-co', '--exclude-standard', '-z'],
                                     cwd=ROOT, check=True, capture_output=True).stdout
        except (OSError, subprocess.CalledProcessError):
            self.skipTest('git is not available')
        leaks = [name for name in listing.decode().split('\0') if name
                 and (ROOT / name).is_file() and serial in (ROOT / name).read_bytes()]
        self.assertEqual(leaks, [])


if __name__ == '__main__':
    unittest.main()
