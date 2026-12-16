"""Steps (the step grid) and zw.pulse headless: masks -> cells, the playhead, flashes, the selection
and intensity, a tap -> the callback and a trigger port's 0/1 sequence, the long press; the Tk
items (updated, not recreated); eDrumSynth's SEQ page on a fake plugin model (tests/fake_edrumsynth.py);
the Qt delegate (PySide6, skipped without). UW_SHOTS=DIR: PNGs of the SEQ page."""

import os

import pytest

import uniwidgets as zw
from uniwidgets import testing as T
from uniwidgets.core import layout as L
from uniwidgets.core.gestures import Pointer
from uniwidgets.core.runtime import PULSE_SEC

from fake_edrumsynth import FakeEDrumSynth
from test_declarations import ed_proc, load

SHOTS = os.environ.get("UW_SHOTS")


def trig(sym):
    return {"symbol": sym, "name": sym, "out": False, "min": 0.0, "max": 1.0, "default": 0.0, "toggled": True,
            "integer": True, "points": []}


class Seq(zw.Widget):
    sel = (1, 2)

    def build(self):
        return zw.Steps([zw.StepRow("A", mask="m0", pos="p0"), zw.StepRow("B", mask="m1", pos="p1")], cols=8,
                        flash="fl", selected=lambda: self.sel, offset=lambda: self.value("page") * 8,
                        intensity=[f"v{i}" for i in range(8)], on_tap=self.tap, on_long=self.long, long_ms=500,
                        beat=4)

    def tap(self, r, c):
        self.taps.append((r, c))
        self.pulse(f"b{c}")

    def long(self, r, c):
        self.longs.append((r, c))


def seq_proc():
    mons = {"m0": 0b10000101, "m1": 0b00000010, "p0": 10, "p1": -1, "fl": 0b10}
    mons.update({f"v{i}": 127 if i % 2 else 64 for i in range(8)})
    p = T.processor_from_ports("Seq", [("page", 0, 3, 1)], monitors=mons)
    for i in range(8):
        p.controllers_dict[f"b{i}"] = T.Zctrl(trig(f"b{i}"))
    return p


def recorder(z):
    seen = []
    orig = z.set_value

    def set_value(v, send=True):
        seen.append(float(v))
        orig(v, send)
    z.set_value = set_value
    return seen


def make():
    Seq.taps, Seq.longs = [], []
    p = seq_proc()
    rt, host = T.instance(Seq, p)
    rt.tick()
    return rt, host, p, next(n for n in rt.nodes if n.kind == "steps")


def test_mask_playhead_flash_selection():
    rt, host, p, n = make()
    st = rt.states[n.id]
    assert st["mask"] == [0b10000101, 0b10]
    assert st["pos"] == [2, -1]                 # step 10 on the page from 8 (page 1 x 8 columns)
    assert st["flash"] == 0b10 and st["sel"] == [1, 2] and st["irow"] == 1
    assert st["vel"][0] == round(64 / 127, 3) and st["vel"][1] == 1.0
    p.controllers_dict["page"].set_value(0)     # step 10 isn't on page 0
    p.engine.monitors["m1"] = 0xFFFF            # (masks are cut to cols bits)
    host.clock.advance(0.2)
    rt.tick()
    st = rt.states[n.id]
    assert st["pos"] == [-1, -1] and st["mask"][1] == 0xFF
    Seq.sel = None
    rt.tick()
    assert rt.states[n.id]["sel"] == [-1, -1] and rt.states[n.id]["vel"] == []
    Seq.sel = (1, 2)


def test_tap_pulses_long_selects():
    rt, host, p, n = make()
    seen = recorder(p.controllers_dict["b5"])
    g = L.steps_geom(n.rect, 2, 8, True, 4)
    x, y, w, h = g["cells"][8 + 5]              # row 1, column 5
    ptr = Pointer(rt)
    ptr.down(x + w / 2, y + h / 2)
    ptr.up()                                    # (with on_long the tap fires on release)
    assert Seq.taps == [(1, 5)] and seen == [1.0]
    host.clock.advance(PULSE_SEC / 2)
    rt.tick()
    assert seen == [1.0]                        # held for a run of the plugin
    host.clock.advance(PULSE_SEC)
    rt.tick()
    assert seen == [1.0, 0.0]
    # two taps in a row: queued, each 1 and 0 held, one write per tick
    rt.press(n.id, 8 + 5)
    rt.release()
    rt.press(n.id, 8 + 5)
    rt.release()
    for _ in range(8):
        host.clock.advance(PULSE_SEC + 0.01)
        rt.tick()
    assert seen == [1.0, 0.0, 1.0, 0.0, 1.0, 0.0]
    # left high (a restored value): a 0 first
    p.controllers_dict["b5"].value = 1.0
    rt.w.pulse("b5")
    for _ in range(4):
        host.clock.advance(PULSE_SEC + 0.01)
        rt.tick()
    assert seen[-3:] == [0.0, 1.0, 0.0]
    # a long press selects only
    rt.press(n.id, 3)
    host.clock.advance(0.6)
    rt.tick()
    rt.release()
    assert Seq.longs == [(0, 3)] and Seq.taps == [(1, 5)] * 3
    # the label column is no cell
    lx, ly, lw, lh = g["labels"][0]
    ptr.down(lx + lw / 2, ly + lh / 2)
    ptr.up()
    assert Seq.taps == [(1, 5)] * 3


def test_pulse_node_callback():
    class Act(zw.Widget):
        def build(self):
            return zw.Row(zw.Button("CLEAR", on_tap=zw.pulse("clr")))
    p = T.processor_from_ports("Act", [])
    p.controllers_dict["clr"] = T.Zctrl(trig("clr"))
    seen = recorder(p.controllers_dict["clr"])
    rt, host = T.instance(Act, p)
    b = next(n for n in rt.nodes if n.kind == "button")
    rt.press(b.id)
    rt.release()
    host.clock.advance(0.1)
    rt.tick()
    assert seen == [1.0, 0.0]


TK_DECL = """
import uniwidgets as zw
API = (0, 1)

class Grid(zw.Widget):
    def build(self):
        return zw.Steps([zw.StepRow("A", mask="m0", pos="p0"), zw.StepRow("B", mask="m1", pos="p1")], cols=8,
                        flash="fl", selected=lambda: (1, 2), offset=lambda: self.value("page") * 8,
                        intensity=["v%d" % i for i in range(8)], on_tap=lambda r, c: None)

zynthian_widget_grid = zw.export(Grid)
"""


def test_pulse_on_a_zynthian_trigger_controller():
    """zynthian's trigger zctrls (pprops:trigger, not toggled) send and fall back to the minimum"""
    class Trig(T.Zctrl):
        is_trigger = True
        sent = []

        def set_value(self, v, send=True):
            if float(v) == self.value:
                return
            self.sent.append(float(v))
            self.value = self.value_min
    p = T.processor_from_ports("Act", [])
    z = p.controllers_dict["clr"] = Trig(trig("clr"))
    rt, host = T.instance(Seq, p)
    for _ in range(2):
        rt.pulse("clr")
        for _ in range(3):
            host.clock.advance(PULSE_SEC + 0.01)
            rt.tick()
    assert z.sent == [1.0, 0.0, 1.0, 0.0]


def test_pulse_on_a_trigger_zynthian_fires_itself():
    """zynthian 2026-12 on (get_trigger_rest): each set_value off the rest value is one firing (the
    engine holds and resets the port), so a pulse is one write; a 0 written fired again (upstream's
    Tk UI: every eDrumSynth step button toggled twice, i.e. not at all, after its first use)"""
    class Trig(T.Zctrl):
        is_trigger = True
        fired = []

        def get_trigger_rest(self):
            return self.value_min

        def set_value(self, v, send=True):
            # (zynthian's one-label trigger: its value never goes below the fired one)
            v = max(float(v), self.value_max) if self.value != self.value_min else float(v)
            if v != self.get_trigger_rest():
                self.fired.append(v)
            self.value = self.get_trigger_rest()
    p = T.processor_from_ports("Act", [])
    z = p.controllers_dict["clr"] = Trig(trig("clr"))
    rt, host = T.instance(Seq, p)
    for _ in range(2):
        rt.pulse("clr")
        for _ in range(3):
            host.clock.advance(PULSE_SEC + 0.01)
            rt.tick()
    assert z.fired == [1.0, 1.0]
    rt.pulse("clr")
    rt.pulse("clr")         # (queued: fired one gap later)
    assert z.fired == [1.0] * 3
    for _ in range(4):
        host.clock.advance(PULSE_SEC + 0.01)
        rt.tick()
    assert z.fired == [1.0] * 4 and not rt._pulses


def test_tk_items_updated_not_recreated(tmp_path):
    path = tmp_path / "zynthian_widget_grid.py"
    path.write_text(TK_DECL)
    with T.tk_standin():
        p = seq_proc()
        h, backend = T.make_host(p, (590, 440))
        assert h.show_widget(p, str(path)), h.error
        w = h.current
        h.update()
        rt, view = w.rt, w.view
        n = next(x for x in rt.nodes if x.kind == "steps")
        it = view.items[n.id]
        accent = view.c("select")
        assert it["fills"][0] == accent and it["fills"][1] != accent       # row 0: on, off
        assert it["fills"][8] != accent                                     # row 1 (intensity): off
        assert it["hpos"] == [2, -1] and it["selpos"] == (1, 2) and it["lfill"][1][0]
        creates = view.creates
        p.engine.monitors["p0"] = 11
        p.engine.monitors["m0"] = 0
        rt._monitor_t = 0
        h.update()
        assert view.creates == creates and it["hpos"] == [3, -1]
        assert all(f != accent for f in it["fills"][:8])


# eDrumSynth's SEQ page on the fake plugin model

def seq_page():
    decl, mod, _ = load("edrumsynth-zyngui.lv2", "edrumsynth")
    p = ed_proc()
    rt, host = T.instance(decl, p)
    rt.w.tab = mod.SEQ
    model = FakeEDrumSynth(p)
    rt.tick()
    return rt, host, p, model, mod


def step(rt, host, model, n=1, dt=0.06, steps=0):
    """n ticks of the UI, the plugin running before each (it runs far more often than the UI ticks)"""
    for _ in range(n):
        model.run(steps)
        host.clock.advance(dt)
        rt.tick()


def test_seq_tap_toggles_from_the_plugin():
    rt, host, p, model, mod = seq_page()
    z = p.controllers_dict
    grid = next(n for n in rt.nodes if n.kind == "steps")
    assert [r.label for r in grid.rows] == ["BD", "T1", "T2", "SD", "CY", "CH", "OH"]
    rt.press(grid.id, 3 * 16 + 5)               # SD, step 6
    rt.release()
    assert z["seq_track"].value == 3 and z["seq_step"].value == 5 and z["seq_button6"].value == 1
    step(rt, host, model, 4)
    assert model.steps[3][5]["on"] and z["seq_button6"].value == 0
    st = rt.states[grid.id]
    assert st["mask"][3] == 1 << 5 and st["sel"] == [3, 5]
    rt.press(grid.id, 3 * 16 + 5)               # again: off
    rt.release()
    step(rt, host, model, 4)
    assert not model.steps[3][5]["on"] and rt.states[grid.id]["mask"][3] == 0
    # a long press selects only
    rt.press(grid.id, 0 * 16 + 9)
    host.clock.advance(0.6)
    rt.tick()
    rt.release()
    step(rt, host, model, 3)
    assert not model.steps[0][9]["on"] and model.sel == 9 and rt.states[grid.id]["sel"] == [0, 9]
    # page 2: the grid and the playhead follow
    model.steps[0][16 + 2]["on"] = True
    model.length[0] = 32
    z["seq_page"].set_value(1)
    z["seq_mode"].set_value(2)
    z["seq_play"].set_value(1)
    step(rt, host, model, 1)
    step(rt, host, model, 2, steps=1)
    st = rt.states[grid.id]
    assert st["mask"][0] == 1 << 2 and st["pos"] == [-1] * 7     # playing steps 0..1: page 1
    step(rt, host, model, 17, steps=1)
    assert model.pos[0] == 18 and rt.states[grid.id]["pos"][:2] == [2, -1]


def test_seq_fields_read_back_and_hold():
    rt, host, p, model, mod = seq_page()
    z = p.controllers_dict
    model.steps[0][4]["velocity"] = 90
    model.steps[0][4]["flam"] = 2
    z["seq_step"].set_value(4)                  # select BD step 5
    step(rt, host, model, 3)
    assert z["seq_step_velocity"].value == 90 and z["seq_step_flam"].value == 2
    assert model.steps[0][4]["velocity"] == 90  # (the read back's write is the same value)
    # the user's change isn't overwritten by the lagging read back
    z["seq_step_velocity"].set_value(70)
    rt.tick()
    model.mon["seq_out_step_velocity"] = 91.0   # (a stale read back while the edit is on its way)
    host.clock.advance(0.06)
    rt.tick()
    assert z["seq_step_velocity"].value == 70
    model.run()
    step(rt, host, model, 3)
    assert model.steps[0][4]["velocity"] == 70 and z["seq_step_velocity"].value == 70
    # a step with other fields selected: they follow at once
    model.steps[0][5]["velocity"] = 33
    rt.cuia("arrow_right")
    assert z["seq_step"].value == 5
    step(rt, host, model, 3)
    assert z["seq_step_velocity"].value == 33 and model.steps[0][4]["velocity"] == 70


def test_seq_arrows_and_actions():
    rt, host, p, model, mod = seq_page()
    z = p.controllers_dict
    rt.cuia("arrow_down")
    assert z["seq_track"].value == 1 and rt.w.voice == 0
    rt.cuia("arrow_up")
    rt.cuia("arrow_up")
    assert z["seq_track"].value == 6
    z["seq_step"].set_value(15)
    rt.cuia("arrow_right")
    assert z["seq_step"].value == 0 and z["seq_page"].value == 1
    rt.cuia("arrow_left")
    assert z["seq_step"].value == 15 and z["seq_page"].value == 0
    rt.w.seq_sub = 1
    rt.tick()
    model.steps[6][3]["on"] = True
    clear = next(n for n in rt.nodes if n.kind == "button" and n.props["label"] == "CLEAR")
    rt.press(clear.id)
    rt.release()
    step(rt, host, model, 3)
    assert not model.steps[6][3]["on"]
    rt.w.tab = 0
    rt.tick()
    rt.cuia("arrow_down")                       # off SEQ: the voices again
    assert rt.w.voice == 1


def test_seq_qt_and_tk_render():
    pytest.importorskip("PySide6")
    from uniwidgets.qt import render
    from uniwidgets.qt.model import DeclModel
    from uniwidgets.shim import adapter
    decl, mod, path = load("edrumsynth-zyngui.lv2", "edrumsynth")

    def demo(p):
        f = FakeEDrumSynth(p)
        z = p.controllers_dict
        for t, steps in enumerate([(0, 4, 8, 12), (6, 11), (14,), (4, 12), (0,), (0, 2, 4, 6, 8, 10, 12, 14), (2, 10)]):
            for s in steps:
                f.steps[t][s]["on"] = True
        for s in (0, 4, 8, 12):
            f.steps[0][s]["velocity"] = 127 - s * 8
        for k, v in (("seq_mode", 2), ("seq_play", 1), ("seq_tempo", 124), ("seq_step", 4), ("seq_mute_t2", 1)):
            z[k].set_value(v)
        f.run()
        f.run(5)
        return f

    render.app()
    for size in ((590, 440), (800, 480)):
        p = ed_proc()
        m = DeclModel(decl, adapter.ControlAdapter(T.Backend(p)))
        v = render.view(m, size)
        m.set_processor(p)
        m.rt.w.tab = mod.SEQ
        demo(p)
        m.refresh()
        m.rt._monitor_t = 0
        render.settle()
        m.refresh()
        render.settle()
        row = next(r for r in m.nodes.rows if r["kind"] == "steps")
        assert len(row["props"]["cells"]) == 7 * 16 and row["st"]["pos"][0] == 4
        img = render.grab(v, os.path.join(SHOTS, f"edrumsynth-seq-{size[0]}x{size[1]}-qt.png") if SHOTS else None)
        assert img.width() == size[0]
        # a canvas repaints on a monitor change (ZwCanvas' drawn connection)
        import time
        cv = next(n for n in m.rt.nodes if n.kind == "canvas")
        px = (int(cv.rect[0] + 10 * m.rt.scale), int(cv.rect[1] + cv.rect[3] / 2))
        colors = []
        for run in (1.0, 0.0):
            p.engine.monitors["seq_out_running"] = run
            for _ in range(4):
                m.refresh()
                time.sleep(0.06)
            render.settle()
            colors.append(render.grab(v, None).pixelColor(*px).name())
        assert colors[0] != colors[1]
        # a tap from QML's slot: the same as the core's
        grid = next(n for n in m.rt.nodes if n.kind == "steps")
        m.pressSub(grid.id, 2 * 16 + 1)
        m.release(grid.id)
        assert p.controllers_dict["seq_button2"].value == 1 and p.controllers_dict["seq_track"].value == 2
        v.close()
        with T.tk_standin():
            p2 = ed_proc()
            h, _ = T.make_host(p2, size)
            assert h.show_widget(p2, str(path)), h.error
            w = h.current
            w.rt.w.tab = mod.SEQ
            demo(p2)
            h.update()
            assert [n.rect for n in w.rt.nodes] == [n.rect for n in m.rt.nodes]
            T.paint_shim(h, os.path.join(SHOTS, f"edrumsynth-seq-{size[0]}x{size[1]}-tk.png") if SHOTS else None)
