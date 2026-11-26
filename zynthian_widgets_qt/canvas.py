"""A recording tkinter.Canvas: the item store (display list) a painter draws.

Tk semantics kept (tests/test_canvas.py): item ids count from 1 and are never reused; the stacking
order is the creation order, changed by tag_raise / tag_lower; "all" and ids (int or digit string)
work wherever a tag does; coords() returns floats; find_withtag returns a tuple in stacking
order; itemconfigure() without options returns the option dict; the defaults per item type
(line, polygon, text filled black; rectangle, oval, arc outlined black, not filled; "" = none).
Not supported: tag expressions ("a&&b"), the "current" tag, window items, postscript."""

import logging
import math

from zynthian_widgets_qt import fonts

# Tk's default options per item type (only the ones the painter uses; others are stored as given)
DEFAULTS = {
    "line": {"fill": "black", "width": 1.0, "dash": "", "smooth": False, "arrow": "none",
             "arrowshape": (8, 10, 3), "capstyle": "butt", "joinstyle": "round", "state": ""},
    "polygon": {"fill": "black", "outline": "", "width": 1.0, "dash": "", "smooth": False,
                "joinstyle": "round", "state": ""},
    "rectangle": {"fill": "", "outline": "black", "width": 1.0, "dash": "", "state": ""},
    "oval": {"fill": "", "outline": "black", "width": 1.0, "dash": "", "state": ""},
    "arc": {"fill": "", "outline": "black", "width": 1.0, "dash": "", "start": 0.0, "extent": 90.0,
            "style": "pieslice", "state": ""},
    "text": {"fill": "black", "text": "", "font": "TkDefaultFont", "anchor": "center",
             "justify": "left", "width": 0, "angle": 0.0, "state": ""},
    "image": {"image": "", "anchor": "center", "state": ""},
    "bitmap": {"bitmap": "", "anchor": "center", "state": ""},
    "window": {"window": "", "anchor": "center", "state": ""},
}

# Option name aliases (Tk accepts unique abbreviations; these are the ones seen in widgets)
_ALIASES = {"tag": "tags", "col": "fill", "colour": "fill", "color": "fill"}

# Options whose value is a number in Tk (strings like "2" are converted)
_FLOATS = {"width", "start", "extent", "angle"}


def _flatten(args):
    out = []
    for a in args:
        if isinstance(a, (list, tuple)):
            out.extend(_flatten(a))
        elif isinstance(a, str):
            out.extend(float(v) for v in a.split())
        else:
            out.append(float(a))
    return out


def _bool(v):
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "yes", "on", "bezier", "raw")
    return bool(v)


class Item:
    __slots__ = ("id", "type", "coords", "opts", "tags")

    def __init__(self, item_id, item_type, coords, opts, tags):
        self.id = item_id
        self.type = item_type
        self.coords = coords
        self.opts = opts
        self.tags = tags

    def opt(self, name):
        v = self.opts.get(name)
        return DEFAULTS[self.type].get(name, "") if v is None else v

    def __repr__(self):
        return f"<{self.type} {self.id} {self.coords} {self.opts} {self.tags}>"


class ItemStore:
    """The canvas items, in stacking order. Every change calls changed() (the painter's update)"""

    def __init__(self):
        self._items = {}
        self._order = []      # ids, bottom first
        self._next_id = 1
        self.version = 0
        self.listeners = []
        self.stats_created = 0

    # Change notification

    def changed(self):
        self.version += 1
        for f in self.listeners:
            f()

    # Lookup

    def _ids(self, tag_or_id):
        """Ids matching a tag or id, in stacking order"""
        if tag_or_id is None:
            return []
        if isinstance(tag_or_id, int) or (isinstance(tag_or_id, str) and tag_or_id.isdigit()):
            i = int(tag_or_id)
            return [i] if i in self._items else []
        if isinstance(tag_or_id, float) and tag_or_id.is_integer():
            return self._ids(int(tag_or_id))
        tag = str(tag_or_id)
        if tag == "all":
            return list(self._order)
        return [i for i in self._order if tag in self._items[i].tags]

    def _first(self, tag_or_id):
        ids = self._ids(tag_or_id)
        return self._items[ids[0]] if ids else None

    def items(self):
        """The items in stacking order (the painter's display list)"""
        items = self._items
        return [items[i] for i in self._order]

    def __len__(self):
        return len(self._order)

    # Creation

    def create(self, item_type, args, kw):
        coords = _flatten(args)
        opts = {}
        tags = []
        for k, v in kw.items():
            k = _ALIASES.get(k, k)
            if k == "tags":
                tags = self._tag_list(v)
            else:
                opts[k] = self._norm(k, v)
        if item_type in ("text", "image", "bitmap", "window") and len(coords) < 2:
            raise ValueError(f"wrong # coordinates for {item_type}: expected 2, got {len(coords)}")
        if item_type in ("rectangle", "oval", "arc") and len(coords) != 4:
            raise ValueError(f"wrong # coordinates for {item_type}: expected 4, got {len(coords)}")
        if item_type == "line" and len(coords) < 4:
            raise ValueError(f"wrong # coordinates for line: expected at least 4, got {len(coords)}")
        item_id = self._next_id
        self._next_id += 1
        self._items[item_id] = Item(item_id, item_type, coords, opts, tags)
        self._order.append(item_id)
        self.stats_created += 1
        self.changed()
        return item_id

    @staticmethod
    def _tag_list(v):
        if v is None or v == "":
            return []
        if isinstance(v, str):
            return v.split()
        return [str(t) for t in v]

    @staticmethod
    def _norm(k, v):
        if k in _FLOATS and isinstance(v, str):
            try:
                return float(v)
            except ValueError:
                return v
        if k == "smooth":
            return _bool(v)
        if k == "arrowshape" and isinstance(v, str):
            return tuple(float(x) for x in v.split())
        return v

    # Changes

    def delete(self, *args):
        gone = set()
        for a in args:
            gone.update(self._ids(a))
        if gone:
            for i in gone:
                del self._items[i]
            self._order = [i for i in self._order if i not in gone]
            self.changed()

    def coords(self, tag_or_id, *args):
        item = self._first(tag_or_id)
        if not args:
            return list(item.coords) if item else []
        if item is None:
            return None
        coords = _flatten(args)
        if coords != item.coords:
            item.coords = coords
            self.changed()
        return None

    def itemconfigure(self, tag_or_id, cnf=None, **kw):
        if cnf:
            kw = dict(cnf, **kw)
        ids = self._ids(tag_or_id)
        if not kw:
            item = self._items[ids[0]] if ids else None
            if item is None:
                return {}
            out = {}
            for k, d in DEFAULTS[item.type].items():
                out[k] = (k, "", "", d, item.opt(k))
            for k, v in item.opts.items():
                out[k] = (k, "", "", DEFAULTS[item.type].get(k, ""), v)
            out["tags"] = ("tags", "", "", "", " ".join(item.tags))
            return out
        dirty = False
        for i in ids:
            item = self._items[i]
            for k, v in kw.items():
                k = _ALIASES.get(k, k)
                if k == "tags":
                    tags = self._tag_list(v)
                    if tags != item.tags:
                        item.tags = tags
                        dirty = True
                    continue
                v = self._norm(k, v)
                if item.opts.get(k, _MISSING) != v:
                    if item.opt(k) != v:
                        dirty = True
                    item.opts[k] = v
        if dirty:
            self.changed()
        return None

    def itemcget(self, tag_or_id, option):
        item = self._first(tag_or_id)
        if item is None:
            return ""
        option = _ALIASES.get(option, option)
        if option == "tags":
            return " ".join(item.tags)
        return item.opt(option)

    def move(self, tag_or_id, dx, dy):
        dx, dy = float(dx), float(dy)
        if not dx and not dy:
            return
        ids = self._ids(tag_or_id)
        for i in ids:
            c = self._items[i].coords
            for j in range(0, len(c) - 1, 2):
                c[j] += dx
                c[j + 1] += dy
        if ids:
            self.changed()

    def moveto(self, tag_or_id, x="", y=""):
        box = self.bbox(tag_or_id)
        if box is None:
            return
        dx = float(x) - box[0] if x != "" else 0.0
        dy = float(y) - box[1] if y != "" else 0.0
        self.move(tag_or_id, dx, dy)

    def scale(self, tag_or_id, xo, yo, xs, ys):
        xo, yo, xs, ys = float(xo), float(yo), float(xs), float(ys)
        ids = self._ids(tag_or_id)
        for i in ids:
            c = self._items[i].coords
            for j in range(0, len(c) - 1, 2):
                c[j] = xo + (c[j] - xo) * xs
                c[j + 1] = yo + (c[j + 1] - yo) * ys
        if ids:
            self.changed()

    def tag_raise(self, tag_or_id, above=None):
        ids = self._ids(tag_or_id)
        if not ids:
            return
        rest = [i for i in self._order if i not in set(ids)]
        if above is None:
            pos = len(rest)
        else:
            ref = self._ids(above)
            if not ref:
                return
            pos = rest.index(ref[-1]) + 1 if ref[-1] in rest else len(rest)
        new = rest[:pos] + ids + rest[pos:]
        if new != self._order:
            self._order = new
            self.changed()

    def tag_lower(self, tag_or_id, below=None):
        ids = self._ids(tag_or_id)
        if not ids:
            return
        rest = [i for i in self._order if i not in set(ids)]
        if below is None:
            pos = 0
        else:
            ref = self._ids(below)
            if not ref:
                return
            pos = rest.index(ref[0]) if ref[0] in rest else 0
        new = rest[:pos] + ids + rest[pos:]
        if new != self._order:
            self._order = new
            self.changed()

    def addtag_withtag(self, newtag, tag_or_id):
        for i in self._ids(tag_or_id):
            if newtag not in self._items[i].tags:
                self._items[i].tags.append(newtag)

    def addtag_all(self, newtag):
        self.addtag_withtag(newtag, "all")

    def dtag(self, tag_or_id, tag_to_delete=None):
        tag_to_delete = tag_or_id if tag_to_delete is None else tag_to_delete
        for i in self._ids(tag_or_id):
            tags = self._items[i].tags
            while tag_to_delete in tags:
                tags.remove(tag_to_delete)

    def gettags(self, tag_or_id):
        item = self._first(tag_or_id)
        return tuple(item.tags) if item else ()

    def type(self, tag_or_id):
        item = self._first(tag_or_id)
        return item.type if item else None

    def find_withtag(self, tag_or_id):
        return tuple(self._ids(tag_or_id))

    def find_all(self):
        return tuple(self._order)

    def find_overlapping(self, x1, y1, x2, y2):
        x1, y1, x2, y2 = float(x1), float(y1), float(x2), float(y2)
        out = []
        for i in self._order:
            b = self.item_bbox(self._items[i])
            if b and b[0] <= x2 and b[2] >= x1 and b[1] <= y2 and b[3] >= y1:
                out.append(i)
        return tuple(out)

    def find_enclosed(self, x1, y1, x2, y2):
        out = []
        for i in self._order:
            b = self.item_bbox(self._items[i])
            if b and b[0] > x1 and b[1] > y1 and b[2] < x2 and b[3] < y2:
                out.append(i)
        return tuple(out)

    def find_closest(self, x, y, halo=None, start=None):
        hits = self.find_overlapping(x, y, x, y)
        if hits:
            return (hits[-1],)
        best, dist = None, None
        for i in self._order:
            b = self.item_bbox(self._items[i])
            if not b:
                continue
            dx = max(b[0] - x, 0, x - b[2])
            dy = max(b[1] - y, 0, y - b[3])
            d = dx * dx + dy * dy
            if dist is None or d <= dist:
                best, dist = i, d
        return (best,) if best is not None else ()

    # Geometry

    def bbox(self, *tags):
        boxes = []
        for t in tags or ("all",):
            for i in self._ids(t):
                b = self.item_bbox(self._items[i])
                if b:
                    boxes.append(b)
        if not boxes:
            return None
        return (min(b[0] for b in boxes), min(b[1] for b in boxes),
                max(b[2] for b in boxes), max(b[3] for b in boxes))

    def item_bbox(self, item):
        """Tk's bbox of one item (integer, a little larger than the shape), None if hidden"""
        if item.opt("state") == "hidden":
            return None
        c = item.coords
        if item.type == "text":
            x0, y0, w, h = text_box(item)
            return (math.floor(x0), math.floor(y0), math.ceil(x0 + w), math.ceil(y0 + h))
        if item.type in ("image", "bitmap", "window"):
            img = item.opt("image") if item.type == "image" else None
            w = img.width() if hasattr(img, "width") else 0
            h = img.height() if hasattr(img, "height") else 0
            x0, y0 = anchor_origin(c[0], c[1], w, h, item.opt("anchor"))
            return (math.floor(x0), math.floor(y0), math.ceil(x0 + w), math.ceil(y0 + h))
        if len(c) < 2:
            return None
        xs, ys = c[0::2], c[1::2]
        try:
            w = float(item.opt("width"))
        except (TypeError, ValueError):
            w = 1.0
        if item.type == "line" and item.opt("arrow") not in ("none", "", None):
            w = max(w, float(_arrowshape(item)[2]) * 2 + w)
        half = w / 2.0
        return (math.floor(min(xs) - half), math.floor(min(ys) - half),
                math.ceil(max(xs) + half) + 1, math.ceil(max(ys) + half) + 1)


_MISSING = object()


def _arrowshape(item):
    s = item.opt("arrowshape")
    try:
        a, b, c = (float(v) for v in s)
        return a, b, c
    except Exception:
        return 8.0, 10.0, 3.0


ANCHOR_FRACTIONS = {
    "nw": (0, 0), "n": (0.5, 0), "ne": (1, 0), "w": (0, 0.5), "center": (0.5, 0.5), "c": (0.5, 0.5),
    "e": (1, 0.5), "sw": (0, 1), "s": (0.5, 1), "se": (1, 1),
}


def anchor_origin(x, y, w, h, anchor):
    fx, fy = ANCHOR_FRACTIONS.get(str(anchor).lower(), (0.5, 0.5))
    return x - fx * w, y - fy * h


def wrap_lines(text, font, width):
    """The text's lines as Tk lays them out: split at newlines, wrapped at width (pixels, 0: no
    wrapping) at spaces (a word longer than the width is broken)"""
    lines = []
    for para in str(text).split("\n"):
        if width <= 0:
            lines.append(para)
            continue
        words = para.split(" ")
        cur = ""
        for word in words:
            cand = word if not cur else cur + " " + word
            if fonts.measure(font, cand) <= width or not cur:
                cur = cand
                while fonts.measure(font, cur) > width and len(cur) > 1:
                    # break a long word
                    n = len(cur)
                    while n > 1 and fonts.measure(font, cur[:n]) > width:
                        n -= 1
                    lines.append(cur[:n])
                    cur = cur[n:]
            else:
                lines.append(cur)
                cur = word
        lines.append(cur)
    return lines


_layouts = {}


def text_layout(item):
    """(lines, font key, metrics, line widths, block width): the painter and bbox share it.
    Cached by text, font and wrap width (the immediate-mode widgets create the same texts every
    frame)"""
    font = item.opt("font")
    try:
        wrap = float(item.opt("width") or 0)
    except (TypeError, ValueError):
        wrap = 0
    key = fonts.parse(font)
    text = item.opt("text")
    ck = (text, key, wrap, id(fonts.backend()))
    hit = _layouts.get(ck)
    if hit is not None:
        return hit
    lines = wrap_lines(text, key, wrap)
    m = fonts.backend().metrics(key)
    widths = [fonts.backend().measure(key, ln) for ln in lines]
    res = (lines, key, m, widths, max(widths) if widths else 0)
    if len(_layouts) > 4096:
        _layouts.clear()
    _layouts[ck] = res
    return res


def text_box(item):
    """(x, y, w, h) of a text item, from its anchor (Tk: the block of lines, linespace each)"""
    lines, key, m, widths, w = text_layout(item)
    h = m["linespace"] * max(1, len(lines))
    x0, y0 = anchor_origin(item.coords[0], item.coords[1], w, h, item.opt("anchor"))
    return x0, y0, w, h


def log_once(cache, key, msg):
    if key not in cache:
        cache.add(key)
        logging.warning(msg)
