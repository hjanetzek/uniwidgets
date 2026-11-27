"""The base of a manual port's model: a QObject per processor that reads the plugin's controllers
and monitors, writes controllers, selects the plugin's control pages and gives QML one state map
per refresh (one signal, one property read per frame), plus the geometry lists a port computes
in Python (curves). QML draws; the model keeps no pixels except where a curve needs them.

The view (zynthian_widgets_qt.qt.view.TkWidgetView) calls refresh() from ChainControl's 50 ms
timer while the port is on screen; the model throttles its monitor reads (REFRESH_SEC) and emits
only when something changed. Python time per refresh is kept in stats (as the shim's)."""

import math
import time

from PySide6.QtCore import QObject, QPointF, Property, Signal, Slot

from zynthian_widgets_qt.host import Stats


def clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def points(flat):
    """[x0, y0, x1, y1, ...] -> [QPointF] (PathPolyline's path)"""
    return [QPointF(flat[i], flat[i + 1]) for i in range(0, len(flat) - 1, 2)]


class PortModel(QObject):
    """Subclasses set REFRESH_SEC, read their state in read_state() and their monitors in
    read_monitors(), and compute derived values in update_state(st, monitors_fresh)."""

    REFRESH_SEC = 0.1
    CTL_SYMS = ()               # the controllers compute() reads: unchanged and no new monitors -> no compute
    stateChanged = Signal()

    def __init__(self, control, parent=None):
        super().__init__(parent)
        self.control = control          # the shim's ControlAdapter (list_data, select, screen_info)
        self.processor = None
        self.monitors = {}
        self._state = {}
        self._next_monitor = 0.0
        self._ctl_key = None
        self.stats = Stats()
        self.width = 1.0
        self.height = 1.0
        self.plots = {}                 # plot name -> (w, h): areas whose geometry Python computes

    # The view's calls

    def set_processor(self, processor):
        self.processor = processor
        self.monitors = {}
        self._next_monitor = 0.0
        self.refresh(force=True)

    def refresh(self, force=False):
        """ChainControl's tick: monitors every REFRESH_SEC, controllers every tick (cheap)"""
        if self.processor is None:
            return
        t0 = time.perf_counter()
        now = time.monotonic()
        fresh = False
        if force or now >= self._next_monitor:
            self._next_monitor = now + self.monitor_interval()
            try:
                self.monitors = self.processor.engine.get_monitors_dict() or {}
            except Exception:
                self.monitors = {}
            fresh = True
        key = self.ctl_key()
        if not (fresh or force or key is None or key != self._ctl_key or not self._state):
            return
        self._ctl_key = key
        st = self.compute(fresh)
        if st != self._state:
            self._state = st
            self.stateChanged.emit()
        self.stats.add("update", time.perf_counter() - t0)

    def ctl_key(self):
        """What compute() depends on besides the monitors (None: always compute)"""
        if not self.CTL_SYMS:
            return None
        try:
            cd = self.processor.controllers_dict
            return tuple(cd[s].value if s in cd else None for s in self.CTL_SYMS)
        except AttributeError:
            return None

    def monitor_interval(self):
        return self.REFRESH_SEC

    def compute(self, monitors_fresh):
        """The state map for QML"""
        return {}

    # Knobs, switches, CUIAs: the Eka widgets take none (the controllers keep them)

    def zynpot(self, i, d):
        return False

    def switch(self, i, t):
        return False

    def cuia(self, name, params=None):
        return False

    # Controllers and monitors

    def ctl(self, sym, fallback=0.0):
        try:
            v = float(self.processor.controllers_dict[sym].value)
            return v if math.isfinite(v) else fallback
        except (AttributeError, KeyError, TypeError, ValueError):
            return fallback

    def mon(self, sym, fallback=0.0):
        try:
            v = float(self.monitors.get(sym, fallback))
            return v if math.isfinite(v) else fallback
        except (TypeError, ValueError):
            return fallback

    def put(self, sym, value):
        try:
            z = self.processor.controllers_dict.get(sym)
        except AttributeError:
            return
        if z is not None:
            z.set_value(value)

    def toggle_ctl(self, sym, default=0.0):
        self.put(sym, 0 if self.ctl(sym, default) >= 0.5 else 1)

    # The plugin's own control pages (the Tk widgets' _select_group)

    def select_group(self, group_sym, group_name=None):
        try:
            rows = self.control.list_data
        except Exception:
            return
        for i, row in enumerate(rows):
            if len(row) >= 4 and row[3] is self.processor and row[0] is not None:
                if row[0] == group_sym or (group_name and row[2] == group_name):
                    try:
                        self.control.select(i)
                    except Exception:
                        pass
                    return

    def current_group(self):
        try:
            info = self.control.screen_info
            if info and len(info) >= 4 and info[3] is self.processor:
                return info[0]
        except Exception:
            pass
        return None

    # QML

    @Property("QVariantMap", notify=stateChanged)
    def state(self):
        return self._state

    @Slot(float, float)
    def setSize(self, w, h):
        w, h = max(1.0, w), max(1.0, h)
        if (w, h) != (self.width, self.height):
            self.width, self.height = w, h
            self.resized()
            self.refresh(force=False)

    @Slot(str, float, float)
    def setPlot(self, name, w, h):
        """QML tells the size of a plot whose points the model computes"""
        size = (max(1.0, w), max(1.0, h))
        if self.plots.get(name) != size:
            self.plots[name] = size
            self.resized()
            self.refresh()

    def plot(self, name):
        return self.plots.get(name, (1.0, 1.0))

    def resized(self):
        """Geometry that Python computes (curves in pixels) is out of date"""
        self._state = {}

    @Slot(str)
    def toggle(self, sym):
        self.toggle_ctl(sym)
        self.refresh()

    @Slot(str, float)
    def setValue(self, sym, value):
        self.put(sym, value)
        self.refresh()
