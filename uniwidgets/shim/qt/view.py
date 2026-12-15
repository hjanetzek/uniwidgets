"""The Qt UI's side of the shim: TkWidgetView (a QObject per ChainControl: the widget host, its
size, pointer, knobs, refresh) and TkCanvas (the QQuickPaintedItem that paints it).

Size: the widgets are laid out for zynthian's V5 (about 590 x 440); below the minimum size
(ZYNTHIAN_QT_TK_WIDGET_MIN_SIZE, default 560x400) the widget gets a larger virtual size and is
painted scaled down, keeping the aspect of the area. Refresh: ChainControl's 50 ms timer calls
refresh() (zynthian_gui_control.plot_zctrls: the widgets' update()); ZYNTHIAN_QT_TK_WIDGET_FPS
caps it (0: every tick). Repaints are coalesced: one per event loop turn."""

import logging
import os
import time
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, QUrl, Property, Signal, Slot
from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QPainter
from PySide6.QtQuick import QQuickPaintedItem

from uniwidgets import ports
from uniwidgets import qt as zwqt
from uniwidgets.shim import adapter, fonts, host as _host, scheduler
from uniwidgets.shim.qt.control import ChainControlBackend
from uniwidgets.shim.qt.painter import Painter

PLACEMENTS = ("overlay", "lowerHalf", "lowerThird")


def _env_size(name, default):
    try:
        w, h = os.environ.get(name, "").lower().split("x")
        return max(1, int(w)), max(1, int(h))
    except ValueError:
        return default


def _env_float(name, default):
    try:
        return float(os.environ.get(name, "") or default)
    except ValueError:
        return default


class TkWidgetView(QObject):
    changed = Signal()          # repaint
    stateChanged = Signal()     # active, collapsed, error, name, size
    portChanged = Signal()      # a manual port shown instead of the Tk widget, or not

    def __init__(self, chain_control):
        super().__init__(chain_control)
        self.cc = chain_control
        if not isinstance(scheduler.get(), scheduler.QtScheduler):
            scheduler.set_scheduler(scheduler.QtScheduler(self))
        if not isinstance(fonts.backend(), fonts.QtMetrics):
            fonts.set_backend(fonts.QtMetrics())
        self.backend = ChainControlBackend(chain_control, self)
        self.control = adapter.ControlAdapter(self.backend)
        self.host = _host.WidgetHost(self.control)
        self.host.listeners.append(self._request_paint)
        self.painter = Painter()
        self._active = False
        self._collapsed = False
        self._screen_shown = False
        self._area = (1, 1)
        self._virtual = (1, 1)
        self._scale = 1.0
        self._dirty = False
        self._min = _env_size("ZYNTHIAN_QT_TK_WIDGET_MIN_SIZE", (560, 400))
        self._fps = _env_float("ZYNTHIAN_QT_TK_WIDGET_FPS", 0)
        self._last_refresh = 0.0
        self.antialias = os.environ.get("ZYNTHIAN_QT_TK_ANTIALIAS", "1") != "0"
        self.paint_stats = _host.Stats()
        # Manual QML ports (uniwidgets.ports, by plugin URI) and uniwidgets declarations (a widget
        # module that declares one), chosen over the Tk widget: one model per processor; _port
        # is the one shown (None: the Tk widget on the shim)
        self._ports = {}
        self._port = None
        self._port_name = ""
        self._port_url = QUrl()
        # First-show timing (stats "show_cold" / "show_warm"): set_processor to the next frame
        self._window = None
        self._swap_connected = False
        self._show_t0 = None
        self._show_kind = None
        self._shown_once = set()
        # ZYNTHIAN_QT_TK_STATS=FILE: the stats (stats()) as JSON every 2 s, for measurements
        self._stats_file = os.environ.get("ZYNTHIAN_QT_TK_STATS", "").strip()
        if self._stats_file:
            self._stats_timer = QTimer(self, interval=2000)
            self._stats_timer.timeout.connect(self._write_stats)
            self._stats_timer.start()

    # ChainControl's calls

    def module_path(self, proc):
        path = getattr(getattr(proc, "engine", None), "custom_gui_fpath", None)
        return path if path and os.path.isfile(path) else None

    def has_port(self, proc):
        """A manual port is registered for the processor's plugin (shown even without a zynthian widget)"""
        return ports.find(proc) is not None

    def set_processor(self, proc):
        """The page's processor has a widget the Qt UI has no view for: show its manual port if
        there is one, else the Tk widget on the shim. False if it can't (no module, it fails):
        ChainControl shows the note instead"""
        try:
            chain_manager = self.cc.chain_manager
            self.host.purge(lambda pid: pid in chain_manager.processors)
            for pid in [p for p in self._ports if p not in chain_manager.processors]:
                self._ports.pop(pid).deleteLater()
        except Exception:
            pass
        self._start_show_timer(proc)
        if self._show_port(proc):
            return True
        path = self.module_path(proc)
        if not path:
            self.hide()
            return False
        self._set_port(None, "")
        ok = self.host.show_widget(proc, path)
        was = self._active
        self._active = ok
        if not ok:
            logging.warning(f"Tk widget shim: {self.host.error}")
        if was != ok:
            self.stateChanged.emit()
        self.stateChanged.emit()
        self._request_paint()
        return ok

    def _start_show_timer(self, proc):
        key = (ports.find(proc) or self.module_path(proc) or "?", getattr(proc, "id", id(proc)))
        self._show_kind = "show_warm" if key in self._shown_once else "show_cold"
        self._shown_once.add(key)
        self._show_t0 = time.perf_counter()
        if self._window is None:
            from PySide6.QtGui import QGuiApplication
            from PySide6.QtQuick import QQuickWindow
            self._window = next((w for w in QGuiApplication.topLevelWindows() if isinstance(w, QQuickWindow)), None)
        # connected once per show; PySide only warns (RuntimeWarning) when disconnecting a slot that isn't
        if self._window is not None and not self._swap_connected:
            try:
                self._window.frameSwapped.connect(self._frame_swapped)
                self._swap_connected = True
            except Exception:
                pass

    def _frame_swapped(self):
        if self._swap_connected:
            self._swap_connected = False
            try:
                self._window.frameSwapped.disconnect(self._frame_swapped)
            except Exception:
                pass
        if self._show_t0 is not None:
            self.paint_stats.add(self._show_kind, time.perf_counter() - self._show_t0)
            self._show_t0 = None

    @Slot(QObject)
    def setWindow(self, window):
        self._window = window

    def _find(self, proc):
        """("port", name) for a manual port, ("decl", class) for a declaration, else None"""
        name = ports.find(proc)
        if name:
            return "port", name
        decl = zwqt.find_declaration(self.module_path(proc))
        if decl is not None:
            return "decl", decl
        return None

    def _show_port(self, proc):
        found = self._find(proc)
        if not found:
            return False
        kind, what = found
        name = what if kind == "port" else "zw:" + what.__name__
        pid = getattr(proc, "id", id(proc))
        model = self._ports.get(pid)
        if model is None or getattr(model, "port_name", None) != name or \
                (kind == "decl" and getattr(model, "decl", None) is not what):
            if model is not None:
                model.deleteLater()
            model = ports.create(what, self.control, self) if kind == "port" else \
                zwqt.create_model(what, self.control, self)
            if model is None:
                return False
            model.port_name = name
            model.port_url = QUrl.fromLocalFile(ports.qml_path(what) if kind == "port" else str(zwqt.DECL_QML))
            if hasattr(model, "collapse"):
                model.collapse = self.toggleCollapsed
            self._ports[pid] = model
        if self.host.current is not None:
            self.host.hide()
        model.set_processor(proc)
        self._set_port(model, name)
        self._active = True
        self.stateChanged.emit()
        return True

    def _set_port(self, model, name):
        if model is not self._port:
            if self._port is not None and hasattr(self._port, "hide"):
                self._port.hide()
            self._port = model
            self._port_name = name
            self._port_url = getattr(model, "port_url", QUrl()) if model is not None else QUrl()
            self.portChanged.emit()

    def hide(self):
        if self._active:
            self._active = False
            self.host.hide()
            self._set_port(None, "")
            self.stateChanged.emit()

    def screen_shown(self, shown):
        """Chain control shown / hidden (the main frame mapped / unmapped: <Map>, <Unmap>)"""
        self._screen_shown = bool(shown)
        self.host.set_visible(self._screen_shown)

    def visible(self):
        """The widget is on screen (not collapsed, not hidden by select mode)"""
        if not (self._active and self._screen_shown and not self._collapsed):
            return False
        if self.cc.selectMode and (self._port is not None or self.host.hide_on_select_mode()):
            return False
        return True

    def refresh(self):
        if not self._active:
            return
        if self._port is not None:
            # (a port does nothing off screen: the Tk widgets' update() checks shown too)
            if self.visible():
                self._port.refresh()
            return
        if self._fps > 0:
            now = time.monotonic()
            if now - self._last_refresh < 1.0 / self._fps:
                return
            self._last_refresh = now
        self.host.update()

    def zynpot(self, i, d):
        if self._port is not None:
            return self._active and self.visible() and self._port.zynpot(i, d)
        return self._active and self.visible() and self.host.zynpot(i, d)

    def switch(self, i, t):
        if self._port is not None:
            return self._active and self.visible() and self._port.switch(i, t)
        return self._active and self.visible() and self.host.switch(i, t)

    def cuia(self, name, params=None):
        if not (self._active and self.visible()):
            return False
        if self._port is not None:
            return bool(self._port.cuia(name, params))
        # A widget may patch the control screen's handler (Eka Roll: cuia_v5_zynpot_switch)
        patched = self.control.__dict__.get("cuia_" + name.lower())
        if callable(patched):
            return bool(self.host.call(patched, params))
        return self.host.cuia(name, params)

    def update_wsleds(self, leds):
        if self._active:
            self.host.update_wsleds(leds)

    # QML

    @Property(bool, notify=stateChanged)
    def active(self):
        return self._active

    @Property(bool, notify=stateChanged)
    def collapsed(self):
        return self._collapsed

    @Slot()
    def toggleCollapsed(self):
        self._collapsed = not self._collapsed
        self.stateChanged.emit()

    @Property(bool, notify=stateChanged)
    def hideOnSelect(self):
        return self._active and (self._port is not None or self.host.hide_on_select_mode())

    @Property(bool, notify=stateChanged)
    def sidebar(self):
        """False: the widget asks for no controller column (a declaration's sidebar, a manual
        port model's sidebar, a Tk widget's SIDEBAR); ChainControl hides it while shown"""
        if not self._active:
            return True
        if self._port is not None:
            decl = getattr(self._port, "decl", None)
            return bool(getattr(decl if decl is not None else self._port, "sidebar", True))
        return self.host.sidebar()

    @Property(QObject, notify=portChanged)
    def port(self):
        """The manual port's model (null: the Tk widget on the shim)"""
        return self._port

    @Property(QUrl, notify=portChanged)
    def portUrl(self):
        return self._port_url if self._port is not None else QUrl()

    @Property(str, constant=True)
    def placement(self):
        """The setting ZYNTHIAN_QT_THIRD_PARTY_WIDGET_PLACEMENT ("": Theme.thirdPartyWidgetPlacement)"""
        v = os.environ.get("ZYNTHIAN_QT_THIRD_PARTY_WIDGET_PLACEMENT", "").strip()
        return v if v in PLACEMENTS else ""

    @Property(str, notify=stateChanged)
    def title(self):
        if self._port is not None:
            return getattr(self._port.processor, "name", "") or self._port_name
        name = self.host.current_name or ""
        name = name.split("#")[0]
        proc = self.host.processor
        pname = getattr(proc, "name", "") if proc is not None else ""
        return pname or name

    @Property(str, notify=stateChanged)
    def error(self):
        return self.host.error

    @Property(QUrl, constant=True)
    def qmlUrl(self):
        return QUrl.fromLocalFile(str(Path(__file__).resolve().parents[1] / "qml" / "TkWidgetArea.qml"))

    @Property(float, notify=stateChanged)
    def scale(self):
        return self._scale

    @Slot(float, float)
    def setArea(self, w, h):
        w, h = max(1, int(w)), max(1, int(h))
        self._area = (w, h)
        mw, mh = self._min
        s = min(1.0, w / mw, h / mh)
        self._scale = s
        self._virtual = (max(1, round(w / s)), max(1, round(h / s)))
        self.host.resize(*self._virtual)
        self._request_paint()

    @Slot(float, float)
    def press(self, x, y):
        self.host.press(x / self._scale, y / self._scale)

    @Slot(float, float)
    def move(self, x, y):
        self.host.motion(x / self._scale, y / self._scale)

    @Slot(float, float)
    def release(self, x, y):
        self.host.release(x / self._scale, y / self._scale)

    # Painting

    def _request_paint(self):
        if not self._dirty:
            self._dirty = True
            QTimer.singleShot(0, self._flush)

    def _flush(self):
        self._dirty = False
        self.changed.emit()

    def paint(self, painter, width, height):
        t0 = time.perf_counter()
        if not self.host.current:
            painter.fillRect(QRectF(0, 0, width, height), self.painter.color(self.backend_bg()) or QColor(0, 0, 0))
        painter.setRenderHint(QPainter.Antialiasing, self.antialias)
        painter.setRenderHint(QPainter.TextAntialiasing, True)
        if self._scale != 1.0:
            painter.scale(self._scale, self._scale)
        self.painter.paint(painter, self.host)
        self.paint_stats.add("paint", time.perf_counter() - t0)

    def backend_bg(self):
        try:
            from uniwidgets.shim import loader
            return loader.gui_config().color_bg
        except Exception:
            return "#000000"

    @Slot(result="QVariant")
    def stats(self):
        """The widget's Python and the painting per call (ms) and load (fraction of a core)"""
        out = self.host.stats.summary()
        out.update(self.paint_stats.summary())
        if self._port is not None:
            out["port"] = self._port_name
            out.update({"port_" + k: v for k, v in self._port.stats.summary().items()})
        out["items"] = self.painter.items_painted
        out["virtual"] = list(self._virtual)
        return out

    def _write_stats(self):
        import json
        try:
            st = self.stats()
            st.update(active=self._active, visible=self.visible(), area=list(self._area), scale=self._scale,
                      widget=self.host.current_name, error=self.host.error,
                      surfaces=[(type(s).__name__, s._tks_geom, len(getattr(s, "_tks_store", ()) or ()))
                                for s, _, _ in self.host.surfaces()])
            with open(self._stats_file, "w") as f:
                json.dump(st, f, indent=1, default=str)
        except Exception as e:
            logging.warning(f"Tk widget shim stats: {e}")

    @Slot()
    def resetStats(self):
        self.host.stats.reset()
        self.paint_stats.reset()
        for m in self._ports.values():
            m.stats.reset()


class TkCanvas(QQuickPaintedItem):
    """Paints a TkWidgetView (QML: TkCanvas { view: ... })"""
    viewChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._view = None
        self.setOpaquePainting(True)
        # ZYNTHIAN_QT_TK_RENDER_TARGET=fbo: QPainter on an OpenGL framebuffer object (needs the
        # OpenGL scene graph; the software renderer falls back to the image)
        if os.environ.get("ZYNTHIAN_QT_TK_RENDER_TARGET", "") == "fbo":
            self.setRenderTarget(QQuickPaintedItem.FramebufferObject)

    def getView(self):
        return self._view

    def setView(self, view):
        if view is self._view:
            return
        if self._view is not None:
            try:
                self._view.changed.disconnect(self.update)
            except (RuntimeError, TypeError):
                pass
        self._view = view
        if view is not None:
            view.changed.connect(self.update)
        self.viewChanged.emit()
        self.update()

    view = Property(QObject, getView, setView, notify=viewChanged)

    def paint(self, painter):
        if self._view is not None:
            self._view.paint(painter, self.width(), self.height())
