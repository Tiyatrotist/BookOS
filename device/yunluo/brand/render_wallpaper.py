#!/usr/bin/env python3
"""Render the BookOS wallpaper package (dark + light) from tokens.json.

Usage: render_wallpaper.py [OUTDIR]       render into OUTDIR (default out/org.bookos.wallpaper)
       render_wallpaper.py --check [DIR]  validate a package; needs no PyQt6

The motif is a page fold: two pages meeting at a spine under a single spark,
echoing the emblem. Only integer geometry and no randomness, so the output is
reproducible on the same Qt build. PyQt6 is imported lazily like render_bootanim.
"""
import json
import os
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIZES = ((2000, 1200), (1600, 960), (1200, 2000))
PREVIEW = (800, 480)
PNG_MAGIC = b'\x89PNG\r\n\x1a\n'
# Plasma picks contents/images for light and contents/images_dark for dark.
VARIANTS = (('images', 'light'), ('images_dark', 'dark'))
META = {
    'KPackageStructure': 'Wallpaper/Images',
    'KPlugin': {
        'Authors': [{'Name': 'BookOS'}],
        'Description': 'BookOS sayfa kıvrımı duvar kâğıdı',
        'Id': 'org.bookos.wallpaper',
        'License': 'GPL-2.0-or-later',
        'Name': 'BookOS',
        'Name[tr]': 'BookOS',
        'Version': '1.0',
    },
}


def check(pkg):
    """Return a list of problems; empty means the package is complete."""
    pkg = Path(pkg)
    errors = []
    try:
        meta = json.loads((pkg / 'metadata.json').read_text(encoding='utf-8'))
        if meta.get('KPlugin', {}).get('Id') != 'org.bookos.wallpaper':
            errors.append('metadata.json: wrong KPlugin.Id')
        if meta.get('KPackageStructure') != 'Wallpaper/Images':
            errors.append('metadata.json: wrong KPackageStructure')
    except (OSError, ValueError) as exc:
        errors.append(f'metadata.json unreadable: {exc}')
    files = [(f'contents/{d}/{w}x{h}.png', w, h) for d, _ in VARIANTS for w, h in SIZES]
    files.append(('contents/screenshot.png', *PREVIEW))
    for rel, w, h in files:
        try:
            head = (pkg / rel).read_bytes()[:24]
        except OSError:
            errors.append(f'{rel} missing')
            continue
        if head[:8] != PNG_MAGIC or head[12:16] != b'IHDR':
            errors.append(f'{rel} is not a PNG')
        elif struct.unpack('>II', head[16:24]) != (w, h):
            errors.append(f'{rel} is not {w}x{h}')
    return errors


def tokens():
    return json.loads((HERE / 'tokens.json').read_text(encoding='utf-8'))['themes']


def paint(p, w, h, t):
    from PyQt6.QtCore import Qt, QPointF
    from PyQt6.QtGui import QBrush, QColor, QLinearGradient, QPen, QPolygonF

    def pt(x, y):
        return QPointF(round(w * x), round(h * y))

    p.fillRect(0, 0, w, h, QColor(t['bg.base']))
    # Valley fold: the spine sits at 52% height, pages rise towards the sides.
    pages = (
        ([(0, .30), (.5, .52), (.5, 1.02), (0, 1.02)], t['bg.window'], t['bg.base']),
        ([(1, .30), (.5, .52), (.5, 1.02), (1, 1.02)], t['bg.raised'], t['bg.window']),
    )
    for poly, top, bottom in pages:
        grad = QLinearGradient(pt(.5, .3), pt(.5, 1.0))
        grad.setColorAt(0, QColor(top))
        grad.setColorAt(1, QColor(bottom))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(grad))
        p.drawPolygon(QPolygonF([pt(x, y) for x, y in poly]))
    unit = max(2, min(w, h) // 300)
    # Page-edge lines parallel to the top edges, faint like the emblem's page lines.
    edge = QColor(t['border'])
    edge.setAlpha(170)
    p.setPen(QPen(edge, unit))
    for i in (1, 2, 3):
        dy = .035 * i
        p.drawLine(pt(0, .30 + dy), pt(.5, .52 + dy))
        p.drawLine(pt(1, .30 + dy), pt(.5, .52 + dy))
    accent = QColor(t['accent'])
    accent.setAlpha(110)
    p.setPen(QPen(accent, unit * 2))
    p.drawLine(pt(.5, .52), pt(.5, 1.02))
    accent.setAlpha(200)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(accent)
    r = max(4, min(w, h) // 90)
    p.drawEllipse(pt(.5, .40), r, r)


def render(outdir):
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QImage, QPainter
    outdir = Path(outdir)
    themes = tokens()

    def image(w, h, theme):
        img = QImage(w, h, QImage.Format.Format_RGB32)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint(p, w, h, themes[theme])
        p.end()
        return img

    (outdir / 'contents').mkdir(parents=True, exist_ok=True)
    (outdir / 'metadata.json').write_text(
        json.dumps(META, ensure_ascii=False, indent=4, sort_keys=True) + '\n', encoding='utf-8')
    for sub, theme in VARIANTS:
        (outdir / 'contents' / sub).mkdir(parents=True, exist_ok=True)
        for w, h in SIZES:
            image(w, h, theme).save(str(outdir / 'contents' / sub / f'{w}x{h}.png'))
    prev = image(1600, 960, 'dark').scaled(
        *PREVIEW, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    prev.save(str(outdir / 'contents' / 'screenshot.png'))


if __name__ == '__main__':
    args = sys.argv[1:]
    if args[:1] == ['--check']:
        problems = check(args[1] if len(args) > 1 else HERE / 'out' / 'org.bookos.wallpaper')
        for line in problems:
            print(f'wallpaper: {line}', file=sys.stderr)
        sys.exit(1 if problems else 0)
    render(args[0] if args else HERE / 'out' / 'org.bookos.wallpaper')
