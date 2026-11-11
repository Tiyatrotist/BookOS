import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

YUNLUO = Path(__file__).resolve().parents[1] / "device" / "yunluo"
SCRIPT = YUNLUO / "bookos-tablet-ux.sh"


class TabletUxTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = self.tmp / "home"
        (self.home / ".config").mkdir(parents=True)
        (self.home / ".config" / "kwinrc").write_text("orig\n")
        stubs = self.tmp / "stubs"
        stubs.mkdir()
        self.log = self.tmp / "log"
        # The write stub records how many backups existed at call time and
        # really mutates the file so rollback is observable.
        self._stub(stubs, "kwriteconfig6",
                   'echo "BK=$(ls "$HOME/.local/share/bookos/ux-backup" 2>/dev/null | wc -l) $*" >> "$LOG"\n'
                   'while [ $# -gt 0 ]; do [ "$1" = --file ] && f=$2; shift; done\n'
                   'echo changed >> "$HOME/.config/$f"\n')
        self._stub(stubs, "qdbus6", 'echo "qdbus6 $*" >> "$LOG"\n')
        self._stub(stubs, "kreadconfig6", "exit 0\n")
        self.env = {"HOME": str(self.home), "LOG": str(self.log),
                    "PATH": f"{stubs}:/usr/bin:/bin", "XDG_CONFIG_HOME": "",
                    "XDG_DATA_HOME": ""}
        del self.env["XDG_CONFIG_HOME"], self.env["XDG_DATA_HOME"]

    def _stub(self, d, name, body):
        p = d / name
        p.write_text("#!/bin/sh\n" + body)
        p.chmod(0o755)

    def run_ux(self, *args):
        return subprocess.run(["sh", str(SCRIPT), *args], env=self.env,
                              capture_output=True, text=True, check=True)

    def test_syntax(self):
        for f in (SCRIPT, YUNLUO / "install-ui.sh", YUNLUO / "bookos-plasma-wayland-session.sh"):
            subprocess.run(["dash", "-n", str(f)], check=True)

    def test_backup_before_first_write_and_rollback(self):
        self.run_ux()
        lines = [l for l in self.log.read_text().splitlines() if l.startswith("BK=")]
        self.assertTrue(lines)
        self.assertTrue(all(l.startswith("BK=1 ") for l in lines))
        self.assertIn("ButtonsOnRight IAX", self.log.read_text())
        self.assertIn("Placement Maximizing", self.log.read_text())
        self.assertIn("TabletMode on", self.log.read_text())
        self.assertIn("changed", (self.home / ".config" / "kwinrc").read_text())
        self.run_ux("--rollback")
        self.assertEqual((self.home / ".config" / "kwinrc").read_text(), "orig\n")
        self.assertFalse((self.home / ".config" / "breezerc").exists())

    def test_session_without_qdbus_does_not_fail(self):
        os.remove(self.tmp / "stubs" / "qdbus6")
        self.run_ux("--session")

    def test_session_calls_plasmashell_and_kwin(self):
        self.run_ux("--session")
        text = self.log.read_text()
        self.assertIn("evaluateScript", text)
        self.assertIn('p.height = (p.location === "bottom") ? 68 : 44', text)
        self.assertIn("org.kde.KWin /KWin reconfigure", text)

    def test_hooks(self):
        ui = (YUNLUO / "install-ui.sh").read_text()
        self.assertIn("runuser -u bookos -- /bin/sh /usr/local/lib/bookos/bookos-tablet-ux.sh", ui)
        self.assertIn('install -m 0755 "$SOURCE/bookos-tablet-ux.sh" /usr/local/lib/bookos/', ui)
        sess = (YUNLUO / "bookos-plasma-wayland-session.sh").read_text()
        self.assertIn("bookos-tablet-ux.sh --session", sess)


if __name__ == "__main__":
    unittest.main()
