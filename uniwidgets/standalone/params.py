# SPDX-License-Identifier: GPL-3.0-or-later
"""The parameter model of uniwidgets.standalone (no Qt): PortInfo, the ParamModel protocol a backend
implements, BaseParamModel, and the adapters that make a ParamModel look like the zynthian
processor / zctrls / control screen the runtime and DeclModel take. See docs/standalone.md."""

from __future__ import annotations

import os
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, runtime_checkable

from uniwidgets.core.ttl import subject_section, ttl_ports, ttl_ports_text

ECHO_SEC = 0.3      # a backend value for a symbol the user changed this recently is an echo: ignored


# Ports

@dataclass
class PortInfo:
    symbol: str
    name: str = ""
    output: bool = False
    min: float = 0.0
    max: float = 1.0
    default: float = 0.0
    toggled: bool = False
    integer: bool = False
    logarithmic: bool = False
    trigger: bool = False
    points: list = field(default_factory=list)      # [(value, label)] sorted by value
    group: str | None = None
    group_name: str | None = None
    enumeration: bool = False

    def __post_init__(self):
        self.name = self.name or self.symbol
        self.min, self.max, self.default = float(self.min), float(self.max), float(self.default)
        if self.max <= self.min:
            self.max = self.min + 1.0
        self.points = sorted((float(v), str(lbl)) for v, lbl in self.points)

    @classmethod
    def from_ttl(cls, p):
        """From a uniwidgets.core.ttl.ttl_ports() dict"""
        return cls(p["symbol"], p["name"], p["out"], p["min"], p["max"], p["default"], p["toggled"], p["integer"],
                   p.get("log", False), p.get("trigger", False), list(p["points"]), p.get("group"),
                   enumeration=p.get("enum", False))

    def as_ttl(self):
        """As a ttl_ports() dict (what the test fakes take)"""
        return {"symbol": self.symbol, "name": self.name, "out": self.output, "min": self.min, "max": self.max,
                "default": self.default, "toggled": self.toggled, "integer": self.integer,
                "log": self.logarithmic, "trigger": self.trigger, "points": list(self.points), "group": self.group,
                "enum": self.enumeration}


def ports_from_ttl(path):
    """[PortInfo] from a plugin's TTL file (uniwidgets' TTL reader, no lilv)"""
    return [PortInfo.from_ttl(p) for p in ttl_ports(path)]


def ttl_plugins(text):
    """The URIs of the lv2:Plugin subjects in a TTL text (<uri> or prefixed names)"""
    prefixes = dict(re.findall(r"@prefix\s+([\w-]*):\s*<([^>]*)>", text))
    out = []
    for full, pfx, local in re.findall(r"^(?:<([^>]+)>|([\w-]*):([\w.-]*))\s*\n?\s*a\s+lv2:Plugin\b", text, re.M):
        uri = full or (prefixes[pfx] + local if pfx in prefixes else None)
        if uri and uri not in out:
            out.append(uri)
    return out


def bundle_info(bundle_dir, uri=None):
    """(uri, name, [PortInfo]) of a plugin in an LV2 bundle directory from its TTL files (no lilv):
    the first lv2:Plugin of manifest.ttl, or the one with this URI; None if there is none"""
    d = Path(bundle_dir)
    try:
        man = (d / "manifest.ttl").read_text(errors="replace")
    except OSError:
        return None
    plugins = ttl_plugins(man)
    if uri is None:
        if not plugins:
            return None
        uri = plugins[0]
    sec = subject_section(man, uri) or man
    files = [d / f for f in re.findall(r"rdfs:seeAlso\s+<([^>]+\.ttl)>", sec)] or sorted(d.glob("*.ttl"))
    ports, name = [], None
    for f in files:
        try:
            text = f.read_text(errors="replace")
        except OSError:
            continue
        part = subject_section(text, uri)
        if part is None and len(ttl_plugins(text)) > 1:
            continue
        if not ports and ("ControlPort" in text or "lv2:Parameter" in text):
            ports = [PortInfo.from_ttl(p) for p in ttl_ports_text(text, part)]
        m = re.search(r"doap:name\s+\"([^\"]+)\"", part or text)
        name = name or (m.group(1) if m else None)
    return uri, name or uri.rstrip("/").rsplit("/", 1)[-1], ports


def ports_from_lilv(uri):
    """[PortInfo] of an installed plugin from lilv (the Python bindings), or None when they or the
    plugin aren't there"""
    try:
        import lilv
    except ImportError:
        return None
    try:
        w = lilv.World()
        w.load_all()
        plugin = w.get_all_plugins().get_by_uri(w.new_uri(uri))
        if plugin is None:
            return None
        ns = lambda s: w.new_uri(s)  # noqa: E731
        lv2 = "http://lv2plug.in/ns/lv2core#"
        ctl, out = ns(lv2 + "ControlPort"), ns(lv2 + "OutputPort")
        toggled, integer, enum = ns(lv2 + "toggled"), ns(lv2 + "integer"), ns(lv2 + "enumeration")
        pp = "http://lv2plug.in/ns/ext/port-props#"
        log, trig = ns(pp + "logarithmic"), ns(pp + "trigger")
        pg = ns("http://lv2plug.in/ns/ext/port-groups#group")
        mins, maxs, defs = plugin.get_port_ranges_float()

        def num(x, d):
            return d if x is None or x != x else float(x)   # NaN: unset

        res = []
        for i in range(plugin.get_num_ports()):
            p = plugin.get_port_by_index(i)
            if not p.is_a(ctl):
                continue
            lo, hi, dflt = mins[i], maxs[i], defs[i]
            g = p.get(pg)
            points = [(float(sp.get_value()), str(sp.get_label())) for sp in (p.get_scale_points() or [])]
            res.append(PortInfo(str(p.get_symbol()), str(p.get_name()), p.is_a(out), num(lo, 0.0), num(hi, 1.0),
                                num(dflt, num(lo, 0.0)), p.has_property(toggled),
                                p.has_property(integer) or p.has_property(enum), p.has_property(log),
                                p.has_property(trig), points,
                                str(g).rstrip("/").rsplit("#", 1)[-1].rsplit("/", 1)[-1] if g else None,
                                enumeration=p.has_property(enum)))
        return res
    except Exception:
        return None


# The interface a backend implements

@runtime_checkable
class ParamModel(Protocol):
    uri: str
    name: str
    bundle_dir: str | None
    midi_chan: int

    def ports(self) -> list: ...
    def get(self, symbol: str) -> float: ...
    def set(self, symbol: str, value: float) -> None: ...
    def monitors(self) -> dict: ...


class BaseParamModel:
    """A ParamModel with a value cache and the optional parts. A backend overrides set() (send,
    then super().set()) and close(); what arrives from the device goes to the processor's notify()
    (see docs/standalone.md)"""

    def __init__(self, uri, name=None, ports=(), bundle_dir=None, midi_chan=0, rate=None):
        self.uri = uri
        self.name = name or (uri or "").rstrip("/").rsplit("/", 1)[-1]
        self.bundle_dir = str(bundle_dir) if bundle_dir else None
        self.midi_chan = int(midi_chan)
        self.rate = rate
        self._ports = list(ports)
        self.values = {p.symbol: p.default for p in self._ports if not p.output}
        self.mons = {p.symbol: p.default for p in self._ports if p.output}
        self.processors = []

    def attach(self, processor):
        """Called by each ParamProcessor made on this model: changed() notifies it"""
        self.processors.append(processor)

    def changed(self, symbol, value):
        """An input value changed on the backend's side (MIDI, a preset, the device): the cache and
        the processors (any thread)"""
        self.values[symbol] = float(value)
        for p in self.processors:
            p.notify(symbol, value)

    def ports(self):
        return self._ports

    def get(self, symbol):
        return self.values.get(symbol, 0.0)

    def set(self, symbol, value):
        self.values[symbol] = float(value)

    def monitors(self):
        return dict(self.mons)

    def sample_rate(self):
        return self.rate

    def plugin_file(self, name):
        if self.bundle_dir:
            p = os.path.join(self.bundle_dir, name)
            if os.path.isfile(p):
                return p
        return None

    def note(self, on, note, vel, chan):
        pass

    def pid(self):
        """The process that hosts the plugin (for files it shares by its pid), None: none"""
        return None

    def close(self):
        pass


# The adapters

class Zctrl:
    """A zynthian zctrl over one control port (a ttl_ports() dict): what declarations and the
    runtime read (value, range, kind, ticks / labels) and write (set_value, nudge)"""

    def __init__(self, port, group="ctrl"):
        self.symbol = port["symbol"]
        self.name = self.short_name = port["name"]
        self.value_min, self.value_max = port["min"], port["max"]
        self.value_default = port["default"]
        self.value = port["default"]
        self.is_toggle = port["toggled"]
        self.is_integer = port["integer"] or port["toggled"]
        self.is_logarithmic = bool(port.get("log"))
        # the port's LV2 scale points and enumeration flag as zynthian's port info has them (fader
        # marks: uniwidgets.core.marks); zynthian's own zctrls don't carry them
        self.scale_points = list(port.get("points") or [])
        self.is_enumeration = bool(port.get("enum"))
        self.is_path = False
        self.path_file_types = None
        self.group_symbol = group
        self.group_name = group
        if port["points"]:
            self.ticks = [v for v, _ in port["points"]]
            self.labels = [lbl for _, lbl in port["points"]]
        elif port["toggled"]:
            self.ticks, self.labels = [0, 1], ["off", "on"]
        else:
            self.ticks = self.labels = None
        self.is_dirty = True
        self.sets = 0

    def get_value(self):
        return self.value

    def set_value(self, v, send=True):
        try:
            v = float(v)
        except (TypeError, ValueError):
            return
        self.value = min(self.value_max, max(self.value_min, v))
        self.is_dirty = True
        self.sets += 1

    def nudge(self, d, **kw):
        step = 1 if self.is_integer else (self.value_max - self.value_min) / 100
        self.set_value(self.value + d * step)
        return True

    def reset_value(self):
        self.set_value(self.value_default)

    def get_value2label(self, val=None):
        val = self.value if val is None else val
        if self.labels and self.ticks:
            for t, lbl in zip(self.ticks, self.labels):
                if t == val:
                    return lbl
        if self.is_integer:
            return str(int(round(val)))
        return f"{val:.2f}"

    def get_value2index(self, val=None):
        val = self.value if val is None else val
        if self.ticks:
            return min(range(len(self.ticks)), key=lambda i: abs(self.ticks[i] - val))
        return None

    def get_label2value(self, label):
        if self.labels:
            return self.ticks[self.labels.index(label)]
        return float(label)


class ParamZctrl(Zctrl):
    """A Zctrl whose user changes go to the ParamModel's set()"""

    def __init__(self, processor, info):
        super().__init__(info.as_ttl(), info.group or "ctrl")
        self.group_name = info.group_name or self.group_symbol
        self._proc = processor
        self.user_t = 0.0

    def set_value(self, v, send=True):
        old = self.value
        super().set_value(v, send)
        if send:
            self.user_t = time.monotonic()
            if self.value != old:
                self._proc._send(self.symbol, self.value)


class ParamEngine:
    def __init__(self, processor):
        self._proc = processor
        m = processor.model
        self.name = m.name
        self.plugin_url = m.uri
        self.jackname = re.sub(r"\W+", "_", m.name.lower())
        self.preset_config = {}

    @property
    def monitors(self):
        return self.get_monitors_dict()

    def get_monitors_dict(self):
        return self._proc.read_monitors()


class ParamProcessor:
    """A zynthian processor over a ParamModel: controllers_dict (ParamZctrl per input port), engine
    (monitors), pages, midi_chan, and the per-instance sample_rate() / plugin_file(). notify() and
    notify_monitors() may be called from any thread; sync() (the GUI thread, before each tick)
    applies what they brought"""

    _ids = iter(range(100000, 10 ** 9))

    def __init__(self, model, page_size=4):
        self.id = next(self._ids)
        self.model = model
        self.name = model.name
        self.chain = None
        self.midi_chan = int(getattr(model, "midi_chan", 0) or 0)
        self._lock = threading.Lock()
        self._pending = {}
        self._pushed = {}
        self.controllers_dict = {}
        for info in model.ports():
            if not info.output:
                z = ParamZctrl(self, info)
                try:
                    z.value = min(z.value_max, max(z.value_min, float(model.get(info.symbol))))
                except (TypeError, ValueError):
                    pass
                self.controllers_dict[info.symbol] = z
        self.engine = ParamEngine(self)
        attach = getattr(model, "attach", None)
        if callable(attach):
            attach(self)
        self.eng_code = "SA/" + model.name
        self.ctrl_screens_dict = {}
        zs = list(self.controllers_dict.values())
        if any(z.group_symbol != "ctrl" for z in zs):
            for z in zs:
                self.ctrl_screens_dict.setdefault(z.group_name, []).append(z)
        else:
            for i in range(0, len(zs), page_size):
                for z in zs[i:i + page_size]:
                    z.group_symbol = f"g{i // page_size}"
                self.ctrl_screens_dict[f"Controllers #{i // page_size + 1}"] = zs[i:i + page_size]
        self.current_screen_index = 0

    # zynthian's processor calls

    def get_ctrl_screens(self):
        return self.ctrl_screens_dict

    def get_ctrl_screen(self, title):
        return self.ctrl_screens_dict[title]

    def get_current_screen_index(self):
        return self.current_screen_index

    def set_current_screen_index(self, i):
        self.current_screen_index = i

    def get_jackname(self):
        return self.engine.jackname

    # per instance

    def sample_rate(self):
        f = getattr(self.model, "sample_rate", None)
        return f() if callable(f) else None

    def plugin_file(self, name):
        f = getattr(self.model, "plugin_file", None)
        if callable(f):
            return f(name)
        d = getattr(self.model, "bundle_dir", None)
        p = os.path.join(d, name) if d else None
        return p if p and os.path.isfile(p) else None

    def pid(self):
        """The plugin host's process id (Widget.plugin_pid), None: none"""
        f = getattr(self.model, "pid", None)
        try:
            return f() if callable(f) else None
        except Exception:
            return None

    def note(self, chan, note, vel):
        f = getattr(self.model, "note", None)
        if callable(f):
            f(vel > 0, int(note), int(vel), int(chan))

    # the backend's side

    def notify(self, symbol, value):
        """An input value changed in the backend (MIDI, a preset, the device). Any thread"""
        with self._lock:
            self._pending[symbol] = value

    def notify_monitors(self, values):
        """Output values pushed by the backend (merged over model.monitors()). Any thread"""
        with self._lock:
            self._pushed.update(values)

    def sync(self):
        """Apply the notified values to the zctrls (GUI thread; WidgetController.refresh calls it)"""
        if not self._pending:
            return
        with self._lock:
            pend, self._pending = self._pending, {}
        now = time.monotonic()
        for s, v in pend.items():
            z = self.controllers_dict.get(s)
            if z is None or now - z.user_t < ECHO_SEC:
                continue
            Zctrl.set_value(z, v)

    def read_monitors(self):
        try:
            m = dict(self.model.monitors() or {})
        except Exception:
            m = {}
        if self._pushed:
            with self._lock:
                m.update(self._pushed)
        return m

    def _send(self, symbol, value):
        self.model.set(symbol, value)


class StandaloneControl:
    """zynthian's control screen as the runtime sees it, without zynthian: the four knob slots (the
    app may map knobs or a wheel to WidgetController.zynpot), no native pages, no MIDI learn or
    controller options (those calls are missing, so LEARN / OPT stay inert)"""

    screen_info = None
    zcontrollers = ()
    list_data = ()

    def __init__(self, processor):
        self.proc = processor
        self.knobs = [None] * 4

    def set_zcontroller(self, i, zctrl):
        self.knobs[i] = zctrl

    def get_zcontroller(self, i):
        return self.knobs[i]

    def get_current_processor(self):
        return self.proc

    def zw_send_note(self, chan, note, vel):
        """The runtime's notes (DeclModel's host takes this): to the ParamModel's note()"""
        self.proc.note(chan, note, vel)
