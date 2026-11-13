import pathlib
import unittest

YUNLUO = pathlib.Path(__file__).resolve().parents[1] / "device/yunluo"


class OldSplashRetiredTest(unittest.TestCase):
    def test_gui_does_not_run_old_splash(self):
        self.assertNotIn("boot-splash.py", (YUNLUO / "bookos-gui.sh").read_text())

    def test_old_plymouth_theme_is_gone_and_removed_on_install(self):
        self.assertFalse((YUNLUO / "plymouth").exists())
        ui = (YUNLUO / "install-ui.sh").read_text()
        self.assertNotIn("plymouth/install.sh", ui)
        self.assertIn('mv -f /usr/local/lib/bookos/boot-splash.py "$BACKUP/plymouth/"', ui)


if __name__ == "__main__":
    unittest.main()
