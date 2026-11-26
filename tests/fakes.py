"""Fakes for headless widget runs: zynthian_gui_config, controllers from a plugin's TTL (a small
regex reader, no lilv), a processor / engine with monitors, and the control backend (the page
list as the Qt UI builds it: a section per processor, its pages after it)."""

import math
import re
import types
from pathlib import Path

from zynthian_widgets_qt import adapter, host, loader, scheduler


def gui_config():
    m = types.ModuleType("zynthian_gui_config")
    m.__dict__.update(
        color_bg="#000000", color_tx="#ffffff", color_tx_off="#e0e0e0", color_on="#ff0000", color_off="#5a626d",
        color_hl="#00c000", color_ml="#f0f000", color_low_on="#b00000", color_panel_bg="#3a424d",
        color_panel_hl="#2a323d", color_info="#8080ff", color_midi="#19b1f7", color_alt="#ff00ff",
        color_error="#ff0000", color_warn="#ff9000", color_panel_tx="#ffffff", color_ctrl_bg_on="#ff0000",
        color_ctrl_bg_off="#5a626d", color_ctrl_tx="#ffffff", color_ctrl_tx_off="#e0e0e0",
        color_header_bg="#000000", color_header_tx="#ffffff", font_family="Audiowide", font_size=16,
        zyngui=None, enable_touch_controller_switches=1, zynswitch_bold_seconds=0.3, zynswitch_long_seconds=2.0,
        display_width=800, display_height=480, screen_width=800, screen_height=480, select_ctrl=3,
        layout={"name": "V5", "rows": 4, "columns": 2})
    return m


# TTL ports



def ttl_ports(path):
    """[(symbol, name, kind 'in'/'out', min, max, default, toggled, integer, enum labels/values)]"""
    text = Path(path).read_text(errors="replace")
    ports = []
    # nested scale point blocks contain brackets: take each port block by balancing brackets
    for block in _port_blocks(text):
        if "ControlPort" not in block:
            continue
        sym = re.search(r'lv2:symbol\s+"([^"]+)"', block)
        if not sym:
            continue
        name = re.search(r'lv2:name\s+"([^"]+)"', block)

        def num(key, default):
            m = re.search(rf"lv2:{key}\s+(-?[0-9.eE+-]+)", block)
            try:
                return float(m.group(1)) if m else default
            except ValueError:
                return default
        points = [(float(v), lbl) for lbl, v in re.findall(
            r'rdfs:label\s+"([^"]*)"\s*;\s*rdf:value\s+(-?[0-9.eE+-]+)', block)]
        points += [(float(v), lbl) for v, lbl in re.findall(
            r'rdf:value\s+(-?[0-9.eE+-]+)\s*;\s*rdfs:label\s+"([^"]*)"', block)]
        lo, hi = num("minimum", 0.0), num("maximum", 1.0)
        ports.append({
            "symbol": sym.group(1), "name": name.group(1) if name else sym.group(1),
            "out": "OutputPort" in block, "min": lo, "max": hi if hi > lo else lo + 1.0,
            "default": num("default", lo), "toggled": "lv2:toggled" in block,
            "integer": "lv2:integer" in block or "enumeration" in block,
            "points": sorted(points)})
    return ports


def _port_blocks(text):
    """The top-level [ ... ] blocks (ports, and other blank nodes the caller filters out)"""
    depth, start, i, n = 0, 0, 0, len(text)
    while i < n:
        c = text[i]
        if c == '"':
            if text.startswith('"""', i):
                j = text.find('"""', i + 3)
                i = n if j < 0 else j + 3
                continue
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            i = j + 1
            continue
        if c == "#" and (i == 0 or text[i - 1] in " \t\n"):
            j = text.find("\n", i)
            i = n if j < 0 else j
            continue
        if c == "[":
            if depth == 0:
                start = i
            depth += 1
        elif c == "]":
            depth -= 1
            if depth == 0:
                yield text[start:i + 1]
        i += 1


class Zctrl:
    def __init__(self, port, group="ctrl"):
        self.symbol = port["symbol"]
        self.name = self.short_name = port["name"]
        self.value_min, self.value_max = port["min"], port["max"]
        self.value_default = port["default"]
        self.value = port["default"]
        self.is_toggle = port["toggled"]
        self.is_integer = port["integer"] or port["toggled"]
        self.is_logarithmic = False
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


class Engine:
    def __init__(self, name, monitors):
        self.name = name
        self.monitors = monitors
        self.proc = types.SimpleNamespace(pid=0)
        self.jackname = name.lower().replace(" ", "_")
        self.preset_config = {}

    def get_monitors_dict(self):
        return dict(self.monitors)


class Processor:
    _ids = iter(range(1, 10000))

    def __init__(self, name, ttl=None, page_size=4):
        self.id = next(self._ids)
        self.name = name
        ports = ttl_ports(ttl) if ttl else []
        self.controllers_dict = {}
        monitors = {}
        self.monitor_ports = {}
        for p in ports:
            if p["out"]:
                monitors[p["symbol"]] = p["default"]
                self.monitor_ports[p["symbol"]] = p
            else:
                self.controllers_dict[p["symbol"]] = Zctrl(p)
        self.engine = Engine(name, monitors)
        self.eng_code = "JV/" + name
        zs = list(self.controllers_dict.values())
        self.ctrl_screens_dict = {}
        for i in range(0, len(zs), page_size):
            title = f"Controllers #{i // page_size + 1}"
            for z in zs[i:i + page_size]:
                z.group_symbol = f"g{i // page_size}"
            self.ctrl_screens_dict[title] = zs[i:i + page_size]
        self.current_screen_index = 0
        self.chain = None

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

    def animate_monitors(self, t):
        """Moving output values (meters, playheads) within the ports' ranges, for live redraws"""
        for k, p in self.monitor_ports.items():
            f = 0.5 + 0.5 * math.sin(t + len(k))
            v = p["min"] + f * (p["max"] - p["min"])
            self.engine.monitors[k] = round(v) if p["integer"] else v


class Backend(adapter.Backend):
    """The Qt ChainControl's page list and knobs, for one processor"""

    def __init__(self, processor):
        self.proc = processor
        self.zyngui = types.SimpleNamespace(state_manager=None, chain_manager=None)
        self.entries = []
        self.row = -1
        self.zctrls = []
        self.knobs = [None] * 4
        self.titles = [None] * 4
        self.rebuilds = 0
        self.rebuild()

    def current_processor(self):
        return self.proc

    def rebuild(self):
        self.rebuilds += 1
        p = self.proc
        self.entries = [{"title": p.name, "separator": True, "header": False, "data": None}]
        for j, title in enumerate(p.get_ctrl_screens()):
            self.entries.append({"title": title, "separator": False, "header": False, "data": ("proc", p, j)})
        sel = 1 + min(p.get_current_screen_index(), max(0, len(self.entries) - 2))
        self.row = -1
        self.select_row(sel if sel < len(self.entries) else -1)

    def page_rows(self):
        return self.entries

    def page_row(self):
        return self.row

    def select_row(self, i):
        if not 0 <= i < len(self.entries) or self.entries[i]["separator"]:
            return
        self.row = i
        kind, proc, j = self.entries[i]["data"]
        proc.set_current_screen_index(j)
        self.zctrls = list(proc.get_ctrl_screen(self.entries[i]["title"]))
        self.knobs = [self.zctrls[k] if k < len(self.zctrls) else None for k in range(4)]

    def page_zctrls(self):
        return self.zctrls

    def set_page_zctrls(self, zctrls):
        self.zctrls = zctrls

    def bind_controller(self, i, zctrl):
        if 0 <= i < 4:
            self.knobs[i] = zctrl

    def controller_zctrl(self, i):
        return self.knobs[i] if 0 <= i < 4 else None

    def set_controller_title(self, i, title):
        self.titles[i] = title


def make_host(processor, size=(590, 440)):
    """A host with the fakes, the manual scheduler and a shown main frame"""
    loader.set_gui_config(gui_config())
    scheduler.set_scheduler(scheduler.ManualScheduler())
    backend = Backend(processor)
    ctl = adapter.ControlAdapter(backend)
    h = host.WidgetHost(ctl)
    h.resize(*size)
    h.set_visible(True)
    return h, backend
