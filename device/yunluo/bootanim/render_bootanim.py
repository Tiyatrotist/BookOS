#!/usr/bin/env python3
"""Render the BookOS boot animation (Android bootanimation.zip) and KSplash art.

Usage: render_bootanim.py OUTDIR         render zip, emblem.png, wordmark.png, preview.png
       render_bootanim.py --check ZIP    validate an existing zip (needs no PyQt6)

PyQt6 is imported lazily so the validator and its tests run anywhere.
"""
import math
import os
import re
import sys
import zipfile
from pathlib import Path

W = H = 720            # small centred canvas keeps the zip tiny; bootanim does not scale
FPS = 30
INTRO, LOOP = 54, 60   # frames; loop is 2 s so pulse and progress line repeat seamlessly
CYAN = '#4cc9f0'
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


def _book_paths():
    """Open book in a 400x400 box: two outlines meeting at the spine."""
    from PyQt6.QtGui import QPainterPath
    paths = []
    for s in (-1, 1):
        path = QPainterPath()
        path.moveTo(200, 316)
        path.cubicTo(200 + s * 50, 284, 200 + s * 108, 278, 200 + s * 152, 292)
        path.lineTo(200 + s * 152, 104)
        path.cubicTo(200 + s * 108, 90, 200 + s * 50, 96, 200, 128)
        path.lineTo(200, 316)
        paths.append(path)
    return paths


def draw_emblem(p, reveal, glow=0.0, shine=None):
    """Draw the emblem into a 400x400 box on painter p.

    reveal 0..1 draws the strokes in; glow 0..1 strengthens a soft halo; shine
    (0..1, or None) moves a white highlight along the outline.
    """
    from PyQt6.QtCore import Qt, QPointF
    from PyQt6.QtGui import QColor, QPen
    if reveal <= 0:
        return
    width = 12.0
    p.setBrush(Qt.BrushStyle.NoBrush)
    for path in _book_paths():
        length = path.length()
        halo = QColor(CYAN)
        halo.setAlphaF(0.10 + 0.22 * glow)
        for pen_w, color in ((width + 14, halo), (width, QColor(CYAN))):
            pen = QPen(color, pen_w)
            pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            if reveal < 1:   # dash trick: one dash of reveal*length, then a long gap
                pen.setDashPattern([length * reveal / pen_w, length * 2 / pen_w])
            p.setPen(pen)
            p.drawPath(path)
        if shine is not None:
            seg = length * 0.14
            pen = QPen(QColor(255, 255, 255, int(235 * math.sin(math.pi * shine))), width)
            pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            pen.setDashPattern([seg / width, (length - seg) / width])
            pen.setDashOffset(((length - shine * length) % length) / width)
            p.setPen(pen)
            p.drawPath(path)
    # Page lines and the spark above the spine appear once the outline is done.
    fade = _ease((reveal - 0.85) / 0.15)
    if fade > 0:
        lines = QColor('#a9b0be')
        lines.setAlpha(int(150 * fade))
        pen = QPen(lines, 7)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        for s in (-1, 1):
            for i, y in enumerate((160, 198, 236)):
                p.drawLine(QPointF(200 + s * 30, y), QPointF(200 + s * (112 - 14 * i), y))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, int(255 * fade * (0.7 + 0.3 * glow))))
        p.drawEllipse(QPointF(200, 62), 9 + 3 * glow, 9 + 3 * glow)


def draw_wordmark(p, w, h, alpha=1.0):
    from PyQt6.QtCore import Qt, QRectF
    from PyQt6.QtGui import QColor, QFont, QFontMetricsF
    font = QFont()
    font.setFamilies(['Noto Sans', 'DejaVu Sans'])
    font.setPixelSize(int(h * 0.72))
    font.setWeight(QFont.Weight.DemiBold)
    font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 3)
    p.setFont(font)
    fm = QFontMetricsF(font)
    x = (w - fm.horizontalAdvance('BookOS')) / 2
    for text, color in (('Book', QColor('#eef1f6')), ('OS', QColor(CYAN))):
        color.setAlphaF(alpha)
        p.setPen(color)
        adv = fm.horizontalAdvance(text)
        p.drawText(QRectF(x, 0, adv + 4, h),
                   int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), text)
        x += adv


def draw_progress(p, phase, alpha):
    from PyQt6.QtCore import QRectF, Qt
    from PyQt6.QtGui import QColor
    track_w, y, seg = 320, 596, 110
    x0 = (W - track_w) / 2
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 255, 255, int(34 * alpha)))
    p.drawRoundedRect(QRectF(x0, y, track_w, 4), 2, 2)
    left = -seg + _ease(phase) * (track_w + seg)
    a, b = max(left, 0), min(left + seg, track_w)
    if b > a:
        c = QColor(CYAN)
        c.setAlphaF(alpha)
        p.setBrush(c)
        p.drawRoundedRect(QRectF(x0 + a, y, b - a, 4), 2, 2)


def frame(reveal, word, bar, phase):
    """One WxH frame. phase is the loop phase 0..1, or None during the intro."""
    from PyQt6.QtGui import QColor, QImage, QPainter
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(0, 0, 0))
    p = QPainter(img)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
    glow = 0.5 - 0.5 * math.cos(2 * math.pi * phase) if phase is not None else 0.0
    p.save()
    p.translate(210, 70)
    p.scale(0.75, 0.75)
    draw_emblem(p, reveal, glow, phase)
    p.restore()
    if word > 0:
        p.save()
        p.translate(0, 430)
        draw_wordmark(p, W, 90, word)
        p.restore()
    if bar > 0:
        draw_progress(p, phase or 0.0, bar)
    p.end()
    return img


def png_bytes(img):
    from PyQt6.QtCore import QBuffer, QByteArray, QIODevice
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, 'PNG')
    return bytes(data)


def render(outdir):
    from PyQt6.QtGui import QColor, QImage, QPainter
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    entries = [('desc.txt', f'{W} {H} {FPS}\np 1 0 part0\np 0 0 part1\n'.encode())]
    for i in range(INTRO):   # stroke reveal ~1 s, then wordmark and bar fade in
        img = frame(_ease(i / 30), _ease((i - 26) / 18), _ease((i - 34) / 14), None)
        entries.append((f'part0/{i:05d}.png', png_bytes(img)))
    for i in range(LOOP):
        entries.append((f'part1/{i:05d}.png', png_bytes(frame(1, 1, 1, i / LOOP))))
    with zipfile.ZipFile(outdir / 'bootanimation.zip', 'w', zipfile.ZIP_STORED) as zf:
        for name, data in entries:   # fixed order and date: reproducible output
            info = zipfile.ZipInfo(name, ZIP_DATE)
            info.compress_type = zipfile.ZIP_STORED
            info.external_attr = 0o644 << 16
            info.create_system = 3   # default depends on the host OS
            zf.writestr(info, data)

    def transparent(w, h, paint):   # 2x PNGs for the KSplash QML
        img = QImage(w, h, QImage.Format.Format_ARGB32)
        img.fill(QColor(0, 0, 0, 0))
        p = QPainter(img)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        paint(p)
        p.end()
        return img

    def emblem(p):
        p.scale(1.5, 1.5)   # 400 box -> 600 px (= 300 logical px at 2x)
        draw_emblem(p, 1)
    transparent(600, 600, emblem).save(str(outdir / 'emblem.png'))
    transparent(600, 180, lambda p: draw_wordmark(p, 600, 180)).save(str(outdir / 'wordmark.png'))

    sheet = QImage(W * 3 // 2, H // 2, QImage.Format.Format_RGB32)
    p = QPainter(sheet)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    for n, img in enumerate((frame(_ease(14 / 30), 0, 0, None), frame(1, 1, 1, 0.0),
                             frame(1, 1, 1, 0.45))):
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
