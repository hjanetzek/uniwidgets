"""Fakes for headless widget runs: zynthian_gui_config, controllers from a plugin's TTL (a small
regex reader, no lilv), a processor / engine with monitors, and the control backend (the page
list as the Qt UI builds it: a section per processor, its pages after it)."""

import types

from zynwidgets.shim import adapter, host, loader, scheduler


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


# TTL ports, controllers, processors: zynwidgets.testing
from zynwidgets.testing import ttl_ports, Zctrl, Engine, Processor  # noqa: E402,F401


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
