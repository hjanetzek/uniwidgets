# SPDX-License-Identifier: GPL-3.0-or-later
"""The escape hatch: a backend-neutral display list (Graphics), and its diff onto a Tk-style
canvas (CanvasDiff). CanvasDiff needs only the tkinter.Canvas API (create_*, coords,
itemconfigure, delete), so it drives the real Tk canvas (the Tk backend) and the shim's
recording canvas, which the shim's painter paints with QPainter (the Qt backend). In steady
state a frame is coords / itemconfigure calls, no create_*.

API 0.8 adds text at an absolute pixel size, family, weight and baseline, pie slices, raw RGB
images and clipping. Tk canvases can't clip, so Graphics clips geometrically: rectangles are
intersected, lines (Liang-Barsky) and polygons (Sutherland-Hodgman) cut, images cropped, and
ellipses, arcs and text that lie wholly outside dropped (a partly outside one stays)."""

import math


def _flat(points):
    if points and isinstance(points[0], (list, tuple)):
        return [float(v) for p in points for v in p[:2]]
    return [float(v) for v in points]


class Graphics:
    """Drawing calls in node pixels; colours are roles or zw.Color (role=, or color= to override)"""

    def __init__(self, w, h, scale=1.0, min_px=6):
        self.w, self.h, self.scale = w, h, scale
        self.min_px = min_px       # the smallest text (the theme's minimum label size)
        self.items = []
        self._clip = None          # (x0, y0, x1, y1) or None

    def _add(self, op, coords, **style):
        self.items.append((op, tuple(coords), tuple(sorted((k, v) for k, v in style.items() if v is not None))))

    # Clipping (API 0.8)

    def clip(self, x=None, y=None, w=None, h=None):
        """What follows is clipped to the rectangle (node pixels); clip() ends it. Geometric (both
        backends): see the module's doc"""
        if x is None:
            self._clip = None
        else:
            self._clip = (float(x), float(y), float(x) + max(0.0, float(w)), float(y) + max(0.0, float(h)))

    def _outside(self, x0, y0, x1, y1):
        c = self._clip
        return c is not None and (min(x0, x1) >= c[2] or max(x0, x1) <= c[0] or min(y0, y1) >= c[3]
                                  or max(y0, y1) <= c[1])

    def _inside(self, x0, y0, x1, y1):
        c = self._clip
        return c is None or (min(x0, x1) >= c[0] and max(x0, x1) <= c[2] and min(y0, y1) >= c[1]
                             and max(y0, y1) <= c[3])

    def line(self, x0, y0, x1, y1, role="grid", color=None, width=1, dash=None, key=None, cap=None):
        if self._clip is not None:
            seg = clip_segment(x0, y0, x1, y1, self._clip)
            if seg is None:
                return
            x0, y0, x1, y1 = seg
        self._add("line", (x0, y0, x1, y1), color=color or role, width=width, dash=tuple(dash) if dash else None,
                  cap=cap)

    def polyline(self, points, role="line", color=None, width=2, smooth=False, dash=None, cap=None):
        pts = _flat(points)
        if len(pts) < 4:
            return
        runs = [pts] if self._inside(min(pts[0::2]), min(pts[1::2]), max(pts[0::2]), max(pts[1::2])) \
            else clip_polyline(pts, self._clip)
        for r in runs:
            if len(r) >= 4:
                self._add("line", r, color=color or role, width=width, smooth=bool(smooth) or None,
                          dash=tuple(dash) if dash else None, cap=cap)

    def polygon(self, points, role="fill", color=None, outline=None, width=1):
        pts = _flat(points)
        if len(pts) >= 6 and not self._inside(min(pts[0::2]), min(pts[1::2]), max(pts[0::2]), max(pts[1::2])):
            pts = clip_polygon(pts, self._clip)
        if len(pts) >= 6:
            self._add("polygon", pts, color=color or role, outline=outline, width=width if outline else None)

    def rect(self, x, y, w, h, role="panel", color=None, outline=None, width=1, radius=0):
        x0, y0, x1, y1 = x, y, x + w, y + h
        if self._clip is not None and not self._inside(x0, y0, x1, y1):
            if self._outside(x0, y0, x1, y1):
                return
            if radius:
                self.polygon(rounded_points(x0, y0, x1, y1, radius), color=color or role, outline=outline,
                             width=width)
                return
            c = self._clip
            x0, y0, x1, y1 = max(x0, c[0]), max(y0, c[1]), min(x1, c[2]), min(y1, c[3])
        self._add("rect", (x0, y0, x1, y1), color=color or role, outline=outline,
                  width=width if outline else None, radius=radius or None)

    def bars(self, rects, role="bar", color=None):
        """[(x, y, w, h), ...] filled"""
        for r in rects:
            self.rect(*r, role=role, color=color)

    def arc(self, cx, cy, r, start, extent, role="accent", color=None, width=3, style="arc", ry=None):
        """An arc of the circle (cx, cy, r): start / extent in degrees counter-clockwise from three
        o'clock (Tk's). style (API 0.8): "arc" (an outline width wide, inside the circle),
        "pieslice" or "chord" (filled in the colour); ry: an ellipse's vertical radius"""
        ry = r if ry is None else ry
        if self._outside(cx - r, cy - ry, cx + r, cy + ry):
            return
        box = (cx - r, cy - ry, cx + r, cy + ry)
        if style == "arc":
            self._add("arc", box, color=color or role, width=width, start=float(start), extent=float(extent))
        else:
            self._add("arc", box, color=color or role, start=float(start), extent=float(extent), style=str(style))

    def ellipse(self, cx, cy, rx, ry, role="select", color=None, outline=None, width=1):
        if self._outside(cx - rx, cy - ry, cx + rx, cy + ry):
            return
        self._add("oval", (cx - rx, cy - ry, cx + rx, cy + ry), color=color or role, outline=outline,
                  width=width if outline else None)

    def text(self, x, y, s, role="label", color=None, size=0.8, anchor="center", font="text_font", bold=False,
             px=None, family=None, weight=None):
        """Text at x, y (anchor: Tk's n, ne, e, se, s, sw, w, nw, center; API 0.8 "baseline": x the
        pen's start, y the baseline). size: relative to the layout's scale, at least the theme's
        smallest label; API 0.8 px=: an absolute pixel size (no minimum), family=: a font family
        (the role's font where it isn't installed), weight=: a CSS weight (bold from 600)"""
        if px is not None:
            px = max(1, int(round(float(px))))
        else:
            px = max(self.min_px, round(12 * size * self.scale))
        if self._clip is not None:
            # (a text's extent isn't known here: dropped when its anchor point is outside by its size)
            c = self._clip
            if x < c[0] - 64 * px or x > c[2] + px or y < c[1] - px or y > c[3] + 2 * px:
                return
        if weight is not None:
            weight = int(weight)
            bold = bold or weight >= 600
        self._add("text", (x, y), color=color or role, text=str(s), size=px, anchor=anchor, font=font,
                  bold=bool(bold) or None, family=family or None, weight=weight)

    def image(self, path, x, y, w, h):
        self._add("image", (x, y), path=str(path), w=int(w), h=int(h))

    def image_rgb(self, x, y, w, h, data, pw, ph):
        """Raw RGB888 pixels (pw x ph, rows top to bottom) scaled into x, y, w, h, nearest
        neighbour (API 0.8). Cropped by the clip"""
        pw, ph = int(pw), int(ph)
        if pw <= 0 or ph <= 0 or w <= 0 or h <= 0 or len(data) < pw * ph * 3:
            return
        if self._clip is not None and not self._inside(x, y, x + w, y + h):
            if self._outside(x, y, x + w, y + h):
                return
            c = self._clip
            sx, sy = pw / w, ph / h
            # whole source pixels inside the clip
            c0 = max(0, int(math.floor((c[0] - x) * sx)))
            r0 = max(0, int(math.floor((c[1] - y) * sy)))
            c1 = min(pw, int(math.ceil((c[2] - x) * sx)))
            r1 = min(ph, int(math.ceil((c[3] - y) * sy)))
            if c1 <= c0 or r1 <= r0:
                return
            data = crop_rgb(data, pw, c0, r0, c1, r1)
            x, y, w, h = x + c0 / sx, y + r0 / sy, (c1 - c0) / sx, (r1 - r0) / sy
            pw, ph = c1 - c0, r1 - r0
        self._add("rgb", (x, y), data=bytes(data), pw=pw, ph=ph, w=max(1, int(round(w))), h=max(1, int(round(h))))


class CanvasDiff:
    """Keeps a canvas' items equal to the last display list (by position). colors: role -> hex,
    fonts: {"font": family, "text_font": family}, images: path, w, h -> an image object.
    API 0.8: rgb(data, pw, ph, w, h) -> an image object of w x h pixels (raw RGB images; kept
    referenced here while shown), ascent(font) -> the ascent in pixels of a Tk font tuple (text
    on its baseline; default 0.8 of the size), family_ok(name) -> whether a family is installed
    (else the role's font)"""

    def __init__(self, canvas, colors, fonts=None, tag="zwdraw", images=None, rgb=None, ascent=None,
                 family_ok=None):
        self.canvas = canvas
        self.colors = colors
        self.fonts = fonts or {}
        self.tag = tag
        self.images = images
        self.rgb = rgb
        self.ascent = ascent
        self.family_ok = family_ok
        self._ascents = {}
        self._families = {}
        self._photos = {}       # item id -> the rgb image object shown (Tk drops unreferenced ones)
        self.prev = []          # [(op, coords, style)]
        self.ids = []
        self.creates = 0
        self.updates = 0

    def color(self, c):
        if c is None:
            return ""
        if isinstance(c, str) and c.startswith("#"):
            return c
        return self.colors.get(c, "#ffffff")

    def _family(self, st):
        fam = st.get("family")
        if fam:
            ok = self._families.get(fam)
            if ok is None:
                try:
                    ok = self._families[fam] = bool(self.family_ok(fam)) if self.family_ok else True
                except Exception:
                    ok = self._families[fam] = False
            if ok:
                return fam
        return self.fonts.get(st.get("font", "text_font"), "")

    def _font(self, st):
        return (self._family(st), -int(st.get("size", 12))) + (("bold",) if st.get("bold") else ())

    def _ascent(self, font):
        a = self._ascents.get(font)
        if a is None:
            a = None
            if self.ascent is not None:
                try:
                    a = float(self.ascent(font))
                except Exception:
                    a = None
            if a is None:
                a = 0.8 * abs(font[1])
            self._ascents[font] = a
        return a

    def _opts(self, op, style):
        st = dict(style)
        c = self.color(st.get("color"))
        o = {}
        if op == "line":
            o = {"fill": c, "width": st.get("width", 1)}
            if st.get("smooth"):
                o["smooth"] = True
            o["dash"] = st.get("dash") or ""
            if st.get("cap"):
                o["capstyle"] = st["cap"]
        elif op in ("polygon", "rect", "oval"):
            o = {"fill": c, "outline": self.color(st.get("outline")) if st.get("outline") else "",
                 "width": st.get("width") or 1}
        elif op == "arc":
            if st.get("style") in ("pieslice", "chord"):
                o = {"fill": c, "outline": "", "width": 0, "start": st.get("start", 0),
                     "extent": st.get("extent", 90), "style": st["style"]}
            else:
                o = {"outline": c, "width": st.get("width", 1), "start": st.get("start", 0),
                     "extent": st.get("extent", 90), "style": "arc"}
        elif op == "text":
            a = st.get("anchor", "center")
            o = {"fill": c, "text": st.get("text", ""), "anchor": "nw" if a == "baseline" else a,
                 "font": self._font(st)}
        elif op == "image":
            if self.images is not None:
                o = {"image": self.images(st.get("path"), st.get("w"), st.get("h")), "anchor": "nw"}
        elif op == "rgb":
            o = {"anchor": "nw"}
            if self.rgb is not None:
                try:
                    o["image"] = self.rgb(st["data"], st["pw"], st["ph"], st["w"], st["h"])
                except Exception:
                    pass
        return o

    def _coords(self, op, coords, style, ox, oy):
        c = self._abs(coords, ox, oy)
        if op == "rect":
            st = dict(style)
            if st.get("radius"):
                c = rounded(c, st["radius"])
        elif op == "text":
            st = dict(style)
            if st.get("anchor") == "baseline":
                c[1] -= self._ascent(self._font(st))
        return c

    def _create(self, op, coords, style, ox, oy):
        cv = self.canvas
        c = self._coords(op, coords, style, ox, oy)
        o = self._opts(op, style)
        self.creates += 1
        if op == "line":
            return cv.create_line(*c, tags=self.tag, **o)
        if op == "polygon":
            return cv.create_polygon(*c, tags=self.tag, **o)
        if op == "rect":
            if dict(style).get("radius"):
                return cv.create_polygon(*c, smooth=True, tags=self.tag, **o)
            return cv.create_rectangle(*c, tags=self.tag, **o)
        if op == "oval":
            return cv.create_oval(*c, tags=self.tag, **o)
        if op == "arc":
            return cv.create_arc(*c, tags=self.tag, **o)
        if op == "text":
            return cv.create_text(*c, tags=self.tag, **o)
        if op in ("image", "rgb"):
            iid = cv.create_image(*c, tags=self.tag, **o)
            if op == "rgb":
                self._photos[iid] = o.get("image")
            return iid
        raise ValueError(op)

    @staticmethod
    def _abs(coords, ox, oy):
        return [v + (ox if i % 2 == 0 else oy) for i, v in enumerate(coords)]

    def apply(self, items, ox=0.0, oy=0.0):
        cv = self.canvas
        prev, ids = self.prev, self.ids
        n = len(items)
        keep = 0
        new_ids = []
        moved = (ox, oy) != getattr(self, "_origin", (0.0, 0.0))
        for i, it in enumerate(items):
            if i >= len(prev) or prev[i][0] != it[0] or (it[0] == "rect" and dict(prev[i][2]).get("radius")
                                                         != dict(it[2]).get("radius")):
                break
            op, coords, style = it
            iid = ids[i]
            # (a text on its baseline moves when its font does)
            if coords != prev[i][1] or moved or (op == "text" and style != prev[i][2]
                                                 and dict(style).get("anchor") == "baseline"):
                cv.coords(iid, *self._coords(op, coords, style, ox, oy))
                self.updates += 1
            if style != prev[i][2]:
                o = self._opts(op, style)
                cv.itemconfigure(iid, **o)
                if op == "rgb":
                    self._photos[iid] = o.get("image")
                self.updates += 1
            new_ids.append(iid)
            keep = i + 1
        for iid in ids[keep:]:
            cv.delete(iid)
            self._photos.pop(iid, None)
        for it in items[keep:n]:
            new_ids.append(self._create(it[0], it[1], it[2], ox, oy))
        self.prev = list(items)
        self.ids = new_ids
        self._origin = (ox, oy)

    def clear(self):
        for iid in self.ids:
            self.canvas.delete(iid)
        self.prev, self.ids = [], []
        self._photos = {}


def rounded(c, r):
    """A rounded rectangle x0, y0, x1, y1 as polygon points (for create_polygon smooth=True)"""
    x0, y0, x1, y1 = c[:4]
    r = max(0.0, min(float(r), (x1 - x0) / 2, (y1 - y0) / 2))
    return [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1,
            x1 - r, y1, x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]


def rounded_points(x0, y0, x1, y1, r, n=4):
    """A rounded rectangle as a plain polygon (corners of n segments), for clipping"""
    r = max(0.0, min(float(r), (x1 - x0) / 2, (y1 - y0) / 2))
    pts = []
    for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for i in range(n + 1):
            a = math.radians(a0 + 90 * i / n)
            pts += [cx + r * math.cos(a), cy + r * math.sin(a)]
    return pts


# Geometric clipping (Tk can't clip canvas items)

def clip_segment(x0, y0, x1, y1, c):
    """Liang-Barsky: the part of the segment inside c = (x0, y0, x1, y1), or None"""
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x0 - c[0]), (dx, c[2] - x0), (-dy, y0 - c[1]), (dy, c[3] - y0)):
        if p == 0:
            if q < 0:
                return None
            continue
        t = q / p
        if p < 0:
            if t > t1:
                return None
            t0 = max(t0, t)
        else:
            if t < t0:
                return None
            t1 = min(t1, t)
    return x0 + t0 * dx, y0 + t0 * dy, x0 + t1 * dx, y0 + t1 * dy


def clip_polyline(pts, c):
    """A polyline cut to c: the runs inside, each a flat point list"""
    runs, cur = [], []
    for i in range(0, len(pts) - 2, 2):
        seg = clip_segment(pts[i], pts[i + 1], pts[i + 2], pts[i + 3], c)
        if seg is None:
            if cur:
                runs.append(cur)
                cur = []
            continue
        if cur and (cur[-2], cur[-1]) == (seg[0], seg[1]):
            cur += [seg[2], seg[3]]
        else:
            if cur:
                runs.append(cur)
            cur = list(seg)
    if cur:
        runs.append(cur)
    return runs


def clip_polygon(pts, c):
    """Sutherland-Hodgman: the polygon (flat points) cut to the rectangle c"""
    poly = [(pts[i], pts[i + 1]) for i in range(0, len(pts) - 1, 2)]
    for edge in range(4):
        if not poly:
            break
        inside = (lambda p: p[0] >= c[0], lambda p: p[0] <= c[2], lambda p: p[1] >= c[1],
                  lambda p: p[1] <= c[3])[edge]

        def cross(a, b, edge=edge):
            (ax, ay), (bx, by) = a, b
            if edge < 2:
                x = c[0] if edge == 0 else c[2]
                t = (x - ax) / (bx - ax) if bx != ax else 0.0
                return x, ay + t * (by - ay)
            y = c[1] if edge == 2 else c[3]
            t = (y - ay) / (by - ay) if by != ay else 0.0
            return ax + t * (bx - ax), y
        out = []
        prev = poly[-1]
        for cur in poly:
            if inside(cur):
                if not inside(prev):
                    out.append(cross(prev, cur))
                out.append(cur)
            elif inside(prev):
                out.append(cross(prev, cur))
            prev = cur
        poly = out
    return [v for p in poly for v in p]


# Raw RGB images (C-speed slicing, no PIL)

def crop_rgb(data, pw, c0, r0, c1, r1):
    """Columns c0..c1, rows r0..r1 of RGB888 data pw pixels wide"""
    mv = memoryview(data)
    return b"".join(mv[(r * pw + c0) * 3:(r * pw + c1) * 3] for r in range(r0, r1))


def scale_rgb(data, pw, ph, w, h):
    """RGB888 data (pw x ph) scaled to w x h, nearest neighbour: a slice assignment per target
    column over all rows at once, then the rows repeated"""
    w, h = max(1, int(w)), max(1, int(h))
    if (w, h) == (pw, ph):
        return bytes(data[:pw * ph * 3])
    src = bytes(data[:pw * ph * 3])
    wide = bytearray(w * ph * 3)
    for X in range(w):
        sx = min(pw - 1, int((X + 0.5) * pw / w))
        for ch in range(3):
            wide[3 * X + ch::3 * w] = src[3 * sx + ch::3 * pw]
    row = 3 * w
    starts = [min(ph - 1, int((Y + 0.5) * ph / h)) * row for Y in range(h)]
    return b"".join(wide[a:a + row] for a in starts)
