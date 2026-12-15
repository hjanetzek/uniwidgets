"""The Qt backend offscreen (needs PySide6; skipped without): DeclView.qml over a DeclModel, value
changes as row updates, the semantic slots, and the shim view picking a declaration."""

import os
import textwrap

import pytest

pytest.importorskip("PySide6")

from uniwidgets import testing as T  # noqa: E402
from uniwidgets.qt import render  # noqa: E402
from uniwidgets.shim import adapter  # noqa: E402

from test_tk import DECL  # noqa: E402

SHOTS = os.environ.get("UW_SHOTS")


@pytest.fixture(scope="module")
def app():
    return render.app()


def mini(tmp_path):
    path = tmp_path / "zynthian_widget_mini.py"
    path.write_text(DECL)
    tog = {"out": False, "min": 0, "max": 1, "default": 0, "toggled": True, "integer": True, "points": []}
    p = T.processor_from_ports("Mini", [("cut", 0, 1, 0.5), ("res", 0, 1, 0.1), ("amp", 0, 1, 0.3)],
                               monitors={"out": -12.0})
    p.controllers_dict["on"] = T.Zctrl(dict(tog, symbol="on", name="On"))
    p.engine.custom_gui_fpath = str(path)
    return path, p


def test_model_rows_and_slots(app, tmp_path):
    from uniwidgets import qt as zwqt
    from uniwidgets.qt.model import DeclModel
    path, p = mini(tmp_path)
    decl = zwqt.find_declaration(str(path))
    assert decl is not None and decl.__name__ == "Mini"
    backend = T.Backend(p)
    m = DeclModel(decl, adapter.ControlAdapter(backend))
    v = render.view(m)
    m.set_processor(p)
    render.settle()
    rows = m.nodes.rows
    assert len(rows) == len(m.rt.nodes) and rows[0]["nw"] > 500
    changed = []
    m.nodes.dataChanged.connect(lambda a, b, r: changed.append(a.row()))
    cut = next(n for n in m.rt.nodes if n.props.get("sym") == "cut")
    m.press(cut.id)
    m.setFraction(cut.id, 0.8)
    m.release(cut.id)
    assert p.controllers_dict["cut"].value == 0.8 and cut.id in changed
    assert all(r in (cut.id,) or m.rt.nodes[r].kind in ("section", "fader", "toggle", "knob") for r in changed)
    assert backend.knobs[0] is p.controllers_dict["cut"]
    p.engine.monitors["out"] = -3.0
    m.refresh()
    img = render.grab(v, os.path.join(SHOTS, "mini-qt.png") if SHOTS else None)
    assert img.width() == 590


def test_view_prefers_the_declaration(app, tmp_path):
    from PySide6.QtCore import QObject
    from uniwidgets.shim.qt import view as V
    path, p = mini(tmp_path)

    class CC(QObject):
        selectMode = False
        ui = None
        shown = True
        chain_manager = type("CM", (), {"processors": {p.id: p}})()
    cc = CC()
    tv = V.TkWidgetView(cc)
    tv.backend = T.Backend(p)
    tv.control = adapter.ControlAdapter(tv.backend)
    assert tv.set_processor(p)
    assert tv.port is not None and tv.portUrl.toLocalFile().endswith("DeclView.qml")
    assert tv.port.rt.root is not None


def test_fader_drag_is_local_and_throttled(app, tmp_path):
    """A drag moves the fader in QML at once; Python gets the value at most every 40 ms"""
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from uniwidgets import qt as zwqt
    from uniwidgets.qt.model import DeclModel
    path, p = mini(tmp_path)
    m = DeclModel(zwqt.find_declaration(str(path)), adapter.ControlAdapter(T.Backend(p)))
    v = render.view(m)
    m.set_processor(p)
    render.settle()
    calls = []
    real = m.rt.set_fraction
    m.rt.set_fraction = lambda nid, f: (calls.append(f), real(nid, f))
    res = next(n for n in m.rt.nodes if n.props.get("sym") == "res")
    x, y, w, h = res.rect
    cx = int(x + w / 2)
    QTest.mousePress(v, Qt.LeftButton, Qt.NoModifier, QPoint(cx, int(y + h * 0.3)))
    for i in range(30):
        QTest.mouseMove(v, QPoint(cx, int(y + h * 0.3 + i * 4)))
    QTest.mouseRelease(v, Qt.LeftButton, Qt.NoModifier, QPoint(cx, int(y + h * 0.3 + 29 * 4)))
    render.settle()
    assert 2 <= len(calls) <= 6, calls          # press, a few throttled moves, the release
    assert abs(p.controllers_dict["res"].value - calls[-1]) < 1e-9


def test_tool_mode_blocks_drags(app, tmp_path):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from uniwidgets import qt as zwqt
    from uniwidgets.qt.model import DeclModel
    path, p = mini(tmp_path)
    m = DeclModel(zwqt.find_declaration(str(path)), adapter.ControlAdapter(T.Backend(p)))
    v = render.view(m)
    m.set_processor(p)
    m.rt.set_tool("options")
    m.refresh()
    render.settle()
    presses = []
    real = m.rt.press
    m.rt.press = lambda nid, sub=None: (presses.append(nid), real(nid, sub))
    res = next(n for n in m.rt.nodes if n.props.get("sym") == "res")
    x, y, w, h = res.rect
    before = p.controllers_dict["res"].value
    QTest.mousePress(v, Qt.LeftButton, Qt.NoModifier, QPoint(int(x + w / 2), int(y + h * 0.3)))
    QTest.mouseMove(v, QPoint(int(x + w / 2), int(y + h * 0.8)))
    QTest.mouseRelease(v, Qt.LeftButton, Qt.NoModifier, QPoint(int(x + w / 2), int(y + h * 0.8)))
    render.settle()
    assert presses == [res.id] and p.controllers_dict["res"].value == before


# The shim's area (TkWidgetArea.qml) as zynthian-ui's chain control loads it: its bars, or none
# when the host switches widget / controllers itself (hostViewSwitch: the daw layout's top bar)

AREA_HOST = """
import QtQuick
Item {
    id: host
    width: 600; height: 400
    property bool hostSwitch: false
    property var view: null
    Loader {
        id: area
        objectName: "area"
        anchors.fill: parent
        readonly property int contentWidth: width
        readonly property int areaY: 0
        readonly property int areaHeight: height
        readonly property bool tkShown: host.view !== null && !host.view.collapsed
        readonly property color barColor: "#202020"
        readonly property color textColor: "#ffffff"
        readonly property string fontFamily: "sans"
        readonly property bool hostViewSwitch: host.hostSwitch
        source: "%s"
        onLoaded: item.view = Qt.binding(() => host.view)
    }
}
"""


def test_area_bars_and_the_hosts_view_switch(app, tmp_path):
    from PySide6.QtCore import QObject, QUrl, Property, Signal, Slot
    from PySide6.QtQuick import QQuickItem, QQuickView
    from uniwidgets.shim.qt import view as shim_view
    from uniwidgets import hook
    hook.register_qml()

    class View(QObject):
        changed = Signal()
        stateChanged = Signal()
        portChanged = Signal()

        def __init__(self):
            super().__init__()
            self._collapsed = False
            self.area = None

        @Property(bool, notify=stateChanged)
        def active(self): return True

        @Property(bool, notify=stateChanged)
        def collapsed(self): return self._collapsed

        @Slot()
        def toggleCollapsed(self):
            self._collapsed = not self._collapsed
            self.stateChanged.emit()

        @Property(str, notify=stateChanged)
        def title(self): return "eDrumSynth"

        @Property(QObject, notify=portChanged)
        def port(self): return None

        @Property(QUrl, notify=portChanged)
        def portUrl(self): return QUrl()

        @Slot(float, float)
        def setArea(self, w, h): self.area = (w, h)

        @Slot(QObject)
        def setWindow(self, w): pass

        def paint(self, painter, w, h): pass

    url = QUrl.fromLocalFile(str(shim_view.Path(shim_view.__file__).resolve().parents[1] / "qml" / "TkWidgetArea.qml"))
    qml = tmp_path / "host.qml"
    qml.write_text(AREA_HOST % url.toString())
    v = QQuickView()
    v.setSource(QUrl.fromLocalFile(str(qml)))
    assert not v.errors(), [e.toString() for e in v.errors()]
    host = v.rootObject()
    view = View()
    host.setProperty("view", view)
    v.show()
    render.settle()

    def items():
        todo, out = [host], []
        while todo:
            it = todo.pop()
            out.append(it)
            todo.extend(it.childItems())
        return out

    def state():
        canvas = next(i for i in items() if type(i).__name__ == "TkCanvas")
        texts = {i.property("text"): i.isVisible() for i in items() if i.property("text") is not None}
        return canvas.y(), canvas.height(), texts.get("▾", False), texts.get("▴ eDrumSynth", False)

    # its own bars: one above the widget (▾ collapses it), one at the bottom while collapsed (▴)
    assert state() == (24, 376, True, False)
    view.toggleCollapsed()
    render.settle()
    assert state()[2:] == (False, True)
    view.toggleCollapsed()
    host.setProperty("hostSwitch", True)
    render.settle()
    # the host switches: no bars, the widget gets their height
    assert state() == (0, 400, False, False)
    assert view.area == (600, 400)
    view.toggleCollapsed()
    render.settle()
    assert state()[2:] == (False, False)
    v.close()
    assert isinstance(host, QQuickItem)


def test_view_passes_the_sidebar_option(app, tmp_path):
    """The view's sidebar (ChainControl hides its controller column for False): a declaration's
    sidebar, a Tk widget's SIDEBAR; True while nothing is shown"""
    from PySide6.QtCore import QObject
    from uniwidgets.shim.qt import view as V
    path, p = mini(tmp_path)

    class CC(QObject):
        selectMode = False
        ui = None
        shown = True
        chain_manager = type("CM", (), {"processors": {p.id: p}})()
    tv = V.TkWidgetView(CC())
    tv.backend = T.Backend(p)
    tv.control = adapter.ControlAdapter(tv.backend)
    assert tv.sidebar
    assert tv.set_processor(p) and tv.port is not None
    assert tv.sidebar                       # the default
    tv.port.decl.sidebar = False
    try:
        assert not tv.sidebar
    finally:
        del tv.port.decl.sidebar
    tv.hide()
    assert tv.sidebar
