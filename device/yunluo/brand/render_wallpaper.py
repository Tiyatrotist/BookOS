#!/usr/bin/env python3
"""Render the BookOS wallpaper package (dark + light) from tokens.json.

Usage: render_wallpaper.py [OUTDIR]       render into OUTDIR (default out/org.bookos.wallpaper)
       render_wallpaper.py --check [DIR]  validate a package; needs no PyQt6

The motif is the B∞kOS infinity: a few nested, very faint lemniscate lines
bleeding off the edges, one of them in orange. No text, so icons stay readable.
No randomness, so the output is reproducible on the same Qt build. PyQt6 is
imported lazily like render_bootanim.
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
        'Description': 'BookOS sonsuzluk işareti duvar kâğıdı',
        'Id': 'org.bookos.wallpaper',
        'License': 'GPL-2.0-or-later',
        'Name': 'BookOS',
        'Name[tr]': 'BookOS',
        'Version': '2.0',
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


def _logo():
    """Shared lemniscate code, imported by path (repo layout or installed bundle)."""
    for base in (HERE / 'logo', HERE / '..' / 'brand' / 'logo'):
        if (base / 'bookos_logo.py').is_file():
            sys.path.insert(0, str(base.resolve()))
            import bookos_logo
            return bookos_logo
    raise SystemExit('bookos_logo.py not found in brand/logo')


def paint(p, w, h, t, dark):
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QColor, QLinearGradient, QPen
    logo = _logo()
    grad = QLinearGradient(0, 0, 0, h)
    top, bottom = (t['bg.base'], t['bg.window']) if dark else (t['bg.raised'], t['bg.window'])
    grad.setColorAt(0, QColor(top))
    grad.setColorAt(1, QColor(bottom))
    p.fillRect(0, 0, w, h, grad)
    unit = max(2, min(w, h) // 300)
    base_w = max(w, h) * 0.95
    p.save()
    p.translate(w * 0.56, h * 0.5)
    p.rotate(-76 if h > w else -14)   # stands up on a portrait panel
    # (scale, colour, alpha, width in units): all low contrast; the orange ring is the accent.
    rings = (
        (1.00, t['border'], 255 if dark else 150, 1.0),
        (0.82, t['surface'], 120 if dark else 255, 1.0),
        (0.64, t['accent'], 70 if dark else 90, 2.0),
        (0.46, t['border'], 255 if dark else 150, 1.0),
        (0.28, t['surface'], 120 if dark else 255, 1.0),
    )
    p.setBrush(Qt.BrushStyle.NoBrush)
    for scale, color, alpha, width in rings:
        c = QColor(color)
        c.setAlpha(alpha)
        pen = QPen(c, unit * width)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.drawPath(logo.lemniscate_path(0, 0, base_w * scale, base_w * scale / 2.3, 96))
    p.restore()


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
        paint(p, w, h, themes[theme], theme == 'dark')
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
