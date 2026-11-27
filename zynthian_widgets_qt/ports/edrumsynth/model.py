# SPDX-License-Identifier: GPL-3.0-only
"""eDrumSynth: a drum-machine view of the LXR drum engine (mdt-lv2's eDrumSynth, GPL-3.0-only;
the engine: Erica Synths' LXR firmware via OpenElixir-02 and MicroDexed-touch), built from the
generic themed components (TabBar, TouchButton, Fader, Selector, Section). A strip of the six
voice slots (tap: select, the pad below: audition its note), the selected voice's SOUND and MOD
pages (the MOD sections follow the slot's engine), the FX / MASTER page, and the global MIDI
mode (Kit / Multi) and LXR CC switch in the header. A section is an encoder group: a touched
control selects it and the four knobs drive it; arrows: up/down the voice, left/right the
group; Z the native controller pages. A drag sets the controller at once. QML: EDrumSynth.qml."""

from PySide6.QtCore import Property, Signal, Slot

from zynthian_widgets_qt.ports.base import PortModel
from zynthian_widgets_qt.ports.edrumsynth import logic as L

QML = "EDrumSynth.qml"


class Model(PortModel):
    layoutChanged = Signal()

    def __init__(self, control, parent=None):
        super().__init__(control, parent)
        self.page = 0
        self.voice = 0
        self.group = 0
        self.collapse = None
        self._layout = []
        self._layout_key = None
        self._notes = {}

    def zctrl(self, sym):
        try:
            return self.processor.controllers_dict.get(sym)
        except AttributeError:
            return None

    def set_processor(self, processor):
        if processor is not self.processor:
            self.page = self.voice = self.group = 0
        self.processor = processor
        self._build_layout()
        self._bind_knobs()
        self.refresh(force=True)

    def monitor_interval(self):
        return 3600.0

    def refresh(self, force=False):
        # no monitors: skip get_monitors_dict's IPC
        if self.processor is None:
            return
        if self._layout_key != self._key():
            self._build_layout()
            self._bind_knobs()
        key = self.ctl_key()
        if not force and key == self._ctl_key and self._state:
            return
        self._ctl_key = key
        st = self.compute(False)
        if st != self._state:
            self._state = st
            self.stateChanged.emit()

    def _engines(self):
        return [L.engine_of(getattr(self.zctrl(p + "_mix_engine"), "value", e)) for p, _, e, _ in L.SLOTS]

    def _key(self):
        return (self.page, self.voice, self._engines()[self.voice])

    def _items(self):
        return [c["sym"] for sec in self._layout for c in sec["controls"]]

    def ctl_key(self):
        syms = self._items() + [p + "_mix_engine" for p, _, _, _ in L.SLOTS] + [L.MIDI_MODE, L.LXR_CC]
        return (self.page, self.voice, self.group, tuple(getattr(self.zctrl(s), "value", None) for s in syms))

    # Layout (static per page, voice and engine)

    def _build_layout(self):
        try:
            present = set(self.processor.controllers_dict)
        except AttributeError:
            present = set()
        engine = self._engines()[self.voice]
        out = []
        for title, items in L.sections(self.page, self.voice, engine, present):
            controls = []
            for sym, label in items:
                z = self.zctrl(sym)
                k = L.kind(z)
                c = {"sym": sym, "label": label, "kind": k}
                if k == "select":
                    c["options"] = [str(x) for x in z.labels]
                controls.append(c)
            out.append({"title": title, "controls": controls,
                        "sliders": [c for c in controls if c["kind"] in ("slider", "step")],
                        "switches": [c for c in controls if c["kind"] in ("select", "toggle")]})
        self._layout = out
        self._layout_key = self._key()
        self.group = int(L.clamp(self.group, 0, max(0, len(out) - 1)))
        self.layoutChanged.emit()

    @Property("QVariantList", notify=layoutChanged)
    def layout(self):
        return self._layout

    @Property("QVariantList", constant=True)
    def pages(self):
        return L.PAGES

    @Property("QVariantList", constant=True)
    def voices(self):
        return [{"label": lb, "engine": L.ENGINES[e].upper(), "pads": [{"label": p, "note": n} for p, n in pads]}
                for _, lb, e, pads in L.SLOTS]

    # State

    def compute(self, fresh):
        vals = {}
        for sym in self._items():
            z = self.zctrl(sym)
            if z is None:
                continue
            lo, hi = L.limits(z)
            try:
                v = float(z.value)
            except (TypeError, ValueError):
                v = lo
            k = L.kind(z)
            if k == "toggle":
                vals[sym] = {"on": v > lo}
            elif k == "select":
                vals[sym] = {"sel": L.nearest(L.choice_values(z), v)}
            else:
                vals[sym] = {"f": L.clamp((v - lo) / (hi - lo), 0.0, 1.0), "text": L.value_text(z, v, lo, hi)}
        engines = self._engines()
        return {"page": self.page, "voice": self.voice, "group": self.group,
                "engines": [L.ENGINES[e].upper() for e in engines],
                "midiMode": int(round(self.ctl(L.MIDI_MODE))), "lxrCc": self.ctl(L.LXR_CC) >= 0.5,
                "values": vals}

    # Encoder groups

    def _group_syms(self):
        if 0 <= self.group < len(self._layout):
            return [c["sym"] for c in self._layout[self.group]["controls"]]
        return []

    def _bind_knobs(self):
        for i, sym in enumerate(self._group_syms()[:4]):
            z = self.zctrl(sym)
            if z is not None:
                try:
                    self.control.set_zcontroller(i, z)
                except Exception:
                    pass

    def _select(self, sym):
        for n, sec in enumerate(self._layout):
            if any(c["sym"] == sym for c in sec["controls"]):
                if n != self.group:
                    self.group = n
                    self._bind_knobs()
                return

    # Touch

    @Slot(str, float)
    def setFraction(self, sym, f):
        """A fader: set the controller at once (a stepped enum snaps to its options)"""
        z = self.zctrl(sym)
        if z is None:
            return
        lo, hi = L.limits(z)
        v = lo + L.clamp(f, 0.0, 1.0) * (hi - lo)
        if L.kind(z) == "step":
            vals = L.choice_values(z)
            v = vals[L.nearest(vals, v)]
        elif getattr(z, "is_integer", False):
            v = round(v)
        self._select(sym)
        if abs(float(z.value) - v) > (hi - lo) / 2000:
            z.set_value(v)
        self.refresh()

    @Slot(str)
    def toggleControl(self, sym):
        z = self.zctrl(sym)
        if z is None:
            return
        lo, hi = L.limits(z)
        z.set_value(lo if float(z.value) > lo else hi)
        self._select(sym)
        self.refresh()

    @Slot(str, int)
    def choose(self, sym, n):
        z = self.zctrl(sym)
        if z is None:
            return
        vals = L.choice_values(z)
        if 0 <= n < len(vals):
            z.set_value(vals[n])
        self._select(sym)
        self.refresh()

    @Slot(int)
    def setPage(self, page):
        page = int(L.clamp(page, 0, len(L.PAGES) - 1))
        if page != self.page:
            self.page, self.group = page, 0
            self.refresh()

    @Slot(int)
    def setVoice(self, voice):
        voice = int(L.clamp(voice, 0, len(L.SLOTS) - 1))
        if voice != self.voice:
            self.voice = voice
            if self.page == 2:
                self.page = 0
            self.refresh()

    @Slot(int)
    def setMidiMode(self, n):
        self.put(L.MIDI_MODE, n)
        self.refresh()

    @Slot()
    def toggleLxrCc(self):
        self.toggle_ctl(L.LXR_CC)
        self.refresh()

    @Slot()
    def native(self):
        if callable(self.collapse):
            self.collapse()

    # Audition pads: the voice's note through zynthian's UI MIDI input

    @Slot(int, bool)
    def pad(self, note, down):
        try:
            from zyncoder.zyncore import lib_zyncore
        except Exception:
            return
        if down:
            chan = L.audition_chan(self.ctl(L.MIDI_MODE), getattr(self.processor, "midi_chan", None))
            self._notes[note] = chan
            lib_zyncore.ui_send_note_on(chan, note & 0x7F, 100)
        elif note in self._notes:
            lib_zyncore.ui_send_note_on(self._notes.pop(note), note & 0x7F, 0)

    # Knobs and arrows

    def zynpot(self, i, d):
        if i not in (0, 1, 2, 3):
            return False
        syms = self._group_syms()
        if i >= len(syms) or not d:
            return True
        z = self.zctrl(syms[i])
        if z is not None:
            if L.kind(z) in ("select", "step", "toggle"):
                vals = L.choice_values(z) if L.kind(z) != "toggle" else list(L.limits(z))
                n = L.nearest(vals, float(z.value))
                z.set_value(vals[int(L.clamp(n + (1 if d > 0 else -1), 0, len(vals) - 1))])
            else:
                z.nudge(d)
        self.refresh()
        return True

    def cuia(self, name, params=None):
        name = name.lower()
        if name in ("arrow_up", "arrow_down"):
            self.setVoice((self.voice + (-1 if name == "arrow_up" else 1)) % len(L.SLOTS))
            return True
        if name in ("arrow_left", "arrow_right", "arrow_prev", "arrow_next"):
            n = len(self._layout)
            if n:
                self.group = (self.group + (-1 if name in ("arrow_left", "arrow_prev") else 1)) % n
                self._bind_knobs()
                self.refresh()
            return True
        return False
