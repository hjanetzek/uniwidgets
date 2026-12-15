"""The widget host: what zynthian_gui_control does with widgets (load the module, one instance
per widget name or per processor with MULTI_INSTANCE, set_processor, display, update), on the
tkinter stand-in, without Qt. The Qt view (uniwidgets.shim.qt.view) drives it: size,
visibility, pointer events, the refresh timer, knobs, switches and CUIAs; tests drive it directly.

Every call into widget code is guarded (call()): an exception is logged with its traceback and
counted; after MAX_ERRORS the widget is given up (failed, error) and the view shows a note
instead. Timing of the widget's own Python is kept in stats (update, events, timers)."""

import logging
import time
import traceback

from uniwidgets.shim import loader
from uniwidgets.shim import tk


class WidgetHost:
    MAX_ERRORS = 20
    DOUBLE_MS = 300          # Tk's double-click time
    DOUBLE_PX = 6

    def __init__(self, control):
        self.control = control
        self.main_frame = tk.Frame(None)
        self.main_frame._tks_host = self
        control.main_frame = self.main_frame
        control.host = self
        self.widgets = {}           # widget name -> instance (Tk's zynthian_gui_control.widgets)
        self.current = None
        self.current_name = None
        self.module_path = None
        self.processor = None
        self.failed = {}            # module path -> error text
        self.error = ""
        self._errors = 0
        self.listeners = []         # repaint callbacks (the view's update)
        self._grab = None
        self._last_press = (None, -1e9, 0, 0)
        self._in_call = 0
        self.stats = Stats()

    # Repaint requests (coalesced by the listeners: QQuickItem.update)

    def changed(self):
        for f in self.listeners:
            f()

    # Guarded calls into widget code

    def call(self, func, *args):
        self._in_call += 1
        t0 = time.perf_counter()
        try:
            return func(*args)
        except Exception as e:
            self._errors += 1
            name = self.current_name or self.module_path or "?"
            logging.error(f"Tk widget shim: {name}: {e}\n{traceback.format_exc()}")
            if self._errors >= self.MAX_ERRORS and self.module_path:
                self.error = f"{type(e).__name__}: {e}"
                self.failed[self.module_path] = self.error
                logging.error(f"Tk widget shim: {name} failed {self._errors} times => given up")
                self.hide()
            return None
        finally:
            self._in_call -= 1
            if self._in_call == 0:
                self.stats.add("calls", time.perf_counter() - t0)

    # Widgets (zynthian_gui_control.show_widget / display_widget / hide_widgets)

    def show_widget(self, processor, module_path):
        """Create (if needed) and show the widget of module_path for processor; False if it
        can't be (the module fails to load or to create: the view shows the note)"""
        if module_path in self.failed and not loader.changed(module_path):
            self.error = self.failed[module_path]
            return False
        if loader.changed(module_path):
            self.destroy_module(module_path)
            self.failed.pop(module_path, None)
        try:
            module = loader.load(module_path)
        except Exception as e:
            self.error = f"can't load {module_path}: {type(e).__name__}: {e}"
            logging.error(f"Tk widget shim: {self.error}\n{traceback.format_exc()}")
            self.failed[module_path] = self.error
            return False
        name = module_path.rsplit("/", 1)[-1][len("zynthian_widget_"):-3]
        if getattr(module, "MULTI_INSTANCE", False):
            name += f"#{getattr(processor, 'id', id(processor))}"
        widget = self.widgets.get(name)
        if widget is not None and getattr(widget, "zyngui_module_path", None) != module_path:
            self._destroy(name)
            widget = None
        if widget is None:
            self.module_path = module_path
            self._errors = 0
            try:
                cls = loader.widget_class(module, module_path)
                widget = cls(self.control)
            except Exception as e:
                self.error = f"can't create {name}: {type(e).__name__}: {e}"
                logging.error(f"Tk widget shim: {self.error}\n{traceback.format_exc()}")
                self.failed[module_path] = self.error
                return False
            widget.zyngui_module_path = module_path
            self.widgets[name] = widget
        self.module_path = module_path
        self.processor = processor
        self.error = ""
        prev = self.current
        self.call(widget.set_processor, processor)
        if module_path in self.failed:
            return False
        if self.widgets.get(name) is not widget:
            return False     # destroyed meanwhile
        self.display(name, prev)
        return True

    def display(self, name, prev=None):
        widget = self.widgets.get(name)
        for k, w in self.widgets.items():
            if w is not widget and w.shown:
                w.grid_remove()
                self.call(w.hide)
        if widget is None:
            return
        self.current = widget
        self.current_name = name
        if getattr(widget, "monitors", 0) is None and getattr(widget, "processor", None) is not None:
            # Monitors before the first <Configure>: some widgets draw from them in on_size
            # (on Tk an update() usually comes first)
            get = getattr(widget, "get_monitors", None)
            if get is not None:
                self.call(get)
        widget.grid(row=0, column=0, sticky="news")
        if not widget.shown or widget is not prev:
            self.call(widget.show)
        self.changed()

    def hide(self):
        """No widget shown (zynthian_gui_control.hide_widgets)"""
        for w in self.widgets.values():
            if w.shown or w._tks_gm is not None:
                w.grid_remove()
                self.call(w.hide)
        self.current = None
        self.current_name = None
        self.changed()

    def _destroy(self, name):
        w = self.widgets.pop(name, None)
        if w is None:
            return
        if w is self.current:
            self.hide()
        try:
            w.destroy()
        except Exception as e:
            logging.warning(f"Tk widget shim: can't destroy {name}: {e}")

    def destroy_module(self, module_path):
        for name in [n for n, w in self.widgets.items() if getattr(w, "zyngui_module_path", None) == module_path]:
            self._destroy(name)

    def purge(self, alive):
        """Drop multi-instance widgets whose processor is gone (alive(proc_id) False)"""
        for name in list(self.widgets):
            parts = name.split("#")
            if len(parts) == 2:
                try:
                    pid = int(parts[1])
                except ValueError:
                    continue
                if not alive(pid):
                    self._destroy(name)

    # Size and visibility

    def resize(self, width, height):
        width, height = max(1, int(width)), max(1, int(height))
        if (width, height) != self.main_frame._tks_geom[2:]:
            self.main_frame._tks_set_geometry(0, 0, width, height)

    def set_visible(self, visible):
        self.main_frame._tks_set_mapped(bool(visible))

    # Refresh (zynthian_gui_control.plot_zctrls: every widget's update; only the shown one draws)

    def update(self):
        t0 = time.perf_counter()
        for w in list(self.widgets.values()):
            self.call(w.update)
        self.stats.add("update", time.perf_counter() - t0)

    # Pointer (virtual coordinates: the main frame's)

    def _target(self, x, y):
        """The deepest mapped widget under (x, y) and the point in its coordinates"""
        w = self.main_frame
        lx, ly = x, y
        while True:
            for k in reversed(w._tks_kids):
                if not k._tks_mapped:
                    continue
                kx, ky, kw, kh = k._tks_geom
                if kx <= lx < kx + kw and ky <= ly < ky + kh:
                    w, lx, ly = k, lx - kx, ly - ky
                    break
            else:
                return w, lx, ly

    def _event(self, widget, x, y, ax, ay, kind):
        return tk.Event(widget, x=int(round(x)), y=int(round(y)), x_root=int(round(ax)), y_root=int(round(ay)),
                        num=1, time=int(time.monotonic() * 1000) & 0x7fffffff, type=kind, state=0)

    def press(self, x, y):
        w, lx, ly = self._target(x, y)
        self._grab = (w, x - lx, y - ly)
        now = time.monotonic() * 1000
        last_w, last_t, px, py = self._last_press
        double = (last_w is w and now - last_t <= self.DOUBLE_MS
                  and abs(px - x) <= self.DOUBLE_PX and abs(py - y) <= self.DOUBLE_PX)
        self._last_press = (None, -1e9, 0, 0) if double else (w, now, x, y)
        t0 = time.perf_counter()
        ev = self._event(w, lx, ly, x, y, "ButtonPress")
        if not (double and self._fire_up(w, "<Double-1>", ev)):
            self._fire_up(w, "<ButtonPress-1>", ev)
        self.stats.add("events", time.perf_counter() - t0)

    def motion(self, x, y):
        t0 = time.perf_counter()
        if self._grab:
            w, ox, oy = self._grab
            self._fire_up(w, "<B1-Motion>", self._event(w, x - ox, y - oy, x, y, "Motion"))
        else:
            w, lx, ly = self._target(x, y)
            self._fire_up(w, "<Motion>", self._event(w, lx, ly, x, y, "Motion"))
        self.stats.add("events", time.perf_counter() - t0)

    def release(self, x, y):
        t0 = time.perf_counter()
        if self._grab:
            w, ox, oy = self._grab
            self._grab = None
            self._fire_up(w, "<ButtonRelease-1>", self._event(w, x - ox, y - oy, x, y, "ButtonRelease"))
        self.stats.add("events", time.perf_counter() - t0)

    def _fire_up(self, w, seq, ev):
        """Tk's bindtags, simplified: the widget's own bindings, else its parents' (a frame
        binding gets the canvas' clicks only when the canvas has none)"""
        while w is not None:
            if w._tks_fire(seq, ev):
                return True
            if w is self.main_frame:
                return False
            ev.x += w._tks_geom[0]
            ev.y += w._tks_geom[1]
            w = w.master
        return False

    # Knobs, switches and CUIAs (zynthian_gui_control: the widget first)

    def zynpot(self, i, d):
        f = getattr(self.current, "zynpot_cb", None)
        return bool(f and self.call(f, i, d))

    def switch(self, i, t):
        f = getattr(self.current, "switch", None)
        return bool(f and self.call(f, i, t))

    def cuia(self, name, params=None):
        f = getattr(self.current, "cuia_" + name.lower(), None)
        return bool(callable(f) and self.call(f, params))

    def update_wsleds(self, leds):
        f = getattr(self.current, "update_wsleds", None)
        if f:
            self.call(f, leds)

    def hide_on_select_mode(self):
        f = getattr(self.current, "hide_on_select_mode", None)
        return True if f is None else bool(self.call(f))

    def sidebar(self):
        """The widget's SIDEBAR (zynthian_widget_base: True; False: no controller column)"""
        return self.current is None or bool(getattr(self.current, "SIDEBAR", True))

    # The display list: (canvas or frame, absolute x, y) in stacking order

    def surfaces(self):
        out = []

        def walk(w, x, y):
            for k in w._tks_kids:
                if not k._tks_mapped:
                    continue
                kx, ky = x + k._tks_geom[0], y + k._tks_geom[1]
                out.append((k, kx, ky))
                walk(k, kx, ky)
        if self.main_frame._tks_mapped:
            walk(self.main_frame, 0, 0)
        return out


class Stats:
    """Accumulated seconds and counts per kind (update, paint, events, calls)"""

    def __init__(self):
        self.reset()

    def reset(self):
        self.t = {}
        self.n = {}
        self.max = {}
        self.since = time.monotonic()

    def add(self, kind, seconds):
        self.t[kind] = self.t.get(kind, 0.0) + seconds
        self.n[kind] = self.n.get(kind, 0) + 1
        if seconds > self.max.get(kind, 0.0):
            self.max[kind] = seconds

    def summary(self):
        span = max(1e-9, time.monotonic() - self.since)
        return {k: {"n": self.n[k], "ms_avg": 1000 * self.t[k] / self.n[k], "ms_max": 1000 * self.max[k],
                    "per_s": self.n[k] / span, "load": self.t[k] / span} for k in self.t}
