"""Multitouch: one press per finger in the core (a finger on one node doesn't end another's press,
repeat or drag), and in Qt real touch sequences with two points (QTest's touch device): a held
fader keeps following its finger while another finger taps buttons, pads, Steps cells, a Stepper."""

import pytest

from zynwidgets import testing as T
from zynwidgets.core import layout as L

from fake_edrumsynth import FakeEDrumSynth
from test_declarations import ed_proc, load
from test_steps import Seq, recorder, seq_proc
from test_stepper import make as stepper_make


# The core (no Qt)

def voice_page():
    decl, mod, _ = load("edrumsynth-zyngui.lv2", "edrumsynth")
    p = ed_proc()
    rt, host = T.instance(decl, p)
    rt.tick()
    return rt, host, p, mod


def test_pad_while_a_fader_is_held():
    rt, host, p, mod = voice_page()
    fader = next(n for n in rt.nodes if n.kind == "fader")
    pads = [n for n in rt.nodes if n.kind == "pad"]
    sym = fader.props["sym"]
    rt.press(fader.id)
    rt.set_fraction(fader.id, 0.2)
    rt.press(pads[0].id)                        # finger 2 on a pad: note on
    rt.set_fraction(fader.id, 0.4)              # finger 1 still drags
    rt.release(fader.id)                        # finger 1 up first: the pad's note stays on
    assert pads[0].id in rt.notes
    v = p.controllers_dict[sym].value
    rt.release(pads[0].id)
    assert pads[0].id not in rt.notes and not rt.presses
    assert v == p.controllers_dict[sym].value and abs(fader_fraction(rt, fader) - 0.4) < 0.02


def fader_fraction(rt, n):
    return rt.states[n.id]["f"]


def test_group_stays_with_the_newest_touch():
    rt, host, p, mod = voice_page()
    faders = [n for n in rt.nodes if n.kind == "fader"]
    a = faders[0]
    b = next(n for n in faders if n.group != a.group)
    rt.press(a.id)
    rt.set_fraction(a.id, 0.3)
    assert rt.group == a.group
    rt.press(b.id)                              # another finger: its group
    rt.release(b.id)
    rt.set_fraction(a.id, 0.5)                  # the first finger's drag goes on, the group stays
    assert rt.group == b.group and abs(fader_fraction(rt, a) - 0.5) < 0.02
    rt.release(a.id)
    rt.set_fraction(a.id, 0.6)                  # (no press: a value selects its group, as before)
    assert rt.group == a.group


def test_stepper_repeat_goes_on_while_another_finger_taps():
    rt, host, z, n = stepper_make()
    lvl = next(m for m in rt.nodes if m.kind == "fader")
    rt.press(n["len"].id, 1)                    # hold + (17)
    host.clock.advance(0.35)
    rt.tick()                                   # 18
    rt.press(lvl.id)                            # another finger: a fader
    rt.set_fraction(lvl.id, 0.9)
    rt.release(lvl.id)
    rt.press(n["pat"].id, 1)                    # and another stepper's +
    rt.release(n["pat"].id, 1)
    assert z["pat"].value == 1 and rt.states[n["len"].id]["down"] == 1
    for _ in range(4):
        host.clock.advance(0.1)
        rt.tick()
    assert z["len"].value == 22 and z["pat"].value == 1
    rt.release(n["len"].id, 1)
    host.clock.advance(1.0)
    rt.tick()
    assert z["len"].value == 22 and not rt.presses


def test_two_steps_cells_each_toggle():
    p = seq_proc()
    rt, host = T.instance(Seq, p)
    rt.w.taps, rt.w.longs = [], []
    rt.tick()
    grid = rt.nodes[0]
    rt.press(grid.id, 0 * 8 + 3)
    rt.press(grid.id, 1 * 8 + 5)
    rt.release(grid.id, 0 * 8 + 3)              # (on_long: the taps fire on release)
    rt.release(grid.id, 1 * 8 + 5)
    assert sorted(rt.w.taps) == [(0, 3), (1, 5)] and rt.w.longs == []
    # one cell held long, another tapped meanwhile
    rt.press(grid.id, 2)
    host.clock.advance(0.3)
    rt.tick()
    rt.press(grid.id, 8 + 6)
    rt.release(grid.id, 8 + 6)
    host.clock.advance(0.3)
    rt.tick()
    rt.release(grid.id, 2)
    assert rt.w.longs == [(0, 2)] and rt.w.taps[-1] == (1, 6)


# Qt: touch sequences

@pytest.fixture(scope="module")
def app():
    pytest.importorskip("PySide6")
    from zynwidgets.qt import render
    return render.app()


def qt_page(tab=None, sub=None, size=(800, 480)):
    from zynwidgets.qt import render
    from zynwidgets.qt.model import DeclModel
    from zynwidgets.shim import adapter
    decl, mod, _ = load("edrumsynth-zyngui.lv2", "edrumsynth")
    p = ed_proc()
    m = DeclModel(decl, adapter.ControlAdapter(T.Backend(p)))
    v = render.view(m, size)
    m.set_processor(p)
    if tab is not None:
        m.rt.w.tab = tab(mod)
    if sub is not None:
        m.rt.w.seq_sub = sub
    m.refresh()
    render.settle()
    return m, v, p, mod


class Fingers:
    """A touch screen on the view: press / move / release points by id, one event per call with
    the other held points stationary (as a touch screen reports them)"""

    def __init__(self, v):
        from PySide6.QtTest import QTest
        self.v = v
        self.dev = QTest.createTouchDevice()
        self.seq = QTest.touchEvent(v, self.dev, False)
        self.held = set()

    def _do(self, op, i, x, y):
        from PySide6.QtCore import QPoint
        from zynwidgets.qt import render
        for j in self.held - {i}:
            self.seq.stationary(j)
        getattr(self.seq, op)(i, QPoint(int(x), int(y)), self.v)
        self.seq.commit()
        if op == "release":
            self.held.discard(i)
        else:
            self.held.add(i)
        render.settle(2)

    def down(self, i, x, y):
        self._do("press", i, x, y)

    def move(self, i, x, y):
        self._do("move", i, x, y)

    def up(self, i, x, y):
        self._do("release", i, x, y)


def centre(n, fy=0.5):
    x, y, w, h = n.rect
    return x + w / 2, y + h * fy


def wait(ms):
    import time
    from zynwidgets.qt import render
    t = time.monotonic() + ms / 1000
    while time.monotonic() < t:
        render.settle(1)


def test_qt_hold_a_fader_tap_a_pulse_button(app):
    m, v, p, mod = qt_page(tab=lambda mod: mod.SEQ, sub=2)
    z = p.controllers_dict
    rt = m.rt
    tempo = next(n for n in rt.nodes if n.kind == "fader" and n.props["sym"] == "seq_tempo")
    copy = next(n for n in rt.nodes if n.kind == "button" and n.props["label"] == "COPY")
    seen = recorder(z["seq_copy_pattern"])
    fx, _ = centre(tempo)
    tx, ty0 = tempo.rect[0], tempo.rect[1]
    f = Fingers(v)
    f.down(0, fx, ty0 + tempo.rect[3] * 0.4)
    wait(60)
    v1 = z["seq_tempo"].value
    bx, by = centre(copy)
    f.down(1, bx, by)                           # finger 2: tap COPY
    f.up(1, bx, by)
    assert seen and seen[0] == 1.0              # the pulse fired
    f.move(0, fx, ty0 + tempo.rect[3] * 0.7)    # finger 1 still drags the fader
    wait(60)
    f.move(0, fx, ty0 + tempo.rect[3] * 0.75)
    wait(60)
    assert z["seq_tempo"].value < v1
    f.up(0, fx, ty0 + tempo.rect[3] * 0.75)
    assert not rt.presses


def test_qt_hold_a_fader_tap_pads(app):
    m, v, p, mod = qt_page()
    rt = m.rt
    notes = []
    rt.host.send_note = lambda ch, note, vel: notes.append((note, vel))
    fader = next(n for n in rt.nodes if n.kind == "fader")
    pads = [n for n in rt.nodes if n.kind == "pad"][:2]
    sym = fader.props["sym"]
    x, y, w, h = fader.rect
    f = Fingers(v)
    f.down(0, x + w / 2, y + h * 0.3)
    wait(50)
    v1 = p.controllers_dict[sym].value
    for i, pad in enumerate(pads):
        px, py = centre(pad)
        f.down(1 + i, px, py)
        f.up(1 + i, px, py)
    assert [vel > 0 for _, vel in notes] == [True, False, True, False]
    f.move(0, x + w / 2, y + h * 0.6)
    wait(60)
    f.move(0, x + w / 2, y + h * 0.65)
    wait(60)
    assert p.controllers_dict[sym].value != v1
    f.up(0, x + w / 2, y + h * 0.65)
    assert not rt.presses


def test_qt_two_steps_cells_at_once(app):
    m, v, p, mod = qt_page(tab=lambda mod: mod.SEQ)
    rt = m.rt
    model = FakeEDrumSynth(p)
    grid = next(n for n in rt.nodes if n.kind == "steps")
    g = L.steps_geom(grid.rect, len(grid.rows), grid.props["cols"], grid.props["labels"], grid.props["beat"])
    a, b = g["cells"][0 * 16 + 2], g["cells"][3 * 16 + 9]
    pulses = []
    rt.w.pulse = lambda sym, *a_, **k: pulses.append(sym)
    f = Fingers(v)
    f.down(0, a[0] + a[2] / 2, a[1] + a[3] / 2)
    f.down(1, b[0] + b[2] / 2, b[1] + b[3] / 2)
    assert len(rt.presses) == 2
    f.up(1, b[0] + b[2] / 2, b[1] + b[3] / 2)
    f.up(0, a[0] + a[2] / 2, a[1] + a[3] / 2)
    assert sorted(pulses) == ["seq_button10", "seq_button3"] and not rt.presses
    model.run()


def test_qt_stepper_held_while_another_finger_taps(app):
    m, v, p, mod = qt_page(tab=lambda mod: mod.SEQ, sub=1)
    rt = m.rt
    z = p.controllers_dict
    st = next(n for n in rt.nodes if n.kind == "stepper" and n.props["sym"] == "seq_track_length")
    mute = next(n for n in rt.nodes if n.kind == "toggle")
    g = L.stepper_geom(st.rect, True)
    inc = g["inc"]
    z["seq_track_length"].set_value(2)
    rt.tick()
    f = Fingers(v)
    f.down(0, inc[0] + inc[2] / 2, inc[1] + inc[3] / 2)    # hold +
    mx, my = centre(mute)
    f.down(1, mx, my)                           # another finger taps a mute
    f.up(1, mx, my)
    assert z[mute.props["sym"]].value == 1
    for _ in range(12):
        wait(80)
        m.refresh()
    assert z["seq_track_length"].value > 4      # repeating
    f.up(0, inc[0] + inc[2] / 2, inc[1] + inc[3] / 2)
    v1 = z["seq_track_length"].value
    wait(300)
    m.refresh()
    assert z["seq_track_length"].value == v1 and not rt.presses


def test_qt_rebuild_keeps_a_held_drag(app):
    """A rebuild that keeps the layout updates the delegates in place: the drag goes on"""
    m, v, p, mod = qt_page()
    rt = m.rt
    fader = next(n for n in rt.nodes if n.kind == "fader")
    sym = fader.props["sym"]
    x, y, w, h = fader.rect
    f = Fingers(v)
    f.down(0, x + w / 2, y + h * 0.3)
    wait(50)
    resets = []
    m.nodes.modelReset.connect(lambda: resets.append(1))
    rt.rebuild()
    render_settle()
    assert not resets
    v1 = p.controllers_dict[sym].value
    f.move(0, x + w / 2, y + h * 0.7)
    wait(60)
    f.move(0, x + w / 2, y + h * 0.72)
    wait(60)
    assert p.controllers_dict[sym].value != v1
    f.up(0, x + w / 2, y + h * 0.72)


def render_settle():
    from zynwidgets.qt import render
    render.settle()

