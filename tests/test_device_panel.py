"""The device panel nodes (API 0.6): zw.Free / zw.Place, zw.Momentary (per-finger holds, minimum
hold, latches and their guard), zw.Encoder (wrapping relative ports), zw.Led, zw.Image (polled
frames, integer scaling), Widget.plugin_pid(); then both backends: the Tk backend on the shim's
stand-in and the Qt backend offscreen (the image's pixels sharp at 2x, multitouch keys)."""

import os
import textwrap
import types

import pytest

import uniwidgets as zw
from uniwidgets import testing as T
from uniwidgets.core import layout as L

SHOTS = os.environ.get("UW_SHOTS")

FRAME_W, FRAME_H = 8, 6


def frame(seq):
    """An 8 x 6 RGB test frame: a checker of red and blue, a green pixel at (seq % 8, 0)"""
    px = bytearray()
    for y in range(FRAME_H):
        for x in range(FRAME_W):
            if y == 0 and x == seq % FRAME_W:
                px += b"\x00\xff\x00"
            else:
                px += b"\xff\x00\x00" if (x + y) % 2 else b"\x00\x00\xff"
    return bytes(px)


class Panel(zw.Widget):
    title = "PANEL"
    nav = zw.Nav(updown=None, leftright="group")
    margin = 0

    def __init__(self):
        self.seq = 0
        self.frame_on = True
        self.leds = {"k0": 0, "k1": 255}
        self.turns = None
        self.refuse = set()

    def can_latch(self, sym):
        return sym not in self.refuse

    def source(self):
        return (frame(self.seq), FRAME_W, FRAME_H, self.seq) if self.frame_on else None

    def build(self):
        return zw.Free(400, 200,
                       zw.Place(zw.Image(self.source, fps=60, label="NO SCREEN"), 0, 0, 160, 120),
                       zw.Place(zw.Momentary("k0", label="C", value=lambda: 90, led=lambda: self.leds["k0"],
                                             shape="pill"), 170, 0, 40, 100),
                       zw.Place(zw.Momentary("k1", label="D", led=lambda: self.leds["k1"], shape="pill",
                                             latch_max_ms=2500), 220, 0, 40, 100),
                       zw.Place(zw.Momentary("b0", label=lambda: "SAVE", sub="SAVE", color="record", long_latch=True),
                                270, 0, 60, 50),
                       zw.Place(zw.Led(lambda: self.leds["k1"], color="play"), 340, 0, 20, 20),
                       zw.Place(zw.Encoder("e0", label="K1", caption=lambda: "Cutoff", group="A",
                                           turns=self.turns), 170, 110, 80, 80),
                       zw.Place(zw.Encoder("e1", label="SEL", group="B"), 260, 110, 80, 80),
                       zw.Place(zw.Knob("lvl", label="MASTER", group="B"), 340, 110, 60, 80))


PORTS = [("k0", 0, 127, 0), ("k1", 0, 127, 0), ("b0", 0, 1, 0), ("e0", 0, 127, 64), ("e1", 0, 127, 64),
         ("lvl", 0, 1, 0.7)]


def make(size=(800, 400)):
    p = T.processor_from_ports("Panel", PORTS)
    for s in ("k0", "k1", "e0", "e1"):
        p.controllers_dict[s].is_integer = True
    rt, host = T.instance(Panel, p, size=size)
    rt.tick()
    return rt, host, p


def node(rt, sym):
    return next(n for n in rt.nodes if n.props.get("sym") == sym)


def val(p, sym):
    return p.controllers_dict[sym].value


# Layout and groups

def test_free_places_scaled_and_centred():
    rt, host, p = make((800, 400))          # 2x the reference 400 x 200: no letterbox
    k0 = node(rt, "k0")
    assert k0.rect == pytest.approx((340, 0, 80, 200))
    rt.resize(800, 600)                     # letterboxed vertically: 100 px above
    assert node(rt, "k0").rect == pytest.approx((340, 100, 80, 200))


def test_free_is_a_scope_of_encoder_groups():
    rt, host, p = make()
    assert rt.groups == [["e0"], ["e1", "lvl"]]
    rt.zynpot(0, 1)                         # group A: e0 one detent
    assert val(p, "e0") == 65


# Momentary

def test_momentary_holds_with_velocity_and_min_hold():
    rt, host, p = make()
    k0 = node(rt, "k0")
    rt.press(k0.id)
    assert val(p, "k0") == 90 and rt.states[k0.id]["down"]
    host.clock.advance(0.01)
    rt.release(k0.id)                       # 10 ms: held on to 30 ms
    assert val(p, "k0") == 90
    host.clock.advance(0.025)
    rt.tick()
    assert val(p, "k0") == 0 and not rt.states[k0.id]["down"]


def test_two_fingers_two_keys():
    rt, host, p = make()
    k0, k1 = node(rt, "k0"), node(rt, "k1")
    rt.press(k0.id)
    rt.press(k1.id)
    assert val(p, "k0") == 90 and val(p, "k1") == 1
    host.clock.advance(0.1)
    rt.release(k0.id)                       # one finger up: the other key stays held
    assert val(p, "k0") == 0 and val(p, "k1") == 1
    rt.release(k1.id)
    assert val(p, "k1") == 0


def test_long_press_latches_and_a_tap_lets_go():
    rt, host, p = make()
    b0 = node(rt, "b0")
    rt.press(b0.id)
    host.clock.advance(0.5)
    rt.tick()                               # 450 ms: latched
    rt.release(b0.id)
    assert val(p, "b0") == 1 and rt.states[b0.id]["latched"]
    assert rt.w.latched() == ["b0"]
    rt.press(b0.id)                         # a tap lets go
    rt.release(b0.id)
    assert val(p, "b0") == 0 and not rt.states[b0.id]["latched"]


def test_a_long_hold_is_a_plain_hold():
    rt, host, p = make()
    k0 = node(rt, "k0")                     # (no long_latch)
    rt.press(k0.id)
    host.clock.advance(3.0)
    rt.tick()
    assert val(p, "k0") == 90 and rt.w.latched() == []
    rt.release(k0.id)
    assert val(p, "k0") == 0


def test_armed_latch_and_back():
    rt, host, p = make()
    k0 = node(rt, "k0")
    assert rt.w.latch_arm() is True
    rt.press(k0.id)
    rt.release(k0.id)
    assert val(p, "k0") == 90 and rt.w.latched() == ["k0"] and not rt.w.latch_armed
    assert rt.cuia("back") is True          # BACK lets go of the latches
    host.clock.advance(0.05)
    rt.tick()
    assert val(p, "k0") == 0 and rt.w.latched() == []
    assert rt.cuia("back") is False         # (nothing latched: BACK is zynthian's)


def test_can_latch_refuses():
    rt, host, p = make()
    rt.w.refuse.add("b0")
    b0 = node(rt, "b0")
    rt.press(b0.id)
    host.clock.advance(0.6)
    rt.tick()
    rt.release(b0.id)                       # refused: a plain momentary
    assert val(p, "b0") == 0 and rt.w.latched() == []


def test_latch_max_lets_go():
    rt, host, p = make()
    k1 = node(rt, "k1")
    rt.w.latch_arm(True)
    rt.press(k1.id)
    rt.release(k1.id)
    host.clock.advance(2.0)
    rt.tick()
    assert val(p, "k1") == 1
    host.clock.advance(0.6)
    rt.tick()                               # 2.6 s > latch_max_ms 2500
    assert val(p, "k1") == 0 and rt.w.latched() == []


def test_hide_lets_go_of_everything():
    rt, host, p = make()
    k0, k1 = node(rt, "k0"), node(rt, "k1")
    rt.w.latch_arm(True)
    rt.press(k1.id)
    rt.release(k1.id)
    rt.press(k0.id)                         # a finger still down
    rt.hide()
    assert val(p, "k0") == 0 and val(p, "k1") == 0 and not rt.presses


def test_on_set_guards_a_momentary():
    class Guarded(Panel):
        @zw.on_set("b0")
        def guard(self, sym, value):
            self.seen = value
            return value == 0 or self.value("k1") == 0      # SAVE only while k1 is up

    p = T.processor_from_ports("Panel", PORTS)
    rt, host = T.instance(Guarded, p, size=(800, 400))
    p.controllers_dict["k1"].value = 1
    b0 = node(rt, "b0")
    rt.press(b0.id)
    assert rt.w.seen == 1 and val(p, "b0") == 0


def test_led_and_momentary_light_states():
    rt, host, p = make()
    k0, k1 = node(rt, "k0"), node(rt, "k1")
    led = next(n for n in rt.nodes if n.kind == "led")
    assert rt.states[k1.id]["a"] == 1.0 and rt.states[k1.id]["glow"] and rt.states[led.id]["glow"]
    assert rt.states[k0.id]["a"] == 0.0
    rt.w.leds["k0"] = 40
    rt.tick()
    assert rt.states[k0.id]["a"] == pytest.approx(0.38) and not rt.states[k0.id]["glow"]
    assert rt.states[node(rt, "b0").id]["text"] == "SAVE"
    assert zw.led_alpha(12) == pytest.approx(0.2) and zw.led_alpha(96) == pytest.approx(0.62)


# Encoder

def test_encoder_wraps_and_counts():
    rt, host, p = make()
    e1 = node(rt, "e1")
    p.controllers_dict["e1"].value = 126
    rt.turn(e1.id, 3)                       # 126 -> 1 (127, 0, 1)
    assert val(p, "e1") == 1 and rt.states[e1.id]["angle"] == 45.0
    rt.turn(e1.id, -2)
    assert val(p, "e1") == 127
    assert rt.group == e1.group             # turning selects its group


def test_encoder_pointer_from_a_turns_source():
    class P2(Panel):
        def __init__(self):
            super().__init__()
            self.turns = lambda: 6

    p = T.processor_from_ports("Panel", PORTS)
    rt, host = T.instance(P2, p, size=(800, 400))
    e0 = node(rt, "e0")
    assert rt.states[e0.id]["angle"] == 90.0 and rt.states[e0.id]["caption"] == "Cutoff"


# Image

def test_image_polls_new_frames_only():
    rt, host, p = make()
    img = next(n for n in rt.nodes if n.kind == "image")
    assert rt.images[img.id][3] == 0 and rt.states[img.id]["has"]
    seen = []
    host.imaged = lambda r, ids: seen.append(list(ids))
    host.clock.advance(0.05)
    rt.poll()
    assert seen == []                       # same seq: nothing
    rt.w.seq = 1
    host.clock.advance(0.05)
    rt.poll()
    assert seen == [[img.id]] and rt.images[img.id][3] == 1


def test_image_geometry():
    assert L.image_geom((0, 0, 480, 480), 240, 240) == (0, 0, 480, 480, False)       # 2x: nearest
    x, y, w, h, sm = L.image_geom((0, 0, 500, 500), 240, 240)                         # 2.08: within 8 %: 2x
    assert (w, sm) == (480, False) and x == 10
    x, y, w, h, sm = L.image_geom((0, 0, 426, 426), 240, 240)                         # 1.78: smooth
    assert w == pytest.approx(426) and sm is True
    assert L.image_geom((0, 0, 426, 426), 240, 240, smooth=False)[4] is False
    assert L.image_geom((0, 0, 200, 100), 240, 240)[2] == pytest.approx(100)           # aspect kept


def test_plugin_pid():
    rt, host, p = make()
    assert rt.w.plugin_pid() is None
    p.engine.proc = types.SimpleNamespace(pid=4242)                                   # zynthian
    assert rt.w.plugin_pid() == 4242
    p.pid = lambda: 77                                                                # uniwidgets.standalone
    assert rt.w.plugin_pid() == 77


def test_standalone_model_pid():
    from uniwidgets.standalone.params import BaseParamModel, ParamProcessor
    from uniwidgets.standalone.lv2 import Lv2Model
    m = BaseParamModel("urn:x", ports=[])
    assert m.pid() is None and ParamProcessor(m).pid() is None
    lm = Lv2Model("urn:x")
    lm.proc = types.SimpleNamespace(pid=99, poll=lambda: None)
    assert ParamProcessor(lm).pid() == 99


# The Tk backend on the shim's stand-in

DECL = textwrap.dedent('''
    import uniwidgets as zw
    API = (0, 6)
    import sys
    sys.path.insert(0, %r)
    from test_device_panel import Panel
    zynthian_widget_panel = zw.export(Panel)
''') % os.path.dirname(os.path.abspath(__file__))


def test_tk_backend(tmp_path):
    path = tmp_path / "zynthian_widget_panel.py"
    path.write_text(DECL)
    with T.tk_standin():
        p = T.processor_from_ports("Panel", PORTS)
        h, backend = T.make_host(p, (800, 400))
        assert h.show_widget(p, str(path)), h.error
        w = h.current
        h.update()
        view = w.view
        rt = w.rt
        img = next(n for n in rt.nodes if n.kind == "image")
        assert img.id in view.photos
        src, shown, k = view.photos[img.id]
        assert src.width() == FRAME_W and src._pixels[4:8] == bytearray(b"\xff\x00\x00\xff")   # (1, 0): red
        k0 = node(rt, "k0")
        x, y, ww, hh = k0.rect
        h.press(x + ww / 2, y + hh / 2)
        assert val(p, "k0") == 90
        h.release(x + ww / 2, y + hh / 2)
        e1 = node(rt, "e1")
        x, y, ww, hh = e1.rect
        h.press(x + ww / 2, y + hh / 2)
        h.motion(x + ww / 2, y + hh / 2 - 8 * rt.scale * 2 - 1)     # 2 detents of 8 reference px
        h.release(x + ww / 2, y + hh / 2 - 8 * rt.scale * 2 - 1)
        assert val(p, "e1") == 66
        img = T.paint_shim(h, os.path.join(SHOTS, "device-panel-tk.png") if SHOTS else None)
        assert img.width() == 800


# The Qt backend offscreen

def wait(cond, sec=2.0):
    import time
    from uniwidgets.qt import render
    t0 = time.monotonic()
    while not cond() and time.monotonic() - t0 < sec:
        time.sleep(0.01)
        render.settle(1)
    assert cond()
    render.settle(3)


def test_qt_backend(tmp_path):
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QColor
    from uniwidgets.qt import render
    from uniwidgets.qt.model import DeclModel
    from uniwidgets.shim import adapter
    app = render.app()  # noqa: F841
    p = T.processor_from_ports("Panel", PORTS)
    for s in ("k0", "k1", "e0", "e1"):
        p.controllers_dict[s].is_integer = True
    m = DeclModel(Panel, adapter.ControlAdapter(T.Backend(p)))
    v = render.view(m, size=(800, 400))
    m.set_processor(p)
    wait(lambda: m.rt.images)               # (the model's poll timer at the image's fps, no tick needed)
    g = render.grab(v, os.path.join(SHOTS, "device-panel-qt.png") if SHOTS else None)
    img = next(n for n in m.rt.nodes if n.kind == "image")
    x, y, w, h, smooth = L.image_geom(img.rect, FRAME_W, FRAME_H)
    k = w / FRAME_W
    assert not smooth and k == int(k)        # 320 x 240 into 8 x 6: 40x, nearest
    # the pixel (1, 1) is blue, (2, 1) red: sampled in the middle of each scaled pixel, and sharp at the edge
    def at(px, py):
        return QColor(g.pixel(QPoint(int(x + (px + 0.5) * k), int(y + (py + 0.5) * k))))
    assert at(1, 1).blue() > 200 and at(1, 1).red() < 50
    assert at(2, 1).red() > 200 and at(2, 1).blue() < 50
    edge = QColor(g.pixel(QPoint(int(x + 2 * k - 1), int(y + 1.5 * k))))
    assert edge.blue() > 200                 # the last column of a blue pixel is still blue: no smoothing
    # a new frame arrives through the poll timer without a tick
    m.rt.w.seq = 3
    wait(lambda: m.rt.images[img.id][3] == 3)
    g2 = render.grab(v)
    gx = QColor(g2.pixel(QPoint(int(x + 3.5 * k), int(y + 0.5 * k))))
    assert gx.green() > 200
    # the slots: two keys at once, an encoder turned by the drag's detents
    k0, k1, e1 = node(m.rt, "k0"), node(m.rt, "k1"), node(m.rt, "e1")
    m.press(k0.id)
    m.press(k1.id)
    assert val(p, "k0") == 90 and val(p, "k1") == 1
    m.release(k0.id)
    m.release(k1.id)
    m.turn(e1.id, 2)
    assert val(p, "e1") == 66
    m.hide()


def test_uw_check_free_rules():
    from uniwidgets.check import free_problems

    class Bad(zw.Widget):
        def build(self):
            return zw.Free(100, 100,
                           zw.Place(zw.Momentary("k0"), 0, 0, 60, 60),
                           zw.Place(zw.Momentary("k1"), 50, 50, 40, 40),       # overlaps k0
                           zw.Place(zw.Momentary("b0"), 0, 94, 5, 5))          # tiny

    p = T.processor_from_ports("Panel", PORTS)
    rt, host = T.instance(Bad, p, size=(590, 440))
    probs = free_problems(rt)
    assert any(err and "overlap" in m for m, err in probs)
    assert any(not err and "hard to touch" in m for m, err in probs)
    rt2, _, _ = make((800, 480))
    assert [m for m, err in free_problems(rt2) if err] == []


def test_manifest_forms(tmp_path):
    """A plugin bundle's own manifest (ui:ui in the plugin's block) as well as an extension bundle's"""
    from uniwidgets.core.bundle import parse_manifest
    from uniwidgets.standalone.declarations import find_declaration
    own = textwrap.dedent('''
        @prefix lv2: <http://lv2plug.in/ns/lv2core#> .
        @prefix ui: <http://lv2plug.in/ns/extensions/ui#> .
        @prefix zyngui: <http://zynthian.org/ns/lv2/zyngui#> .
        # a comment
        <urn:fm1player:lv2>
            a lv2:Plugin ;
            lv2:binary <fm1player.so> ;
            ui:ui <http://zynthian.org/zyngui/fm1player> .

        <http://zynthian.org/zyngui/fm1player>
            a zyngui:widget ;
            ui:binary <zynthian_widget_fm1player.py> ;
            zyngui:help <zynthian_widget_fm1player.html> .
        ''')
    m = parse_manifest(own)
    assert m["plugins"] == {"urn:fm1player:lv2": ["http://zynthian.org/zyngui/fm1player"]}
    assert m["widgets"]["http://zynthian.org/zyngui/fm1player"]["binary"] == "zynthian_widget_fm1player.py"
    b = tmp_path / "fm1player.lv2"
    b.mkdir()
    (b / "manifest.ttl").write_text(own)
    (b / "zynthian_widget_fm1player.py").write_text("import uniwidgets as zw\n")
    assert find_declaration("urn:fm1player:lv2", [tmp_path]) == str(b / "zynthian_widget_fm1player.py")
    ext = parse_manifest('<urn:x> ui:ui <urn:x#zw> .\n<urn:x#zw>\n\ta zyngui:widget ;\n\tui:binary <w.py> .\n')
    assert ext["plugins"] == {"urn:x": ["urn:x#zw"]} and ext["widgets"]["urn:x#zw"]["binary"] == "w.py"
