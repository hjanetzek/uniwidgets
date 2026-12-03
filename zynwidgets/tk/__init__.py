# SPDX-License-Identifier: GPL-3.0-or-later
"""The Tk backend: a declaration as a zynthian Tk widget (a zynthian_widget_base subclass, which
zynthian_gui_control creates like any widget). Canvas items are created once per build and kept;
a value change is a coords / itemconfigure of that component's items. Colours come from
zynthian_gui_config (the roles table below). The only module of zynwidgets that imports tkinter."""

import logging
import threading

from zynwidgets.core import layout as L
from zynwidgets.core import theme as T
from zynwidgets.core.draw import CanvasDiff
from zynwidgets.core.gestures import Pointer
from zynwidgets.core.runtime import Host, Instance

_classes = {}
BOUND_KINDS = {"fader", "knob", "toggle", "selector", "xy", "stepper"}


def role_table(cfg):
    """The roles in zynthian_gui_config's palette (derived shades where Tk has none)"""
    def g(name, default):
        v = getattr(cfg, name, None)
        return v if isinstance(v, str) and v.startswith("#") and len(v) in (4, 7) else default
    bg = g("color_bg", "#000000")
    panel_bg = g("color_panel_bg", "#3a424d")
    tx = g("color_tx", "#ffffff")
    tx_off = g("color_tx_off", "#e0e0e0")
    on = g("color_on", "#ff0000")
    panel = T.blend(bg, panel_bg, 0.3)
    return {
        "background": bg, "panel": panel, "panel_line": g("color_panel_hl", "#2a323d"), "text": tx,
        "text_off": tx_off, "label": T.blend(bg, tx_off, 0.5), "accent": on, "select": on,
        "select_text": tx, "frame_active": tx, "button": panel_bg, "button_text": tx_off, "on_text": bg,
        "line": "#5a9ef0", "fill": "#203a58", "bar": "#3a78c0", "grid": "#2e4a2e", "zero": "#808080",
        "meter_low": g("color_hl", "#40b040"), "meter_high": g("color_error", "#e04040"),
        "bypass": "#b0b0b0", "track": T.blend(panel, "#ffffff", 0.12), "divider": "#666666",
        # semantic roles: zynthian's status colours (the mixer's mute red, MIDI learn yellow for
        # solo), the control grid's section colours as the groups
        "mute": "#cc0000", "solo": g("color_ml", "#f0f000"), "active": on, "warning": g("color_warn", "#ff9000"),
        "alert": g("color_error", "#ff0000"), "play": g("color_hl", "#00c000"),
        "record": g("color_low_on", "#b00000"), "value": tx, "host": tx,
        **{f"group_{i + 1}": c for i, c in enumerate(_GROUP_COLORS)},
    }


# group_1 .. group_6 (zynthian_control_grid_data's section colours, and its chain colour)
_GROUP_COLORS = ("#5a9ef0", "#f49500", "#03a598", "#c44795", "#f45c51", "#d8d8d8")


def _main_thread():
    return threading.current_thread() is threading.main_thread()


class _TkHost(Host):
    """The view's side. zynthian calls some widget methods from other threads (show_widget ->
    set_processor from the CUIA thread, zynpot_cb from the zynpot thread); Tk calls from there
    are marshalled by tkinter and can crash the UI (Python 3.14: a segfault in Tcl_ServiceEvent
    on create_polygon). So canvas work off the main thread is queued and done by the next
    refresh_gui (zynthian's 32 ms loop on the main thread)."""

    def __init__(self, widget):
        self.widget = widget
        self.control = widget.zyngui_control
        self.pending_rebuild = False
        self.pending_ids = set()
        self.pending_draw = set()

    def collapse(self):
        """Z: the native controller pages (hide the widget; the next page shown brings it back)"""
        ctl = self.control
        try:
            ctl.hide_widgets()
            for c in getattr(ctl, "zgui_controllers", ()):
                c.enable(True)
        except Exception as e:
            logging.warning(f"zynwidgets: collapse: {e}")

    def rebuilt(self, rt):
        if not _main_thread():
            self.pending_rebuild = True
            return
        self.pending_rebuild = False
        self.pending_ids.clear()
        self.pending_draw.clear()
        self.widget.view.rebuild(rt)

    def changed(self, rt, ids):
        if not _main_thread():
            self.pending_ids.update(ids)
            return
        self.widget.view.update(rt, ids)

    def drawn(self, rt, ids):
        if not _main_thread():
            self.pending_draw.update(ids)
            return
        self.widget.view.draw(rt, ids)

    def flush(self, rt):
        """The canvas work queued off the main thread (call on the main thread)"""
        if self.pending_rebuild:
            self.rebuilt(rt)
            return
        ids, self.pending_ids = sorted(self.pending_ids), set()
        draw, self.pending_draw = sorted(i for i in self.pending_draw if i in rt.drawings), set()
        if ids:
            self.widget.view.update(rt, ids)
        if draw:
            self.widget.view.draw(rt, draw)


class View:
    """The canvas items of one instance"""

    TAG = "zw"

    def __init__(self, canvas, colors, family, font_factory):
        self.cv = canvas
        self.colors = colors
        self.family = family
        self._font = font_factory
        self._fonts = {}
        self.items = {}         # node id -> {name: item id or [ids]}
        self.diffs = {}         # node id -> CanvasDiff
        self.creates = 0
        self.updates = 0

    # helpers

    def c(self, role, default="text"):
        return T.resolve(role, self.colors, default)

    def font(self, px, bold=False):
        px = max(6, int(round(px)))
        key = (px, bold)
        f = self._fonts.get(key)
        if f is None:
            f = self._font(family=self.family, size=-px, weight="bold" if bold else "normal")
            self._fonts[key] = f
        return f

    def fit(self, text, px, width, bold=False, minimum=7):
        """A font that fits text into width (QML's HorizontalFit)"""
        f = self.font(px, bold)
        try:
            w = f.measure(text)
        except Exception:
            return f
        if w > width > 0:
            px = max(minimum, px * width / w)
            f = self.font(px, bold)
            while px > minimum and f.measure(text) > width:
                px -= 1
                f = self.font(px, bold)
        return f

    def _new(self, kind, *args, **kw):
        self.creates += 1
        return getattr(self.cv, "create_" + kind)(*args, tags=self.TAG, **kw)

    def _text(self, rect, text, color, px, bold=False, anchor="center"):
        x, y, w, h = rect
        f = self.fit(text, px, w - 4, bold)
        ax = {"center": x + w / 2, "w": x + 2, "e": x + w - 2}[anchor]
        return self._new("text", ax, y + h / 2, text=text, fill=color, font=f, anchor=anchor)

    # build

    def rebuild(self, rt):
        self.cv.delete(self.TAG)
        self.items = {}
        self.diffs = {}
        self.creates = 0
        for n in rt.nodes:
            f = getattr(self, "_mk_" + n.kind, None)
            if f is not None:
                self.items[n.id] = f(rt, n) or {}
                if n.kind in BOUND_KINDS:
                    x, y, w, h = n.rect
                    self.items[n.id]["bind"] = self._new("text", x + w - 3, y + 3, text="", anchor="ne",
                                                         fill=self.c("select"), font=self.font(max(8, 9 * rt.scale)))
        self.update(rt, [n.id for n in rt.nodes])
        self.draw(rt, list(rt.drawings))

    def update(self, rt, ids):
        for i in ids:
            n = rt.nodes[i] if 0 <= i < len(rt.nodes) else None
            if n is None or i not in self.items:
                continue
            f = getattr(self, "_up_" + n.kind, None)
            st = rt.states.get(i, {})
            if f is not None:
                f(rt, n, st, self.items[i])
            it = self.items[i]
            if "bind" in it:
                self.cv.itemconfigure(it["bind"], text=st.get("bind", ""))
                if st.get("learn") and "frame" in it:
                    self.cv.itemconfigure(it["frame"], outline=self.c("select"), width=3)
                elif "frame" in it:
                    self.cv.itemconfigure(it["frame"], width=2)

    def draw(self, rt, ids):
        for i in ids:
            n = rt.nodes[i]
            items = rt.drawings.get(i)
            if items is None:
                continue
            d = self.diffs.get(i)
            if d is None:
                d = self.diffs[i] = CanvasDiff(self.cv, self.colors, {"font": self.family, "text_font": self.family},
                                               tag=self.TAG)
            d.apply(items, n.rect[0], n.rect[1])
            for hid in self.items.get(i, {}).get("handles", []):
                for iid in hid:
                    self.cv.tag_raise(iid)

    def accent(self, rt, n):
        return rt.accent(n)

    def _frame(self, n):
        x, y, w, h = n.rect
        return self._new("rectangle", x, y, x + w, y + h, outline="", width=2, fill="")

    def _button(self, rect, text, px=None):
        x, y, w, h = rect
        px = px or max(10, min(h * 0.34, 22))
        r = self._new("rectangle", x, y, x + w, y + h, fill=self.c("button"), outline=self.c("panel_line"), width=1)
        t = self._text(rect, text, self.c("text_off"), px)
        return [r, t]

    def _style_button(self, ids, on, accent, dimmed=False, down=False):
        r, t = ids
        a = self.c(accent)
        off = self.c("text_off") if T.off_neutral(accent) else a   # state roles: neutral while off
        fill = a if on else (T.blend(self.c("button"), "#000000", 0.25) if down else self.c("button"))
        self.cv.itemconfigure(r, fill=fill, outline=a if on else (off if not dimmed else self.c("panel_line")),
                              width=2 if on else 1)
        tc = self.c("on_text") if on else (self.c("label") if dimmed else off)
        self.cv.itemconfigure(t, fill=tc)
        self.updates += 2

    # components: _mk_* creates the items, _up_* updates them from the node's state

    def _mk_section(self, rt, n):
        x, y, w, h = n.rect
        b = L.band_height(h)
        bg = self._new("rectangle", x, y, x + w, y + h, fill=self.c("panel"), outline="")
        band = self._new("rectangle", x + 3, y, x + w - 3, y + b, fill=self.c("select"), outline="")
        t = self._text((x + 3, y, w - 6, b), n.props["title"], self.c("select_text"), b * 0.55, bold=True)
        return {"bg": bg, "band": band, "t": t}

    def _up_section(self, rt, n, st, it):
        a = n.props.get("accent")
        if a is None:
            a = "select" if st.get("sel") else "button"
        tr = n.props.get("title_role")
        tc = self.c(tr) if tr else (T.text_on(a, self.colors) if n.props.get("accent") or st.get("sel")
                                     else self.c("text_off"))
        self.cv.itemconfigure(it["band"], fill=self.c(a))
        self.cv.itemconfigure(it["t"], fill=tc)

    def _mk_fader(self, rt, n):
        x, y, w, h = n.rect
        g = L.fader_geom(n.rect, rt.scale)
        it = {"frame": self._frame(n)}
        it["label"] = self._text(g["label"], rt.label(n), self.c("text"), g["fs"], bold=True)
        it["value"] = self._text(g["value"], "", self.c("text_off"), g["fs"] * 0.9)
        sw = g["slot"]
        cx = g["cx"]
        it["slot"] = self._new("rectangle", cx - sw / 2, g["top"], cx + sw / 2, g["bottom"], fill=self.c("track"),
                               outline="")
        it["ticks"] = [self._new("line", x + w * 0.18, g["top"] + i * (g["bottom"] - g["top"]) / 8,
                                 x + w * 0.82, g["top"] + i * (g["bottom"] - g["top"]) / 8, fill=self.c("divider"))
                       for i in range(9)]
        it["fill"] = self._new("rectangle", cx - sw / 2, g["bottom"], cx + sw / 2, g["bottom"], outline="",
                               fill=self.c(self.accent(rt, n)))
        it["marks"] = self._fader_marks(rt, n, g)
        it["cap"] = self._new("rectangle", 0, 0, 1, 1, fill=self.c("button"), outline=self.c(self.accent(rt, n)), width=2)
        it["capline"] = self._new("line", 0, 0, 1, 1, fill=self.c(self.accent(rt, n)), width=2)
        it["g"] = g
        return it

    def _fader_marks(self, rt, n, g):
        """Scale-point marks (zynwidgets.core.marks): a tick across the slot, the label on a box of
        the background centred on the slot next to it; under the cap, over the fill"""
        items = []
        px = L.fader_mark_px(g, 7.0)
        bg = self.c("panel" if n.section is not None or rt._section_of(n) is not None else "background")
        for f, label in rt.marks(n):
            m = L.fader_mark(g, f, px)
            items.append(self._new("line", m["x0"], m["y"], m["x1"], m["y"], fill=self.c("text_off"), width=2))
            if label:
                x, w = n.rect[0], n.rect[2]
                font = self.fit(label, px, w - 8)
                try:
                    tw = min(w - 4, font.measure(label) + 6)
                except Exception:
                    tw = w * 0.6
                cx, ly, lh = g["cx"], m["ly"], m["lh"]
                items.append(self._new("rectangle", cx - tw / 2, ly, cx + tw / 2, ly + lh, fill=bg, outline=""))
                items.append(self._new("text", cx, ly + lh / 2, text=label, fill=self.c("text_off"), font=font,
                                       anchor="center"))
        return items

    def _up_fader(self, rt, n, st, it):
        g = it["g"]
        cv = self.cv
        avail = st.get("avail", True)
        a = self.c(self.accent(rt, n)) if avail else self.c("label")
        yv = g["bottom"] - st.get("f", 0.0) * (g["bottom"] - g["top"])
        cx, sw, cw, ch = g["cx"], g["slot"], g["cap_w"], g["cap"]
        cv.coords(it["fill"], cx - sw / 2, yv, cx + sw / 2, g["bottom"])
        cv.coords(it["cap"], cx - cw / 2, yv - ch / 2, cx + cw / 2, yv + ch / 2)
        cv.coords(it["capline"], cx - cw * 0.35, yv, cx + cw * 0.35, yv)
        cv.itemconfigure(it["value"], text=st.get("text", ""))
        cv.itemconfigure(it["frame"], outline=self.c("frame_active") if st.get("sel") else "")
        cv.itemconfigure(it["fill"], fill=a)
        cv.itemconfigure(it["cap"], outline=a, fill=self.c("button") if avail else self.c("track"))
        cv.itemconfigure(it["capline"], fill=a)
        cv.itemconfigure(it["label"], fill=self.c("text") if avail else self.c("label"))
        self.updates += 1

    def _mk_knob(self, rt, n):
        g = L.knob_geom(n.rect)
        cx, cy, r = g["cx"], g["cy"], g["r"]
        it = {"frame": self._frame(n), "g": g}
        it["label"] = self._text(g["label"], rt.label(n), self.c("text"), g["fs"], bold=True)
        it["value"] = self._text(g["value"], "", self.c("text_off"), g["fs"] * 0.9)
        wd = max(3, r * 0.18)
        it["track"] = self._new("arc", cx - r, cy - r, cx + r, cy + r, start=-45, extent=270, style="arc",
                                outline=self.c("track"), width=wd)
        it["arc"] = self._new("arc", cx - r, cy - r, cx + r, cy + r, start=225, extent=0, style="arc",
                              outline=self.c(self.accent(rt, n)), width=wd)
        return it

    def _up_knob(self, rt, n, st, it):
        f = st.get("f", 0.0)
        self.cv.itemconfigure(it["arc"], extent=-270 * f if f > 0.004 else -1,
                              outline=self.c(self.accent(rt, n)) if st.get("avail", True) else self.c("label"))
        self.cv.itemconfigure(it["value"], text=st.get("text", ""))
        self.cv.itemconfigure(it["frame"], outline=self.c("frame_active") if st.get("sel") else "")
        self.updates += 1

    def _mk_toggle(self, rt, n):
        return {"frame": self._frame(n), "b": self._button(L.toggle_geom(n.rect), rt.label(n))}

    def _up_toggle(self, rt, n, st, it):
        self._style_button(it["b"], st.get("on"), self.accent(rt, n), dimmed=not st.get("avail", True))
        self.cv.itemconfigure(it["frame"], outline=self.c("frame_active") if st.get("sel") else "")

    def _mk_stepper(self, rt, n):
        label = rt.label(n)
        g = L.stepper_geom(n.rect, bool(label), L.stepper_orientation(n))
        it = {"frame": self._frame(n)}
        if label:
            it["label"] = self._text(g["label"], label, self.c("text"), g["fs"], bold=True)
        bpx = min(g["dec"][3] * 0.6, 26)
        it["dec"] = self._button(g["dec"], "\u2212", px=bpx)
        it["inc"] = self._button(g["inc"], "+", px=bpx)
        vx, vy, vw, vh = g["value"]
        it["vbg"] = self._new("rectangle", vx, vy, vx + vw, vy + vh, fill=self.c("track"), outline="")
        it["value"] = self._new("text", vx + vw / 2, vy + vh / 2, text="", fill=self.c("text"),
                                font=self.font(min(vh * 0.45, 20), True), anchor="center")
        it["vpx"], it["vw"], it["vtext"] = min(vh * 0.45, 20), vw, None
        return it

    def _up_stepper(self, rt, n, st, it):
        avail = st.get("avail", True)
        a = self.accent(rt, n) if avail else "label"
        down = st.get("down", -1)
        for i, k in ((0, "dec"), (1, "inc")):
            can = avail and st.get(k, True)
            self._style_button(it[k], down == i, a if can else "label", dimmed=not can, down=down == i)
        text = st.get("text", "")
        if text != it["vtext"]:
            it["vtext"] = text
            self.cv.itemconfigure(it["value"], text=text, font=self.fit(text, it["vpx"], it["vw"] - 4, True))
        self.cv.itemconfigure(it["value"], fill=self.c("text") if avail else self.c("label"))
        if "label" in it:
            self.cv.itemconfigure(it["label"], fill=self.c("text") if avail else self.c("label"))
        self.cv.itemconfigure(it["frame"], outline=self.c("frame_active") if st.get("sel") else "")
        self.updates += 1

    def _mk_selector(self, rt, n):
        opts = rt.options(n)
        label = rt.label(n)
        g = L.selector_geom(n.rect, len(opts), n.props.get("cols"), bool(label))
        it = {"frame": self._frame(n)}
        if label:
            it["label"] = self._text(g["label"], label, self.c("text"), g["fs"], bold=True)
        it["cells"] = [self._button(c, o, px=min(g["fs"], c[3] * 0.42)) for c, o in zip(g["cells"], opts)]
        return it

    def _up_selector(self, rt, n, st, it):
        cur = st.get("cur", -1)
        avail = st.get("avail", True)
        a = self.accent(rt, n) if avail else "label"
        for i, b in enumerate(it["cells"]):
            self._style_button(b, i == cur, a, dimmed=not avail)
        self.cv.itemconfigure(it["frame"], outline=self.c("frame_active") if st.get("sel") else "")

    def _mk_tabbar(self, rt, n):
        tabs = n.props["tabs"]
        sub = n.props.get("sub") or []
        cells = L.tab_cells(n.rect, len(tabs))
        return {"cells": [self._button(c, t + ("\n" + sub[i] if i < len(sub) and sub[i] else ""))
                          for i, (c, t) in enumerate(zip(cells, tabs))]}

    def _up_tabbar(self, rt, n, st, it):
        for i, b in enumerate(it["cells"]):
            self._style_button(b, i == st.get("cur"), n.props.get("accent") or "select")

    def _mk_button(self, rt, n):
        return {"b": self._button(n.rect, n.props["label"])}

    def _up_button(self, rt, n, st, it):
        self._style_button(it["b"], st.get("on"), n.props.get("accent") or "text", down=st.get("down"))

    def _mk_pad(self, rt, n):
        return {"b": self._button(n.rect, n.props["label"])}

    def _up_pad(self, rt, n, st, it):
        self._style_button(it["b"], st.get("on"), n.props.get("accent") or "meter_low")

    def _mk_native(self, rt, n):
        b = self._button(n.rect, n.props["label"])
        self._style_button(b, False, "host")
        return {}

    def _mk_learn(self, rt, n):
        return {"b": self._button(n.rect, n.props["label"])}

    def _up_learn(self, rt, n, st, it):
        self._style_button(it["b"], st.get("on"), "host")

    _mk_options = _mk_learn
    _up_options = _up_learn

    def _mk_label(self, rt, n):
        x, y, w, h = n.rect
        spans = n.props["spans"]
        px = h * n.props.get("size", 0.7)
        bold = n.props.get("bold", True)
        text = "".join(s for s, _ in spans)
        f = self.fit(text, px, w - 4, bold)
        try:
            widths = [f.measure(s) for s, _ in spans]
        except Exception:
            widths = [len(s) * px * 0.6 for s, _ in spans]
        total = sum(widths)
        align = n.props.get("align", "left")
        cx = x + 2 if align == "left" else (x + (w - total) / 2 if align == "center" else x + w - 2 - total)
        ids = []
        for (s, c), sw in zip(spans, widths):
            ids.append(self._new("text", cx, y + h / 2, text=s, anchor="w", font=f,
                                 fill=self.c(c or n.props.get("role") or "text")))
            cx += sw
        return {"t": ids}

    def _mk_value(self, rt, n):
        x, y, w, h = n.rect
        return {"t": self._text(n.rect, "", self.c(n.props.get("role") or "text"), h * n.props.get("size", 0.6))}

    def _up_value(self, rt, n, st, it):
        self.cv.itemconfigure(it["t"], text=st.get("text", ""))

    @staticmethod
    def _meter_rect(n):
        """The bar's track: below the label (vertical meters, as the Qt LevelMeter)"""
        x, y, w, h = n.rect
        lh = max(12, w * 0.5) if n.props.get("label") and not n.props.get("horizontal") else 0
        return x, y + lh, w, h - lh, lh

    def _mk_meter(self, rt, n):
        x, y, w, h, lh = self._meter_rect(n)
        if lh:
            lb = str(n.props["label"])
            self._new("text", x + w / 2, y - lh / 2, text=lb, fill=self.c("label"),
                      font=self.fit(lb, min(14, lh * 0.8), w, False))
        bg = self._new("rectangle", x, y, x + w, y + h, fill=self.c("track"), outline="")
        bar = self._new("rectangle", x, y + h, x + w, y + h, fill=self.c("meter_low"), outline="")
        return {"bg": bg, "bar": bar}

    def _up_meter(self, rt, n, st, it):
        x, y, w, h, _ = self._meter_rect(n)
        f = st.get("f", 0.0)
        if n.props.get("horizontal"):
            self.cv.coords(it["bar"], x, y, x + w * f, y + h)
        else:
            self.cv.coords(it["bar"], x, y + h * (1 - f), x + w, y + h)
        self.cv.itemconfigure(it["bar"], fill=self.c("meter_high") if f > 0.95 else self.c("meter_low"))
        self.updates += 1

    def _mk_plot(self, rt, n):
        x, y, w, h = n.rect
        bg = self._new("rectangle", x, y, x + w, y + h, fill=self.c("panel"), outline=self.c("panel_line"))
        hs = []
        r = max(6, 9 * rt.scale)
        for hd in n.handles:
            o = self._new("oval", 0, 0, 1, 1, fill=self.c(hd.color or "select"), outline=self.c("text"), width=1)
            t = self._new("text", 0, 0, text=hd.label or "", fill=T.text_on(hd.color or "select", self.colors),
                          font=self.font(r * 1.1, True))
            hs.append((o, t))
        return {"bg": bg, "handles": hs, "r": r}

    def _up_plot(self, rt, n, st, it):
        x, y = n.rect[:2]
        r = it["r"]
        for (o, t), h in zip(it["handles"], st.get("handles") or []):
            self.cv.coords(o, x + h["x"] - r, y + h["y"] - r, x + h["x"] + r, y + h["y"] + r)
            self.cv.coords(t, x + h["x"], y + h["y"])
            self.updates += 1

    def _mk_xy(self, rt, n):
        x, y, w, h = n.rect
        bg = self._new("rectangle", x, y, x + w, y + h, fill=self.c("panel"), outline=self.c("panel_line"))
        hl = self._new("line", 0, 0, 1, 1, fill=self.c("grid"))
        vl = self._new("line", 0, 0, 1, 1, fill=self.c("grid"))
        dot = self._new("oval", 0, 0, 1, 1, fill=self.c(self.accent(rt, n)), outline=self.c("text"))
        lb = rt.label(n)
        if lb:
            self._new("text", x + 4, y + 4, text=lb, anchor="nw", fill=self.c("label"), font=self.font(12 * rt.scale))
        return {"bg": bg, "h": hl, "v": vl, "dot": dot, "r": max(6, 10 * rt.scale)}

    def _up_xy(self, rt, n, st, it):
        x, y, w, h = n.rect
        px, py = x + w * st.get("fx", 0.5), y + h * (1 - st.get("fy", 0.5))
        r = it["r"]
        self.cv.coords(it["h"], x, py, x + w, py)
        self.cv.coords(it["v"], px, y, px, y + h)
        self.cv.coords(it["dot"], px - r, py - r, px + r, py + r)
        self.updates += 1

    def _mk_steps(self, rt, n):
        g = L.steps_geom(n.rect, len(n.rows), n.props["cols"], n.props["labels"], n.props["beat"])
        it = {"g": g, "cells": [], "fills": [], "labels": [], "lfill": [], "heads": [], "hpos": []}
        for rect, row in zip(g["labels"], n.rows) if n.props["labels"] else ():
            x, y, w, h = rect
            r = self._new("rectangle", x, y, x + w, y + h, fill=self.c("button"), outline="")
            t = self._text(rect, row.label, self.c("text_off"), min(h * 0.5, 18), bold=True)
            it["labels"].append((r, t))
            it["lfill"].append(None)
        for x, y, w, h in g["cells"]:
            it["cells"].append(self._new("rectangle", x, y, x + w, y + h, fill=self.c("track"), outline=""))
            it["fills"].append(None)
        for _ in n.rows:
            it["heads"].append(self._new("rectangle", 0, 0, 1, 1, fill=self.c("meter_low"), outline="", state="hidden"))
            it["hpos"].append(-1)
        it["sel"] = self._new("rectangle", 0, 0, 1, 1, outline=self.c("frame_active"), width=2, fill="", state="hidden")
        it["selpos"] = None
        return it

    def steps_fill(self, rt, n, st, r, c):
        """A cell's colour: on (the accent, the intensity row scaled), off (two shades by beat)"""
        on = st.get("mask", [0] * (r + 1))[r] >> c & 1
        beat = n.props["beat"]
        off = self.c("track") if not beat or (c // beat) % 2 == 0 else T.blend(self.c("track"), self.c("panel"), 0.45)
        lens = st.get("len") or []
        if r < len(lens) and c >= lens[r]:
            # outside the row's length: darker (an on step there still shows, faint)
            out = T.blend(self.c("background"), self.c("panel"), 0.5)
            return T.blend(out, self.c(self.accent(rt, n)), 0.25) if on else out
        if not on:
            return off
        a = self.c(self.accent(rt, n))
        if st.get("dim", 0) >> r & 1:
            return T.blend(off, a, 0.35)
        vel = st.get("vel") or []
        if r == st.get("irow") and c < len(vel):
            return T.blend(off, a, 0.3 + 0.7 * vel[c])
        return a

    def _up_steps(self, rt, n, st, it):
        cv = self.cv
        cols = n.props["cols"]
        cells = it["g"]["cells"]
        for i, iid in enumerate(it["cells"]):
            f = self.steps_fill(rt, n, st, *divmod(i, cols))
            if f != it["fills"][i]:
                it["fills"][i] = f
                cv.itemconfigure(iid, fill=f)
                self.updates += 1
        flash = st.get("flash", 0)
        for r, (rect, t) in enumerate(it["labels"]):
            lit = (bool(flash >> r & 1), bool(st.get("dim", 0) >> r & 1))
            if lit != it["lfill"][r]:
                it["lfill"][r] = lit
                cv.itemconfigure(rect, fill=self.c("meter_low") if lit[0] else self.c("button"))
                cv.itemconfigure(t, fill=self.c("on_text") if lit[0] else self.c("label" if lit[1] else "text_off"))
                self.updates += 1
        for r, c in enumerate(st.get("pos", [])):
            if c == it["hpos"][r]:
                continue
            it["hpos"][r] = c
            hid = it["heads"][r]
            if c < 0:
                cv.itemconfigure(hid, state="hidden")
            else:
                x, y, w, h = cells[r * cols + c]
                cv.coords(hid, x, y + h * 0.78, x + w, y + h)
                cv.itemconfigure(hid, state="normal")
            self.updates += 1
        sel = tuple(st.get("sel", (-1, -1)))
        if sel != it["selpos"]:
            it["selpos"] = sel
            if sel[0] < 0:
                cv.itemconfigure(it["sel"], state="hidden")
            else:
                x, y, w, h = cells[sel[0] * cols + sel[1]]
                cv.coords(it["sel"], x + 1, y + 1, x + w - 1, y + h - 1)
                cv.itemconfigure(it["sel"], state="normal")
            self.updates += 1


def make_class(decl):
    """The Tk widget class for a declaration (cached)"""
    cls = _classes.get(decl)
    if cls is not None:
        return cls
    import tkinter
    import tkinter.font as tkfont
    from zyngui import zynthian_gui_config as cfg
    from zyngui import zynthian_widget_base

    class DeclHost(zynthian_widget_base.zynthian_widget_base):
        __zw_decl__ = decl

        def __init__(self, parent):
            super().__init__(parent)
            colors = role_table(cfg)
            self.widget_canvas = tkinter.Canvas(self, bg=colors["background"], bd=0, highlightthickness=0,
                                                relief="flat", width=1, height=1)
            self.widget_canvas.grid(row=0, column=0, sticky="news")
            try:
                self.columnconfigure(0, weight=1)
                self.rowconfigure(0, weight=1)
            except Exception:
                pass
            self.view = View(self.widget_canvas, colors, getattr(cfg, "font_family", "Audiowide"),
                             lambda **kw: tkfont.Font(**kw))
            self._lock = threading.RLock()      # the runtime is entered from several threads (see _TkHost)
            self.host = _TkHost(self)
            self.rt = Instance(decl, self.host)
            self.pointer = Pointer(self.rt)
            self.widget_canvas.bind("<ButtonPress-1>", lambda e: self._guard(self.pointer.down, e.x, e.y))
            self.widget_canvas.bind("<B1-Motion>", lambda e: self._guard(self.pointer.move, e.x, e.y))
            self.widget_canvas.bind("<ButtonRelease-1>", lambda e: self._guard(self.pointer.up, e.x, e.y))

        def _guard(self, f, *a):
            try:
                with self._lock:
                    return f(*a)
            except Exception as e:
                logging.exception(f"zynwidgets {decl.__name__}: {e}")

        def on_size(self, event):
            if super().on_size(event):
                self._guard(self.rt.resize, self.width, self.height)
                return True
            return False

        def set_processor(self, processor):
            # (zynthian calls this on every page change of the processor: same one, nothing to do)
            super().set_processor(processor)
            if processor is not self.rt.processor or self.rt.root is None:
                self._guard(self.rt.set_processor, processor)

        def show(self):
            super().show()
            self._guard(self.rt.show)

        def hide(self):
            super().hide()
            self._guard(self.rt.hide)

        def get_monitors(self):
            pass            # the runtime polls the monitors only when the declaration uses them

        def _tick(self):
            if _main_thread():
                self.host.flush(self.rt)
            self.rt.tick()

        def refresh_gui(self):
            self._guard(self._tick)

        def zynpot_cb(self, i, dval):
            return bool(self._guard(self.rt.zynpot, i, dval))

        def switch(self, i, t):
            return bool(self._guard(self.rt.switch, i, t))

        def hide_on_select_mode(self):
            return bool(decl.hide_on_select)

        def destroy(self):
            try:
                self.rt.release_all()
            except Exception:
                pass
            super().destroy()

    def _cuia(name):
        def f(self, params=None):
            return bool(self._guard(self.rt.cuia, name, params))
        f.__name__ = "cuia_" + name
        return f

    names = {"arrow_up", "arrow_down", "arrow_left", "arrow_right", "arrow_prev", "arrow_next", "back"}
    names |= {k[5:] for k in dir(decl) if k.startswith("cuia_")}
    for name in names:
        setattr(DeclHost, "cuia_" + name, _cuia(name))
    DeclHost.__name__ = DeclHost.__qualname__ = f"zynthian_widget_{decl.__name__}"
    _classes[decl] = DeclHost
    return DeclHost
