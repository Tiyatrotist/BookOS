import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'device/yunluo/ui'))
from power_keys import PowerKeys  # noqa: E402


def press(k, t):
    return k.feed(1, 116, 1, t)


def release(k, t):
    return k.feed(1, 116, 0, t)


class PowerKeysTest(unittest.TestCase):
    def test_short_press_toggles(self):
        k = PowerKeys()
        self.assertIsNone(press(k, 10.0))
        self.assertEqual(release(k, 10.3), 'toggle')

    def test_long_press_menu_no_toggle(self):
        k = PowerKeys()
        press(k, 10.0)
        self.assertEqual(k.fire(), 'menu')
        self.assertIsNone(release(k, 11.5))

    def test_late_timer_long_press_no_toggle(self):
        k = PowerKeys()
        press(k, 10.0)
        self.assertIsNone(release(k, 11.3))

    def test_double_short_press_one_toggle(self):
        k = PowerKeys()
        press(k, 10.0)
        self.assertEqual(release(k, 10.1), 'toggle')
        press(k, 10.3)
        self.assertIsNone(release(k, 10.4))
        press(k, 11.0)
        self.assertEqual(release(k, 11.1), 'toggle')

    def test_syn_dropped_resets(self):
        k = PowerKeys()
        press(k, 10.0)
        k.feed(0, 3, 0, 10.1)
        self.assertIsNone(k.fire())
        self.assertIsNone(release(k, 10.2))

    def test_other_keys_ignored(self):
        k = PowerKeys()
        self.assertIsNone(k.feed(1, 30, 1, 1.0))
        self.assertIsNone(k.feed(1, 30, 0, 1.1))


if __name__ == '__main__':
    unittest.main()
