"""What widgets see of zynthian_gui_control (widget.zyngui_control) and of zynthian_gui
(widget.zyngui), on a backend: the Qt UI's ChainControl (uniwidgets.shim.qt.control) or a
test fake. Exactly the parts the third-party widgets use (README, "Control screen adapter"):

- the page list as Tk's list_data rows: (group, row, title, processor, j) for a processor's
  page, ("CHAIN_j", -1, title, processor, j, zctrls) for a chain controller page and
  (None, None, "> name", processor) for a section; one row per row of the Qt page list, so
  select(i) selects row i there;
- fill_list() rebuilds the pages from processor.get_ctrl_screens() (a widget's replaced
  ctrl_screens_dict shows up), screen_info / screen_title the selected row;
- zcontrollers (the page's controllers, settable), set_zcontroller(i, zctrl) binds knob i
  without changing the page (the widgets' encoder rebinding);
- zgui_controllers[i]: zctrl, config(), set_title(), enable(), show() / hide();
- mode, shown, midi_learning, wide, layout["rows"], get_current_processor(), current_widget,
  hide_widgets() / display_widget(), main_frame (the host's root frame).

Anything else a widget reads is logged once (and raises AttributeError, as on Tk when a widget
uses something that isn't there)."""

import logging

from uniwidgets.shim import scheduler

_warned = set()


class Backend:
    """The interface the adapter needs from the UI (uniwidgets.shim.qt.control.ChainControlBackend)"""

    zyngui = None
    wide = True
    rows = 4

    def current_processor(self):
        return None

    def rebuild(self):
        pass

    def page_rows(self):
        """[{"title", "separator", "header", "data": (kind, proc, arg) or None}] (Qt's entries)"""
        return []

    def page_row(self):
        return -1

    def select_row(self, i):
        pass

    def page_zctrls(self):
        return []

    def set_page_zctrls(self, zctrls):
        pass

    def bind_controller(self, i, zctrl):
        pass

    def controller_zctrl(self, i):
        return None

    def set_controller_title(self, i, title):
        pass

    def shown(self):
        return True

    def mode(self):
        return "control"

    def midi_learning(self):
        return 0

    def midi_learn(self, i, mode):
        """MIDI learn the controller of knob i (zynthian_gui_control.midi_learn)"""

    def exit_midi_learn(self):
        pass

    def controller_options(self, i):
        """The options menu of knob i's controller (zynthian_gui_control.controller_options)"""

    def cuia(self, name, params):
        return False


class ZguiController:
    """zynthian_gui_controller as widgets use it: the knob's zctrl, its title"""

    def __init__(self, backend, index):
        self._b = backend
        self.index = index
        self.title = None
        self.shown = True
        self.enabled = True

    @property
    def zctrl(self):
        return self._b.controller_zctrl(self.index)

    def config(self, zctrl):
        self._b.bind_controller(self.index, zctrl)

    def set_title(self, title):
        self.title = title
        self._b.set_controller_title(self.index, title)

    def enable(self, enabled=True):
        self.enabled = bool(enabled)

    def show(self):
        self.shown = True

    def hide(self):
        self.shown = False

    def calculate_plot_values(self):
        pass

    def plot_value(self):
        pass

    def set_midi_bind(self, *args):
        pass

    def zynpot_cb(self, dval):
        z = self.zctrl
        if z is not None:
            z.nudge(dval)
            return True
        return False


class ZynguiProxy:
    """widget.zyngui: the UI object (ZynUI in the Qt UI) plus Tk's after / after_idle"""

    def __init__(self, real):
        object.__setattr__(self, "_real", real)

    def after(self, ms, func=None, *args):
        if func is None:
            return None
        return scheduler.get().call_later(int(ms), lambda: func(*args))

    def after_idle(self, func, *args):
        return self.after(0, func, *args)

    def after_cancel(self, handle):
        scheduler.get().cancel(handle)

    def __getattr__(self, name):
        real = object.__getattribute__(self, "_real")
        if real is None:
            raise AttributeError(name)
        return getattr(real, name)

    def __setattr__(self, name, value):
        setattr(object.__getattribute__(self, "_real"), name, value)


class ControlAdapter:
    """widget.zyngui_control (see the module doc)"""

    def __init__(self, backend):
        self._b = backend
        self.zyngui = ZynguiProxy(backend.zyngui)
        self.main_frame = None          # the host's root frame (WidgetHost sets it)
        self.host = None
        self.zgui_controllers = [ZguiController(backend, i) for i in range(4)]
        self.screen_type = None
        self.widgets = {}

    # Layout

    @property
    def wide(self):
        return self._b.wide

    @property
    def layout(self):
        return {"rows": self._b.rows, "columns": 2, "name": "V5", "ctrl_pos": [(0, 1), (1, 1), (2, 1), (3, 1)],
                "list_pos": (0, 0)}

    @property
    def shown(self):
        return self._b.shown()

    @property
    def mode(self):
        return self._b.mode()

    @property
    def midi_learning(self):
        return self._b.midi_learning()

    @property
    def current_widget(self):
        return self.host.current if self.host else None

    # Processor and pages

    def get_current_processor(self):
        return self._b.current_processor()

    def fill_list(self):
        self._b.rebuild()

    @property
    def list_data(self):
        rows = []
        entries = self._b.page_rows()
        for i, e in enumerate(entries):
            data = e.get("data")
            if e.get("separator") or data is None:
                # A section: the processor of the pages that follow (none for the chain's)
                proc = None
                for f in entries[i + 1:]:
                    d = f.get("data")
                    if d:
                        proc = d[1] if d[0] != "chain" else None
                        break
                title = e.get("title", "")
                rows.append((None, None, f"> {title}", proc))
                continue
            kind, proc, arg = data
            if kind == "chain":
                j, zctrls = arg
                procs = [d["data"][1] for d in entries if d.get("data") and d["data"][0] != "chain"]
                rows.append((f"CHAIN_{j}", -1, e["title"], procs[0] if procs else None, j, zctrls))
            elif kind == "empty":
                rows.append((None, None, f"> {e['title']}", proc))
            else:
                group = None
                try:
                    zs = proc.get_ctrl_screens()[e["title"]]
                    group = next((z.group_symbol for z in zs if z is not None), None)
                except Exception:
                    pass
                rows.append((group, i, e["title"], proc, arg))
        return rows

    @property
    def index(self):
        return self._b.page_row()

    def select(self, index=None, set_zctrl=True):
        if index is not None:
            self._b.select_row(int(index))

    def select_screen(self, index):
        """The processor's screen index (Surge XT's fallback): the row of that page"""
        proc = self.get_current_processor()
        for i, row in enumerate(self.list_data):
            if len(row) >= 5 and row[1] != -1 and row[3] is proc and row[4] == index:
                self.select(i)
                return

    @property
    def screen_info(self):
        i = self._b.page_row()
        rows = self.list_data
        if 0 <= i < len(rows) and len(rows[i]) >= 5:
            return rows[i]
        return None

    @property
    def screen_title(self):
        info = self.screen_info
        return info[2] if info else ""

    def get_current_screen(self):
        return "control"

    # Controllers

    @property
    def zcontrollers(self):
        return self._b.page_zctrls()

    @zcontrollers.setter
    def zcontrollers(self, zctrls):
        self._b.set_page_zctrls(list(zctrls or []))

    def set_zcontroller(self, i, zctrl):
        self._b.bind_controller(i, zctrl)

    def get_zcontroller(self, i):
        return self._b.controller_zctrl(i)

    def get_zgui_controller(self, zctrl):
        for c in self.zgui_controllers:
            if c.zctrl is zctrl:
                return c
        return None

    def get_zgui_controller_by_index(self, i):
        return self.zgui_controllers[i]

    # Widgets

    def hide_widgets(self):
        if self.host:
            self.host.hide()

    def display_widget(self, name):
        if self.host:
            self.host.display(name)

    def set_current_widget(self, widget):
        pass

    def refresh_midi_bind(self, *args):
        pass

    # Actions the widgets call on the control screen

    def midi_learn(self, i, mlmode=1):
        return self._b.midi_learn(i, mlmode)

    def exit_midi_learn(self):
        return self._b.exit_midi_learn()

    def controller_options(self, i=None, *args, **kw):
        return self._b.controller_options(0 if i is None else i)

    def cuia_v5_zynpot_switch(self, params):
        return self._b.cuia("v5_zynpot_switch", params)

    def show_menu(self):
        return self._b.cuia("menu", None)

    def __getattr__(self, name):
        # zw_*: optional hooks uniwidgets itself asks for (e.g. zw_send_note); not having them is normal
        if name.startswith("__") or name.startswith("zw_"):
            raise AttributeError(name)
        if name not in _warned:
            _warned.add(name)
            logging.warning(f"Tk widget shim: a widget uses zyngui_control.{name}, which the Qt adapter doesn't have")
        raise AttributeError(name)
