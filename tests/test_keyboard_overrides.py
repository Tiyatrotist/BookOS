import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MALIIT = ROOT / "device/yunluo/maliit"
INSTALL = (ROOT / "device/yunluo/install-ui.sh").read_text(encoding="utf-8")
DEB = ROOT / "work/input-method-rc1/archives/maliit-keyboard_2.3.1-6+b2_arm64.deb"
CHANGED = {"keyboardHeightLandscape", "keyboardHeightPortrait", "fontSize"}


def stock(relpath):
    """Return a stock file from the deb, or skip when it cannot be extracted."""
    if not shutil.which("dpkg-deb") or not DEB.exists():
        raise unittest.SkipTest("dpkg-deb or the maliit deb is not available")
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["dpkg-deb", "-x", str(DEB), tmp], check=True)
        return (Path(tmp) / relpath).read_text(encoding="utf-8")


class KeyboardOverrides(unittest.TestCase):
    def test_tablet_json_only_three_keys_differ(self):
        mine = json.loads((MALIIT / "tablet.json").read_text(encoding="utf-8"))
        self.assertEqual(mine["keyboardHeightLandscape"], 0.455)
        self.assertEqual(mine["keyboardHeightPortrait"], 0.34)
        base = json.loads(stock("usr/share/maliit/keyboard2/devices/tablet.json"))
        self.assertEqual(mine["fontSize"], base["fontSize"] * 1.2)
        self.assertEqual(mine.keys(), base.keys())
        self.assertEqual({k for k in base if base[k] != mine[k]}, CHANGED)

    def test_tr_layout_keeps_stock_rows_and_adds_nav_row(self):
        base = stock("usr/lib/aarch64-linux-gnu/maliit/keyboard2/languages/tr/Keyboard_tr.qml")
        mine = (MALIIT / "Keyboard_tr.qml").read_text(encoding="utf-8")
        self.assertLessEqual(set(base.splitlines()), set(mine.splitlines()))
        for action in ("left", "right", "up", "down", "home", "end"):
            self.assertIn('action: "%s"' % action, mine)

    def test_install_backs_up_before_installing(self):
        for name in ("tablet.json", "Keyboard_tr.qml"):
            backup = INSTALL.index('"$BACKUP/maliit/%s"' % name)
            install = INSTALL.index('install -m 0644 "$SOURCE/maliit/%s"' % name)
            self.assertLess(backup, install)


if __name__ == "__main__":
    unittest.main()
