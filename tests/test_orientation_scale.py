import importlib.util
import json
import unittest
from pathlib import Path
from unittest import mock

PATH = Path(__file__).resolve().parents[1] / "device/yunluo/orientation_wayland.py"
spec = importlib.util.spec_from_file_location("orientation_wayland", PATH)
ow = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ow)


class OrientationScaleTest(unittest.TestCase):
    def apply(self, mode):
        _, size, rotation = ow.MODES[mode]
        w, h = size.split("x")
        doc = {"outputs": [{"name": "DSI-1", "size": {"width": int(w), "height": int(h)},
                            "rotation": int(rotation), "currentModeId": "1",
                            "scale": ow.SCALE, "enabled": True}]}
        calls = []

        def fake_run(*args):
            calls.append(args)
            return json.dumps(doc) if args[:2] == ("kscreen-doctor", "-j") else ""

        with mock.patch.object(ow, "run", fake_run), \
                mock.patch.object(ow, "publish_orientation"):
            ow.apply(mode)
        return next(c for c in calls if c[0] == "kscreen-doctor" and c[1] != "-j")

    def test_scale_and_mode_every_orientation(self):
        for mode, (rot, _, _) in ow.MODES.items():
            args = self.apply(mode)
            self.assertIn(f"output.DSI-1.scale.{ow.SCALE}", args)
            self.assertIn("output.DSI-1.mode.1", args)
            self.assertIn(f"output.DSI-1.rotation.{rot}", args)

    def test_scale_matches_the_qpainter_shim(self):
        # The KWin shim and the session readiness check hard-code the scale.
        root = PATH.parents[2]
        shim = (root / "device/yunluo/kwin-qpainter-output-transform.cpp").read_text()
        session = (root / "device/yunluo/bookos-plasma-wayland-session.sh").read_text()
        self.assertIn(f"scale = {ow.SCALE}", shim)
        self.assertIn(f"Scale:.*{ow.SCALE}", session)

    def test_wrong_scale_readback_fails(self):
        doc = {"outputs": [{"name": "DSI-1", "size": {"width": 2000, "height": 1200},
                            "rotation": 8, "currentModeId": "1", "scale": ow.SCALE + 0.25, "enabled": True}]}
        with mock.patch.object(ow, "run", lambda *a: json.dumps(doc)), \
                mock.patch.object(ow, "publish_orientation"):
            with self.assertRaises(RuntimeError):
                ow.apply("landscape")


if __name__ == "__main__":
    unittest.main()
