# SPDX-License-Identifier: GPL-3.0-or-later
"""Ultramaster KR-106: a manual QML port of Nicola Sulas' (Nicolaz71) widget for the original
KR-106 LV2 (zynthian-widgets, GPL-3.0-or-later), built from the generic themed components in
ports/components (Fader, TouchButton, Selector, Section, TabBar). Same function: the four
pages (SYNTH, ENV/CHORUS, PLAY, SET) with all 56 parameters, faders, toggle buttons and
selectors, the chorus OFF/I/II rule, the encoder groups (a touched control selects its group;
the four knobs then drive it), the arrows (up/down: page, left/right: group) and Z (the
native controller pages: collapses the widget). Unlike the original, a touch changes the
value at once (the original's first touch only armed the group): a fader drag sets the
controller directly, as the mixer's faders do. QML: KR106.qml."""

from PySide6.QtCore import Property, Signal, Slot

from zynthian_widgets_qt.ports.base import PortModel
from zynthian_widgets_qt.ports.kr106 import logic as L

QML = "KR106.qml"


class Model(PortModel):
    REFRESH_SEC = 1.0          # no monitors; controllers are read every tick (ctl_key)
    layoutChanged = Signal()

    def __init__(self, control, parent=None):
        super().__init__(control, parent)
        self.controls = {}
        self.page = 0
        self.group = L.ENCODER_GROUPS[0]
        self.collapse = None    # set by the view: Z shows the native controller pages
        self._layout = []

    def set_processor(self, processor):
        if processor is not self.processor:
            self.page = 0
            self.group = L.ENCODER_GROUPS[0]
        self.controls = L.resolve_controls(processor)
        self.processor = processor
        self._build_layout()
        super().set_processor(processor)
        self._bind_knobs()

    def monitor_interval(self):
        return 3600.0

    def refresh(self, force=False):
        # (no monitors to read: skip get_monitors_dict's IPC)
        if self.processor is None:
            return
        key = self.ctl_key()
        if not force and key == self._ctl_key and self._state:
            return
        self._ctl_key = key
        st = self.compute(False)
        if st != self._state:
            self._state = st
            self.stateChanged.emit()

    def ctl_key(self):
        return (self.page, self.group, tuple(getattr(self.controls.get(i), "value", None)
                                            for i in self._page_items()))

    # Layout (static per page)

    def _page_items(self):
        return [i for _, ids in L.PAGES[self.page][1] for i in ids]

    def _build_layout(self):
        sections = L.PAGES[self.page][1]
        widths = L.PAGE_WIDTHS.get(self.page)
        if widths is None:
            counts = [sum(i in L.CONTINUOUS for i in ids) for _, ids in sections]
            widths = [max(1.5, c + 0.55 * (len(ids) - c) + 0.5) for c, (_, ids) in zip(counts, sections)]
        total = float(sum(widths))
        out = []
        for (title, ids), w in zip(sections, widths):
            sliders, switches = [], []
            for i in ids:
                z = self.controls.get(i)
                entry = {"idx": i, "label": L.SHORT_LABELS.get(i, L.PARAMS[i]).upper(),
                         "kind": L.kind(i), "present": z is not None}
                if entry["kind"] == "select":
                    vals = L.choice_values(i, z)
                    entry["options"] = L.choice_labels(i, z, vals)
                (sliders if entry["kind"] == "slider" else switches).append(entry)
            out.append({"title": title, "band": L.BAND_COLORS.get(title, "white"), "weight": w / total,
                        "sliders": sliders, "switches": switches})
        self._layout = out
        self.layoutChanged.emit()

    @Property("QVariantList", notify=layoutChanged)
    def layout(self):
        return self._layout

    @Property("QVariantList", constant=True)
    def pages(self):
        return ["1 SYNTH", "2 ENV", "3 PLAY", "4 SET"]

    # State (values of the page's controls)

    def compute(self, fresh):
        vals = {}
        for i in self._page_items():
            z = self.controls.get(i)
            if z is None:
                vals[str(i)] = {"f": 0.5, "text": "N/A", "on": False, "sel": -1}
                continue
            lo, hi = L.limits(z)
            try:
                v = float(z.value)
            except (TypeError, ValueError):
                v = lo
            k = L.kind(i)
            if k == "slider":
                vals[str(i)] = {"f": L.clamp((v - lo) / (hi - lo), 0.0, 1.0), "text": L.slider_text(i, v, lo, hi)}
            elif k == "toggle":
                vals[str(i)] = {"on": v > lo}
            else:
                vals[str(i)] = {"sel": L.nearest(L.choice_values(i, z), v)}
        return {"page": self.page, "group": list(self.group), "values": vals}

    # Touch and buttons

    def _select(self, idx):
        g = L.GROUP_BY_PARAM.get(idx)
        if g is not None and g != self.group:
            self.group = g
            self._bind_knobs()

    def _bind_knobs(self):
        """The four knobs (and the controller column) show the selected group"""
        for i, idx in enumerate(self.group[:4]):
            z = self.controls.get(idx)
            if z is not None:
                try:
                    self.control.set_zcontroller(i, z)
                except Exception:
                    pass

    @Slot(int, float)
    def setFraction(self, idx, f):
        """A fader: set the controller at once (the mixer's way)"""
        z = self.controls.get(idx)
        if z is None:
            return
        lo, hi = L.limits(z)
        v = lo + L.clamp(f, 0.0, 1.0) * (hi - lo)
        if getattr(z, "is_integer", False):
            v = round(v)
        self._select(idx)
        if abs(float(z.value) - v) > (hi - lo) / 2000:
            z.set_value(v)
        self.refresh()

    def _set_binary(self, idx, state):
        z = self.controls.get(idx)
        if z is not None:
            lo, hi = L.limits(z)
            z.set_value(hi if state else lo)

    def _value(self, idx):
        try:
            return float(self.controls[idx].value)
        except (KeyError, TypeError, ValueError, AttributeError):
            return None

    def _chorus(self, idx, on):
        # OFF is an exclusive bypass, I and II are independent (the original's rule)
        if idx == 26:
            if on:
                self._set_binary(27, False)
                self._set_binary(28, False)
            self._set_binary(26, on)
        else:
            self._set_binary(idx, on)
            one = (self._value(27) or 0) > L.limits(self.controls.get(27))[0] if 27 in self.controls else False
            two = (self._value(28) or 0) > L.limits(self.controls.get(28))[0] if 28 in self.controls else False
            self._set_binary(26, not (one or two))

    @Slot(int)
    def toggleControl(self, idx):
        z = self.controls.get(idx)
        if z is None:
            return
        lo, hi = L.limits(z)
        on = float(z.value) <= lo
        if idx in (26, 27, 28):
            self._chorus(idx, True if idx == 26 else on)
        else:
            self._set_binary(idx, on)
        self._select(idx)
        self.refresh()

    @Slot(int, int)
    def choose(self, idx, n):
        z = self.controls.get(idx)
        if z is None:
            return
        vals = L.choice_values(idx, z)
        if 0 <= n < len(vals):
            z.set_value(vals[n])
        self._select(idx)
        self.refresh()

    @Slot(int)
    def setPage(self, page):
        page = int(L.clamp(page, 0, len(L.PAGES) - 1))
        if page != self.page:
            self.page = page
            items = self._page_items()
            self.group = L.GROUP_BY_PARAM[items[0]] if items else ()
            self._bind_knobs()
            self._build_layout()
            self.refresh()

    @Slot()
    def native(self):
        if callable(self.collapse):
            self.collapse()

    # Knobs and arrows (the original's zynpot_cb and cuia_arrow_*)

    def zynpot(self, i, d):
        if i not in (0, 1, 2, 3):
            return False
        if i >= len(self.group) or not d:
            return True
        idx = self.group[i]
        z = self.controls.get(idx)
        if z is None:
            return True
        if idx in L.CONTINUOUS:
            z.nudge(d)
        elif idx in (26, 27, 28):
            self._chorus(idx, d > 0)
        elif idx in L.TOGGLES:
            self._set_binary(idx, d > 0)
        else:
            vals = L.choice_values(idx, z)
            step = (1 if d > 0 else -1) * (-1 if idx == 34 else 1)
            z.set_value(vals[int(L.clamp(L.nearest(vals, float(z.value)) + step, 0, len(vals) - 1))])
        self.refresh()
        return True

    def cuia(self, name, params=None):
        name = name.lower()
        if name in ("arrow_up", "arrow_down"):
            self.setPage((self.page + (-1 if name == "arrow_up" else 1)) % len(L.PAGES))
            return True
        if name in ("arrow_left", "arrow_right", "arrow_prev", "arrow_next"):
            groups = L.PAGE_ENCODER_GROUPS[self.page]
            pos = groups.index(self.group) if self.group in groups else 0
            self.group = groups[(pos + (-1 if name in ("arrow_left", "arrow_prev") else 1)) % len(groups)]
            self._bind_knobs()
            self.refresh()
            return True
        return False
