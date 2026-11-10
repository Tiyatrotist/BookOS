import importlib.util
from pathlib import Path
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('dpms_wayland', ROOT / 'device/yunluo/dpms_wayland.py')
d = importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)


class Stop(Exception):
    pass


class DpmsWatcherTests(unittest.TestCase):
    def run_states(self, states):
        """Feed a sequence of sysfs states; return how often restore() ran."""
        feed = iter(states)

        def read():
            try:
                return next(feed)
            except StopIteration:
                raise Stop
        with mock.patch.object(d, 'read_state', side_effect=read), \
             mock.patch.object(d.time, 'sleep'), \
             mock.patch.object(d, 'restore') as restore, \
             mock.patch('builtins.print'):
            with self.assertRaises(Stop):
                d.main()
        return restore.call_count

    def test_restores_only_on_off_to_on(self):
        self.assertEqual(self.run_states(['On', 'On', 'Off', 'Off', 'On', 'On']), 1)
        self.assertEqual(self.run_states(['On', 'Off', 'On', 'Off', 'On']), 2)
        self.assertEqual(self.run_states(['On', 'On', 'On']), 0)
        self.assertEqual(self.run_states(['Off', 'On']), 1)

    def test_unreadable_state_is_ignored(self):
        self.assertEqual(self.run_states(['On', 'Off', None, 'On']), 1)

    def test_uses_the_pinned_wrapper(self):
        self.assertEqual(d.RESTORE, ['sudo', '-n', '/usr/local/libexec/bookos/bookos-panel-restore'])


if __name__ == '__main__':
    unittest.main()
