"""The Tk backend headless: a declaration module loaded by the shim's host (as zynthian_gui_control
would), on the tkinter stand-in; items are created once, updates are coords/itemconfigure."""

import textwrap

import pytest

from uniwidgets import testing as T

DECL = textwrap.dedent('''
    import uniwidgets as zw
    API = (0, 1)

    class Mini(zw.Widget):
        tab = zw.state(0)

        def build(self):
            return zw.Column(
                zw.Row(zw.Label(["MI", ("NI", "select")]), zw.NativeButton(), zw.TabBar(["A", "B"]), weight=1),
                zw.Row(zw.Section("ONE", zw.auto("cut"), zw.auto("res"), zw.Toggle("on"), accent=zw.Color("#c8342a")),
                       zw.Section("TWO", zw.Knob("amp"), zw.Meter(monitor="out")), weight=6))

    zynthian_widget_mini = zw.export(Mini)
''')


@pytest.fixture
def mini(tmp_path):
    path = tmp_path / "zynthian_widget_mini.py"
    path.write_text(DECL)
    tog = {"out": False, "min": 0, "max": 1, "default": 0, "toggled": True, "integer": True, "points": []}
    with T.tk_standin():
        p = T.processor_from_ports("Mini", [("cut", 0, 1, 0.5), ("res", 0, 1, 0.1), ("amp", 0, 1, 0.3)],
                                   monitors={"out": -12.0})
        p.controllers_dict["on"] = T.Zctrl(dict(tog, symbol="on", name="On"))
        h, backend = T.make_host(p, (590, 440))
        assert h.show_widget(p, str(path)), h.error
        yield h, backend, p


def test_created_once_then_updated(mini):
    h, backend, p = mini
    w = h.current
    assert type(w).__name__ == "zynthian_widget_Mini" and w.rt.root is not None
    store = w.widget_canvas._tks_store
    n_items = len(store.items())
    assert n_items > 40
    creates = w.view.creates
    h.update()
    p.controllers_dict["cut"].set_value(0.9)
    h.update()
    assert w.view.creates == creates and len(store.items()) == n_items
    cut = next(n for n in w.rt.nodes if n.props.get("sym") == "cut")
    assert w.rt.states[cut.id]["f"] == 0.9


def test_pointer_through_tk_bindings(mini):
    h, backend, p = mini
    w = h.current
    from uniwidgets.core import layout as L
    res = next(n for n in w.rt.nodes if n.props.get("sym") == "res")
    g = L.fader_geom(res.rect)
    h.press(g["cx"], g["top"])
    h.motion(g["cx"], (g["top"] + g["bottom"]) / 2)
    h.release(g["cx"], (g["top"] + g["bottom"]) / 2)
    assert abs(p.controllers_dict["res"].value - 0.5) < 0.01
    assert backend.knobs[0] is p.controllers_dict["cut"] and backend.knobs[2] is p.controllers_dict["on"]
    tb = next(n for n in w.rt.nodes if n.kind == "tabbar")
    x, y, ww, hh = L.tab_cells(tb.rect, 2)[1]
    h.press(x + 3, y + 3)
    h.release(x + 3, y + 3)
    assert w.rt.w.tab == 1


def test_monitor_and_knobs(mini):
    h, backend, p = mini
    w = h.current
    meter = next(n for n in w.rt.nodes if n.kind == "meter")
    h.update()
    assert abs(w.rt.states[meter.id]["f"] - 48 / 60) < 1e-6
    assert h.zynpot(0, 3)
    assert p.controllers_dict["cut"].value > 0.5
    assert h.cuia("arrow_right")
    assert backend.knobs[0] is p.controllers_dict["amp"]


def test_paint_tk_on_the_shim(mini):
    pytest.importorskip("PySide6")
    import os
    h, backend, p = mini
    shots = os.environ.get("UW_SHOTS")
    img = T.paint_shim(h, os.path.join(shots, "mini-tk.png") if shots else None)
    assert img.width() == 590


def test_off_main_thread_canvas_work_is_deferred(mini):
    """zynthian calls set_processor from its CUIA thread: no Tk calls there, the next refresh_gui
    (main thread) does them"""
    import threading
    h, backend, p = mini
    w = h.current
    q = T.processor_from_ports("Mini2", [("cut", 0, 1, 0.2), ("res", 0, 1, 0.1), ("amp", 0, 1, 0.3)],
                               monitors={"out": -12.0})
    calls = []
    for name in ("rebuild", "update", "draw"):
        f = getattr(w.view, name)
        setattr(w.view, name, lambda *a, f=f, name=name: (calls.append((name, threading.current_thread().name)), f(*a)))
    t = threading.Thread(target=w.set_processor, args=(q,), name="CUIA")
    t.start()
    t.join()
    t = threading.Thread(target=w.zynpot_cb, args=(0, 5), name="zynpot")
    t.start()
    t.join()
    assert w.rt.processor is q and w.host.pending_rebuild and calls == []
    w.refresh_gui()
    assert not w.host.pending_rebuild and calls[0] == ("rebuild", "MainThread")
    assert {th for _, th in calls} == {"MainThread"}
    cut = next(n for n in w.rt.nodes if n.props.get("sym") == "cut")
    assert w.rt.states[cut.id]["f"] == pytest.approx(q.controllers_dict["cut"].value)


def test_main_thread_never_blocks_on_the_lock(mini):
    """Another thread holding the runtime's lock can be waiting for the main thread (a Tk call it
    makes is handed to the main thread: the garbage collector deleting a Tk font, zynthian's
    after_idle). The main thread blocking on the lock froze upstream's Tk UI: refresh_gui skips,
    pointer events wait in order and run once the lock is free"""
    import threading
    import time
    from uniwidgets.core import layout as L
    from uniwidgets.shim import scheduler
    h, backend, p = mini
    w = h.current
    held, free = threading.Event(), threading.Event()

    def holder():
        with w._lock:
            held.set()
            free.wait(5)

    t = threading.Thread(target=holder, name="CUIA")
    t.start()
    held.wait(5)
    t0 = time.monotonic()
    w.refresh_gui()
    tb = next(n for n in w.rt.nodes if n.kind == "tabbar")
    x, y, ww, hh = L.tab_cells(tb.rect, 2)[1]
    h.press(x + 3, y + 3)
    h.release(x + 3, y + 3)
    assert time.monotonic() - t0 < 0.2 and w.rt.w.tab == 0 and len(w._events) == 2
    free.set()
    t.join()
    scheduler.get().advance(10)
    assert w.rt.w.tab == 1 and not w._events


def test_sidebar_option_becomes_zynthians_attribute(tmp_path):
    """sidebar=False on the declaration: the Tk class's SIDEBAR (zynthian_gui_control hides its
    controller column); default True. The shim's host reads it for Tk widgets in the Qt UI."""
    path = tmp_path / "zynthian_widget_mini.py"
    path.write_text(DECL.replace("tab = zw.state(0)", "tab = zw.state(0)\n    sidebar = False"))
    with T.tk_standin():
        p = T.processor_from_ports("Mini", [("cut", 0, 1, 0.5), ("res", 0, 1, 0.1), ("amp", 0, 1, 0.3)],
                                   monitors={"out": -12.0})
        h, backend = T.make_host(p, (590, 440))
        assert h.show_widget(p, str(path)), h.error
        assert h.current.SIDEBAR is False and h.sidebar() is False


def test_sidebar_default(mini):
    h, backend, p = mini
    assert h.current.SIDEBAR is True and h.sidebar() is True


def test_value_texts_fit_their_column(mini):
    """A fader's or knob's value text is fitted when it changes (Tk doesn't clip canvas text: a
    long value ran into its neighbour's, eDrumSynth's "127.0000.000"): shrunk, elided at the minimum"""
    h, backend, p = mini
    w = h.current
    cv = w.widget_canvas
    for sym in ("cut", "amp"):
        n = next(n for n in w.rt.nodes if n.props.get("sym") == sym)
        it = w.view.items[n.id]
        g = it["g"]
        for text in ("0.5", "127.000", "-12345.678901234 dB", "0123456789" * 8):
            getattr(w.view, "_up_" + n.kind)(w.rt, n, dict(w.rt.states[n.id], text=text), it)
            shown, font = cv.itemcget(it["value"], "text"), cv.itemcget(it["value"], "font")
            assert font.measure(shown) <= g["value"][2] - 4
            assert shown == text or shown.endswith("…")
        assert shown != text


def test_value_text_fewer_decimals_before_eliding(mini):
    """A number that doesn't fit at the smallest size loses decimals (rounded) before it is elided"""
    h, backend, p = mini
    w = h.current
    cv, v = w.widget_canvas, w.view
    it = {"t": cv.create_text(0, 0, text="")}
    full = v.font(6).measure("127.000")
    v._set_fit(it, "t", "127.000", 12, full - 1)
    assert cv.itemcget(it["t"], "text") == "127.00"
    v._set_fit(it, "t", "-0.996 dB", 12, v.font(6).measure("-1.0 dB") + 1)
    assert cv.itemcget(it["t"], "text") == "-1.0 dB"
    v._set_fit(it, "t", "Sine wave", 12, v.font(6).measure("Sine") + 1)
    assert cv.itemcget(it["t"], "text").endswith("…")
