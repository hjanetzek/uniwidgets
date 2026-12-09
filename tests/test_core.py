"""The core (pure Python): binding, auto kinds, groups, knobs, navigation, follow page, gestures,
layout, rebuilds on dependencies, display lists and their diff."""

import pytest

import uniwidgets as zw
from uniwidgets import testing as T
from uniwidgets.core import layout as L
from uniwidgets.core.draw import CanvasDiff, Graphics
from uniwidgets.core.gestures import Pointer


def proc():
    ports = [("cut", 20, 20000, 1000), ("res", 0, 1, 0.2), ("env", 0, 1, 0.5), ("lfo", 0, 1, 0.0),
             ("kbd", 0, 1, 0.0), ("amp", 0, 1, 0.8)]
    p = T.processor_from_ports("Test", ports)
    t = T.Zctrl({"symbol": "on", "name": "On", "out": False, "min": 0, "max": 1, "default": 0,
                 "toggled": True, "integer": True, "points": [(0, "off"), (1, "on")]})
    m = T.Zctrl({"symbol": "mode", "name": "Mode", "out": False, "min": 0, "max": 2, "default": 0,
                 "toggled": False, "integer": True, "points": [(0, "A"), (1, "B"), (2, "C")]})
    big = T.Zctrl({"symbol": "wave", "name": "Wave", "out": False, "min": 0, "max": 7, "default": 0,
                   "toggled": False, "integer": True, "points": [(i, f"W{i}") for i in range(8)]})
    for z in (t, m, big):
        p.controllers_dict[z.symbol] = z
    p.ctrl_screens_dict["Extra"] = [t, m, big]
    return p


class Synth(zw.Widget):
    tab = zw.state(0)
    nav = zw.Nav(updown="tab", leftright="group")
    built = 0

    def build(self):
        Synth.built += 1
        head = zw.Row(zw.Label(["SYN", ("TH", "select")]), zw.NativeButton(),
                      zw.TabBar(["A", "B"], bind="tab", weight=2), weight=1)
        if self.tab == 0:
            body = zw.Row(zw.Section("VCF", *(zw.auto(s) for s in ("cut", "res", "env", "lfo", "kbd"))),
                          zw.Section("AMP", zw.auto("amp"), zw.auto("on"), zw.auto("mode"), zw.auto("missing")),
                          weight=8)
        else:
            body = zw.Row(zw.Section("WAVE", zw.auto("wave"), zw.Fader("cut", fmt=zw.percent, on_double=zw.reset)),
                          weight=8)
        return zw.Column(head, body)


def kinds(rt):
    return {n.props.get("sym"): n.kind for n in rt.nodes if n.props.get("sym")}


def test_auto_kinds_and_groups():
    rt, host = T.instance(Synth, proc())
    assert kinds(rt) == {"cut": "fader", "res": "fader", "env": "fader", "lfo": "fader", "kbd": "fader",
                         "amp": "fader", "on": "toggle", "mode": "selector", "missing": "fader"}
    assert rt.groups == [["cut", "res", "env", "lfo"], ["kbd"], ["amp", "on", "mode", "missing"]]
    assert [getattr(z, "symbol", None) for z in host.control.knobs] == ["cut", "res", "env", "lfo"]
    missing = next(n for n in rt.nodes if n.props.get("sym") == "missing")
    assert rt.states[missing.id] == {"f": 0.0, "text": "N/A", "avail": False, "sel": False}


def test_layout_fills_the_area():
    rt, _ = T.instance(Synth, proc(), size=(800, 480))
    for n in rt.nodes:
        x, y, w, h = n.rect
        assert x >= 0 and y >= 0 and x + w <= 800.5 and y + h <= 480.5, n
    secs = [n for n in rt.nodes if n.kind == "section"]
    assert secs[0].rect[2] > 0 and abs(secs[0].rect[2] - secs[1].rect[2]) < 1


def test_section_switches_below_or_beside():
    """Switches below the sliders while the sliders keep about half the widget's height
    (SLIDER_MIN_FRACTION), else in columns beside them at the body's full height"""
    rt, _ = T.instance(Synth, proc(), size=(800, 480))
    sec = next(n for n in rt.nodes if n.kind == "section" and n.props["title"] == "AMP")
    bx, by, bw, bh = L.section_body(sec)
    amp, missing, on, mode = (next(n for n in rt.nodes if n.props.get("sym") == s)
                              for s in ("amp", "missing", "on", "mode"))
    # a tall section: the switches in a band below, the sliders still >= 0.4 of the height
    assert amp.rect[3] >= L.SLIDER_MIN_FRACTION * 480 and on.rect[1] >= amp.rect[1] + amp.rect[3]
    sec.props["split"] = 0.5                       # below: the sliders' share of the height
    rt._layout()
    assert abs(amp.rect[3] - bh * 0.5) < 1
    # beside: sliders at full height, one switch column on the right, the selector (3 segments)
    # taller than the toggle; the column about SWITCH_COL slider widths wide
    sec.props.update(split=None, switches="right")
    rt._layout()
    for f in (amp, missing):
        assert abs(f.rect[1] - by) < 1 and abs(f.rect[3] - bh) < 1
    assert abs(on.rect[0] - mode.rect[0]) < 1 and on.rect[0] >= max(amp.rect[0], missing.rect[0]) + amp.rect[2] - 1
    assert mode.rect[3] > 2 * on.rect[3] and mode.rect[1] + mode.rect[3] <= by + bh + 1
    assert abs(on.rect[2] / amp.rect[2] - L.SWITCH_COL) < 0.2
    sec.props["split"] = 0.5                       # beside: the sliders' share of the width
    rt._layout()
    assert abs((amp.rect[2] + missing.rect[2]) - on.rect[2]) < 8
    sec.props["switches"] = "left"
    rt._layout()
    assert on.rect[0] < amp.rect[0]
    # a short section (a quarter of the widget): beside by default
    class Short(zw.Widget):
        def build(self):
            return zw.Column(zw.Spacer(weight=3), zw.Section("AMP", zw.auto("amp"), zw.auto("on"), weight=1))
    rt2, _ = T.instance(Short, proc(), size=(800, 480))
    on2, amp2 = (next(n for n in rt2.nodes if n.props.get("sym") == s) for s in ("on", "amp"))
    assert on2.rect[0] > amp2.rect[0] and abs(on2.rect[1] - amp2.rect[1]) < 1


def test_touch_selects_group_and_sets_value():
    p = proc()
    rt, host = T.instance(Synth, p)
    amp = next(n for n in rt.nodes if n.props.get("sym") == "amp")
    ptr = Pointer(rt)
    g = L.fader_geom(amp.rect)
    ptr.down(g["cx"], g["top"])
    assert p.controllers_dict["amp"].value == 1.0
    assert rt.group == 2 and host.control.knobs[0] is p.controllers_dict["amp"]
    ptr.move(g["cx"], g["bottom"])
    assert p.controllers_dict["amp"].value == 0.0
    ptr.up()
    assert rt.states[amp.id]["f"] == 0.0 and rt.states[amp.id]["sel"]
    on = next(n for n in rt.nodes if n.props.get("sym") == "on")
    ptr.down(on.rect[0] + 5, on.rect[1] + on.rect[3] / 2)
    ptr.up()
    assert p.controllers_dict["on"].value == 1.0 and rt.states[on.id]["on"]
    mode = next(n for n in rt.nodes if n.props.get("sym") == "mode")
    cells = L.selector_geom(mode.rect, 3, None, True)["cells"]
    ptr.down(cells[2][0] + 2, cells[2][1] + 2)
    ptr.up()
    assert p.controllers_dict["mode"].value == 2 and rt.states[mode.id]["cur"] == 2


def test_knobs_arrows_tabs():
    p = proc()
    rt, host = T.instance(Synth, p)
    rt.zynpot(0, 5)
    assert p.controllers_dict["cut"].value > 1000
    rt.cuia("arrow_right")
    rt.cuia("arrow_right")
    assert rt.group == 2
    rt.zynpot(2, 1)                 # a selector steps
    assert p.controllers_dict["mode"].value == 1
    rt.zynpot(1, 1)                 # a toggle: on
    assert p.controllers_dict["on"].value == 1
    rt.cuia("arrow_down")           # next tab: rebuilt, first group
    assert rt.w.tab == 1 and rt.group == 0 and kinds(rt)["wave"] == "fader"
    wave = next(n for n in rt.nodes if n.props.get("sym") == "wave")
    assert wave.props["steps"] == [float(i) for i in range(8)]
    rt.zynpot(0, 1)
    assert p.controllers_dict["wave"].value == 1
    tb = next(n for n in rt.nodes if n.kind == "tabbar")
    rt.press(tb.id, 0)
    rt.release()
    assert rt.w.tab == 0


def test_double_tap_reset_and_native():
    p = proc()
    rt, host = T.instance(Synth, p)
    rt.w.tab = 1
    rt.tick()
    cut = next(n for n in rt.nodes if n.kind == "fader" and n.props.get("sym") == "cut")
    rt.set_fraction(cut.id, 1.0)
    assert p.controllers_dict["cut"].value == 20000
    assert rt.states[cut.id]["text"] == "100%"
    rt.press(cut.id)
    rt.release()
    host.clock.advance(0.1)
    rt.press(cut.id)
    rt.set_fraction(cut.id, 0.5)          # suppressed until release
    rt.release()
    assert p.controllers_dict["cut"].value == 1000
    z = next(n for n in rt.nodes if n.kind == "native")
    rt.press(z.id)
    assert host.collapsed == 1


def test_values_from_outside_and_follow_page():
    p = proc()
    rt, host = T.instance(Synth, p)
    n0 = Synth.built
    p.controllers_dict["res"].set_value(0.9)
    host.changes.clear()
    rt.tick()
    res = next(n for n in rt.nodes if n.props.get("sym") == "res")
    assert host.changes == [[res.id]] and Synth.built == n0
    rt.tick()
    assert host.changes == [[res.id]]             # nothing new: nothing sent
    host.control.index = list(p.ctrl_screens_dict).index("Extra")   # the user picks the native page
    rt.tick()
    assert rt.group == 2
    host.control.index = 0
    rt.tick()
    assert rt.group == 0


class Deps(zw.Widget):
    def build(self):
        n = int(self.value("mode"))
        return zw.Row(*(zw.auto(s) for s in ["cut", "res", "env"][:n + 1]))


def test_rebuild_on_value_read_in_build():
    p = proc()
    rt, host = T.instance(Deps, p)
    assert len(kinds(rt)) == 1
    p.controllers_dict["mode"].set_value(2)
    rt.tick()
    assert len(kinds(rt)) == 3 and host.rebuilds == 2


class Chorus(zw.Widget):
    def build(self):
        return zw.Section("CH", zw.Toggle("off"), zw.Toggle("one"))

    @zw.on_set("off", "one")
    def rule(self, sym, on):
        if sym == "off" and on:
            self.set("one", 0)
        elif sym == "one":
            self.set("off", 0 if on else 1)
        return True


def test_on_set():
    tog = {"out": False, "min": 0, "max": 1, "toggled": True, "integer": True, "points": []}
    p = T.Processor("C")
    for s, d in (("off", 1), ("one", 0)):
        p.controllers_dict[s] = T.Zctrl(dict(tog, symbol=s, name=s, default=d))
    rt, _ = T.instance(Chorus, p)
    one = next(n for n in rt.nodes if n.props.get("sym") == "one")
    rt.press(one.id)
    rt.release()
    assert p.controllers_dict["one"].value == 1 and p.controllers_dict["off"].value == 0


class Eq(zw.Widget):
    def build(self):
        return zw.Column(zw.Plot(x=zw.LogAxis(20, 20000), y=zw.Axis(-18, 18, grid=6), draw=self.curve,
                                 handles=[zw.Handle(x="cut", y="gain", on_double=zw.reset)], weight=3),
                         zw.Meter(monitor="out"))

    def curve(self, g, plot):
        f = self.value("cut")
        g.polyline(plot.map([20, f, 20000], [0, self.value("gain"), 0]), role="line")
        g.text(10, 10, "%.0f" % self.monitor("out"))


def eq_proc():
    return T.processor_from_ports("Eq", [("cut", 20, 20000, 1000), ("gain", -18, 18, 0)], monitors={"out": -20.0})


def test_plot_draw_handles_monitors():
    p = eq_proc()
    rt, host = T.instance(Eq, p)
    plot = next(n for n in rt.nodes if n.kind == "plot")
    items = rt.drawings[plot.id]
    assert sum(1 for op, *_ in items if op == "line") >= 6 and rt.uses_monitors
    h = rt.states[plot.id]["handles"][0]
    ptr = Pointer(rt)
    ptr.down(plot.rect[0] + h["x"], plot.rect[1] + h["y"])
    ptr.move(plot.rect[0] + h["x"], plot.rect[1] + 0)
    ptr.up()
    assert p.controllers_dict["gain"].value == 18
    host.draws.clear()
    host.clock.advance(1)
    rt.tick()
    assert host.draws == [[plot.id]]          # gain changed (the draw read it)
    host.draws.clear()
    host.clock.advance(1)
    rt.tick()
    assert host.draws == []                   # nothing new
    p.engine.monitors["out"] = -3.0
    host.clock.advance(1)
    rt.tick()
    meter = next(n for n in rt.nodes if n.kind == "meter")
    assert host.draws == [[plot.id]] and abs(rt.states[meter.id]["f"] - 57 / 60) < 1e-6


def test_plot_handles_follow_resize():
    p = eq_proc()
    rt, host = T.instance(Eq, p, size=(590, 440))
    rt.resize(800, 480)
    plot = next(n for n in rt.nodes if n.kind == "plot")
    h = rt.states[plot.id]["handles"][0]
    assert (h["x"], h["y"]) == pytest.approx(plot.px(1000, 0))


class Rec:
    """A canvas recording the tkinter calls"""

    def __init__(self):
        self.n = 0
        self.calls = []

    def _new(self, *a, **k):
        self.n += 1
        self.calls.append("create")
        return self.n

    create_line = create_polygon = create_rectangle = create_oval = create_arc = create_text = _new

    def coords(self, *a):
        self.calls.append("coords")

    def itemconfigure(self, *a, **k):
        self.calls.append("config")

    def delete(self, *a):
        self.calls.append("delete")


def test_canvas_diff_steady_state():
    cv = Rec()
    d = CanvasDiff(cv, {"line": "#fff", "grid": "#333", "label": "#888"})
    for i in range(3):
        g = Graphics(100, 100)
        g.line(0, 0, 10, 10)
        g.polyline([0, 0, 5, i, 10, 0])
        g.text(5, 5, "x%d" % (i // 2))
        cv.calls.clear()
        d.apply(g.items)
        if i == 0:
            assert cv.calls == ["create"] * 3
        elif i == 1:
            assert cv.calls == ["coords"]
        else:
            assert cv.calls == ["coords", "config"]
    g = Graphics(100, 100)
    g.line(0, 0, 10, 10)
    cv.calls.clear()
    d.apply(g.items)
    assert cv.calls == ["delete", "delete"]


def test_api_check():
    class Future(zw.Widget):
        API = (zw.API[0] + 1, 0)

        def build(self):
            return zw.Row()
    import pytest
    with pytest.raises(RuntimeError):
        zw.export(Future)
    assert zw.declaration(zw.export(Synth)) is Synth


class LearnCtl(T.FakeControl):
    """The control screen's MIDI learn and options (zynthian_gui_control / ChainControl)"""

    def __init__(self, proc):
        super().__init__(proc)
        self.midi_learning = 0
        self.learn_z = None
        self.opened = []
        sm = type("SM", (), {"get_midi_learn_zctrl": lambda s2: self.learn_z})()
        self.zyngui = type("UI", (), {"state_manager": sm, "chain_manager": None})()

    def midi_learn(self, i, mode):
        self.midi_learning, self.learn_z = mode, self.knobs[i]

    def exit_midi_learn(self):
        self.midi_learning, self.learn_z = 0, None

    def controller_options(self, i):
        self.opened.append(self.knobs[i])


class Tools(zw.Widget):
    def build(self):
        return zw.Column(zw.Header(zw.Label("T")), zw.Section("S", zw.auto("cut"), zw.auto("res"), zw.auto("env"),
                                                             zw.auto("lfo"), zw.auto("kbd")))


def test_learn_and_options_modes():
    from uniwidgets.core.runtime import Instance
    p = proc()
    host = T.RecordingHost(LearnCtl(p))
    rt = Instance(Tools, host)
    rt.resize(590, 440)
    rt.set_processor(p)
    rt.show()
    learn = next(n for n in rt.nodes if n.kind == "learn")
    opts = next(n for n in rt.nodes if n.kind == "options")
    kbd = next(n for n in rt.nodes if n.props.get("sym") == "kbd")
    rt.press(learn.id); rt.release()
    assert rt.tool == "learn" and rt.states[learn.id]["on"]
    v = p.controllers_dict["kbd"].value
    ptr = Pointer(rt)
    g = L.fader_geom(kbd.rect)
    ptr.down(g["cx"], g["top"]); ptr.move(g["cx"], g["bottom"]); ptr.up()
    assert p.controllers_dict["kbd"].value == v                     # no value change
    assert host.control.learn_z is p.controllers_dict["kbd"] and host.control.knobs[0] is p.controllers_dict["kbd"]
    assert rt.states[kbd.id]["learn"] and rt.states[kbd.id]["bind"] == "??"
    host.control.exit_midi_learn()                                   # a CC arrived
    rt.tick()
    assert not rt.states[kbd.id]["learn"] and rt.tool == "learn"
    rt.press(opts.id); rt.release()                                  # options: learn mode off
    assert rt.tool == "options" and not rt.states[learn.id]["on"]
    cut = next(n for n in rt.nodes if n.props.get("sym") == "cut")
    rt.press(cut.id); rt.release()
    assert host.control.opened == [p.controllers_dict["cut"]] and rt.tool == "options"
    assert rt.cuia("back") and rt.tool == ""
    assert not rt.cuia("back")


def test_semantic_roles():
    """API 0.2: the semantic roles exist, the Tk backend maps every role, the state roles are
    neutral while off, and the drawings' text floor follows the theme's minimum"""
    from types import SimpleNamespace

    from uniwidgets.core import theme as TH
    from uniwidgets.core.draw import Graphics
    from uniwidgets.tk import role_table

    for r in ("mute", "solo", "active", "warning", "alert", "play", "record", "value", "group_1", "group_6"):
        assert TH.role(r) == r
    table = role_table(SimpleNamespace())
    assert set(TH.ROLES) <= set(table)
    assert all(TH.off_neutral(r) for r in TH.STATE_ROLES)
    assert not TH.off_neutral("select") and not TH.off_neutral("#ff0000")
    g = Graphics(100, 20, scale=0.2, min_px=10)
    g.text(0, 0, "PAT", size=0.5)
    assert dict(g.items[0][2])["size"] == 10
