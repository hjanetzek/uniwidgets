"""Draws the shim's widget tree with QPainter (frames' backgrounds, canvas items), as Tk would.

Tk -> QPainter:
- line: a polyline; smooth as Tk's quadratic B-spline (curves through the midpoints, the points
  as control points); dash in pixels -> QPen dash pattern (in pen widths); arrows as Tk's
  polygons (arrowshape d1 d2 d3), the line shortened to the arrow's neck; capstyle / joinstyle;
- polygon: filled black by default, no outline; smooth as a closed spline;
- rectangle / oval / arc: the outline inside the coordinates (half the width in); arc start /
  extent in degrees counterclockwise from 3 o'clock (Qt: 1/16 degree), style pieslice / chord
  / arc (outline only);
- text: anchored block of lines (Tk's linespace = ascent + descent), justify, wrap width, angle;
- image: PhotoImage pixels (RGBA) or its file.
QColor / QPen / QFont / QImage are cached; the painter runs in the GUI thread (QQuickPaintedItem),
which works with the software renderer (linuxfb, the v4 theme) as with OpenGL."""

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QImage, QPainterPath, QPen, QPolygonF

from zynthian_widgets_qt import canvas as _canvas
from zynthian_widgets_qt import colors, fonts

_CAPS = {"butt": Qt.FlatCap, "round": Qt.RoundCap, "projecting": Qt.SquareCap}
_JOINS = {"round": Qt.RoundJoin, "bevel": Qt.BevelJoin, "miter": Qt.MiterJoin}
_DASH_CHARS = {".": (2, 4), "-": (6, 4), ",": (4, 4), "_": (8, 4)}


class Painter:
    def __init__(self):
        self._colors = {}
        self._pens = {}
        self._images = {}
        self.metrics = fonts.backend() if isinstance(fonts.backend(), fonts.QtMetrics) else fonts.QtMetrics()
        self.items_painted = 0

    # Caches

    def color(self, spec):
        try:
            return self._colors[spec]
        except (KeyError, TypeError):
            pass
        c = None
        rgb = colors.parse(spec)
        if rgb is not None:
            c = QColor(*rgb)
        elif spec not in (None, ""):
            q = QColor(str(spec).replace(" ", ""))
            c = q if q.isValid() else None
        try:
            self._colors[spec] = c
        except TypeError:
            pass
        return c

    def pen(self, color, width, dash="", cap="butt", join="round"):
        key = (color, width, dash if not isinstance(dash, list) else tuple(dash), cap, join)
        p = self._pens.get(key)
        if p is None:
            qc = self.color(color)
            if qc is None:
                p = Qt.NoPen
            else:
                p = QPen(qc)
                p.setWidthF(max(1.0, width))
                p.setCapStyle(_CAPS.get(str(cap), Qt.FlatCap))
                p.setJoinStyle(_JOINS.get(str(join), Qt.RoundJoin))
                pattern = dash_pattern(dash, max(1.0, width))
                if pattern:
                    p.setDashPattern(pattern)
            self._pens[key] = p
        return p

    def brush(self, color):
        qc = self.color(color)
        return Qt.NoBrush if qc is None else QBrush(qc)

    def image(self, img):
        if img is None or not hasattr(img, "_pixels_version"):
            return None
        key = id(img)
        cached = self._images.get(key)
        if cached and cached[0] == img._pixels_version and cached[1] is img:
            return cached[2]
        if img._file and not any(img._pixels):
            q = QImage(str(img._file))
        else:
            q = QImage(bytes(img._pixels), img._w, img._h, 4 * img._w, QImage.Format_RGBA8888).copy()
        if len(self._images) > 64:
            self._images.clear()
        self._images[key] = (img._pixels_version, img, q)
        return q

    # The tree

    def paint(self, p, host):
        """All mapped frames and canvases of the host, in stacking order (each clipped to its window)"""
        n = 0
        surfaces = host.surfaces()
        for i, (surface, x, y) in enumerate(surfaces):
            sw, sh = surface._tks_geom[2], surface._tks_geom[3]
            p.save()
            p.translate(x, y)
            p.setClipRect(QRectF(0, 0, sw, sh))
            # (no background where the next surface, a child, covers it all with its own)
            nxt = surfaces[i + 1][0] if i + 1 < len(surfaces) else None
            covered = (nxt is not None and nxt.master is surface and nxt._tks_paints_bg
                       and nxt._tks_geom == (0, 0, sw, sh) and self.color(nxt._tks_cfg.get("bg")) is not None)
            if surface._tks_paints_bg and not covered:
                bg = self.color(surface._tks_cfg.get("bg"))
                if bg is not None:
                    p.fillRect(QRectF(0, 0, sw, sh), bg)
            store = getattr(surface, "_tks_store", None)
            if store is not None:
                n += self.paint_items(p, store)
                hl = surface._tks_cfg.get("highlightthickness", 0)
                try:
                    hl = float(hl)
                except (TypeError, ValueError):
                    hl = 0
                if hl > 0:
                    c = self.color(surface._tks_cfg.get("highlightbackground", "#d9d9d9"))
                    if c is not None:
                        pen = QPen(c)
                        pen.setWidthF(hl)
                        pen.setJoinStyle(Qt.MiterJoin)
                        p.setPen(pen)
                        p.setBrush(Qt.NoBrush)
                        p.drawRect(QRectF(hl / 2, hl / 2, sw - hl, sh - hl))
            p.restore()
        self.items_painted = n
        return n

    def paint_items(self, p, store):
        n = 0
        for item in store.items():
            if item.opt("state") == "hidden":
                continue
            f = getattr(self, "_" + item.type, None)
            if f is not None:
                f(p, item)
                n += 1
        return n

    # Items

    @staticmethod
    def _width(item, default=1.0):
        try:
            return float(item.opt("width"))
        except (TypeError, ValueError):
            return default

    def _line(self, p, item):
        c = item.coords
        if len(c) < 4:
            return
        w = self._width(item)
        pts = [QPointF(c[i], c[i + 1]) for i in range(0, len(c) - 1, 2)]
        arrow = str(item.opt("arrow") or "none")
        heads = []
        if arrow in ("first", "both", "last") and len(pts) >= 2:
            d1, d2, d3 = _canvas._arrowshape(item)
            if arrow in ("first", "both"):
                poly, neck = arrow_head(pts[0], pts[1], d1, d2, d3, w)
                if poly:
                    heads.append(poly)
                    pts[0] = neck
            if arrow in ("last", "both"):
                poly, neck = arrow_head(pts[-1], pts[-2], d1, d2, d3, w)
                if poly:
                    heads.append(poly)
                    pts[-1] = neck
        pen = self.pen(item.opt("fill"), w, item.opt("dash"), item.opt("capstyle"), item.opt("joinstyle"))
        if pen == Qt.NoPen:
            return
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        if item.opt("smooth") and len(pts) >= 3:
            p.drawPath(spline_path(pts, closed=False))
        elif len(pts) == 2:
            p.drawLine(pts[0], pts[1])
        else:
            p.drawPolyline(QPolygonF(pts))
        if heads:
            p.setPen(Qt.NoPen)
            p.setBrush(self.brush(item.opt("fill")))
            for poly in heads:
                p.drawPolygon(poly)

    def _polygon(self, p, item):
        c = item.coords
        if len(c) < 4:
            return
        pts = [QPointF(c[i], c[i + 1]) for i in range(0, len(c) - 1, 2)]
        w = self._width(item)
        outline = item.opt("outline")
        p.setPen(self.pen(outline, w, item.opt("dash"), "butt", item.opt("joinstyle")) if outline and w > 0 else Qt.NoPen)
        p.setBrush(self.brush(item.opt("fill")))
        if item.opt("smooth") and len(pts) >= 3:
            p.drawPath(spline_path(pts, closed=True))
        else:
            p.drawPolygon(QPolygonF(pts))

    def _box(self, p, item):
        """The pen, brush and rectangle of a rectangle / oval / arc (outline inside the box)"""
        x1, y1, x2, y2 = item.coords[:4]
        r = QRectF(QPointF(x1, y1), QPointF(x2, y2)).normalized()
        w = self._width(item)
        outline = item.opt("outline")
        if outline and w > 0:
            p.setPen(self.pen(outline, w, item.opt("dash"), "butt", "miter"))
            h = w / 2.0
            r.adjust(h, h, -h, -h)
        else:
            p.setPen(Qt.NoPen)
        p.setBrush(self.brush(item.opt("fill")))
        return r

    def _rectangle(self, p, item):
        r = self._box(p, item)
        if r.width() >= 0 and r.height() >= 0:
            p.drawRect(r)

    def _oval(self, p, item):
        p.drawEllipse(self._box(p, item))

    def _arc(self, p, item):
        r = self._box(p, item)
        try:
            start = float(item.opt("start"))
            extent = float(item.opt("extent"))
        except (TypeError, ValueError):
            return
        style = str(item.opt("style"))
        a, s = int(round(start * 16)), int(round(extent * 16))
        if style == "arc":
            p.setBrush(Qt.NoBrush)
            p.drawArc(r, a, s)
        elif style == "chord":
            p.drawChord(r, a, s)
        else:
            p.drawPie(r, a, s)

    def _text(self, p, item):
        text = item.opt("text")
        if text in (None, ""):
            return
        c = self.color(item.opt("fill"))
        if c is None:
            return
        lines, key, m, widths, w = _canvas.text_layout(item)
        h = m["linespace"] * max(1, len(lines))
        x, y = item.coords[0], item.coords[1]
        try:
            angle = float(item.opt("angle") or 0)
        except (TypeError, ValueError):
            angle = 0.0
        p.setFont(self.metrics.qfont(key))
        p.setPen(c)
        if angle:
            p.save()
            p.translate(x, y)
            p.rotate(-angle)
            x, y = 0.0, 0.0
        x0, y0 = _canvas.anchor_origin(x, y, w, h, item.opt("anchor"))
        justify = str(item.opt("justify"))
        for i, (ln, lw) in enumerate(zip(lines, widths)):
            dx = (w - lw) / 2 if justify == "center" else (w - lw) if justify == "right" else 0
            p.drawText(QPointF(x0 + dx, y0 + m["ascent"] + i * m["linespace"]), ln)
        if angle:
            p.restore()

    def _image(self, p, item):
        img = self.image(item.opt("image"))
        if img is None or img.isNull():
            return
        x0, y0 = _canvas.anchor_origin(item.coords[0], item.coords[1], img.width(), img.height(), item.opt("anchor"))
        p.drawImage(QPointF(round(x0), round(y0)), img)


def dash_pattern(dash, width):
    """Tk's dash (a tuple of pixel lengths or a string of . - , _ and spaces) as a QPen pattern"""
    if not dash:
        return None
    if isinstance(dash, str):
        s = dash.strip()
        if not s:
            return None
        if all(ch in "0123456789 " for ch in s):
            vals = [float(v) for v in s.split()]
        else:
            vals = []
            for ch in s:
                if ch == " " and vals:
                    vals[-1] += 4
                elif ch in _DASH_CHARS:
                    vals.extend(_DASH_CHARS[ch])
    else:
        try:
            vals = [float(v) for v in dash]
        except (TypeError, ValueError):
            return None
    vals = [max(0.5, v) for v in vals if v >= 0]
    if not vals:
        return None
    if len(vals) % 2:
        vals = vals * 2
    return [v / width for v in vals]


def arrow_head(tip, prev, d1, d2, d3, width):
    """Tk's arrowhead at tip (coming from prev): the polygon and the neck the line ends at"""
    dx, dy = tip.x() - prev.x(), tip.y() - prev.y()
    length = math.hypot(dx, dy)
    if length < 1e-6:
        return None, tip
    ux, uy = dx / length, dy / length
    px, py = -uy, ux
    half = width / 2.0 + d3
    neck = QPointF(tip.x() - ux * d1, tip.y() - uy * d1)
    back = QPointF(tip.x() - ux * d2, tip.y() - uy * d2)
    w1 = QPointF(back.x() + px * half, back.y() + py * half)
    w2 = QPointF(back.x() - px * half, back.y() - py * half)
    return QPolygonF([tip, w1, neck, w2]), neck


def spline_path(pts, closed):
    """Tk's smooth lines and polygons: quadratic Bézier segments through the midpoints of the
    point pairs, the points as control points (a line starts and ends at its end points)"""
    path = QPainterPath()
    n = len(pts)

    def mid(a, b):
        return QPointF((a.x() + b.x()) / 2, (a.y() + b.y()) / 2)
    if closed:
        path.moveTo(mid(pts[-1], pts[0]))
        for i in range(n):
            path.quadTo(pts[i], mid(pts[i], pts[(i + 1) % n]))
        path.closeSubpath()
        return path
    path.moveTo(pts[0])
    if n == 3:
        path.quadTo(pts[1], pts[2])
        return path
    path.lineTo(pts[0])
    for i in range(1, n - 2):
        path.quadTo(pts[i], mid(pts[i], pts[i + 1]))
    path.quadTo(pts[n - 2], pts[n - 1])
    return path
