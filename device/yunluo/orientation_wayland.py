#!/usr/bin/python3
"""KScreen orientation control for BookOS Plasma Wayland."""

import fcntl
import json
import os
from pathlib import Path
import subprocess


STATE = Path.home() / ".config/bookos"
OUTPUT = "DSI-1"
# Logical size = native / SCALE (landscape 1600x960); touch is unaffected.
# shortcut: kept at 1.25 because kwin-qpainter-output-transform.cpp and the
# session readiness check hard-code 1600x960/1.25; raise it to 1.5 only
# together with those (docs/mobile-ux-plan.md A6), validated on the device.
SCALE = 1.25
MODES = {
    "portrait": ("normal", "1200x2000", "1"),
    "portrait-inverted": ("inverted", "1200x2000", "4"),
    "landscape": ("right", "2000x1200", "8"),
    "landscape-left": ("left", "2000x1200", "2"),
}


def run(*args):
    completed = subprocess.run(
        args, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        timeout=12, env={**os.environ, "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"},
    )
    if completed.returncode:
        raise RuntimeError(completed.stderr.strip() or completed.stdout.strip() or
                           f"{args[0]} exited {completed.returncode}")
    return completed.stdout


def output_state():
    document = json.loads(run("kscreen-doctor", "-j"))
    output = next((item for item in document["outputs"]
                   if item["name"] == OUTPUT), None)
    if output is None:
        raise RuntimeError("DSI-1 is not available")
    return {
        "geometry": f'{output["size"]["width"]}x{output["size"]["height"]}',
        "rotation": str(output["rotation"]),
        "mode": output["currentModeId"],
        "scale": float(output["scale"]),
        "enabled": bool(output["enabled"]),
    }


def current():
    state = output_state()
    for name, (_, size, rotation) in MODES.items():
        if state["geometry"] == size and state["rotation"] == rotation:
            return name
    raise RuntimeError(f"Unsupported panel state: {state}")


def publish_orientation(mode):
    """Publish the software scanout transform before KScreen changes shape.

    KWin's QPainter backend begins repainting as soon as the output transform
    changes.  Publishing after the KScreen round trip lets one or more frames
    use the old transform with the new geometry, which can leave the MTK panel
    showing a torn or apparently colour-inverted frame.
    """
    STATE.mkdir(parents=True, exist_ok=True)
    temporary = STATE / "orientation-wayland.tmp"
    temporary.write_text(json.dumps({"mode": mode}) + "\n")
    temporary.replace(STATE / "orientation-wayland.json")


def apply(mode):
    rotation, size, expected = MODES[mode]
    # The LD_PRELOAD QPainter shim consumes this state synchronously while the
    # modeset is in progress, so it must lead the KScreen transaction.
    publish_orientation(mode)
    # Apply the native preferred panel mode, scale and transform atomically.
    # Rotation-only updates left KScreen's persistent mode at its 800x600
    # placeholder even while the compositor was actually scanning 1200x2000.
    run("kscreen-doctor", f"output.{OUTPUT}.enable",
        f"output.{OUTPUT}.mode.1", f"output.{OUTPUT}.scale.{SCALE}",
        f"output.{OUTPUT}.position.0,0",
        f"output.{OUTPUT}.rotation.{rotation}")
    state = output_state()
    if (not state["enabled"] or state["geometry"] != size or
            state["rotation"] != expected or state["mode"] != "1" or
            state["scale"] != SCALE):
        raise RuntimeError(f"Wayland display readback failed: {state}")
    # Keep the vendor COLOR/CCORR/GAMMA/PQ blocks in the neutral relay state
    # selected at session startup. This ioctl is idempotent and does not touch
    # panel calibration or persistent storage.
    run("sudo", "-n", "/usr/local/sbin/bookos-mtk-pq-bypass", "neutral")
    # The DRM QPainter swapchain keeps its native 1200x2000 allocation across
    # transform-only modesets. KWin can consequently reuse partial damage from
    # the previous orientation and leave stale, apparently inverted or noisy
    # pixels on the panel. Mapping and removing one opaque fullscreen surface
    # invalidates the complete logical output and repaints both buffers.
    run("/usr/local/lib/bookos/force-full-repaint.py")
    # The vendor panel callback can reset the physical light during a modeset.
    run("sudo", "-n", "/usr/local/libexec/bookos/bookos-panel-restore")
    return {"mode": mode, "resolution": size, "rotation": rotation}


def action(command, argument=None):
    STATE.mkdir(parents=True, exist_ok=True)
    with (STATE / "orientation-wayland.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if command == "status":
            return {"mode": current()}
        if command == "startup":
            return apply("landscape")
        if command == "automatic":
            previous = current()
            try:
                return apply(argument)
            except Exception:
                apply(previous)
                raise
        raise ValueError(command)


if __name__ == "__main__":
    import sys
    command, *arguments = sys.argv[1:]
    try:
        print(json.dumps(action(command, arguments[0] if arguments else None)))
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)
