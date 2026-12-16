"""Drawing primitives shared by the map, ledger, and settings views."""

import math
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QLinearGradient,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
)

W, H = 364, 484
CX, CY = W // 2, 172
ASSETS = Path(__file__).resolve().parent / "assets"
GOLD, IVORY, MUTED, TEAL = "#e0b879", "#f6e6c9", "#b8b1a2", "#81ded2"
LINE = "#705537"
DIVINE, EXALTED, BOX = "Divine Orb", "Exalted Orb", "Strongbox"
CENTER, LEFT, RIGHT = (
    Qt.AlignCenter,
    Qt.AlignVCenter | Qt.AlignLeft,
    Qt.AlignVCenter | Qt.AlignRight,
)


@lru_cache(None)
def art(name):
    pix = QPixmap(str(ASSETS / (name + (".png" if name == "astrolabe" else ".webp"))))
    if pix.isNull():
        raise FileNotFoundError(f"Could not load {name} from {ASSETS}")
    return pix


@lru_cache(None)
def font(size=14, serif=False, spacing=0, bold=False):
    f = QFont()
    f.setFamilies(
        ["Georgia", "Palatino", "DejaVu Serif"]
        if serif
        else ["Avenir Next", "Segoe UI", "DejaVu Sans"]
    )
    f.setPixelSize(size)
    if spacing:
        f.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
    f.setWeight(QFont.DemiBold if bold else QFont.Normal)
    return f


def label(p, bounds, text, face, color=IVORY, align=CENTER):
    p.setFont(face)
    p.setPen(QColor(color))
    p.drawText(QRectF(*bounds), align, text)


def fitted(p, bounds, text, face, color=IVORY, align=CENTER):
    """Scale unusually long amounts to their columns without losing digits."""
    x, y, w, h = bounds
    scale = min(1.0, w / max(1.0, QFontMetricsF(face).horizontalAdvance(text) + 1))
    p.save()
    p.translate(x, y)
    p.scale(scale, 1)
    label(p, (0, 0, w / scale, h), text, face, color, align)
    p.restore()


def line(p, x1, y1, x2, y2, color=LINE, width=1):
    p.setPen(QPen(QColor(color), width, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(x1, y1), QPointF(x2, y2))


def poly(points):
    return QPolygonF([QPointF(x, y) for x, y in points])


def diamond(p, x, y, r, fill=GOLD, border=None, stretch=1):
    p.setBrush(QColor(fill))
    p.setPen(QPen(QColor(border), 1) if border else Qt.NoPen)
    p.drawPolygon(poly([(x - r, y), (x, y - r * stretch), (x + r, y), (x, y + r * stretch)]))


def gradient(y, h, *colors):
    fill = QLinearGradient(0, y, 0, y + h)
    for i, stop in enumerate(colors):
        fill.setColorAt(i / (len(colors) - 1), QColor(stop))
    return fill


def bevel(p, rect, fill, border, cut=5, width=1):
    x, y, w, h = rect
    p.setBrush(QColor(fill) if isinstance(fill, str) else fill)
    p.setPen(QPen(QColor(border) if isinstance(border, str) else border, width))
    p.drawPolygon(
        poly(
            [
                (x + cut, y),
                (x + w - cut, y),
                (x + w, y + cut),
                (x + w, y + h - cut),
                (x + w - cut, y + h),
                (x + cut, y + h),
                (x, y + h - cut),
                (x, y + cut),
            ]
        )
    )


def sprite(p, name, x, y, size):
    pic = art(name)
    p.drawPixmap(QRectF(x - size / 2, y - size / 2, size, size), pic, QRectF(pic.rect()))


def glow(p, x, y, radius, color, strength):
    g = QRadialGradient(x, y, radius)
    c = QColor(color)
    c.setAlphaF(min(1.0, max(0.0, strength)))
    g.setColorAt(0, c)
    c.setAlpha(0)
    g.setColorAt(1, c)
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawEllipse(QPointF(x, y), radius, radius)


def icon(p, name, x, y, color=GOLD, size=18):
    """Small line icons, in a common 24px coordinate system."""
    p.save()
    p.translate(x, y)
    p.scale(size / 24, size / 24)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(color), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    if name == "compass":
        p.setPen(QPen(QColor("#ad8045"), 0.8))
        p.drawEllipse(QPointF(), 8, 8)
        for i in range(8):
            r = 12 if i % 2 == 0 else 7
            p.setPen(Qt.NoPen)
            for dx, shade in [(-2.4, "#ffe3a2"), (2.4, "#ac742d")]:
                p.setBrush(QColor(shade))
                p.drawPolygon(poly([(0, 0), (0, -r), (dx, -2)]))
            p.rotate(45)
        diamond(p, 0, 0, 3.4, "#0b4444", "#e0bf74")
        diamond(p, 0, 0, 1.6, TEAL)
    elif name == "journal":
        for d in (-1, 1):
            path = QPainterPath(QPointF(0, 8))
            path.quadTo(5 * d, 5, 10 * d, 6)
            path.lineTo(10 * d, -8)
            path.quadTo(5 * d, -9, 0, -6)
            path.closeSubpath()
            p.drawPath(path)
    elif name == "settings":
        pts = []
        for i in range(8):
            for offset, r in [(-0.32, 8), (-0.18, 10.7), (0.18, 10.7), (0.32, 8)]:
                a = (i + offset) * math.pi / 4
                pts.append((r * math.sin(a), r * math.cos(a)))
        p.drawPolygon(poly(pts))
        p.drawEllipse(QPointF(), 3.3, 3.3)
    elif name == "close":
        p.drawLine(-7, -7, 7, 7)
        p.drawLine(-7, 7, 7, -7)
    elif name == "minimize":
        p.drawLine(-8, 0, 8, 0)
    elif name == "time":
        p.drawEllipse(QPointF(), 9.5, 9.5)
        p.drawPolyline(poly([(0, -6), (0, 0), (4, 2)]))
    elif name == "back":
        p.drawPolyline(poly([(1, -7), (-6, 0), (1, 7)]))
        p.drawLine(-6, 0, 9, 0)
    elif name == "cancel":
        p.drawArc(-8, -8, 16, 16, -135 * 16, 270 * 16)
        p.drawPolyline(poly([(-6, -11), (-6, -5), (0, -5)]))
    elif name == "quill":
        path = QPainterPath(QPointF(-7, 6))
        path.cubicTo(-7, -3, 0, -11, 10, -10)
        path.lineTo(7, -3)
        path.lineTo(3, -2)
        path.lineTo(6, -1)
        path.quadTo(2, 6, -7, 6)
        p.fillPath(path, QColor(color))
        line(p, -10, 10, -4, 3, color, 1.4)
        line(p, -6, 5, 5, -6, "#141716", 1)
    p.restore()


def background(p, title=None, back_hover=False):
    p.fillRect(0, 0, W, H, gradient(0, H, "#151b1d", "#101416", "#0d1011"))
    p.fillRect(0, 0, W, 53, gradient(0, 53, "#252520", "#191b1a", "#101313"))
    if title:
        icon(p, "back", 31, 28, IVORY if back_hover else GOLD, 23)
    else:
        icon(p, "compass", 31, 28, size=27)
    fitted(
        p,
        (53, 8, 159, 40),
        title.upper() if title else "MAP DEVICE",
        font(18, True, 1.4),
        "#f4d99f",
        LEFT,
    )
    line(p, 285, 20, 285, 36, "#554431")


def frame(p):
    for y in (52.5, 411.5):
        line(p, 6, y + 1, W - 6, y + 1, "#030607")
        line(p, 6, y, W - 6, y, "#705333")
        diamond(p, CX, y, 4, "#4e3923", "#bf9259", 0.7)
        diamond(p, CX, y, 1.4, "#ffe098")
    bevel(
        p, (1, 1, W - 2, H - 2), Qt.NoBrush, gradient(0, H, "#b28b51", "#5d4832", "#826341"), 10, 2
    )
    bevel(p, (4, 4, W - 8, H - 8), Qt.NoBrush, "#44392c", 7)
    for x, y, sx, sy in [(0, 0, 1, 1), (W, 0, -1, 1), (W, H, -1, -1), (0, H, 1, -1)]:
        p.save()
        p.translate(x, y)
        p.scale(sx, sy)
        p.setPen(QPen(QColor("#d3ac6a"), 1))
        p.drawPolyline(poly([(2, 28), (4, 13), (13, 4), (28, 2)]))
        diamond(p, 8, 8, 3, "#845d32", "#dbb876")
        diamond(p, 8, 8, 1.2, "#ffe4a9")
        p.restore()


def scene(p):
    img = art("astrolabe")
    p.drawPixmap(QRectF(5, 61, 354, 236), img, QRectF(img.rect()))
    p.fillRect(5, 53, 354, 8, QColor("#060809"))
    p.fillRect(5, 61, 354, 13, gradient(61, 13, "#060809", "#00060809"))
    p.fillRect(5, 278, 354, 20, gradient(278, 20, "#000e1213", "#0e1213"))
    p.fillRect(5, 298, 354, 31, gradient(298, 31, "#0e1213", "#101415"))


def empty_slot(p, hover=False):
    glow(p, CX, CY, 49, "#27c6c4", 0.52 if hover else 0.26)
    p.setPen(QPen(QColor("#6fcccc" if hover else "#37736e"), 1, Qt.DashLine))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QPointF(CX, CY), 39, 39)
    c = "#fff4c2" if hover else "#edce97"
    line(p, CX - 11, CY, CX + 11, CY, c, 2)
    line(p, CX, CY - 11, CX, CY + 11, c, 2)


def action_label(p, text, hover=False, color=IVORY):
    face = font(19, True, 0.35)
    half = QFontMetricsF(face).horizontalAdvance(text) / 2 + 17
    for s in (-1, 1):
        x = CX + s * half
        line(p, x, 303.5, CX + s * 149, 303.5, "#745630")
        diamond(p, x, 303.5, 3, "#c39a5b", stretch=1.3)
        diamond(p, x + s * 9, 303.5, 1.4, "#a8814b")
    label(p, (10, 284, W - 20, 38), text, face, "#ffdf98" if hover else color)


def task_frame(p, elapsed, running=False, focus=False):
    label(p, (22, 325, 160, 24), "TASK", font(11, False, 1.9, True), GOLD, LEFT)
    c = TEAL if running else MUTED
    elapsed_font = font(14, False, 0.65, True)
    icon(p, "time", 329 - QFontMetricsF(elapsed_font).horizontalAdvance(elapsed), 337, c, 15)
    label(p, (142, 325, 200, 24), elapsed, elapsed_font, c, RIGHT)
    bevel(p, (21.5, 354.5, W - 43, 40), "#080b0b", GOLD if focus else "#655034", 4)
    icon(p, "quill", 42, 374, "#c29b63", 20)


def button(p, bounds, title, hover=False, primary=False):
    x, y, w, h = bounds
    fill = ("#70522d", "#3c2a18") if primary else ("#353025", "#1d1b17")
    if hover:
        fill = ("#76572d", "#473421")
    bevel(p, bounds, gradient(y, h, *fill), "#f2cc84" if hover else "#b08751")
    bevel(p, (x + 3, y + 3, w - 6, h - 6), Qt.NoBrush, "#55412b", 3)
    label(p, bounds, title, font(15, True), "#ffe5b3")


@lru_cache(maxsize=8)
def _balance_layout(texts):
    """Fit both values at one font size, keeping the digits undistorted."""
    for size in range(17, 8, -1):
        face = font(size, True)
        metrics = QFontMetricsF(face)
        widest = max(metrics.horizontalAdvance(text) for text in texts)
        if size == 17 and widest <= 46:
            return face, 33, 19, ((100, 446), (181, 446))
        if widest <= 128:
            return face, 26, 18, ((96, 432), (96, 460))
        # Reclaim the divider and its margins before shrinking long numbers further.
        if size <= 14 and widest <= 148:
            break
    return face, 22, 16, ((80, 432), (80, 460))


def balance(p, d, e, hover=False, withdrawing=False):
    p.fillRect(5, 412, W - 10, 67, gradient(412, 67, "#201f1a", "#131513"))
    sprite(p, BOX, 41, 447, 45)
    texts = (f"{d:,} D", f"{e:,} E")
    face, size, offset, positions = _balance_layout(texts)
    if size > 22:
        line(p, 74.5, 430, 74.5, 464, "#59442d")
    for name, text, (x, y) in zip((DIVINE, EXALTED), texts, positions):
        sprite(p, name, x, y, size)
        left = x + offset
        label(p, (left, y - 13, 245 - left, 26), text, face, IVORY, LEFT)
    button(p, (251.5, 428.5, 92, 36), "Back" if withdrawing else "Withdraw", hover)
