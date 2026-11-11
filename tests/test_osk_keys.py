import http.client
import importlib.util
import json
import shutil
import struct
import subprocess
import sys
import threading
import unittest
from http.server import HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
YUNLUO = ROOT / "device/yunluo"
MALIIT = YUNLUO / "maliit"
spec = importlib.util.spec_from_file_location("osk", YUNLUO / "bookos-osk-keys.py")
osk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(osk)

CTRL, SHIFT, ALT, C, LEFT = 29, 42, 56, 46, 105


class ParseCombo(unittest.TestCase):
    def test_accepts(self):
        self.assertEqual(osk.parse_combo("ctrl+shift+c"), ([CTRL, SHIFT], [C]))
        self.assertEqual(osk.parse_combo("alt+left"), ([ALT], [LEFT]))
        self.assertEqual(osk.parse_combo("C"), ([SHIFT], [C]))
        self.assertEqual(osk.parse_combo("ctrl+@"), ([CTRL, SHIFT], [3]))
        self.assertEqual(osk.parse_combo("ctrl++"), ([CTRL, SHIFT], [13]))
        self.assertEqual(osk.parse_combo("f12"), ([], [88]))

    def test_rejects(self):
        for bad in ("", "ctrl", "ctrl+alt+f1", "ctrl+alt+f12", "ctrl+alt+del", "sysrq", "ctrl+ğ", "a+b", "x" * 10):
            with self.assertRaises(ValueError, msg=bad):
                osk.parse_combo(bad)


class Events(unittest.TestCase):
    def test_tap_order_and_syn(self):
        out = []
        osk.Osk(out.append).tap([CTRL, SHIFT], [C])
        decoded = [struct.unpack("llHHi", e) for e in out]
        self.assertTrue(all(len(e) == struct.calcsize("llHHi") for e in out))
        keys = [(code, val) for _, _, t, code, val in decoded if t == osk.EV_KEY]
        self.assertEqual(keys, [(CTRL, 1), (SHIFT, 1), (C, 1), (C, 0), (SHIFT, 0), (CTRL, 0)])
        self.assertTrue(all(decoded[i + 1][2] == osk.EV_SYN for i in range(0, len(decoded), 2)))

    def test_release_all(self):
        out = []
        dev = osk.Osk(out.append)
        dev.down = [CTRL, C]
        dev.release_all()
        self.assertEqual([struct.unpack("llHHi", e)[3:] for e in out[::2]], [(C, 0), (CTRL, 0)])


class Http(unittest.TestCase):
    def setUp(self):
        self.out = []
        self.dev = osk.Osk(self.out.append)
        self.srv = HTTPServer(("127.0.0.1", 0), osk.make_handler(self.dev, osk.RateLimit(osk.MAX_EVENTS_PER_SEC)))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def call(self, method="POST", path="/k", body=b"ctrl+c", host=osk.HOST_HEADER, header="1", length=None):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_port)
        c.putrequest(method, path, skip_host=True)
        if host:
            c.putheader("Host", host)
        if header:
            c.putheader("X-BookOS-Kbd", header)
        c.putheader("Content-Length", str(len(body) if length is None else length))
        c.endheaders(body)
        r = c.getresponse()
        r.read()
        c.close()
        return r

    def test_ok_and_no_cors(self):
        r = self.call()
        self.assertEqual(r.status, 204)
        self.assertIsNone(r.getheader("Access-Control-Allow-Origin"))
        self.assertEqual(len(self.out), 8)

    def test_rejections(self):
        self.assertEqual(self.call(method="GET").status, 405)
        self.assertEqual(self.call(host="localhost:1").status, 403)
        self.assertEqual(self.call(header="").status, 403)
        self.assertEqual(self.call(body=b"x" * 65).status, 413)
        self.assertEqual(self.call(body=b"ctrl+alt+f1").status, 400)
        self.assertEqual(self.call(path="/other").status, 404)
        self.assertEqual(self.out, [])

    def test_releaseall(self):
        self.dev.down = [CTRL]
        self.assertEqual(self.call(path="/releaseall", body=b"").status, 204)
        self.assertEqual(self.dev.down, [])

    def test_rate_limit(self):
        now = [0.0]
        lim = osk.RateLimit(200, clock=lambda: now[0])
        self.assertTrue(lim.take(200))
        self.assertFalse(lim.take(1))
        now[0] += 0.5
        self.assertTrue(lim.take(100))
        self.assertFalse(lim.take(1))


class SelfTest(unittest.TestCase):
    def test_exit_zero(self):
        r = subprocess.run([sys.executable, "-I", str(YUNLUO / "bookos-osk-keys.py"), "--selftest"])
        self.assertEqual(r.returncode, 0)


class Pages(unittest.TestCase):
    """Pages.js is plain ES5 data, so evaluate it with node when available."""

    @classmethod
    def setUpClass(cls):
        node = shutil.which("node")
        if not node:
            raise unittest.SkipTest("node is not available")
        src = (MALIIT / "bookos/Pages.js").read_text(encoding="utf-8").replace(".pragma library", "")
        prog = src + "\nconsole.log(JSON.stringify(PAGES));"
        cls.pages = json.loads(subprocess.run([node, "-e", prog], capture_output=True, text=True,
                                              check=True, encoding="utf-8").stdout)

    def test_rows_are_13_units(self):
        for name, rows in self.pages.items():
            for row in rows:
                self.assertEqual(sum(k["w"] for k in row), 13, name)

    def test_turkish_letters_and_case(self):
        chars = {k["l"]: k["s"] for row in self.pages["abc"] for k in row if k["t"] == "char"}
        for c in "çğıiöşü":
            self.assertIn(c, chars)
        self.assertEqual(chars["i"], "İ")
        self.assertEqual(chars["ı"], "I")


class Wiring(unittest.TestCase):
    def test_qml_is_qt5_and_keeps_maliit_contract(self):
        qml = (MALIIT / "Keyboard.qml").read_text(encoding="utf-8")
        for needle in ('objectName: "fullScreenItem"', "MaliitGeometry.visibleRect", "property variant event_handler",
                       "import QtQuick 2.15", "import MaliitKeyboard 2.0"):
            self.assertIn(needle, qml)
        for path in MALIIT.glob("**/*.qml"):
            if path.name != "Keyboard_tr.qml":
                self.assertNotIn("QtGraphicalEffects", path.read_text(encoding="utf-8"))

    def test_session_starts_helper_only_if_installed(self):
        sh = (YUNLUO / "bookos-plasma-wayland-session.sh").read_text(encoding="utf-8")
        self.assertIn('[ -f "$OSK_KEYS" ]', sh)
        self.assertLess(sh.index("OSK_KEYS_PID=$!"), sh.index("startplasma-wayland &"))
        self.assertIn("OSK_KEYS_PID", sh[sh.index("trap "):])


if __name__ == "__main__":
    unittest.main()
