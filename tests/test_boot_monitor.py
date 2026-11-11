import pathlib
import unittest

GUI = pathlib.Path(__file__).resolve().parents[1] / "device/yunluo/bookos-gui.sh"


class BootMonitorTest(unittest.TestCase):
    def test_boot_completed_is_set_after_desktop_ready_and_before_ready_file(self):
        text = GUI.read_text()
        mark = text.index("setprop sys.boot_completed 1")
        # Only on the healthy path: after the failure exit and the commit, before ready is announced.
        self.assertGreater(mark, text.index("exit 46"))
        self.assertGreater(mark, text.index("vdc checkpoint commitChanges"))
        self.assertLess(mark, text.index(">/data/local/tmp/bookos-gui.ready"))


if __name__ == "__main__":
    unittest.main()
