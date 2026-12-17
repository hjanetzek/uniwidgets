# SPDX-License-Identifier: GPL-3.0-or-later
"""Display lists in the "ED" format 1 (Anton's Lua widgets: electra-one docs/display-list.md),
decoded in pure Python and drawn as Graphics items (draw.py), which both backends render:
zw.DisplayList (API 0.8). Nothing here imports Anton.

decode(data) -> List: the header and the ops as (opcode, fields) tuples; unknown ops are
skipped by their length, an op running past the end ends the list, a version other than 1 is
refused (DisplayListError).

render(dl, g, w, h, ...) draws it into Graphics g at w x h node pixels, in the unit's pixel
model (a pixel (x, y) is the square to (x + 1, y + 1); lines and outlines one unit pixel wide
through the pixel centres), scaled; clipped to the list's area (CLIP_RECT, SAVE / RESTORE too).
Text is drawn per word (a run of the bytes 0x21-0x7E) at the firmware's pen of its first byte,
or per glyph (glyphs=True: exact, more items; always for family 1, the unit's narrowed face,
which the backends draw unnarrowed), in the family, weight and pixel size the op
gives; other bytes are not drawn (the unit draws them as spaces)."""

import struct

from uniwidgets.core.theme import PALETTE_ROLES

FORMAT_VERSION = 1
FLAG_BITMAP = 1
FLAG_TRUNCATED = 2

OP_SAVE, OP_RESTORE, OP_CLIP_RECT = 0x01, 0x02, 0x03
OP_SET_COLOR, OP_SET_TEXT_BACKGROUND, OP_CLEAR = 0x04, 0x05, 0x06
OP_PIXEL, OP_LINE, OP_RECT, OP_FILL_RECT = 0x10, 0x11, 0x12, 0x13
OP_ROUND_RECT, OP_FILL_ROUND_RECT, OP_TRIANGLE, OP_FILL_TRIANGLE = 0x14, 0x15, 0x16, 0x17
OP_ELLIPSE, OP_FILL_ELLIPSE, OP_FILL_CURVE, OP_ARC = 0x1A, 0x1B, 0x1C, 0x1D
OP_TEXT, OP_BITMAP = 0x20, 0x30

PALETTE_BACKGROUND = 16
PALETTE_NONE = 0xFF
# the Electra One's named colours 0..5 (WHITE, RED, ORANGE, BLUE, GREEN, PURPLE) -> the theme's
# palette roles (zw.DisplayList's default palette, API 0.9; as zynthian-ui's GridWidgetCell);
# BACKGROUND is the node's bg (the cell's background); colours given as ARGB stay as they are
THEME_PALETTE = dict(enumerate(PALETTE_ROLES))

# ED font families -> installed faces (the theme's text font where missing); family 1 is Open
# Sans SemiCondensed on the unit (Open Sans narrowed to 87.5 %: neither backend narrows it)
FAMILIES = ("Liberation Sans", "Open Sans", "DejaVu Sans Mono", "Open Sans")

_SHAPES = {OP_PIXEL: "<2f", OP_LINE: "<4f", OP_RECT: "<4f", OP_FILL_RECT: "<4f", OP_ROUND_RECT: "<5f",
           OP_FILL_ROUND_RECT: "<5f", OP_TRIANGLE: "<6f", OP_FILL_TRIANGLE: "<6f", OP_ELLIPSE: "<4f",
           OP_FILL_ELLIPSE: "<4f", OP_FILL_CURVE: "<3fI", OP_ARC: "<6f", OP_CLIP_RECT: "<4f"}
_SIZES = {op: struct.calcsize(f) for op, f in _SHAPES.items()}
_TEXT_HEAD = "<3f4B2f2H2fI"
_TEXT_SIZE = struct.calcsize(_TEXT_HEAD)
_BITMAP_HEAD = "<4f3I"
_BITMAP_SIZE = struct.calcsize(_BITMAP_HEAD)


class DisplayListError(ValueError):
    pass


class List:
    """A decoded list: width, height (logical), flags, ops [(opcode, fields tuple)], declared
    (the header's op count)"""

    __slots__ = ("width", "height", "flags", "ops", "declared")

    def __init__(self, width, height, flags, ops, declared):
        self.width, self.height, self.flags, self.ops, self.declared = width, height, flags, ops, declared

    @property
    def bitmap(self):
        return bool(self.flags & FLAG_BITMAP)


def _finite(t):
    return tuple(0.0 if isinstance(v, float) and (v != v or v in (float("inf"), float("-inf"))) else v for v in t)


def _read(fmt, size, data, at, length):
    """A known op's fields: read only as far as known, zeros past a short payload"""
    if length >= size:
        return _finite(struct.unpack_from(fmt, data, at))
    return _finite(struct.unpack_from(fmt, bytes(data[at:at + length]) + bytes(size - length)))


def decode(data):
    """The list in data (bytes-like) -> List"""
    mv = memoryview(data) if not isinstance(data, memoryview) else data
    n = len(mv)
    if n < 16 or bytes(mv[0:2]) != b"ED":
        raise DisplayListError("not a display list")
    version, hlen, width, height, count, flags = struct.unpack_from("<BBHHIH", mv, 2)
    if version != FORMAT_VERSION:
        raise DisplayListError(f"display list version {version} (this decoder: {FORMAT_VERSION})")
    at = max(hlen, 16)
    ops = []
    add = ops.append
    unpack = struct.unpack_from
    shapes, sizes = _SHAPES, _SIZES
    while at + 8 <= n:
        op, _f, length = unpack("<HHI", mv, at)
        at += 8
        if at + length > n:
            break                   # (runs past the end: the list ends)
        if op in shapes:
            add((op, _read(shapes[op], sizes[op], mv, at, length)))
        elif op in (OP_SET_COLOR, OP_SET_TEXT_BACKGROUND, OP_CLEAR):
            add((op, _read("<IB", 5, mv, at, length)))
        elif op in (OP_SAVE, OP_RESTORE):
            add((op, ()))
        elif op == OP_TEXT:
            head = _read(_TEXT_HEAD, _TEXT_SIZE, mv, at, length)
            k = head[-1]
            p = at + _TEXT_SIZE
            if k * 5 > length - _TEXT_SIZE:
                k = 0               # (more characters than the op holds: none drawn)
            pens = _finite(unpack("<%df" % k, mv, p)) if k else ()
            text = bytes(mv[p + 4 * k:p + 5 * k])
            add((op, head[:-1] + (pens, text)))
        elif op == OP_BITMAP:
            head = _read(_BITMAP_HEAD, _BITMAP_SIZE, mv, at, length)
            pw, ph = head[4], head[5]
            p = at + _BITMAP_SIZE
            add((op, head + (mv[p:p + min(length - _BITMAP_SIZE, pw * ph * 4)],)))
        # else: an op of a newer format, skipped
        at += length
    return List(width, height, flags, ops, count)


def argb_to_rgb(pixels, pw, ph):
    """ARGB32 little-endian pixels (bytes B, G, R, A) -> RGB888, in C-speed slices"""
    a = bytes(pixels[:pw * ph * 4])
    rgb = bytearray(pw * ph * 3)
    rgb[0::3] = a[2::4]
    rgb[1::3] = a[1::4]
    rgb[2::3] = a[0::4]
    return bytes(rgb)


def _hex(argb):
    return "#%06x" % (argb & 0xFFFFFF)


def colour_map(palette, bg):
    """The palette as given to zw.DisplayList -> {index: role or "#rrggbb"}; None: the theme
    mapping (THEME_PALETTE); False: the list's own colours; BACKGROUND -> bg unless given"""
    if palette is False:
        return {}
    m = dict(THEME_PALETTE if palette is None else palette)
    m.setdefault(PALETTE_BACKGROUND, bg)
    return m


def fit_rect(dl, w, h, fit="stretch"):
    """(ox, oy, sx, sy): where the list goes in a w x h node"""
    if dl.width <= 0 or dl.height <= 0:
        return 0.0, 0.0, 1.0, 1.0
    sx, sy = w / dl.width, h / dl.height
    if fit == "aspect":
        s = min(sx, sy)
        return (w - dl.width * s) / 2, (h - dl.height * s) / 2, s, s
    return 0.0, 0.0, sx, sy


def render(dl, g, w, h, colours=None, fit="stretch", glyphs=False):
    """Draws dl into Graphics g (node pixels, w x h). colours: colour_map(...) ({} or None: the
    list's own ARGB). Returns the number of items added"""
    colours = colours or {}
    n0 = len(g.items)
    ox, oy, sx, sy = fit_rect(dl, w, h, fit)
    s = (sx * sy) ** 0.5            # a unit pixel's size (lines, outlines)
    lw = max(1.0, s)
    W, H = dl.width, dl.height
    full = (ox, oy, W * sx, H * sy)
    clip = full
    stack = []
    g.clip(*clip)
    white = colours.get(0) or "#ffffff"
    col = white

    def X(x):
        return ox + x * sx

    def Y(y):
        return oy + y * sy

    def colour(f):
        argb, idx = f[0], f[1]
        c = colours.get(idx)
        if c is not None:
            return c
        return None if (argb >> 24) == 0 else _hex(argb)

    rect, line, polygon = g.rect, g.line, g.polygon
    for op, f in dl.ops:
        if op == OP_SET_COLOR:
            col = colour(f)
        elif op == OP_FILL_RECT or op == OP_PIXEL:
            if col is None:
                continue
            if op == OP_PIXEL:
                x, y, ww, hh = f[0], f[1], 1.0, 1.0
            else:
                x, y, ww, hh = f
            if ww > 0 and hh > 0:
                rect(X(x), Y(y), ww * sx, hh * sy, color=col)
        elif op == OP_TEXT:
            if col is None:
                continue
            x, y, _w, _al, _face, _size, _sp, base, _lh, fam, weight, psize, _tw, pens, text = f
            px = psize * sy
            if px < 1:
                continue
            family = FAMILIES[fam] if 0 <= fam < 4 else FAMILIES[0]
            by = Y(y + base)
            # (family 1 is narrowed on the unit, which neither backend can: its glyphs each at their pen)
            per_glyph = glyphs or fam == 1
            i, k = 0, min(len(text), len(pens))
            while i < k:
                b = text[i]
                if b <= 0x20 or b > 0x7E:
                    i += 1
                    continue
                j = i + 1
                if not per_glyph:
                    while j < k and 0x20 < text[j] <= 0x7E:
                        j += 1
                g.text(X(x + pens[i]), by, text[i:j].decode("ascii"), color=col, anchor="baseline", px=px,
                       family=family, weight=weight)
                i = j
        elif op == OP_LINE:
            if col is not None:
                x1, y1, x2, y2 = f
                line(X(x1 + 0.5), Y(y1 + 0.5), X(x2 + 0.5), Y(y2 + 0.5), color=col, width=lw, cap="projecting")
        elif op == OP_RECT or op == OP_ROUND_RECT or op == OP_FILL_ROUND_RECT:
            x, y, ww, hh = f[:4]
            r = f[4] if op != OP_RECT else 0.0
            if col is None or ww <= 0 or hh <= 0:
                continue
            if op == OP_FILL_ROUND_RECT:
                if r <= 0:
                    rect(X(x), Y(y), ww * sx, hh * sy, color=col)
                else:
                    rect(X(x), Y(y), ww * sx, hh * sy, color=col, radius=min(r + 0.5, min(ww, hh) / 2) * s)
            elif r <= 0:
                for ex, ey, ew, eh in ((x, y, ww, 1), (x, y + hh - 1, ww, 1), (x, y, 1, hh), (x + ww - 1, y, 1, hh)):
                    rect(X(ex), Y(ey), ew * sx, eh * sy, color=col)
            else:
                # 1 wide through the edge pixels' centres (inset 0.5): its outer edge is the box
                # (Graphics' outlines lie inside their box), the corner's radius r + 0.5
                rect(X(x), Y(y), ww * sx, hh * sy, role=None, outline=col, width=lw,
                     radius=(min(r, min(ww, hh) / 2) + 0.5) * s)
        elif op == OP_TRIANGLE:
            if col is not None:
                x1, y1, x2, y2, x3, y3 = f
                for a, b, c, d in ((x1, y1, x2, y2), (x2, y2, x3, y3), (x3, y3, x1, y1)):
                    line(X(a + 0.5), Y(b + 0.5), X(c + 0.5), Y(d + 0.5), color=col, width=lw, cap="projecting")
        elif op == OP_FILL_TRIANGLE:
            if col is not None:
                x1, y1, x2, y2, x3, y3 = f
                polygon([X(x1 + 0.5), Y(y1 + 0.5), X(x2 + 0.5), Y(y2 + 0.5), X(x3 + 0.5), Y(y3 + 0.5)],
                        color=col, outline=col, width=lw)
        elif op == OP_ELLIPSE:
            if col is not None:
                cx, cy, rx, ry = f
                k = lw / 2
                g.ellipse(X(cx + 0.5), Y(cy + 0.5), rx * sx + k, ry * sy + k, role=None, outline=col, width=lw)
        elif op == OP_FILL_ELLIPSE:
            if col is not None:
                cx, cy, rx, ry = f
                g.ellipse(X(cx + 0.5), Y(cy + 0.5), (rx + 0.5) * sx, (ry + 0.5) * sy, color=col)
        elif op == OP_FILL_CURVE:
            if col is not None:
                cx, cy, r, seg = f
                start = (180.0, 90.0, 0.0, 270.0)[seg & 3]
                g.arc(X(cx + 0.5), Y(cy + 0.5), (r + 0.5) * sx, start, 90.0, color=col, style="pieslice",
                      ry=(r + 0.5) * sy)
        elif op == OP_ARC:
            if col is None:
                continue
            cx, cy, r, a0, a1, t = f
            t = max(1.0, t)
            if r <= 0:
                continue
            inner, outer = max(0.0, r - t / 2), r + t / 2
            sweep = min(abs(a1 - a0), 360.0)
            # (the unit: clockwise from twelve; Tk: counter-clockwise from three)
            g.arc(X(cx + 0.5), Y(cy + 0.5), outer * sx, 90.0 - min(a0, a1), -sweep, color=col,
                  width=max(1.0, (outer - inner) * s), ry=outer * sy)
        elif op == OP_CLEAR:
            c = colour(f)
            if c is not None:
                rect(full[0], full[1], full[2], full[3], color=c)
        elif op == OP_SAVE:
            stack.append((clip, col))
        elif op == OP_RESTORE:
            if stack:
                clip, col = stack.pop()
                g.clip(*clip)
        elif op == OP_CLIP_RECT:
            x, y, ww, hh = f
            x0, y0 = max(clip[0], X(x)), max(clip[1], Y(y))
            x1, y1 = min(clip[0] + clip[2], X(x + max(0.0, ww))), min(clip[1] + clip[3], Y(y + max(0.0, hh)))
            clip = (x0, y0, max(0.0, x1 - x0), max(0.0, y1 - y0))
            g.clip(*clip)
        elif op == OP_BITMAP:
            x, y, ww, hh, pw, ph, fmt, px = f
            if fmt != 1 or pw <= 0 or ph <= 0 or pw > 4096 or ph > 4096 or len(px) < pw * ph * 4:
                continue
            g.image_rgb(X(x), Y(y), ww * sx, hh * sy, argb_to_rgb(px, pw, ph), pw, ph)
        # SET_TEXT_BACKGROUND: what the unit's anti-aliasing blends onto, nothing here
    g.clip()
    return len(g.items) - n0


def to_logical(dl_size, w, h, x, y, fit="stretch"):
    """Node pixels -> the list's logical coordinates (dl_size: (width, height))"""
    W, H = dl_size
    if W <= 0 or H <= 0 or w <= 0 or h <= 0:
        return x, y
    ox, oy, sx, sy = fit_rect(List(W, H, 0, (), 0), w, h, fit)
    return (x - ox) / sx, (y - oy) / sy
