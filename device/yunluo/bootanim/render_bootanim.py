#!/usr/bin/env python3
"""Render the BookOS boot animation (Android bootanimation.zip) and KSplash art.

The B∞kOS logo itself is drawn by brand/logo/bookos_logo.py (shared with the wallpaper).

Usage: render_bootanim.py OUTDIR         render zip, logo.png, logo-geometry.js, preview.png
       render_bootanim.py --check ZIP    validate an existing zip (needs no PyQt6)

PyQt6 is imported lazily so the validator and its tests run anywhere.
"""
import math
import os
import re
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent

W = H = 720            # small centred canvas keeps the zip tiny; bootanim does not scale
FPS = 30
INTRO, LOOP = 36, 60   # frames: 1.2 s draw-in, then a 2 s seamless loop
DRAW = 30              # intro frame at which the infinity is fully drawn
BLACK = '#000000'
ORANGE = '#ff8a1f'     # progress line (accent)
LOGO_W = 560           # logo width in the 720 px canvas
BAR_Y = 470
MAX_ZIP = 3 * 1024 * 1024
ZIP_DATE = (1980, 1, 1, 0, 0, 0)   # fixed so the zip is byte-reproducible
PNG_MAGIC = b'\x89PNG\r\n\x1a\n'

# ---------------------------------------------------------------- validator


def check_zip(path):
    """Return a list of problems; empty means the zip is a valid bootanimation."""
    path = Path(path)
    try:
        zf = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as exc:
        return [f'cannot open zip: {exc}']
    errors = []
    with zf:
        infos = {i.filename: i for i in zf.infolist()}
        if path.stat().st_size > MAX_ZIP:
            errors.append('zip larger than 3 MB')
        for name, info in infos.items():
            if not name.endswith('/') and info.compress_type != zipfile.ZIP_STORED:
                errors.append(f'{name} is compressed (must be STORED)')
        if 'desc.txt' not in infos:
            return errors + ['desc.txt missing']
        lines = [l.strip() for l in zf.read('desc.txt').decode('ascii', 'replace').splitlines()
                 if l.strip()]
        head = lines[0].split() if lines else []
        if len(head) != 3 or not all(t.isdigit() for t in head) or 0 in map(int, head):
            return errors + ['desc.txt first line must be "<w> <h> <fps>"']
        if int(head[2]) > 30:
            errors.append('fps above 30')
        parts = []
        for line in lines[1:]:
            m = re.fullmatch(r'[pc] \d+ \d+ (\w+)(?: #[0-9A-Fa-f]{6})?', line)
            if m:
                parts.append(m.group(1))
            else:
                errors.append(f'bad desc.txt line: {line!r}')
        if not parts:
            errors.append('desc.txt lists no parts')
        for part in parts:
            frames = sorted(n for n in infos if n.startswith(part + '/') and not n.endswith('/'))
            if not frames:
                errors.append(f'{part}/ has no frames')
            elif frames != [f'{part}/{i:05d}.png' for i in range(len(frames))]:
                errors.append(f'{part}/ frames must be 00000.png.. with no gaps')
            elif not all(zf.read(n)[:8] == PNG_MAGIC for n in frames):
                errors.append(f'{part}/ contains a non-PNG frame')
    return errors

# ---------------------------------------------------------------- drawing


def _ease(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def _logo():
    """Import the shared logo module by path so the bundle layout works on the device."""
    for base in (HERE / '..' / 'brand' / 'logo', HERE / 'logo'):   # repo / installed bundle
        if (base / 'bookos_logo.py').is_file():
            sys.path.insert(0, str(base.resolve()))
            import bookos_logo
            return bookos_logo
    raise SystemExit('bookos_logo.py not found next to brand/ or bootanim/')


def draw_progress(p, phase, alpha):
    from PyQt6.QtCore import QRectF, Qt
    from PyQt6.QtGui import QColor
    track_w, seg = 320, 110
    x0 = (W - track_w) / 2
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 255, 255, int(34 * alpha)))
    p.drawRoundedRect(QRectF(x0, BAR_Y, track_w, 3), 1.5, 1.5)
    left = -seg + _ease(phase) * (track_w + seg)
    a, b = max(left, 0), min(left + seg, track_w)
    if b > a:
        c = QColor(ORANGE)
        c.setAlphaF(alpha)
        p.setBrush(c)
        p.drawRoundedRect(QRectF(x0 + a, BAR_Y, b - a, 3), 1.5, 1.5)


def frame(reveal, word, bar, phase, head=None):
    """One WxH frame. phase is the loop phase 0..1 (progress line), head the highlight position."""
    from PyQt6.QtGui import QColor, QImage, QPainter
    logo = _logo()
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(BLACK))
    p = QPainter(img)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
    lw, lh = logo.logo_size(LOGO_W)
    logo.draw_logo(p, (W - lw) / 2, 360 - lh / 2, LOGO_W, reveal=reveal, word=word,
                   slide=40, head=head)
    if bar > 0:
        draw_progress(p, phase, bar)
    p.end()
    return img


def png_bytes(img):
    from PyQt6.QtCore import QBuffer, QByteArray, QIODevice
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, 'PNG')
    return bytes(data)


def intro_frame(i):
    # The leading edge of the stroke is the bright head, so the draw-in flows into the loop.
    if i < DRAW:
        return frame(_ease(i / DRAW), _ease((i - 14) / 14), _ease((i - 22) / 12), 0.0)
    return frame(1, 1, _ease((i - 22) / 12), 0.0, head=(i - DRAW) / LOOP)


def loop_frame(i):
    # Starts where the intro stopped (head already 6 frames past the crossing).
    return frame(1, 1, 1, i / LOOP, head=((i + INTRO - DRAW) / LOOP) % 1)


def render_splash_art(outdir, logo):
    """logo.png (2x, transparent) and logo-geometry.js: what Splash.qml needs for the orbit."""
    from PyQt6.QtGui import QColor, QImage, QPainter
    pad, width = 40, 1200   # 2x px
    lw, lh = logo.logo_size(width)
    iw, ih = int(lw + 2 * pad), int(lh + 2 * pad)
    img = QImage(iw, ih, QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    p = QPainter(img)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
    logo.draw_logo(p, pad, pad, width)
    p.end()
    img.save(str(outdir / 'logo.png'))
    # Geometry in logical px (the image is shown at half size) for the QML PathAnimation.
    left, top, w, h = logo.infinity_box(pad / 2, pad / 2, width / 2)
    scaled = logo.infinity_centerline(pad / 2, pad / 2, width / 2)
    (outdir / 'logo-geometry.js').write_text(
        '// Generated by render_bootanim.py: infinity position inside logo.png (logical px).\n'
        '.pragma library\n'
        f'var imageWidth = {iw / 2:.1f}, imageHeight = {ih / 2:.1f};\n'
        f'var infinityWidth = {w:.1f}, infinityHeight = {h:.1f}, infinityLeft = {left:.1f}, '
        f'infinityTop = {top:.1f};\n'
        f'var path = "{scaled}";\n', encoding='utf-8')


def render(outdir):
    from PyQt6.QtGui import QImage, QPainter
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    logo = _logo()
    entries = [('desc.txt', f'{W} {H} {FPS}\np 1 0 part0\np 0 0 part1\n'.encode())]
    for i in range(INTRO):
        entries.append((f'part0/{i:05d}.png', png_bytes(intro_frame(i))))
    for i in range(LOOP):
        entries.append((f'part1/{i:05d}.png', png_bytes(loop_frame(i))))
    with zipfile.ZipFile(outdir / 'bootanimation.zip', 'w', zipfile.ZIP_STORED) as zf:
        for name, data in entries:   # fixed order and date: reproducible output
            info = zipfile.ZipInfo(name, ZIP_DATE)
            info.compress_type = zipfile.ZIP_STORED
            info.external_attr = 0o644 << 16
            info.create_system = 3   # default depends on the host OS
            zf.writestr(info, data)

    render_splash_art(outdir, logo)

    sheet = QImage(W * 3 // 2, H // 2, QImage.Format.Format_RGB32)
    p = QPainter(sheet)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    for n, img in enumerate((intro_frame(14), intro_frame(DRAW + 3), loop_frame(25))):
        p.drawImage(n * W // 2, 0, img.scaled(W // 2, H // 2))
    p.end()
    sheet.save(str(outdir / 'preview.png'))

    size = (outdir / 'bootanimation.zip').stat().st_size
    print(f'wrote {outdir}/bootanimation.zip ({size} bytes, {INTRO}+{LOOP} frames)')
    errors = check_zip(outdir / 'bootanimation.zip')
    if errors:
        raise SystemExit('generated zip failed validation: ' + '; '.join(errors))


def main(argv):
    if len(argv) == 3 and argv[1] == '--check':
        errors = check_zip(argv[2])
        for e in errors:
            print('FAIL:', e, file=sys.stderr)
        if not errors:
            print('OK')
        return 1 if errors else 0
    if len(argv) != 2 or argv[1].startswith('-'):
        print(__doc__, file=sys.stderr)
        return 2
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PyQt6.QtGui import QGuiApplication
    app = QGuiApplication(['render_bootanim'])   # noqa: F841 - fonts need an app instance
    render(argv[1])
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
