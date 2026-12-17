"""API 0.8: the declaration's tick hook, data-driven redraws (invalidate, Canvas(gen=)), virtual
controllers (zw.Virtual), coordinate touches (on_touch) and zw.DisplayList (the ED decoder, the
draw layer's additions); the core headless, then the Tk backend on the shim's stand-in, the Qt
backend offscreen and uniwidgets.standalone. The ED fixtures (tests/data/ed) are frames recorded
by libanton from electra-one's tests/fixtures (gallery, widgets, text, stepgrid)."""

import os
import struct
import textwrap
from pathlib import Path

import pytest

import uniwidgets as zw
from uniwidgets import testing as T
from uniwidgets.core import displaylist as D
from uniwidgets.core.draw import CanvasDiff, Graphics, clip_polygon, clip_segment, scale_rgb
from uniwidgets.core.gestures import Pointer

SHOTS = os.environ.get("UW_SHOTS")
ED = Path(__file__).resolve().parent / "data" / "ed"
FIXTURES = sorted(ED.glob("*.ed"))


def ed(name):
    return (ED / f"{name}.ed").read_bytes()


def build_list(width, height, ops):
    """A display list by hand: ops [(opcode, payload)]"""
    data = b"ED" + bytes([1, 16]) + struct.pack("<HHIHH", width, height, len(ops), 0, 0)
    for opcode, payload in ops:
        data += struct.pack("<HHI", opcode, 0, len(payload)) + payload
    return data


def colour(argb, idx=255):
    return struct.pack("<IB3x", argb, idx)


# The tick hook

class Ticker(zw.Widget):
    title = "TICK"

    def __init__(self):
        self.seen = []
        self.gen = 0
        self.draws = 0

    def tick(self, now):
        self.seen.append(now)

    def draw(self, g, node):
        self.draws += 1
        g.rect(0, 0, 10, 10, role="accent")

    def build(self):
        return zw.Column(zw.Canvas(self.draw, fps=20, gen=lambda: self.gen, key="cv"),
                         zw.Canvas(self.draw, fps=20, key="plain"))


def make(cls, ports=(("a", 0, 1, 0.5),), size=(590, 440)):
    p = T.processor_from_ports(cls.__name__, list(ports))
    rt, host = T.instance(cls, p, size=size)
    rt.tick()
    return rt, host, p


def test_tick_hook_every_tick_and_throttled():
    rt, host, p = make(Ticker)
    n = len(rt.w.seen)
    for _ in range(5):
        host.clock.advance(0.03)
        rt.tick()
    assert len(rt.w.seen) == n + 5 and rt.w.seen[-1] == host.clock.t
    type(rt.w).tick_hz = 10
    try:
        k = len(rt.w.seen)
        for _ in range(10):                 # 0.3 s at 10 Hz: 3 calls (the first at once)
            host.clock.advance(0.03)
            rt.tick()
        assert len(rt.w.seen) - k in (3, 4)
    finally:
        type(rt.w).tick_hz = None


def test_no_tick_hook_is_fine():
    class Plain(zw.Widget):
        def build(self):
            return zw.Fader("a")
    rt, host, p = make(Plain)
    assert rt._tick_fn is None
    rt.tick()


def test_canvas_gen_redraws_on_change_only():
    rt, host, p = make(Ticker)
    cv = next(n for n in rt.nodes if n.key == "cv")
    host.draws.clear()
    for _ in range(5):
        host.clock.advance(0.1)
        rt.tick()
    assert host.draws == []                 # nothing moved: no redraws per tick
    rt.w.gen = 1
    host.clock.advance(0.1)
    rt.tick()
    assert host.draws == [[cv.id]]


def test_invalidate_by_key_node_and_all_within_fps():
    rt, host, p = make(Ticker)
    cv = next(n for n in rt.nodes if n.key == "cv")
    plain = next(n for n in rt.nodes if n.key == "plain")
    host.clock.advance(0.1)
    rt.tick()
    host.draws.clear()
    rt.w.invalidate("plain")
    rt.tick()                               # (within 1/fps of the last draw: later)
    assert host.draws == [[plain.id]] or host.draws == []
    host.clock.advance(0.06)
    rt.tick()
    assert [plain.id] in host.draws and all(cv.id not in d for d in host.draws)
    host.draws.clear()
    host.clock.advance(0.06)
    rt.w.invalidate(cv)
    rt.tick()
    assert host.draws == [[cv.id]]
    host.draws.clear()
    host.clock.advance(0.06)
    rt.w.invalidate()
    rt.tick()
    assert sorted(host.draws[0]) == sorted([cv.id, plain.id])


def test_a_throttled_value_redraw_is_not_lost():
    class Dep(zw.Widget):
        def draw(self, g, node):
            g.text(0, 0, f"{self.value('a'):.2f}")

        def build(self):
            return zw.Canvas(self.draw, fps=10)
    rt, host, p = make(Dep)
    cv = rt.nodes[0]
    host.clock.advance(1)
    rt.tick()
    p.controllers_dict["a"].set_value(0.1)
    host.clock.advance(0.01)
    rt.tick()                               # drawn now (a second since the last)
    host.draws.clear()
    p.controllers_dict["a"].set_value(0.2)
    host.clock.advance(0.01)
    rt.tick()                               # too soon for 10 fps
    assert host.draws == []
    host.clock.advance(0.1)
    rt.tick()                               # later: drawn (before 0.8 it was dropped)
    assert host.draws == [[cv.id]] and dict(rt.drawings[cv.id][0][2])["text"] == "0.20"


# Virtual controllers

class Synth(zw.Widget):
    title = "VIRTUAL"

    def __init__(self):
        self.sent = []
        self.hooked = []
        self.cut = zw.Virtual("cut", value=64, lo=0, hi=127, integer=True, label="Cutoff", short="CUT",
                              on_set=lambda v: self.sent.append(("cut", v)))
        self.mode = zw.Virtual("mode", labels=["SAW", "SQR", "TRI"], label="Mode",
                               on_set=lambda v: self.sent.append(("mode", v)))
        self.gain = zw.Virtual("gain", value=0.5, label="Gain", text=lambda v: f"{v * 100:.0f} %",
                               on_set=lambda v: self.sent.append(("gain", v)))
        self.page = 0

    def tick(self, now):
        if self.page == 0 and self.virtuals.keys() != {"cut", "mode", "gain"}:
            self.set_virtuals([self.cut, self.mode, self.gain])

    @zw.on_set("gain")
    def gain_set(self, sym, value):
        self.hooked.append(value)
        return True

    def build(self):
        syms = list(self.virtuals) or ["a"]
        return zw.Section("PAGE", *(zw.auto(s) for s in syms))


def test_virtual_attributes_follow_zynthian_controller():
    v = zw.Virtual("x", value=3, lo=0, hi=10, integer=True, label="Level")
    assert (v.symbol, v.name, v.short_name, v.value, v.value_min, v.value_max) == ("x", "Level", "Level", 3, 0, 10)
    assert v.nudge_factor == 1 and v.get_value2label() == "3" and v.ticks is None
    v.nudge(2)
    assert v.value == 5
    v.set_value(99)
    assert v.value == 10
    e = zw.Virtual("e", labels=["A", "B", "C"])
    assert e.ticks == [0, 1, 2] and e.value_max == 2 and not e.is_toggle and e.get_value2label() == "A"
    e.nudge(1)
    assert e.get_value2label() == "B"
    t = zw.Virtual("t", labels=["off", "on"])
    assert t.is_toggle and t.value_max == 1
    f = zw.Virtual("f", lo=0, hi=1, text=lambda v: "half" if v == 0.5 else None, value=0.5)
    assert f.get_value2label() == "half" and f.nudge_factor == 0.01
    g = zw.Virtual("g", get=lambda: 0.25)
    assert g.value == 0.25


def test_virtual_binds_components_and_calls_on_set():
    rt, host, p = make(Synth)
    assert set(rt.virtuals) == {"cut", "mode", "gain"}
    kinds = {n.props.get("sym"): n.kind for n in rt.nodes if n.props.get("sym")}
    assert kinds == {"cut": "fader", "mode": "selector", "gain": "fader"}
    cut = next(n for n in rt.nodes if n.props.get("sym") == "cut")
    assert rt.label(cut) == "CUT" and rt.states[cut.id]["text"] == "64"
    rt.press(cut.id)
    rt.set_fraction(cut.id, 1.0)
    rt.release(cut.id)
    assert rt.w.sent[-1] == ("cut", 127) and rt.w.cut.value == 127
    # the knobs: the group's controllers are the virtuals
    assert host.control.knobs[:3] == [rt.w.cut, rt.w.mode, rt.w.gain]
    rt.zynpot(1, 1)                         # the selector steps
    assert rt.w.sent[-1] == ("mode", 1) and rt.w.mode.get_value2label() == "SQR"
    rt.zynpot(2, 3)                         # a continuous one nudges (zynthian's factor)
    assert rt.w.sent[-1][0] == "gain" and rt.w.gain.value == pytest.approx(0.53)
    gain = next(n for n in rt.nodes if n.props.get("sym") == "gain")
    assert rt.states[gain.id]["text"] == "53 %"
    rt.press(gain.id)
    rt.set_fraction(gain.id, 0.75)
    rt.release(gain.id)
    assert rt.w.hooked == [0.75] and rt.w.sent[-1] == ("gain", 0.75)   # (@zw.on_set sees virtual keys too)


def test_virtual_values_from_the_source_refresh_without_on_set():
    rt, host, p = make(Synth)
    cut = next(n for n in rt.nodes if n.props.get("sym") == "cut")
    rebuilds, sent = host.rebuilds, len(rt.w.sent)
    host.changes.clear()
    rt.w.cut.update(value=10)
    rt.tick()
    assert rt.states[cut.id]["f"] == pytest.approx(10 / 127) and [cut.id] in host.changes
    assert host.rebuilds == rebuilds and len(rt.w.sent) == sent


def test_virtual_relabel_and_page_change_rebuild_and_rebind():
    rt, host, p = make(Synth)
    rebuilds = host.rebuilds
    rt.w.cut.update(label="Freq", short="FRQ", hi=255)
    rt.tick()
    cut = next(n for n in rt.nodes if n.props.get("sym") == "cut")
    assert host.rebuilds == rebuilds + 1 and rt.label(cut) == "FRQ" and rt.w.cut.value_max == 255
    assert host.control.knobs[0] is rt.w.cut
    # another page: other controls
    rt.w.page = 1
    other = zw.Virtual("res", value=0.2, label="Reso")
    rt.w.set_virtuals({"res": other})
    rt.tick()
    assert [n.props.get("sym") for n in rt.nodes if n.props.get("sym")] == ["res"]
    assert host.control.knobs[0] is other and host.control.knobs[1] is None
    # the same set again: nothing
    n = host.rebuilds
    rt.w.set_virtuals([other])
    rt.tick()
    assert host.rebuilds == n


def test_virtual_is_not_midi_learned():
    rt, host, p = make(Synth)
    calls = []
    host.control.midi_learn = lambda *a: calls.append(a)
    rt.set_tool("learn")
    cut = next(n for n in rt.nodes if n.props.get("sym") == "cut")
    rt.press(cut.id)
    rt.release(cut.id)
    assert calls == [] and "learn" not in rt.states[cut.id]
    assert rt.w.sent == []                  # (and the tap didn't change it)


# Coordinate touches

class Touchy(zw.Widget):
    def __init__(self):
        self.events = []

    def on_touch(self, ev, x, y, tid):
        self.events.append((ev, round(x), round(y), tid))

    def build(self):
        return zw.Row(zw.Canvas(lambda g, n: None, on_touch=self.on_touch), zw.Fader("a"))


def test_touch_events_click_long_double():
    rt, host, p = make(Touchy)
    cv = rt.nodes[1]
    assert cv.kind == "canvas" and cv.interactive
    x, y = cv.rect[:2]
    ptr = Pointer(rt)
    ptr.down(x + 10, y + 20)
    ptr.move(x + 12, y + 21)
    ptr.up(x + 12, y + 21)
    assert rt.w.events == [("down", 10, 20, 0), ("move", 12, 21, 0), ("up", 12, 21, 0), ("click", 12, 21, 0)]
    rt.w.events.clear()
    host.clock.advance(0.1)
    ptr.down(x + 12, y + 21)
    ptr.up(x + 12, y + 21)
    assert rt.w.events[-1][0] == "double"
    rt.w.events.clear()
    host.clock.advance(1)
    ptr.down(x + 5, y + 5)
    host.clock.advance(0.6)
    rt.tick()
    ptr.up(x + 5, y + 5)
    assert [e[0] for e in rt.w.events] == ["down", "long", "up"]      # no click after a long
    rt.w.events.clear()
    host.clock.advance(1)
    ptr.down(x + 5, y + 5)
    ptr.move(x + 60, y + 5)                 # moved: a drag, no click, no long
    host.clock.advance(0.6)
    rt.tick()
    ptr.up(x + 60, y + 5)
    assert [e[0] for e in rt.w.events] == ["down", "move", "up"]


def test_touch_points_get_small_ids_and_hide_lifts_them():
    rt, host, p = make(Touchy)
    cv = rt.nodes[1]
    rt.touch(cv.id, "down", 1, 1, 1001)
    rt.touch(cv.id, "down", 50, 50, 1002)
    rt.touch(cv.id, "move", 2, 2, 1001)
    rt.touch(cv.id, "up", 2, 2, 1001)
    rt.touch(cv.id, "down", 3, 3, 1003)     # the free id 0 again
    assert [e[3] for e in rt.w.events] == [0, 1, 0, 0, 0, 0]
    rt.w.events.clear()
    rt.hide()
    assert sorted(e[:1] + e[3:] for e in rt.w.events) == [("up", 0), ("up", 1)] and not rt.touches


# The display list decoder and the draw layer

def test_decode_every_fixture():
    for f in FIXTURES:
        dl = D.decode(f.read_bytes())
        assert dl.width > 0 and dl.height > 0 and len(dl.ops) == dl.declared, f.name
    assert D.decode(ed("3-pixels")).bitmap


def test_decode_pad():
    dl = D.decode(ed("3-pad"))
    assert (dl.width, dl.height) == (146, 146)
    ops = [o for o, _ in dl.ops]
    assert ops[:4] == [D.OP_CLEAR, D.OP_SET_COLOR, D.OP_SET_COLOR, D.OP_FILL_ROUND_RECT]
    text = next(f for o, f in dl.ops if o == D.OP_TEXT)
    assert text[-1] == b"ON 0 LEVEL 0" and text[9] == 3 and text[10] == 700 and text[11] == 11.0


def test_decode_skips_unknown_ops_and_ends_at_a_short_one():
    good = build_list(10, 10, [(0x04, colour(0xFFFF0000)), (0x7F, b"\x01\x02\x03\x04"),
                               (0x13, struct.pack("<4f", 0, 0, 5, 5))])
    dl = D.decode(good)
    assert [o for o, _ in dl.ops] == [0x04, 0x13]
    short = good[:-4]
    assert [o for o, _ in D.decode(short).ops] == [0x04]
    with pytest.raises(D.DisplayListError):
        D.decode(b"ED" + bytes([2, 16]) + bytes(12))
    with pytest.raises(D.DisplayListError):
        D.decode(b"XX" + bytes(14))
    # a shorter payload of a known op: zeros (a later version may append fields)
    dl = D.decode(build_list(10, 10, [(0x13, struct.pack("<2f", 1, 2))]))
    assert dl.ops[0][1] == (1.0, 2.0, 0.0, 0.0)


def test_render_pad_items():
    dl = D.decode(ed("3-pad"))
    g = Graphics(292, 292)
    D.render(dl, g, 292, 292, D.colour_map(False, "panel"))
    ops = [i[0] for i in g.items]
    assert ops[0] == "rect" and dict(g.items[0][2])["color"] == "#000000"
    rr = g.items[1]
    assert rr[0] == "rect" and dict(rr[2])["color"] == "#303030" and dict(rr[2])["radius"] == pytest.approx(13)
    words = [dict(i[2])["text"] for i in g.items if i[0] == "text"]
    assert words == ["ON", "0", "LEVEL", "0", "T", "-", "P", "-"]
    t = next(i for i in g.items if i[0] == "text")
    st = dict(t[2])
    assert st["anchor"] == "baseline" and st["size"] == 22 and st["family"] == "Open Sans" and st["bold"]
    # the theme palette: WHITE -> palette_white, BACKGROUND -> the node's bg
    g = Graphics(146, 146)
    D.render(dl, g, 146, 146, D.colour_map(None, "panel"))
    assert dict(g.items[0][2])["color"] == "panel"
    assert dict(next(i for i in g.items if i[0] == "text")[2])["color"] == "palette_white"


def test_render_clip_save_restore():
    dl = D.decode(build_list(20, 20, [
        (0x04, colour(0xFFFF0000)), (0x01, b""), (0x03, struct.pack("<4f", 0, 0, 10, 10)),
        (0x04, colour(0xFF00FF00)), (0x13, struct.pack("<4f", 0, 0, 20, 20)), (0x02, b""),
        (0x13, struct.pack("<4f", 10, 10, 20, 20))]))
    g = Graphics(40, 40)
    D.render(dl, g, 40, 40)
    assert [(i[1], dict(i[2])["color"]) for i in g.items] == [((0, 0, 20, 20), "#00ff00"),
                                                              ((20, 20, 40, 40), "#ff0000")]


def test_render_family_one_per_glyph_and_word_mode():
    dl = D.decode(ed("5-quick-mode"))       # family 1 (the unit's narrowed face): per glyph
    g = Graphics(146, 56)
    D.render(dl, g, 146, 56)
    assert all(len(dict(i[2])["text"]) == 1 for i in g.items if i[0] == "text")
    dl = D.decode(ed("2-wide-text"))
    g1, g2 = Graphics(480, 146), Graphics(480, 146)
    D.render(dl, g1, 480, 146)
    D.render(dl, g2, 480, 146, glyphs=True)
    assert len(g2.items) >= len(g1.items)


def test_render_utf8_is_drawn_as_spaces():
    a, b = Graphics(146, 90), Graphics(146, 90)
    D.render(D.decode(ed("4-utf8")), a, 146, 90)
    D.render(D.decode(ed("4-ascii")), b, 146, 90)
    assert a.items == b.items


def test_render_bitmap_and_arc_and_curve():
    g = Graphics(146, 90)
    D.render(D.decode(ed("3-pixels")), g, 146, 90)
    (op, xy, st), = g.items
    st = dict(st)
    assert op == "rgb" and (st["pw"], st["ph"], st["w"], st["h"]) == (146, 90, 146, 90) and len(st["data"]) == 146 * 90 * 3
    g = Graphics(146, 146)
    D.render(D.decode(ed("2-curves")), g, 146, 146)
    assert any(dict(i[2]).get("style") == "pieslice" for i in g.items if i[0] == "arc")
    g = Graphics(146, 146)
    D.render(D.decode(ed("2-arcs")), g, 146, 146)
    assert any(i[0] == "arc" and "width" in dict(i[2]) for i in g.items)


def test_render_aspect_fit_and_logical_touches():
    dl = D.decode(ed("2-wide-text"))       # 480 x 146
    ox, oy, sx, sy = D.fit_rect(dl, 480, 292, "aspect")
    assert (ox, sx, sy) == (0, 1, 1) and oy == pytest.approx(73)
    assert D.to_logical((480, 146), 480, 292, 10, 83, "aspect") == pytest.approx((10, 10))
    assert D.to_logical((480, 146), 960, 292, 10, 20, "stretch") == pytest.approx((5, 10))


def test_graphics_clip():
    assert clip_segment(-10, 5, 30, 5, (0, 0, 20, 10)) == (0, 5, 20, 5)
    assert clip_segment(-10, 50, 30, 50, (0, 0, 20, 10)) is None
    poly = clip_polygon([-10, -10, 10, -10, 10, 10, -10, 10], (0, 0, 20, 20))
    xs, ys = poly[0::2], poly[1::2]
    assert min(xs) == 0 and min(ys) == 0 and max(xs) == 10 and max(ys) == 10
    g = Graphics(100, 100)
    g.clip(0, 0, 50, 50)
    g.rect(40, 40, 20, 20, role="accent")
    g.rect(60, 60, 5, 5)                    # outside: dropped
    g.line(0, 25, 100, 25)
    g.ellipse(200, 200, 5, 5)               # outside
    g.ellipse(50, 50, 10, 10)               # partly: kept
    g.text(400, 400, "x", px=10)            # outside
    g.polyline([0, 0, 100, 0, 100, 40, 0, 40])
    g.image_rgb(40, 0, 20, 10, bytes(range(30)) * 2, 2, 1)        # 2 x 1 pixels: the left one stays
    g.clip()
    g.rect(60, 60, 5, 5)
    ops = [(i[0], i[1]) for i in g.items]
    assert ops[0] == ("rect", (40, 40, 50, 50)) and ops[1] == ("line", (0, 25, 50, 25))
    assert ops[2][0] == "oval" and ops[-1] == ("rect", (60, 60, 65, 65))
    lines = [c for o, c in ops if o == "line"]
    assert (0, 0, 50, 0) in lines and (50, 40, 0, 40) in lines
    rgb = next(i for i in g.items if i[0] == "rgb")
    st = dict(rgb[2])
    assert (st["pw"], st["ph"], st["w"]) == (1, 1, 10) and st["data"] == bytes(range(3))


def test_scale_rgb_nearest():
    px = bytes([255, 0, 0, 0, 0, 255])      # red, blue
    out = scale_rgb(px, 2, 1, 4, 2)
    assert out == bytes([255, 0, 0] * 2 + [0, 0, 255] * 2) * 2
    assert scale_rgb(px, 2, 1, 1, 1) == bytes([0, 0, 255])


class _Recorder:
    """A tkinter.Canvas stand-in recording calls"""

    def __init__(self):
        self.made, self.n = [], 0

    def _new(self, kind, *c, **o):
        self.n += 1
        self.made.append((kind, c, o))
        return self.n

    def __getattr__(self, name):
        if name.startswith("create_"):
            return lambda *c, **o: self._new(name[7:], *c, **o)
        return lambda *a, **k: None


def test_canvas_diff_baseline_family_pieslice_rgb():
    cv = _Recorder()
    imgs = []
    d = CanvasDiff(cv, {"text": "#ffffff"}, {"text_font": "Theme Sans"}, rgb=lambda *a: imgs.append(a) or "IMG",
                   ascent=lambda f: 8.0, family_ok=lambda f: f == "Open Sans")
    g = Graphics(100, 100)
    g.text(10, 30, "AB", px=10, family="Open Sans", weight=700, anchor="baseline")
    g.text(10, 50, "C", px=10, family="Missing Face", anchor="baseline")
    g.arc(50, 50, 10, 0, 90, color="#ff0000", style="pieslice")
    g.image_rgb(0, 0, 4, 2, bytes(6), 2, 1)
    d.apply(g.items)
    (k1, c1, o1), (k2, c2, o2), (k3, c3, o3), (k4, c4, o4) = cv.made
    assert k1 == "text" and c1 == (10, 22.0) and o1["anchor"] == "nw" and o1["font"] == ("Open Sans", -10, "bold")
    assert o2["font"] == ("Theme Sans", -10)
    assert k3 == "arc" and o3["style"] == "pieslice" and o3["fill"] == "#ff0000" and o3["outline"] == ""
    assert k4 == "image" and o4["image"] == "IMG" and imgs == [(bytes(6), 2, 1, 4, 2)]


# A declaration with all of it

class Anton(zw.Widget):
    title = "ANTON"
    nav = zw.Nav(updown=None, leftright="group")
    margin = 0

    def __init__(self):
        self.gen = 1
        self.frame = ed("3-pad")
        self.polls = 0
        self.ticks = 0
        self.events = []
        self.sent = []
        self.level = zw.Virtual("level", value=0.25, label="Level", on_set=self.sent.append)

    def tick(self, now):
        self.ticks += 1
        if not self.virtuals:
            self.set_virtuals([self.level])

    def source(self):
        self.polls += 1
        return self.gen, self.frame

    def on_touch(self, ev, x, y, tid):
        self.events.append((ev, round(x), round(y), tid))

    def build(self):
        return zw.Row(zw.DisplayList(self.source, fps=30, palette=False, on_touch=self.on_touch, weight=2),
                      zw.Section("V", *(zw.Fader(k) for k in self.virtuals)), gap=0)


def test_displaylist_polls_and_redraws_on_gen_only():
    rt, host, p = make(Anton, ports=[], size=(600, 300))
    dl = next(n for n in rt.nodes if n.kind == "displaylist")
    assert dl.id in rt.lists and rt.drawings[dl.id]
    host.draws.clear()
    for _ in range(5):
        host.clock.advance(0.05)
        rt.tick()
    assert host.draws == [] and rt.w.polls >= 5
    rt.w.gen, rt.w.frame = 2, ed("2-shapes")
    host.clock.advance(0.05)
    rt.tick()
    assert host.draws == [[dl.id]] and rt.lists[dl.id][0] == 2
    # a broken frame keeps the last picture
    rt.w.gen, rt.w.frame = 3, b"junk"
    host.clock.advance(0.05)
    rt.tick()
    assert rt.lists[dl.id][1] is not None and host.draws == [[dl.id]]
    assert "decode" in rt.stats.summary()


def test_displaylist_touch_in_logical_coordinates():
    rt, host, p = make(Anton, ports=[], size=(600, 300))
    dl = next(n for n in rt.nodes if n.kind == "displaylist")
    x, y, w, h = dl.rect
    ptr = Pointer(rt)
    ptr.down(x + w / 2, y + h / 4)
    ptr.up(x + w / 2, y + h / 4)
    assert rt.w.events[0] == ("down", 73, 36, 0) and rt.w.events[-1][0] == "click"


# The Tk backend on the shim's stand-in

DECL = textwrap.dedent('''
    import uniwidgets as zw
    API = (0, 8)
    import sys
    sys.path.insert(0, %r)
    from test_api08 import Anton
    zynthian_widget_anton = zw.export(Anton)
''') % os.path.dirname(os.path.abspath(__file__))


def test_tk_backend(tmp_path):
    path = tmp_path / "zynthian_widget_anton.py"
    path.write_text(DECL)
    with T.tk_standin():
        p = T.processor_from_ports("Anton", [])
        h, backend = T.make_host(p, (600, 300))
        assert h.show_widget(p, str(path)), h.error
        w = h.current
        h.update()
        rt, view = w.rt, w.view
        w.refresh_gui()                     # (the tick hook: the virtuals, a rebuild)
        h.update()
        dl = next(n for n in rt.nodes if n.kind == "displaylist")
        assert dl.id in view.diffs and view.diffs[dl.id].ids
        texts = [view.cv.itemcget(i, "text") for i in view.diffs[dl.id].ids if view.cv.type(i) == "text"]
        assert texts == ["ON", "0", "LEVEL", "0", "T", "-", "P", "-"]
        x, y, ww, hh = dl.rect
        h.press(x + ww / 2, y + hh / 4)
        h.release(x + ww / 2, y + hh / 4)
        assert [e[0] for e in rt.w.events] == ["down", "up", "click"]
        fader = next(n for n in rt.nodes if n.props.get("sym") == "level")
        assert backend.knobs[0] is rt.w.level
        rt.zynpot(0, 10)
        assert rt.w.sent and rt.w.level.value == pytest.approx(0.35)
        # the bitmap fixture: an image item with the scaled pixels
        rt.w.gen, rt.w.frame = 9, ed("3-pixels")
        rt._list_t.clear()                  # (due now)
        rt.tick()
        h.update()
        photos = [o for o in view.diffs[dl.id]._photos.values() if o is not None]
        assert len(photos) == 1 and photos[0].width() == round(ww)
        assert fader is not None
        img = T.paint_shim(h, os.path.join(SHOTS, "api08-anton-tk.png") if SHOTS else None)
        assert img.width() == 600


# The Qt backend offscreen

def test_qt_backend():
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtGui import QColor
    from PySide6.QtTest import QTest
    from uniwidgets.qt import render
    from uniwidgets.qt.model import DeclModel
    from uniwidgets.shim import adapter
    render.app()
    p = T.processor_from_ports("Anton", [])
    backend = T.Backend(p)
    m = DeclModel(Anton, adapter.ControlAdapter(backend))
    v = render.view(m, size=(600, 300))
    m.set_processor(p)
    m.refresh()
    render.settle()
    rt = m.rt
    dl = next(n for n in rt.nodes if n.kind == "displaylist")
    assert backend.knobs[0] is rt.w.level and m.nodes.rows[dl.id]["props"]["touch"] is True
    g = render.grab(v, os.path.join(SHOTS, "api08-anton-qt.png") if SHOTS else None)
    x, y, w, h = dl.rect
    # the PAD's fill (#303030) in the middle of its rounded rectangle (4, 4, 138, 60 of 146 x 146)
    c = QColor(g.pixel(QPoint(int(x + w * 73 / 146), int(y + h * 30 / 146))))
    assert (c.red(), c.green(), c.blue()) == (0x30, 0x30, 0x30)
    # a mouse click on it: down, up, click in logical coordinates
    QTest.mouseClick(v, Qt.LeftButton, pos=QPoint(int(x + w / 2), int(y + h / 4)))
    render.settle()
    assert [e[0] for e in rt.w.events] == ["down", "up", "click"]
    assert rt.w.events[0][1:3] == (73, 36)
    # two fingers through the slot: their own ids
    rt.w.events.clear()
    m.touch(dl.id, "down", 10, 10, 77)
    m.touch(dl.id, "down", 100, 100, 78)
    m.touch(dl.id, "up", 10, 10, 77)
    m.touch(dl.id, "up", 100, 100, 78)
    assert [(e[0], e[3]) for e in rt.w.events] == [("down", 0), ("down", 1), ("up", 0), ("click", 0), ("up", 1),
                                                   ("click", 1)]
    # a new frame through the model's poll timer (no tick): the bitmap
    rt.w.gen, rt.w.frame = 5, ed("3-pixels")
    import time
    t0 = time.monotonic()
    while rt.lists[dl.id][0] != 5 and time.monotonic() - t0 < 2:
        render.settle(1)
    assert rt.lists[dl.id][0] == 5
    m.hide()


# uniwidgets.standalone: the controller's refresh ticks the hook and the virtuals

def test_standalone():
    pytest.importorskip("PySide6")
    from uniwidgets.qt import render
    from uniwidgets.standalone.params import BaseParamModel
    from uniwidgets.standalone.qt import WidgetController
    render.app()
    model = BaseParamModel("urn:test:anton", ports=[])
    wc = WidgetController(Anton, model)
    wc.refresh()
    rt = wc.runtime
    assert rt.w.ticks >= 1 and "level" in rt.zctrls
    assert wc.zynpot(0, 5) and rt.w.sent


# The ED fixtures in both backends: PNGs (UW_SHOTS), compared with each other

class Fixture(zw.Widget):
    margin = 0
    data = b""

    def build(self):
        return zw.DisplayList(lambda: (1, self.data), palette=False)


def _tk_png(data, size, path):
    from uniwidgets.shim import tk as stk
    with T.tk_standin():
        p = T.processor_from_ports("F", [])
        h, backend = T.make_host(p, size)
        src = Path(path).parent / "zynthian_widget_fixture.py" if path else None
        mod = textwrap.dedent('''
            import uniwidgets as zw
            API = (0, 8)
            class F(zw.Widget):
                margin = 0
                data = %r
                def build(self):
                    return zw.DisplayList(lambda: (1, self.data), palette=False)
            zynthian_widget_fixture = zw.export(F)
        ''') % (data,)
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "zynthian_widget_fixture.py"
            f.write_text(mod)
            assert h.show_widget(p, str(f)), h.error
            h.update()
            img = T.paint_shim(h, path)
        del src, stk
        return img


def _diff(a, b):
    from PySide6.QtGui import QImage
    a = a.convertToFormat(QImage.Format_RGB32)
    b = b.convertToFormat(QImage.Format_RGB32)
    w, h = min(a.width(), b.width()), min(a.height(), b.height())
    tot = off = 0
    for y in range(0, h, 2):
        for x in range(0, w, 2):
            p, q = a.pixel(x, y), b.pixel(x, y)
            d = [abs(((p >> s) & 255) - ((q >> s) & 255)) for s in (0, 8, 16)]
            tot += sum(d)
            off += max(d) > 64
    n = ((h + 1) // 2) * ((w + 1) // 2)
    return tot / (3 * n), off / n


@pytest.mark.parametrize("fixture", [f.stem for f in FIXTURES])
def test_fixture_tk_vs_qt(fixture):
    pytest.importorskip("PySide6")
    from uniwidgets.qt import render
    from uniwidgets.qt.model import DeclModel
    from uniwidgets.shim import adapter
    render.app()
    data = ed(fixture)
    dl = D.decode(data)
    k = 2 if dl.width < 400 else 1
    size = (dl.width * k, dl.height * k)
    out = Path(SHOTS) if SHOTS else None
    tk = _tk_png(data, size, str(out / f"ed-{fixture}-tk.png") if out else None)
    cls = type("F", (Fixture,), {"data": data})
    p = T.processor_from_ports("F", [])
    m = DeclModel(cls, adapter.ControlAdapter(T.Backend(p)))
    v = render.view(m, size=size)
    m.set_processor(p)
    render.settle()
    qt = render.grab(v, str(out / f"ed-{fixture}-qt.png") if out else None)
    mean, off = _diff(tk, qt)
    # (the same items, the same painter: only the Tk host's frame and the fonts' fallbacks differ)
    assert mean < 3 and off < 0.02, (fixture, mean, off)
    m.hide()


# Momentary colours from a source (a firmware's pad colours): read every tick, no rebuild

class PadColours(zw.Widget):
    title = "PADS"

    def __init__(self):
        self.col = "warning"

    def build(self):
        return zw.Momentary("a", label="1", color=lambda: self.col, accent=lambda: self.col, led=lambda: 255)


def test_momentary_colour_source():
    rt, host, p = make(PadColours)
    n = next(n for n in rt.nodes if n.kind == "momentary")
    assert rt.states[n.id]["col"] == "warning" and rt.states[n.id]["acc"] == "warning"
    builds = rt.builds if hasattr(rt, "builds") else None
    rt.w.col = "#5a5a5a"
    host.clock.advance(0.05)
    rt.tick()
    assert rt.states[n.id]["col"] == "#5a5a5a"
    if builds is not None:
        assert rt.builds == builds
    with T.tk_standin():
        from uniwidgets.qt.model import static_props
        assert static_props(rt, n)["color"] == "active"
