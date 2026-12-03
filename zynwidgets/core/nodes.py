# SPDX-License-Identifier: GPL-3.0-or-later
"""The node tree a declaration's build() returns: layout containers and components. Nodes are
plain data; the runtime (runtime.py) resolves them against the processor, the layout solver
(layout.py) gives them rectangles and the backends draw them."""

from zynwidgets.core import theme

INTERACTIVE = {"fader", "knob", "selector", "toggle", "button", "pad", "tabbar", "native", "learn", "options", "xy",
               "plot", "steps", "stepper"}
BOUND = {"fader", "knob", "selector", "toggle", "value", "xy", "stepper"}       # kinds bound to one or two symbols
CONTAINERS = {"row", "column", "grid", "stack", "section"}


class Node:
    kind = "node"

    def __init__(self, *children, weight=1.0, min=0, key=None, on_tap=None, on_long=None, on_double=None,
                 long_ms=600, **props):
        flat = []
        for c in children:
            if c is None or c is False:
                continue
            if isinstance(c, (list, tuple)):
                flat.extend(x for x in c if x is not None and x is not False)
            else:
                flat.append(c)
        for c in flat:
            if not isinstance(c, Node):
                raise TypeError(f"{type(self).__name__}: a child is {type(c).__name__}, not a zw node")
        self.children = flat
        self.weight = float(weight)
        self.min = min
        self.key = key
        self.on_tap = on_tap
        self.on_long = on_long
        self.on_double = on_double
        self.long_ms = long_ms
        self.props = props
        # set by the runtime
        self.id = -1
        self.rect = (0.0, 0.0, 0.0, 0.0)
        self.parent = None
        self.group = None            # encoder group index (bound controls)
        self.section = None          # the Section node it is in

    def __repr__(self):
        return f"<{self.kind} {self.props.get('sym') or self.props.get('title') or self.props.get('label') or ''} {self.rect}>"

    @property
    def interactive(self):
        return self.kind in INTERACTIVE or bool(self.on_tap or self.on_long or self.on_double)

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()


# Layout


class Row(Node):
    """Children side by side; widths by weight= (min= pixels at the 590x440 reference)"""
    kind = "row"

    def __init__(self, *children, gap=4, margin=0, **kw):
        super().__init__(*children, gap=gap, margin=margin, **kw)


class Column(Node):
    """Children one below the other; heights by weight="""
    kind = "column"

    def __init__(self, *children, gap=4, margin=0, **kw):
        super().__init__(*children, gap=gap, margin=margin, **kw)


class Grid(Node):
    """Children in rows of cols cells"""
    kind = "grid"

    def __init__(self, *children, cols=2, gap=4, margin=0, **kw):
        super().__init__(*children, cols=max(1, int(cols)), gap=gap, margin=margin, **kw)


class Stack(Node):
    """Children on top of each other, each filling the area"""
    kind = "stack"


class Spacer(Node):
    kind = "spacer"

    def __init__(self, weight=1.0, **kw):
        super().__init__(weight=weight, **kw)


class Section(Node):
    """A titled frame with an accent band, and an encoder group (or several: the controls'
    group= keys, else chunks of four). Its controls: the sliders side by side; the switches and
    selectors below them while the sliders keep about half the widget's height, else in columns
    beside them at full height (switches="below"|"right"|"left" picks; split: the sliders' share of
    the height below, of the width beside; cols: the switch columns, "row": one per switch)."""
    kind = "section"

    def __init__(self, title, *children, accent=None, title_role=None, split=None, cols=None, switches=None,
                 **kw):
        if switches not in (None, "below", "left", "right"):
            raise ValueError(f"Section {title!r}: switches={switches!r} (below, left or right)")
        super().__init__(*children, title=str(title), accent=theme.check(accent, "accent"),
                         title_role=theme.check(title_role, "title_role"), split=split, cols=cols,
                         switches=switches, **kw)


# Components


def _bound(cls_kind):
    class _B(Node):
        kind = cls_kind

        def __init__(self, sym, label=None, accent=None, group=None, **kw):
            super().__init__(sym=sym, label=label, accent=theme.check(accent, "accent"), **kw)
            self.group_key = group
    return _B


class Fader(_bound("fader")):
    """A fader on a controller: label above, value text below (fmt(value, zctrl) -> str),
    steps= snaps (default: the zctrl's enum values for an enum). marks=[(value, label), ...]:
    labelled marks on the travel; None (default): the port's single LV2 scale point on a
    continuous control (zynwidgets.core.marks); False: none"""

    def __init__(self, sym, label=None, fmt=None, steps=None, horizontal=False, marks=None, **kw):
        if marks not in (None, False, True):
            try:
                marks = [(float(v), str(lb)) for v, lb in marks]
            except (TypeError, ValueError):
                raise ValueError(f"Fader {sym!r}: marks= is a list of (value, label), None or False") from None
        super().__init__(sym, label=label, fmt=fmt, steps=steps, horizontal=horizontal, marks=marks, **kw)


class Knob(_bound("knob")):
    """A rotary control (vertical drag)"""

    def __init__(self, sym, label=None, fmt=None, **kw):
        super().__init__(sym, label=label, fmt=fmt, **kw)


class Selector(_bound("selector")):
    """All options as segments, the current one lit (options: labels, values: the controller
    values, default: the zctrl's enum)"""

    def __init__(self, sym, options=None, values=None, label=None, cols=None, **kw):
        super().__init__(sym, label=label, options=options, values=values, cols=cols, **kw)


class Stepper(_bound("stepper")):
    """A value for fine tuning: - and + buttons around its text (fmt(value, zctrl) -> str), label
    above. A tap steps once, holding repeats (after repeat_ms, every repeat_every ms); the knob
    of its encoder group steps too. step: the increment (default: the enum's next value, 1 for an
    integer controller, 1/100 of the range otherwise); at the ends it clamps, or wraps (wrap).
    orientation="vertical": + / value / - in a column (in a section: in the fader row)"""

    def __init__(self, sym, label=None, fmt=None, step=None, wrap=False, repeat_ms=400, repeat_every=80,
                 orientation="horizontal", **kw):
        if orientation not in ("horizontal", "vertical"):
            raise ValueError(f"Stepper orientation: 'horizontal' or 'vertical', not {orientation!r}")
        super().__init__(sym, label=label, fmt=fmt, step=step, wrap=bool(wrap), repeat_ms=int(repeat_ms),
                         repeat_every=int(repeat_every), orientation=orientation, **kw)


class Toggle(_bound("toggle")):
    """An on/off button on a controller"""


class Value(_bound("value")):
    """A controller's value as text"""

    def __init__(self, sym, label=None, fmt=None, role="text", size=0.6, **kw):
        super().__init__(sym, label=label, fmt=fmt, role=theme.check(role), size=size, **kw)


class Button(Node):
    """A button (on_tap, on_long, on_double); on: a callable -> bool (lit), evaluated per tick"""
    kind = "button"

    def __init__(self, label, on=None, accent=None, **kw):
        super().__init__(label=str(label), on=on, accent=theme.check(accent, "accent"), **kw)


class Pad(Node):
    """An audition pad: note on while pressed (on the processor's channel)"""
    kind = "pad"

    def __init__(self, label, note=60, vel=100, accent="meter_low", **kw):
        super().__init__(label=str(label), note=int(note), vel=int(vel), accent=theme.check(accent, "accent"), **kw)


def Pads(*pads, gap=4, **kw):
    """Pads in a row"""
    return Row(*pads, gap=gap, **kw)


class TabBar(Node):
    """Tabs bound to a state field (bind="tab"): a tap sets it; sub: a second line per tab"""
    kind = "tabbar"

    def __init__(self, tabs, bind="tab", sub=None, accent=None, **kw):
        super().__init__(tabs=[str(t) for t in tabs], bind=bind, sub=[str(s) for s in sub] if sub else None,
                         accent=theme.check(accent, "accent"), **kw)


class NativeButton(Node):
    """Collapses the widget to the native controller pages (zynthian's own list)"""
    kind = "native"

    def __init__(self, label="Z", **kw):
        super().__init__(label=str(label), **kw)


class LearnButton(Node):
    """MIDI learn mode: while it is on, tapping a control starts MIDI learn for its controller (as
    zynthian's control screen); values don't change. Off (or BACK) ends it"""
    kind = "learn"

    def __init__(self, label="LEARN", **kw):
        super().__init__(label=str(label), **kw)


class OptionsButton(Node):
    """Options mode: while it is on, tapping a control opens its controller options (as a long
    press on zynthian's control screen); values don't change. It stays on until tapped again"""
    kind = "options"

    def __init__(self, label="OPT", **kw):
        super().__init__(label=str(label), **kw)


HOST_TOOLS = ("native", "learn", "options")


def drop_host_tools(node):
    """The tree without zynthian's host buttons (Z, LEARN, OPT) and the spacer next to them, for
    hosts without zynthian's pages, MIDI learn and options (zynwidgets.standalone): the other
    children of their row take the width. Changes the tree in place, returns it"""
    kids, drop = node.children, [c.kind in HOST_TOOLS for c in node.children]
    if any(drop):
        for i, c in enumerate(kids):
            # a spacer that separates a run of host buttons from the rest
            if c.kind == "spacer" and not drop[i] and ((i > 0 and drop[i - 1]) or (i + 1 < len(kids) and drop[i + 1])):
                drop[i] = True
                break
        node.children = [c for c, d in zip(kids, drop) if not d]
    for c in node.children:
        drop_host_tools(c)
    return node


def Header(*children, z="Z", learn="LEARN", options="OPT", weight=1, **kw):
    """A header row: the children, then (after a gap) Z, the MIDI learn and the options toggles"""
    tools = [Spacer(weight=2), NativeButton(z, weight=5), LearnButton(learn, weight=8), OptionsButton(options, weight=6)]
    return Row(*children, *tools, weight=weight, **kw)


class Label(Node):
    """Static text; text may be a list of spans: "plain" or (text, role / zw.Color)"""
    kind = "label"

    def __init__(self, text, role="text", size=0.7, align="left", font="font", bold=True, **kw):
        spans = text if isinstance(text, (list, tuple)) else [text]
        spans = [(s, None) if isinstance(s, str) else (str(s[0]), theme.check(s[1])) for s in spans]
        super().__init__(spans=spans, role=theme.check(role), size=size, align=align, font=font, bold=bold, **kw)

    @property
    def text(self):
        return "".join(s for s, _ in self.props["spans"])


class Meter(Node):
    """A level from a monitor (an output port) in lo..hi (dB by default)"""
    kind = "meter"

    def __init__(self, monitor, lo=-60.0, hi=0.0, label=None, horizontal=False, **kw):
        super().__init__(monitor=monitor, lo=float(lo), hi=float(hi), label=label, horizontal=horizontal, **kw)


class Axis:
    """A linear axis lo..hi (grid: lines, or a list of values)"""

    log = False

    def __init__(self, lo, hi, grid=0, label=None):
        self.lo, self.hi = float(lo), float(hi)
        self.grid = grid
        self.label = label

    def norm(self, v):
        span = self.hi - self.lo
        return (float(v) - self.lo) / span if span else 0.0

    def denorm(self, f):
        return self.lo + float(f) * (self.hi - self.lo)

    def samples(self, n):
        n = max(2, int(n))
        return [self.denorm(i / (n - 1)) for i in range(n)]

    def grid_values(self):
        if isinstance(self.grid, (list, tuple)):
            return [float(v) for v in self.grid]
        n = int(self.grid or 0)
        return [self.denorm(i / n) for i in range(1, n)] if n > 1 else []


class LogAxis(Axis):
    log = True

    def __init__(self, lo, hi, grid=None, label=None):
        super().__init__(lo, hi, grid, label)
        if self.lo <= 0:
            raise ValueError("LogAxis: lo must be > 0")

    def norm(self, v):
        import math
        v = max(float(v), 1e-12)
        return math.log(v / self.lo) / math.log(self.hi / self.lo)

    def denorm(self, f):
        return self.lo * (self.hi / self.lo) ** float(f)

    def grid_values(self):
        if isinstance(self.grid, (list, tuple)):
            return [float(v) for v in self.grid]
        out, d = [], 1.0
        while d <= self.hi:
            for m in (1, 2, 5):
                v = m * d
                if self.lo < v < self.hi:
                    out.append(v)
            d *= 10
        return out


class Handle:
    """A draggable point of a Plot on one or two controllers (x=, y= symbols)"""

    def __init__(self, x=None, y=None, color=None, label=None, on_tap=None, on_double=None):
        self.x, self.y = x, y
        self.color = theme.check(color, "handle colour")
        self.label = label
        self.on_tap, self.on_double = on_tap, on_double


class Plot(Node):
    """A curve area: axes in plugin units, grid lines, handles, and draw(g, plot) for the curve"""
    kind = "plot"

    def __init__(self, x=None, y=None, draw=None, handles=(), fps=15, **kw):
        super().__init__(draw=draw, fps=fps, **kw)
        self.x = x or Axis(0, 1)
        self.y = y or Axis(0, 1)
        self.handles = list(handles)

    # node pixels <-> axis units (rect set by the solver)

    def px(self, xv, yv):
        x, y, w, h = self.rect
        return w * self.x.norm(xv), h * (1.0 - self.y.norm(yv))

    def map(self, xs, ys):
        """[x0, y0, x1, y1, ...] in node pixels, ys clamped to the plot"""
        _, _, w, h = self.rect
        out = []
        for xv, yv in zip(xs, ys):
            out.append(w * self.x.norm(xv))
            out.append(h * (1.0 - min(1.0, max(0.0, self.y.norm(yv)))))
        return out

    def map_fill(self, xs, ys, base=None):
        """A polygon under the curve down to base (default: the axis' lower end)"""
        _, _, w, h = self.rect
        b = self.y.lo if base is None else base
        by = h * (1.0 - min(1.0, max(0.0, self.y.norm(b))))
        pts = self.map(xs, ys)
        if not pts:
            return []
        return [pts[0], by] + pts + [pts[-2], by]

    def value_at(self, px, py):
        """Node pixels -> (x value, y value)"""
        _, _, w, h = self.rect
        fx = min(1.0, max(0.0, px / w)) if w else 0.0
        fy = min(1.0, max(0.0, 1.0 - py / h)) if h else 0.0
        return self.x.denorm(fx), self.y.denorm(fy)


class StepRow:
    """One row of a Steps grid. Its sources (each a monitor symbol: an output port, a callable ->
    value, or a constant): mask: bit c = column c on; pos: the row's playing step (-1: none,
    shown at pos - the grid's offset); length: the row's steps (cells from step length on are
    drawn as outside; None or a value < 0: all inside)"""

    def __init__(self, label="", mask=0, pos=-1, length=None):
        self.label = str(label)
        self.mask, self.pos, self.length = mask, pos, length


class Steps(Node):
    """A step grid: rows x cols cells, on/off from a bit mask per row, a playhead per row, trigger
    flashes per row (flash: a bit mask, bit r = row r), the selected cell (selected: a callable
    -> (row, col) or None), and per-cell intensity of one row (intensity: cols sources in
    0..intensity_max, for the row intensity_row returns, default the selected one), rows dimmed
    (dimmed: a bit mask, e.g. the muted tracks). Sources:
    a monitor symbol, a callable or a constant; offset: the step number of the first column
    (a source, e.g. the page x 16). on_tap(row, col), on_long(row, col): the cell touched (with
    on_long, on_tap fires on release unless the long press did). labels: the row labels at the
    left; beat: a wider gap every beat columns."""
    kind = "steps"

    def __init__(self, rows, cols=16, flash=None, selected=None, offset=0, intensity=None, intensity_row=None,
                 intensity_max=127, dimmed=None, accent=None, labels=True, beat=4, **kw):
        rows = [r if isinstance(r, StepRow) else StepRow(*r) for r in rows]
        if intensity is not None and len(intensity) != cols:
            raise ValueError(f"Steps: intensity has {len(intensity)} sources, not cols={cols}")
        super().__init__(cols=max(1, int(cols)), flash=flash, selected=selected, offset=offset,
                         intensity=list(intensity) if intensity is not None else None, intensity_row=intensity_row,
                         intensity_max=float(intensity_max), dimmed=dimmed, accent=theme.check(accent, "accent"),
                         labels=bool(labels), beat=int(beat or 0), **kw)
        self.rows = rows

    def monitor_syms(self):
        """The monitor symbols its sources name"""
        p = self.props
        srcs = [p["flash"], p["offset"], p["intensity_row"], p["dimmed"]] + list(p["intensity"] or [])
        for r in self.rows:
            srcs += [r.mask, r.pos, r.length]
        return [s for s in srcs if isinstance(s, str)]


class XY(Node):
    """A 2D pad on two controllers"""
    kind = "xy"

    def __init__(self, xsym, ysym, label=None, accent=None, **kw):
        super().__init__(sym=xsym, ysym=ysym, label=label, accent=theme.check(accent, "accent"), **kw)


class Canvas(Node):
    """The escape hatch: draw(g, node) into a display list (draw.Graphics)"""
    kind = "canvas"

    def __init__(self, draw, fps=15, **kw):
        super().__init__(draw=draw, fps=fps, **kw)


class Auto(Node):
    """zw.auto(sym): the component the controller's kind asks for (resolved by the runtime)"""
    kind = "auto"

    def __init__(self, sym, label=None, group=None, **kw):
        super().__init__(sym=sym, label=label, **kw)
        self.group_key = group


def auto(sym, label=None, group=None, **kw):
    return Auto(sym, label=label, group=group, **kw)
