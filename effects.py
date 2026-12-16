"""Time-based encounter effects. Nothing here mutates the journal or wallet."""

from math import cos, sin, tau

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainterPath, QPen

from theme import (
    CX,
    CY,
    DIVINE,
    EXALTED,
    IVORY,
    W,
    bevel,
    diamond,
    font,
    glow,
    label,
    line,
    poly,
    sprite,
)

KILL_MS, DROP_MS, REVEAL_MS, FLY_MS = 780, 980, 1250, 920
AMBER, ICE = "#ffac3e", "#a7ebff"


def _unit(t):
    return min(1.0, max(0.0, t))


def _glint(p, x, y, r, color):
    if r < 0.1:
        return
    glow(p, x, y, r * 2.3, color, 0.65)
    diamond(p, x, y, r * 0.24, "#fffbdb", stretch=4)
    diamond(p, x, y, r * 0.75, "#fff5c2", stretch=0.22)


def _boss(p, ms, hover):
    pulse = 0.5 + 0.5 * sin(ms / 465)
    glow(p, CX, CY, 87 + hover * 14, "#ef500f", 0.71 + 0.23 * pulse)
    sprite(p, "MapBoss", CX, CY, 137)
    for x in (CX - 11, CX + 11):
        glow(p, x, CY + 2, 7 + 3 * pulse, AMBER, 0.32 + 0.35 * pulse)
    for i in range(12):
        t = (ms / 2350 + i * 0.38197) % 1
        x = CX + (-1) ** i * (51 + 9 * sin(i + t * 4))
        diamond(p, x, CY + 40 - 88 * t, sin(t * tau / 2), AMBER, stretch=1.7)


def _fracture(i):
    # Adjacent fragments share jagged edges so the entire face breaks apart.
    angle = i * tau / 15
    return [
        (r * cos(a), r * sin(a)) for r, a in ((25, angle + 0.15 * sin(i * tau / 5)), (64, angle))
    ]


def _kill(p, ms):
    t = _unit((ms - 105) / (KILL_MS - 105))
    p.save()
    p.translate(CX, CY)
    if not t:
        glow(p, 0, 0, 92, "#ff4d14", 0.9)
        sprite(p, "MapBoss", 0, 0, 137 - ms * 0.14)
    else:
        fade = 1 - _unit((t - 0.23) / 0.53)
        for i in range(15):
            a = (i + 0.5) * tau / 15
            distance = (54 + 32 * sin(i * 7) ** 2) * (2 * t - t * t)
            p.save()
            p.setOpacity(fade)
            p.translate(distance * cos(a), distance * sin(a) + 60 * t * t)
            p.rotate(110 * t * sin(5 * i))
            p.scale(1 - 0.55 * t, 1 - 0.55 * t)
            shard = poly([(0, 0), *_fracture(i), *_fracture(i + 1)[::-1]])
            path = QPainterPath()
            path.addPolygon(shard)
            path.closeSubpath()
            p.setClipPath(path, Qt.IntersectClip)
            sprite(p, "MapBoss", 0, 0, 122)
            p.setPen(QPen(QColor(AMBER), 1.3))
            p.drawPolyline(shard)
            p.restore()

        # Expanding ring, then sparks separating on ballistic trajectories.
        p.save()
        p.setOpacity((1 - t) ** 2)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#ffe0a2"), 3 * (1 - t)))
        radius = 112 * (1 - (1 - t) ** 3)
        p.drawEllipse(QPointF(), radius, radius)
        p.restore()
        for i in range(47):
            a = i * 2.39996
            r = 6 + (85 + 58 * sin(7 * i)) * (2 * t - t * t)
            x, y = r * cos(a), r * sin(a) + t * (79 * t - 32)
            line(
                p,
                x,
                y,
                x + 8 * (1 - t) * cos(a),
                y + 8 * (1 - t) * sin(a),
                AMBER if i % 3 else IVORY,
                1.9 * (1 - t),
            )

    flash = max(0, 1 - abs(ms - 105) / 170)
    glow(p, 0, 0, 108, "#ff841b", flash)
    glow(p, 0, 0, 73, "#fff9ce", flash)
    if flash:
        p.setOpacity(flash)
        l, r = -82 + 164 * _unit((ms - 104) / 171), -82 + 164 * _unit(ms / 105)
        for width, color in [(8, "#70ff8515"), (3, "#fff1a4"), (1, "#ffffff")]:
            line(p, l, -l * 0.75, r, -r * 0.75, color, width)
        _glint(p, r, -r * 0.75, 12, IVORY)
    p.restore()


def _pile(d, e):
    # A bounded pile represents a stack. Never draw a type that didn't drop.
    names = [DIVINE] * min(d, 3 if e else 6) + [EXALTED] * min(e, 4 if d else 6)
    n = len(names)
    if n == 1:
        return [(names[0], CX, CY, 59)]
    # Form a ring, with the first orb prominently in the middle on larger drops.
    ring = n if n < 5 else n - 1
    radius = (0, 0, 29, 33, 39, 51, 51, 51)[n]
    size = (0, 0, 55, 54, 51, 50, 48, 47)[n]
    start = 0 if n == 2 else (-tau / 8 if n in (4, 5) else -tau / 4)
    pile = [(names[0], CX, CY, size + 3)] if n > ring else []
    for i in range(ring):
        a = start + i * tau / ring
        pile.append((names[n - ring + i], CX + radius * cos(a), CY + radius * sin(a), size))
    return pile


def _amounts(p, d, e):
    texts = (f"+{d:,} D", f"+{e:,} E")
    face = font(17, True)
    widths = [QFontMetricsF(face).horizontalAdvance(s) + 59 for s in texts]
    width = sum(widths)
    p.save()
    p.translate(CX, 255)
    p.scale(min(1, (W - 34) / width), 1)
    x = -width / 2
    bevel(p, (x, -20, width, 40), "#f6080d0f", "#d8ae66", 6)
    for text, name, w in zip(texts, (DIVINE, EXALTED), widths):
        sprite(p, name, x + 23, 0, 28)
        label(p, (x + 39, -19, w - 54, 38), text, face)
        x += w
        if x < width / 2 - 1:
            line(p, x, -10, x, 10)
    p.restore()


def _loot(p, stage, ms, d, e, hover):
    pile = _pile(d, e)
    fly = stage == "fly"
    drop = stage == "drop"
    shade = 1 - _unit(ms / 460) if fly else _unit(ms / 190) if drop else 1.0
    glow(p, CX, CY, 143, "#020507", 0.98 * shade)
    for i, (name, x, y, size) in enumerate(pile):
        color = AMBER if name == DIVINE else ICE
        if drop:
            # Stagger the launch and let each orb rebound twice on landing.
            t = _unit((ms - i * 38) / (DROP_MS - 228))
            if not t:
                continue
            u = min(t / 0.67, 1)
            x = CX + (x - CX) * u
            y = CY + (y - CY) * u - (233 + 19 * cos(i)) * u * (1 - u)
            if t > 0.67:
                j = (t - 0.67) / 0.33
                y -= 17 * (1 - j) * abs(sin(tau * j))
            size *= _unit(t * 6)
            glow(p, x, y, size, color, 1 - t)
        elif fly:
            t = _unit((ms - i * 43) / 555)
            u = 1 - t
            # Quadratic path rounds the left side of the task field.
            x = u * u * x + 2 * u * t * (18 + i * 4) + t * t * 41
            y = u * u * y + 2 * u * t * (CY + 4 * i) + t * t * 447
            size *= 1 - t**3
            if not size:
                continue
            glow(p, x, y, 35, color, 0.85)
        glow(p, x, y, size * 0.76, color, 0.92 if hover else 0.69)
        sprite(p, name, x, y, size)
        if not fly:
            wave = (ms / 1550 + i * 0.382) % 1
            if wave < 0.29:
                _glint(p, x - 0.18 * size, y - 0.3 * size, 8 * sin(wave * tau / 0.58), color)

    if stage == "reveal" or fly:
        p.save()
        alpha = 1 - _unit(ms / 180) if fly else _unit(ms / 140)
        p.setOpacity(alpha)
        p.translate(0, (1 - alpha) * 5)
        _amounts(p, d, e)
        p.restore()
    if fly:
        t = _unit((ms - 430) / (FLY_MS - 430))
        glow(p, 41, 447, 40, AMBER, 0.8 * sin(t * tau / 2))
        _glint(p, 41, 439, 15 * sin(t * tau / 2), AMBER)


def draw_encounter(p, stage, ms, d, e, hover=False):
    """Paint one frame. Timed stages use local elapsed milliseconds."""
    p.save()
    try:
        if stage != "fly":
            p.setClipRect(QRectF(5, 54, W - 10, 230), Qt.IntersectClip)
        if stage == "running":
            _boss(p, ms, hover)
        elif stage == "kill":
            _kill(p, ms)
        elif stage in ("drop", "loot", "reveal", "fly"):
            _loot(p, stage, ms, d, e, hover)
    finally:
        p.restore()
