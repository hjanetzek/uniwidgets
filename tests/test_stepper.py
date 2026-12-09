"""zw.Stepper headless: - / + step (clamp, wrap, enum values, a float's step), a held button
repeats, the knob of its group steps, learn mode doesn't change it, the pointer's parts, the Tk
items (created once), the Qt slots (PySide6, skipped without); the vertical stepper (+ / value / -
in a column, in the section's fader row); eDrumSynth's SEQ page: the track
length read back on another track, the grid's cells past the length."""

import pytest

import uniwidgets as zw
from uniwidgets import testing as T
from uniwidgets.core import layout as L
from uniwidgets.core.gestures import Pointer

from fake_edrumsynth import FakeEDrumSynth
from test_steps import seq_page, step


def enum(sym, labels):
    return {"symbol": sym, "name": sym, "out": False, "min": 0.0, "max": float(len(labels) - 1), "default": 0.0,
            "toggled": False, "integer": True, "points": [(float(i), lb) for i, lb in enumerate(labels)]}


def integer(sym, lo, hi, df):
    return {"symbol": sym, "name": sym, "out": False, "min": float(lo), "max": float(hi), "default": float(df),
            "toggled": False, "integer": True, "points": []}


class Steppers(zw.Widget):
    def build(self):
        return zw.Row(zw.Section("A", zw.Stepper("pat", label="PAT", fmt=lambda v, z: f"{int(v) + 1:02d}"),
                                 zw.Stepper("trk", label="TRK", wrap=True), zw.Stepper("amt", step=0.25),
                                 zw.Fader("lvl")),
                      zw.Section("B", zw.Stepper("len", label="LEN", repeat_ms=300, repeat_every=100)))


def make():
    p = T.processor_from_ports("S", [integer("pat", 0, 63, 0), enum("trk", ["BD", "SD", "HH"]),
                                     ("amt", 0, 1, 0.5), ("lvl", 0, 1, 0.5), integer("len", 1, 64, 16)])
    rt, host = T.instance(Steppers, p)
    rt.tick()
    nodes = {n.props.get("sym"): n for n in rt.nodes if n.kind == "stepper"}
    return rt, host, p.controllers_dict, nodes


def tap(rt, n, part):
    rt.press(n.id, part)
    rt.release()


def test_steps_clamp_wrap_enum_float():
    rt, host, z, n = make()
    assert rt.states[n["pat"].id]["text"] == "01" and not rt.states[n["pat"].id]["dec"]
    tap(rt, n["pat"], 0)                       # at the low end: clamps
    assert z["pat"].value == 0
    tap(rt, n["pat"], 1)
    tap(rt, n["pat"], 1)
    assert z["pat"].value == 2 and rt.states[n["pat"].id]["text"] == "03" and rt.states[n["pat"].id]["dec"]
    tap(rt, n["trk"], 0)                       # wraps through the enum's values
    assert z["trk"].value == 2
    tap(rt, n["trk"], 1)
    assert z["trk"].value == 0
    tap(rt, n["amt"], 1)
    tap(rt, n["amt"], 1)
    assert z["amt"].value == 1.0 and not rt.states[n["amt"].id]["inc"]
    tap(rt, n["amt"], 1)
    assert z["amt"].value == 1.0
    tap(rt, n["pat"], 2)                       # the value: selects only
    assert z["pat"].value == 2 and rt.group == n["pat"].group


def test_held_button_repeats_until_released():
    rt, host, z, n = make()
    rt.press(n["len"].id, 1)
    assert z["len"].value == 17 and rt.states[n["len"].id]["down"] == 1
    host.clock.advance(0.2)
    rt.tick()
    assert z["len"].value == 17               # (before repeat_ms)
    for _ in range(5):
        host.clock.advance(0.1)
        rt.tick()
    assert z["len"].value == 22               # (at 0.3, 0.4 ... 0.7 s)
    rt.release()
    assert rt.states[n["len"].id]["down"] == -1
    host.clock.advance(1.0)
    rt.tick()
    assert z["len"].value == 22               # (at 0.3, 0.4 ... 0.7 s)


def test_knob_steps_and_learn_mode():
    rt, host, z, n = make()
    rt.select_group(n["pat"].group)
    assert rt.groups[rt.group] == ["pat", "trk", "amt", "lvl"]
    rt.zynpot(0, 3)
    rt.zynpot(1, -1)
    rt.zynpot(2, -1)
    assert z["pat"].value == 3 and z["trk"].value == 2 and z["amt"].value == 0.25
    rt.zynpot(0, -10)
    assert z["pat"].value == 0
    rt.set_tool("learn")
    tap(rt, n["len"], 1)
    assert z["len"].value == 16 and rt.group == n["len"].group


def test_pointer_parts_and_tk_items():
    rt, host, z, n = make()
    ptr = Pointer(rt)
    g = L.stepper_geom(n["len"].rect, True)
    for part, want in (("inc", 17), ("inc", 18), ("dec", 17)):
        x, y, w, h = g[part]
        ptr.down(x + w / 2, y + h / 2)
        ptr.up()
        assert z["len"].value == want
    x, y, w, h = g["value"]
    ptr.down(x + w / 2, y + h / 2)
    ptr.up()
    assert z["len"].value == 17
    with T.tk_standin():
        from uniwidgets.tk import View
        from uniwidgets.tk import role_table
        import types
        import tkinter
        cv = tkinter.Canvas(None)
        view = View(cv, role_table(types.SimpleNamespace()), "Audiowide", lambda **kw: types.SimpleNamespace(
            measure=lambda t: 8 * len(t)))
        view.rebuild(rt)
        creates = view.creates
        tap(rt, n["len"], 1)
        view.update(rt, [n["len"].id])
        assert view.creates == creates
        assert cv.itemcget(view.items[n["len"].id]["value"], "text") == "18"


def test_qt_slots(tmp_path):
    pytest.importorskip("PySide6")
    from uniwidgets.qt import render
    from uniwidgets.qt.model import DeclModel
    from uniwidgets.shim import adapter
    render.app()
    p = T.processor_from_ports("S", [integer("pat", 0, 63, 0), enum("trk", ["BD", "SD", "HH"]),
                                     ("amt", 0, 1, 0.5), ("lvl", 0, 1, 0.5), integer("len", 1, 64, 16)])
    m = DeclModel(Steppers, adapter.ControlAdapter(T.Backend(p)))
    v = render.view(m, (590, 440))
    m.set_processor(p)
    render.settle()
    row = next(r for r in m.nodes.rows if r["kind"] == "stepper" and r["props"]["label"] == "LEN")
    assert set(row["props"]["geom"]) == {"label", "dec", "value", "inc", "fs"}
    m.pressSub(row["nid"], 1)
    m.release(row["nid"])
    assert p.controllers_dict["len"].value == 17 and m.nodes.rows[row["nid"]]["st"]["text"] == "17"
    render.grab(v, None)
    v.close()


class Vertical(zw.Widget):
    def build(self):
        return zw.Row(zw.Section("A", zw.Fader("lvl"), zw.Fader("amt"),
                                 zw.Stepper("len", label="LEN", orientation="vertical")))


def make_vertical():
    p = T.processor_from_ports("V", [("amt", 0, 1, 0.5), ("lvl", 0, 1, 0.5), integer("len", 1, 64, 16)])
    rt, host = T.instance(Vertical, p)
    rt.tick()
    return rt, host, p, next(n for n in rt.nodes if n.kind == "stepper")


def test_vertical_geometry():
    g = L.stepper_geom((10, 20, 80, 300), True, "vertical")
    inc, val, dec, lab = g["inc"], g["value"], g["dec"], g["label"]
    assert lab[1] + lab[3] <= inc[1] < inc[1] + inc[3] < val[1] < val[1] + val[3] < dec[1]
    assert dec[1] + dec[3] <= 20 + 300 and inc[0] == val[0] == dec[0] and inc[2] == val[2] == dec[2] <= 80
    assert abs(inc[0] + inc[2] / 2 - 50) < 1e-6 and inc[3] == dec[3]
    assert L.stepper_geom((10, 20, 80, 300), True) == L.stepper_geom((10, 20, 80, 300), True, "horizontal")
    for part, want in (("inc", 1), ("dec", 0), ("value", 2)):
        x, y, w, h = g[part]
        assert L.stepper_part((10, 20, 80, 300), True, x + w / 2, y + h / 2, "vertical") == want
    with pytest.raises(ValueError):
        zw.Stepper("len", orientation="diagonal")


def test_vertical_in_the_fader_row_and_steps():
    rt, host, p, n = make_vertical()
    faders = [f for f in rt.nodes if f.kind == "fader"]
    assert all(f.rect[1] == n.rect[1] and f.rect[3] == n.rect[3] for f in faders)
    assert n.rect[0] > max(f.rect[0] for f in faders)
    z = p.controllers_dict["len"]
    ptr = Pointer(rt)
    g = L.stepper_geom(n.rect, True, "vertical")
    for part, want in (("inc", 17), ("inc", 18), ("dec", 17), ("value", 17)):
        x, y, w, h = g[part]
        ptr.down(x + w / 2, y + h / 2)
        ptr.up()
        assert z.value == want
    assert rt.group == n.group


def test_vertical_qt_props():
    pytest.importorskip("PySide6")
    from uniwidgets.qt import render
    from uniwidgets.qt.model import DeclModel
    from uniwidgets.shim import adapter
    render.app()
    p = T.processor_from_ports("V", [("amt", 0, 1, 0.5), ("lvl", 0, 1, 0.5), integer("len", 1, 64, 16)])
    m = DeclModel(Vertical, adapter.ControlAdapter(T.Backend(p)))
    v = render.view(m, (590, 440))
    m.set_processor(p)
    render.settle()
    row = next(r for r in m.nodes.rows if r["kind"] == "stepper")
    assert row["props"]["vertical"] is True
    assert row["props"]["geom"]["inc"][1] < row["props"]["geom"]["dec"][1]
    m.pressSub(row["nid"], 1)
    m.release(row["nid"])
    assert p.controllers_dict["len"].value == 17
    render.grab(v, None)
    v.close()


@pytest.mark.parametrize("per_track", [True, False], ids=["0.3.2", "0.3.1"])
def test_seq_track_length_read_back_and_grid(per_track):
    rt, host, p, model, mod = seq_page()
    if not per_track:                           # 0.3.1: no seq_out_len_<track>
        for t in ("bd", "t1", "t2", "sd", "cy", "hhc", "hho"):
            model.mon.pop(f"seq_out_len_{t}", None)
        model.per_track_lengths = False
    assert model.per_track_lengths == per_track
    z = p.controllers_dict
    rt.w.seq_sub = 1
    rt.tick()
    steppers = {n.props["sym"]: n for n in rt.nodes if n.kind == "stepper"}
    assert {"seq_track", "seq_track_length", "seq_euclid_fill", "seq_euclid_rotation"} <= set(steppers)
    grid = next(n for n in rt.nodes if n.kind == "steps")
    for _ in range(4):                          # LENGTH - 4: BD 12 steps
        tap(rt, steppers["seq_track_length"], 0)
    step(rt, host, model, 3)
    assert model.length[0] == 12 and rt.states[grid.id]["len"] == [12] + [16] * 6
    tap(rt, steppers["seq_track"], 1)           # T1: its length (16) read back, the grid follows
    step(rt, host, model, 3)
    assert z["seq_track"].value == 1 and z["seq_track_length"].value == 16 and model.length[0] == 12
    # 0.3.2: every row its own length; 0.3.1: only the edited track's
    assert rt.states[grid.id]["len"] == ([12] if per_track else [16]) + [16] * 6
    tap(rt, steppers["seq_track_length"], 0)    # and an edit there is a change for the plugin
    step(rt, host, model, 3)
    assert model.length[1] == 15 and model.length[0] == 12
    assert rt.states[grid.id]["len"][:2] == ([12, 15] if per_track else [16, 15])
    tap(rt, steppers["seq_track"], 0)           # back to BD: 12 again
    step(rt, host, model, 3)
    assert z["seq_track_length"].value == 12 and rt.states[grid.id]["len"][0] == 12
    z["seq_page"].set_value(1)                  # page 2: BD's 12 steps are all on page 1
    step(rt, host, model, 2)
    assert rt.states[grid.id]["len"][0] == 0
    tap(rt, steppers["seq_track"], 0)           # (wraps: BD -> OH)
    assert z["seq_track"].value == 6
