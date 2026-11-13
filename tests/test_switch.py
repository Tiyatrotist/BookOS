import importlib.util
from pathlib import Path
import re
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
DEVICE = ROOT / 'device/yunluo'
SW = DEVICE / 'switch'
spec = importlib.util.spec_from_file_location('switchd', SW / 'bookos-switchd.py')
sd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sd)
UP, DOWN = sd.KEY_VOLUMEUP, sd.KEY_VOLUMEDOWN


def key(c, code, value, t):
    c.feed(1, code, value, t)


class ChordTest(unittest.TestCase):
    def test_both_held_two_seconds_fires_once(self):
        c = sd.Chord()
        key(c, UP, 1, 10.0)
        key(c, DOWN, 1, 10.3)
        self.assertFalse(c.poll(12.2))
        self.assertTrue(c.poll(12.3))
        self.assertFalse(c.poll(14.0))

    def test_release_resets(self):
        c = sd.Chord(cooldown=0)
        key(c, UP, 1, 10.0)
        key(c, DOWN, 1, 10.0)
        self.assertFalse(c.poll(11.9))
        key(c, DOWN, 0, 11.95)
        key(c, DOWN, 1, 12.0)
        self.assertFalse(c.poll(13.9))
        self.assertTrue(c.poll(14.0))
        key(c, UP, 0, 14.1)
        key(c, UP, 1, 15.0)
        self.assertTrue(c.poll(17.0))

    def test_cooldown_blocks_second_fire(self):
        c = sd.Chord(cooldown=30)
        key(c, UP, 1, 0.0)
        key(c, DOWN, 1, 0.0)
        self.assertTrue(c.poll(2.0))
        key(c, UP, 0, 3.0)
        key(c, UP, 1, 4.0)
        self.assertFalse(c.poll(10.0))
        self.assertTrue(c.poll(32.0))

    def test_single_key_and_other_keys_never_fire(self):
        c = sd.Chord()
        key(c, UP, 1, 0.0)
        key(c, 116, 1, 0.0)
        self.assertFalse(c.poll(100.0))

    def test_syn_dropped_clears_state(self):
        c = sd.Chord()
        key(c, UP, 1, 0.0)
        key(c, DOWN, 1, 0.0)
        c.feed(0, 3, 0, 1.0)
        self.assertFalse(c.poll(5.0))


class WrapperTest(unittest.TestCase):
    text = (DEVICE / 'libexec/bookos-switch').read_text()

    def run_wrapper(self, *args):
        return subprocess.run(['sh', str(DEVICE / 'libexec/bookos-switch'), *args],
                              capture_output=True, text=True)

    def test_argument_validation(self):
        for bad in [(), ('x',), ('android', 'linux'), ('', ), ('android;id',), ('ANDROID',), ('durum',)]:
            self.assertEqual(self.run_wrapper(*bad).returncode, 64, bad)

    def test_sudoers_pins_exact_args(self):
        s = (DEVICE / 'rootfs-overlay/etc/sudoers.d/bookos').read_text()
        for arg in ('android', 'linux'):
            self.assertRegex(s, r'bookos-switch %s(,| *\n)' % arg)
        self.assertNotRegex(s, r'bookos-switch\s*[,\n]')


class ModeScriptTest(unittest.TestCase):
    def order(self, name, *needles):
        text = (SW / name).read_text()
        pos = [text.index(n) for n in needles]
        self.assertEqual(pos, sorted(pos), needles)

    def test_android_start_order(self):
        self.order('android_mode.sh', 'bookos-mtk-pq-bypass vendor', 'ctl.start vendor.hwcomposer-2-3',
                   'ctl.start pq-2-2', 'ctl.start surfaceflinger', 'ctl.start vendor.wifi_hal_legacy',
                   'ctl.restart "$SVC"', 'ctl.stop zygote_secondary', 'ctl.start zygote\n',
                   'ctl.start zygote_secondary')
        # zygote's onrestart set (init.zygote64.rc) must be replayed, netd above all.
        text = (SW / 'android_mode.sh').read_text()
        for svc in ('audioserver', 'cameraserver', 'media.tuner', 'netd', 'wificond', 'abort_fuse'):
            self.assertIn(svc, text)
        # The panel LED goes back to Android's lights HAL and returns to Linux.
        self.order('android_mode.sh', 'led-backlight', '/unbind', 'ctl.restart vendor.light-default',
                   'ctl.start vendor.hwcomposer-2-3')
        self.order('android_mode.sh', 'reap ||', 'drm_holders)', 'ctl.start vendor.audio-hal',
                   'ctl.start vendor.hwcomposer-2-3')

    def test_linux_is_an_orderly_reboot(self):
        # The live desktop restart raced the seat broker on the device; the way
        # back is a reboot, framework-orderly first, init as the fallback.
        self.order('linux_mode.sh', 'safe_sync', 'svc power reboot bookos-linux',
                   'sys.powerctl reboot,bookos-linux')
        wrapper = (DEVICE / 'libexec/bookos-switch').read_text()
        self.assertNotIn('bookos-gui.sh" ||', wrapper)

    def test_boot_monitor_not_rearmed(self):
        for f in SW.glob('*.sh'):
            self.assertNotRegex(f.read_text(), r'setprop\s+sys\.boot_completed')
        self.assertIn('!= 1', (SW / 'common.sh').read_text())

    def test_no_partition_or_slot_writes(self):
        files = [*(p for p in SW.iterdir() if p.is_file() and p.suffix != '.pyc'),
                 DEVICE / 'libexec/bookos-switch']
        bad = re.compile(r'\bdd\b|fastboot|bootctl|set-active|/dev/block/|slot_suffix\s*=|\bmkfs')
        for f in files:
            code = '\n'.join(l for l in f.read_text().splitlines() if not l.lstrip().startswith('#'))
            code = re.sub(r'"[^"\n]*getprop ro\.boot\.slot_suffix[^"\n]*"', '', code)
            self.assertIsNone(bad.search(code), f.name)


if __name__ == '__main__':
    unittest.main()
