"""The Qt backend offscreen (needs PySide6; skipped without): DeclView.qml over a DeclModel, value
changes as row updates, the semantic slots, and the shim view picking a declaration."""

import os
import textwrap

import pytest

pytest.importorskip("PySide6")

from zynwidgets import testing as T  # noqa: E402
from zynwidgets.qt import render  # noqa: E402
from zynwidgets.shim import adapter  # noqa: E402

from test_tk import DECL  # noqa: E402

SHOTS = os.environ.get("ZW_SHOTS")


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
    from zynwidgets import qt as zwqt
    from zynwidgets.qt.model import DeclModel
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
    from zynwidgets.shim.qt import view as V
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
    from zynwidgets import qt as zwqt
    from zynwidgets.qt.model import DeclModel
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
    from zynwidgets import qt as zwqt
    from zynwidgets.qt.model import DeclModel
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
