"""The ports' models with fake processors (needs PySide6; skipped without): state, touch slots,
and the Python time per refresh."""

import os
import time

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication  # noqa: E402

import fakes  # noqa: E402
from zynwidgets import ports
from zynwidgets.shim import adapter  # noqa: E402

EKA = os.path.join(os.path.dirname(__file__), "..", "widgets", "eka", "plugins")
CASES = {"eka_press": "press/lv2/eka_press.ttl", "eka_q4": "q4/lv2/eka_q4.ttl", "eka_echo": "echo/lv2/eka_echo.ttl"}


@pytest.fixture(scope="module")
def app():
    return QCoreApplication.instance() or QCoreApplication([])


def make(name):
    ttl = os.path.join(EKA, CASES[name])
    if not os.path.isfile(ttl):
        pytest.skip("Eka submodule not checked out")
    proc = fakes.Processor("Eka", ttl)
    mon = {"in_peak": -6.0, "out_peak": -9.0, "gr_db": 4.0, "sc_peak": -6.0, "wet_l_db": -20.0, "wet_r_db": -24.0}
    mon.update({f"spec_{i}": -30.0 for i in range(24)})
    proc.engine = fakes.Engine("Eka", mon)
    control = adapter.ControlAdapter(fakes.Backend(proc))
    m = ports.create(name, control)
    for plot in ("curve", "trace", "graph", "taps"):
        m.setPlot(plot, 400, 300)
    m.set_processor(proc)
    return m, proc


@pytest.mark.parametrize("name", list(CASES))
def test_state_and_timing(app, name):
    m, proc = make(name)
    assert m.state
    t0 = time.perf_counter()
    for _ in range(200):
        m._next_monitor = 0
        m.refresh()
    per = (time.perf_counter() - t0) / 200 * 1000
    print(f"{name}: {per:.3f} ms per refresh with new monitors")
    t0 = time.perf_counter()
    for _ in range(200):
        m.refresh()
    print(f"{name}: {(time.perf_counter() - t0) / 200 * 1000:.3f} ms per refresh, nothing new")


def test_press_touch(app):
    m, proc = make("eka_press")
    m.dragTransfer(0.5, 0.0, True)
    assert proc.controllers_dict["threshold"].value == -30.0
    m.nextMode()
    assert m.state["mode"] == 1
    m.toggleBypass()
    assert m.state["bypass"] is True


def test_q4_touch(app):
    m, proc = make("eka_q4")
    x, y = m._nodes["b1"]
    m.graphPress(x, y)
    m.graphMove(x, y - 50)
    m.graphRelease()
    assert m.state["selected"] == 1 and proc.controllers_dict["b2_gain"].value > 0
    time.sleep(0.4)
    m.graphPress(*m._nodes["b1"])
    m.graphRelease()
    m.graphPress(*m._nodes["b1"])    # double tap: 0 dB
    assert proc.controllers_dict["b2_gain"].value == 0.0


def test_echo_touch(app):
    m, proc = make("eka_echo")
    m.button("fx")
    assert m.state["fxView"] is True
    m.padDrag(1.0, 0.0, True)
    assert proc.controllers_dict["time_fx"].value == 100.0
    m.button("snap")
    m.release()
    assert proc.controllers_dict["time_fx"].value == 0.0
