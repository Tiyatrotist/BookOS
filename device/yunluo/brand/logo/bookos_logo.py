"""Shared drawing code for the BookOS logo "B∞kOS".

The two o's of "BookOS" are replaced by ONE continuous orange lemniscate (an
infinity sign) as wide as 'oo' and as tall as the x-height. In motion the
infinity is never static: a bright head with a fading tail keeps re-tracing it.

Used by render_bootanim.py and render_wallpaper.py (they import this file by
path). Everything is sized in a reference box and scaled, so any width works.
Only lemniscate_points() is Qt-free (and unit-tested); the rest needs PyQt6
and, for text metrics, an existing QGuiApplication.
"""
import math

ORANGE_LIGHT = '#ff8a1f'   # gradient start (brand.orange.light)
ORANGE_DEEP = '#e8590c'    # gradient end (brand.orange.deep)
WHITE = '#f1f3f5'          # wordmark (logo.white)
FONTS = ['Noto Sans', 'DejaVu Sans']
REF = 200.0                # reference font size in px
STROKE = 0.26              # stroke width as a fraction of the x-height
_Y_NORM = math.sqrt(2) / 4  # max |y| of the unit Bernoulli lemniscate


def lemniscate_points(cx, cy, w, h, n=64):
    """n points of a closed lemniscate fitted to a w x h centre-line box.

    Bernoulli's x = cos t / (1 + sin^2 t), y = sin t cos t / (1 + sin^2 t),
    stretched so the box is exactly w x h (o's are rounder than the pure curve).
    Point 0 is the centre crossing, so a travelling head can loop seamlessly.
    """
    pts = []
    for i in range(n):
        t = math.pi / 2 + 2 * math.pi * i / n
        d = 1 + math.sin(t) ** 2
        pts.append((cx + (w / 2) * math.cos(t) / d,
                    cy + (h / 2) * math.sin(t) * math.cos(t) / d / _Y_NORM))
    return pts


def _cubics(pts):
    """Closed Catmull-Rom spline through pts as (c1, c2, end) cubic segments."""
    n = len(pts)
    for i in range(n):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        yield ((p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6),
               (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6), p2)


def lemniscate_path(cx, cy, w, h, n=64):
    """Smooth closed QPainterPath starting at the crossing."""
    from PyQt6.QtGui import QPainterPath
    pts = lemniscate_points(cx, cy, w, h, n)
    path = QPainterPath()
    path.moveTo(*pts[0])
    for c1, c2, end in _cubics(pts):
        path.cubicTo(*c1, *c2, *end)
    return path


def lemniscate_svg(cx, cy, w, h, n=32):
    """The same curve as an SVG path string (Qt-free; used by the splash geometry)."""
    pts = lemniscate_points(cx, cy, w, h, n)
    f = lambda v: f'{v:.1f}'.rstrip('0').rstrip('.')  # noqa: E731
    out = [f'M{f(pts[0][0])} {f(pts[0][1])}']
    out += ['C' + ' '.join(f(v) for pt in seg for v in pt) for seg in _cubics(pts)]
    return ' '.join(out) + 'Z'


def _font(px=REF):
    from PyQt6.QtGui import QFont
    f = QFont()
    f.setFamilies(FONTS)
    f.setPixelSize(int(px))
    f.setWeight(QFont.Weight.Black)   # falls back to Bold where no Black face exists
    return f


def _infinity(cx, cy, outer_w, outer_h):
    """(path, stroke width) whose OUTER stroke edge fills outer_w x outer_h."""
    sw = STROKE * outer_h
    return lemniscate_path(cx, cy, outer_w - sw, outer_h - sw), sw


def layout():
    """Reference geometry of the full logo (font px = REF), baseline at y = 0."""
    from PyQt6.QtGui import QFontMetricsF
    fm = QFontMetricsF(_font())
    adv_b = fm.horizontalAdvance('B')
    adv_oo = fm.horizontalAdvance('oo')
    lsb, rsb = fm.leftBearing('o'), fm.rightBearing('o')
    box = fm.tightBoundingRect('BkOS')
    return {
        'adv_b': adv_b, 'adv_oo': adv_oo,
        'inf_x': adv_b + lsb, 'inf_w': adv_oo - lsb - rsb, 'xh': fm.xHeight(),
        'width': adv_b + adv_oo + fm.horizontalAdvance('kOS'),
        'top': box.top(), 'bottom': box.bottom(),   # relative to the baseline
    }


def logo_size(width):
    """(width, height) of the visible full logo when drawn `width` wide."""
    lay = layout()
    return width, (lay['bottom'] - lay['top']) * width / lay['width']


def infinity_box(x, y, width):
    """(left, top, w, h) of the infinity's outer edge inside draw_logo(p, x, y, width)."""
    lay = layout()
    s = width / lay['width']
    return x + lay['inf_x'] * s, y - (lay['top'] + lay['xh']) * s, lay['inf_w'] * s, lay['xh'] * s


def infinity_centerline(x, y, width, n=32):
    """SVG path of the infinity's centre line in the same coordinates as infinity_box."""
    left, top, w, h = infinity_box(x, y, width)
    sw = STROKE * h
    return lemniscate_svg(left + w / 2, top + h / 2, w - sw, h - sw, n)


def mark_height(width):
    lay = layout()
    return width * lay['xh'] / lay['inf_w']


def _sub_path(path, a, b, per_unit=500):
    """Polyline along `path` from fraction a to b (may wrap past 1)."""
    from PyQt6.QtGui import QPainterPath
    n = max(2, int(abs(b - a) * per_unit))
    sub = QPainterPath(path.pointAtPercent(a % 1.0))
    for i in range(1, n + 1):
        sub.lineTo(path.pointAtPercent((a + (b - a) * i / n) % 1.0))
    return sub


def _highlight():
    from PyQt6.QtGui import QColor
    a, b = QColor(ORANGE_LIGHT), QColor(WHITE)
    return QColor((a.red() + 2 * b.red()) // 3, (a.green() + 2 * b.green()) // 3,
                  (a.blue() + 2 * b.blue()) // 3)


def _mix(a, b, f):
    from PyQt6.QtGui import QColor
    return QColor(*(round(x + (y - x) * f) for x, y in
                    ((a.red(), b.red()), (a.green(), b.green()), (a.blue(), b.blue()))))


def _pen(brush, sw, cap):
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QPen
    pen = QPen(brush, sw)
    pen.setCapStyle(cap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def _stroke(p, path, sw, x0, x1, reveal, head, tail, alpha):
    """Gradient stroke of the infinity, plus the renewing head/tail when head is set."""
    from PyQt6.QtCore import Qt, QPointF
    from PyQt6.QtGui import QBrush, QColor, QLinearGradient
    grad = QLinearGradient(x0, 0, x1, 0)
    for pos, col in ((0, ORANGE_LIGHT), (1, ORANGE_DEEP)):
        c = QColor(col)
        c.setAlphaF(alpha)
        grad.setColorAt(pos, c)
    p.setBrush(Qt.BrushStyle.NoBrush)
    if reveal > 0:
        p.setPen(_pen(QBrush(grad), sw, Qt.PenCapStyle.RoundCap))
        p.drawPath(path if reveal >= 1 else _sub_path(path, 0.0, reveal))
    if reveal < 1:   # while drawing in, the leading edge is the bright head
        head, tail = reveal, min(tail, reveal)
    if head is None or reveal <= 0:
        return
    steps = 24   # opaque slices (no alpha) so overlaps leave no seams; brighter towards the head
    base, hi = QColor(ORANGE_LIGHT), QColor(ORANGE_DEEP)
    white = _highlight()
    for k in reversed(range(steps)):
        end = head - tail * k / steps
        mid = path.pointAtPercent((end - tail / steps / 2) % 1.0)
        f = min(max((mid.x() - x0) / (x1 - x0), 0.0), 1.0)
        under = _mix(base, hi, f)
        c = _mix(under, white, 0.9 * (1 - k / steps) ** 1.6)
        c.setAlphaF(alpha)
        p.setPen(_pen(QBrush(c), sw * 0.8, Qt.PenCapStyle.RoundCap))
        p.drawPath(_sub_path(path, end - tail / steps * 1.15, end, per_unit=900))
    c = QColor(white)
    c.setAlphaF(alpha)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(c)
    p.drawEllipse(QPointF(path.pointAtPercent(head % 1.0)), sw * 0.42, sw * 0.42)


def draw_logo(p, x, y, width, reveal=1.0, word=1.0, slide=0.0, head=None, tail=0.2,
              alpha=1.0):
    """Draw the full logo with its visible box's top-left at (x, y), `width` wide.

    reveal 0..1  infinity drawn in as a stroke
    word   0..1  opacity of the letters; slide = how far (ref px) they travel in
    head         None for a still infinity, or 0..1 position of the travelling highlight
    """
    from PyQt6.QtCore import QPointF
    from PyQt6.QtGui import QColor
    lay = layout()
    s = width / lay['width']
    p.save()
    p.translate(x, y - lay['top'] * s)   # baseline origin
    p.scale(s, s)
    p.setFont(_font())
    col = QColor(WHITE)
    col.setAlphaF(word * alpha)
    p.setPen(col)
    off = slide * (1 - word)
    p.drawText(QPointF(-off, 0), 'B')
    p.drawText(QPointF(lay['adv_b'] + lay['adv_oo'] + off, 0), 'kOS')
    path, sw = _infinity(lay['inf_x'] + lay['inf_w'] / 2, -lay['xh'] / 2, lay['inf_w'], lay['xh'])
    _stroke(p, path, sw, lay['inf_x'], lay['inf_x'] + lay['inf_w'], reveal, head, tail, alpha)
    p.restore()


def draw_mark(p, x, y, width, reveal=1.0, head=None, tail=0.2, alpha=1.0):
    """Emblem: the infinity alone, top-left (x, y), `width` wide, for small sizes."""
    h = mark_height(width)
    path, sw = _infinity(x + width / 2, y + h / 2, width, h)
    _stroke(p, path, sw, x, x + width, reveal, head, tail, alpha)
