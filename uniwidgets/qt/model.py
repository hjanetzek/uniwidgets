# SPDX-License-Identifier: GPL-3.0-or-later
"""The Qt backend's model: a declaration instance (the core's runtime) as a QObject for DeclView.qml.
The nodes are a list model (one row per node: kind, rectangle, static props, state); a value
change is a dataChanged of that row only, so a moving fader dirties one delegate. QML handles
drags locally and calls the semantic slots (setFraction, choose, press, release, setXY,
dragHandle) with the result, throttled; there is no Python round trip per pointer move.

It is shown through the shim's view (uniwidgets.shim.qt.view.TkWidgetView) like a manual port:
set_processor, refresh (ChainControl's 50 ms tick), zynpot, switch, cuia, stats, collapse."""

import time

from PySide6.QtCore import QAbstractListModel, QModelIndex, QObject, Qt, Property, Signal, Slot

from uniwidgets.core import layout as L
from uniwidgets.core import theme as T
from uniwidgets.core.runtime import Host, Instance

ROLES = {"kind": Qt.UserRole + 1, "nx": Qt.UserRole + 2, "ny": Qt.UserRole + 3, "nw": Qt.UserRole + 4,
         "nh": Qt.UserRole + 5, "props": Qt.UserRole + 6, "st": Qt.UserRole + 7, "nid": Qt.UserRole + 8}
ST_ROLE = ROLES["st"]


def _c(c):
    return "" if c is None else str(c)


def static_props(rt, n):
    """What a node's delegate needs besides its state (JSON-able)"""
    k = n.kind
    p = {}
    if k in ("fader", "knob", "toggle", "selector", "xy", "value", "stepper"):
        p["label"] = rt.label(n)
        p["accent"] = _c(rt.accent(n))
    if k == "knob":
        g = L.knob_geom(n.rect)
        x0, y0 = n.rect[:2]
        p["geom"] = {"wide": g["align"] == "w", "fs": g["fs"], "cx": g["cx"] - x0, "cy": g["cy"] - y0, "r": g["r"],
                     "label": [g["label"][0] - x0, g["label"][1] - y0, g["label"][2], g["label"][3]],
                     "value": [g["value"][0] - x0, g["value"][1] - y0, g["value"][2], g["value"][3]]}
    if k == "fader":
        p["marks"] = [[f, lb] for f, lb in rt.marks(n)]
        p["markBg"] = "panel" if rt._section_of(n) is not None else "background"
    if k == "selector":
        p["options"] = rt.options(n)
        p["cols"] = L.selector_cols(len(p["options"]), n.props.get("cols"), n.rect)
    elif k == "stepper":
        g = L.stepper_geom(n.rect, bool(p["label"]), L.stepper_orientation(n))
        p["vertical"] = L.stepper_orientation(n) == "vertical"
        x0, y0 = n.rect[:2]
        p["geom"] = dict({k_: [r[0] - x0, r[1] - y0, r[2], r[3]] for k_, r in g.items() if k_ != "fs"}, fs=g["fs"])
    elif k == "section":
        p.update(title=n.props["title"], accent=_c(n.props.get("accent")), titleRole=_c(n.props.get("title_role")))
    elif k == "tabbar":
        p.update(tabs=n.props["tabs"], sub=n.props.get("sub") or [], accent=_c(n.props.get("accent")) or "select")
    elif k in ("learn", "options"):
        p.update(label=n.props["label"], accent="select")
    elif k in ("button", "pad", "native"):
        p.update(label=n.props["label"], accent=_c(n.props.get("accent")) or ("meter_low" if k == "pad" else "text"))
    elif k == "label":
        p.update(spans=[[s, _c(c)] for s, c in n.props["spans"]], role=_c(n.props.get("role")) or "text",
                 size=float(n.props.get("size", 0.7)), align=n.props.get("align", "left"),
                 font=n.props.get("font", "font"), bold=bool(n.props.get("bold", True)))
    elif k == "value":
        p.update(role=_c(n.props.get("role")) or "text", size=float(n.props.get("size", 0.6)))
    elif k == "meter":
        p.update(horizontal=bool(n.props.get("horizontal")), label=n.props.get("label") or "")
    elif k == "plot":
        p.update(n=len(n.handles))
    elif k == "momentary":
        col, acc = n.props["color"], n.props.get("accent")
        p.update(shape=n.props["shape"], color="active" if callable(col) else _c(col), face=_c(n.props["face"]),
                 accent=("panel_line" if callable(acc) else _c(acc)) or "panel_line")
    elif k == "led":
        p.update(shape=n.props["shape"], color=_c(n.props["color"]), label=n.props.get("label") or "")
    elif k == "encoder":
        p.update(accent=_c(rt.accent(n)), face=_c(n.props["face"]), detentPx=float(n.props["detent_px"]))
    elif k in ("canvas", "displaylist"):
        p.update(touch=n.props.get("on_touch") is not None)
    elif k == "image":
        p.update(bg=_c(n.props["bg"]), label=n.props.get("label") or "", smooth=n.props["smooth"],
                 snap=float(n.props["snap"]))
    elif k == "steps":
        g = L.steps_geom(n.rect, len(n.rows), n.props["cols"], n.props["labels"], n.props["beat"])
        x0, y0 = n.rect[:2]
        rel = lambda rs: [[x - x0, y - y0, w, h] for x, y, w, h in rs]  # noqa: E731
        p.update(cols=n.props["cols"], rows=len(n.rows), cells=rel(g["cells"]),
                 labels=rel(g["labels"]) if n.props["labels"] else [], names=[r.label for r in n.rows],
                 accent=_c(rt.accent(n)), beat=n.props["beat"], long=n.on_long is not None)
    return p


def _rgb_photo(data, pw, ph, w, h):
    """A raw RGB image of a display list as the shim's PhotoImage (its painter draws it), scaled
    nearest in Python"""
    from uniwidgets.core.draw import scale_rgb
    from uniwidgets.shim import tk as _tk
    photo = _tk.PhotoImage(width=w, height=h)
    _tk.PhotoImage._by_name.pop(photo.name, None)       # (referenced by its item only)
    photo._tks_put_rgb(scale_rgb(data, pw, ph, w, h), w, h)
    return photo


def _ascent(font):
    from uniwidgets.shim import fonts
    return fonts.metrics(font)["ascent"]


_families = None


def _family_ok(name):
    global _families
    if _families is None:
        from PySide6.QtGui import QFontDatabase
        _families = {f.lower() for f in QFontDatabase.families()}
    return name.lower() in _families


class NodeModel(QAbstractListModel):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows = []

    def roleNames(self):
        return {v: k.encode() for k, v in ROLES.items()}

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self.rows):
            return None
        r = self.rows[index.row()]
        for k, v in ROLES.items():
            if v == role:
                return r.get(k)
        return None

    def reset(self, rows):
        """New rows. The same nodes (kinds and rectangles) as before: updated in place, so the
        delegates stay, and a drag another finger holds goes on through a rebuild"""
        same = len(rows) == len(self.rows) and all(
            a["kind"] == b["kind"] and (a["nx"], a["ny"], a["nw"], a["nh"]) == (b["nx"], b["ny"], b["nw"], b["nh"])
            for a, b in zip(rows, self.rows))
        if same and rows:
            changed = [i for i, (a, b) in enumerate(zip(rows, self.rows)) if a != b]
            self.rows = rows
            for i in changed:
                ix = self.index(i, 0)
                self.dataChanged.emit(ix, ix, [ROLES["props"], ST_ROLE])
            return
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def set_state(self, i, st):
        if 0 <= i < len(self.rows):
            self.rows[i]["st"] = st
            ix = self.index(i, 0)
            self.dataChanged.emit(ix, ix, [ST_ROLE])


class _QtHost(Host):
    def __init__(self, model):
        self.model = model
        self.control = model.control
        # a control may bring its own note path (zw_send_note; uniwidgets.standalone: the ParamModel's note())
        send = getattr(model.control, "zw_send_note", None)
        if callable(send):
            self.send_note = send

    def collapse(self):
        if callable(self.model.collapse):
            self.model.collapse()

    def rebuilt(self, rt):
        self.model._rebuilt()

    def changed(self, rt, ids):
        for i in ids:
            self.model.nodes.set_state(i, rt.states.get(i, {}))

    def drawn(self, rt, ids):
        for i in ids:
            self.model._drawn(i)

    def imaged(self, rt, ids):
        for i in ids:
            self.model.imaged.emit(i)


class DeclModel(QObject):
    rebuilt = Signal()
    drawn = Signal(int)
    imaged = Signal(int)
    toolChanged = Signal()

    def __init__(self, decl, control, parent=None, host_tools=True):
        super().__init__(parent)
        self.decl = decl
        self.control = control
        self.collapse = None            # set by the view: Z collapses the widget
        self.port_name = "zw:" + decl.__name__
        self._nodes = NodeModel(self)
        self.stores = {}                # node id -> the shim canvas its display list is diffed onto
        self.diffs = {}
        self.rt = Instance(decl, _QtHost(self), host_tools=host_tools)
        self.stats = self.rt.stats
        self._poll = None               # a timer at the images' fps (the ChainControl tick is 50 ms)

    @property
    def processor(self):
        return self.rt.processor

    @property
    def nodes_model(self):
        return self._nodes

    # The view's calls (as a manual port's)

    def set_processor(self, processor):
        if processor is not self.rt.processor or self.rt.root is None:
            self.rt.set_processor(processor)
        self.rt.show()
        self._poll_timer()

    def refresh(self, force=False):
        self.rt.tick()
        self._tool()

    def _tool(self):
        if self.rt.tool != getattr(self, "_last_tool", ""):
            self._last_tool = self.rt.tool
            self.toolChanged.emit()

    @Property(str, notify=toolChanged)
    def tool(self):
        """"learn" / "options" while the header's mode toggle is on: taps don't change values"""
        return self.rt.tool

    def zynpot(self, i, d):
        return self.rt.zynpot(i, d)

    def switch(self, i, t):
        return self.rt.switch(i, t)

    def cuia(self, name, params=None):
        r = self.rt.cuia(name, params)
        self._tool()
        return r

    def hide(self):
        self.rt.hide()
        self._poll_timer()

    # The runtime's

    def _rebuilt(self):
        rt = self.rt
        rows = []
        for n in rt.nodes:
            x, y, w, h = n.rect
            rows.append({"kind": n.kind, "nx": x, "ny": y, "nw": w, "nh": h, "props": static_props(rt, n),
                         "st": rt.states.get(n.id, {}), "nid": n.id})
        self.stores = {}
        self.diffs = {}
        self._nodes.reset(rows)
        self.rebuilt.emit()
        self._poll_timer()

    def _poll_timer(self):
        fps = self.rt.image_fps() if self.rt.shown else 0
        if fps <= 0:
            if self._poll is not None:
                self._poll.stop()
            return
        if self._poll is None:
            from PySide6.QtCore import QTimer
            self._poll = QTimer(self)
            self._poll.timeout.connect(self._on_poll)
        self._poll.setInterval(max(10, int(1000 / fps)))
        if not self._poll.isActive():
            self._poll.start()

    def _on_poll(self):
        t0 = time.perf_counter()
        self.rt.poll()
        self.stats.add("poll", time.perf_counter() - t0)

    def image(self, nid):
        """The newest frame of image node nid: (data, w, h, seq) or None"""
        return self.rt.images.get(nid)

    def _drawn(self, i):
        from uniwidgets.core.draw import CanvasDiff
        from uniwidgets.qt.canvas import new_store
        d = self.diffs.get(i)
        if d is None:
            cv = new_store()
            self.stores[i] = cv
            d = self.diffs[i] = CanvasDiff(cv, self.colors(), {"font": self.family, "text_font": self.text_family},
                                           rgb=_rgb_photo, ascent=_ascent, family_ok=_family_ok)
        d.apply(self.rt.drawings.get(i, []))
        self.drawn.emit(i)

    # The theme (the display lists' roles -> colours): QML tells it

    _colors = None
    family = "Audiowide"
    text_family = ""

    def colors(self):
        if self._colors is None:
            from uniwidgets.tk import role_table
            import types
            self._colors = role_table(types.SimpleNamespace())
        return self._colors

    @Slot("QVariantMap", str, str)
    def setTheme(self, colors, family, text_family):
        c = {k: (v.name() if hasattr(v, "name") else str(v)) for k, v in colors.items() if k in T.ROLES}
        if c and c != self._colors:
            self._colors = dict(self.colors(), **c)
            self.family, self.text_family = family, text_family or family
            for d in self.diffs.values():
                d.colors = self._colors
                d.fonts = {"font": self.family, "text_font": self.text_family}
                d.prev, old = [], d.ids
                for iid in old:
                    d.canvas.delete(iid)
                d.ids = []
            for i in list(self.diffs):
                self._drawn(i)

    @Slot(float)
    def setMinText(self, px):
        """The theme's smallest label (PortTheme.minLabelPx): the drawings' text floor"""
        self.rt.set_min_text(px)

    # QML

    @Property(float, notify=rebuilt)
    def layoutScale(self):
        """The layout's scale (the area against the reference size): sizes that are the same for
        every component of a kind (a fader's cap) scale with it, as in the Tk backend"""
        return float(self.rt.scale)

    @Property(QObject, constant=True)
    def nodes(self):
        return self._nodes

    @Slot(float, float)
    def setSize(self, w, h):
        t0 = time.perf_counter()
        self.rt.resize(w, h)
        self.stats.add("resize", time.perf_counter() - t0)

    @Slot(int, float)
    def setFraction(self, nid, f):
        self.rt.set_fraction(nid, f)

    @Slot(int, int)
    def choose(self, nid, i):
        self.rt.choose(nid, i)

    @Slot(int)
    def press(self, nid):
        self.rt.press(nid)
        self._tool()

    @Slot(int, int)
    def pressSub(self, nid, sub):
        self.rt.press(nid, sub)
        self._tool()

    @Slot(int)
    def release(self, nid):
        """A finger up on node nid (its newest press)"""
        self.rt.release(nid)

    @Slot(int, int)
    def releaseSub(self, nid, sub):
        """A finger up on part sub of node nid (a Steps cell, a Stepper button, a tab, a plot
        handle; < 0: none): each finger releases its own press"""
        self.rt.release(nid, sub if sub >= 0 else None)

    @Slot(int, int)
    def turn(self, nid, detents):
        """An encoder turned by a drag: detents (+ = clockwise)"""
        self.rt.turn(nid, detents)

    @Slot(int, str, float, float, int)
    def touch(self, nid, event, x, y, tid):
        """A touch point on a node with on_touch (API 0.8): "down", "move", "up" or "cancel", in
        node pixels; tid: the point's id (each finger its own)"""
        self.rt.touch(nid, event, x, y, tid)

    @Slot(int, float, float)
    def setXY(self, nid, fx, fy):
        self.rt.set_xy(nid, fx, fy)

    @Slot(int, int, float, float)
    def dragHandle(self, nid, hi, x, y):
        self.rt.drag_handle(nid, hi, x, y)
