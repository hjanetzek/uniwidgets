"""Fader scale-point marks (zynwidgets.core.marks): the rule (a single point on a continuous port;
none on enums, toggles, ports zynthian made selectors; explicit marks= win, marks=False none), the
position through the binding (zynthian's log taper), the three sources (zynthian's LV2 port
description through sys.modules, the standalone ParamZctrl, the test Zctrl), zw-check's warning,
bazz_voice, and offscreen renders of both backends."""

import math
import os
import sys
import types
from pathlib import Path

import pytest

import zynwidgets as zw
from zynwidgets import testing as T
from zynwidgets.core import binding as B

DATA = Path(__file__).resolve().parent / "data"
TTL = DATA / "marks" / "marks.ttl"
URI = "urn:zynwidgets:test:marks"
SYMS = ("drive", "decay", "level", "mix", "mode", "far", "top")


class Marks(zw.Widget):
    API = (0, 5)
    explicit = None

    def build(self):
        fs = [zw.Fader(s, label=s.upper()) for s in SYMS[:4]]
        if self.explicit is not None:
            fs[0] = zw.Fader("drive", label="DRIVE", marks=self.explicit)
        return zw.Row(zw.Section("MARKS", *fs, accent="group_2"),
                      zw.Section("NONE", *(zw.Fader(s, label=s.upper()) for s in SYMS[4:]), accent="group_3"))


def marks_of(rt):
    return {n.props["sym"]: rt.marks(n) for n in rt.nodes if n.kind == "fader"}


def instance(cls=Marks, proc=None):
    return T.instance(cls, proc or T.processor_from_ports("marks", T.ttl_ports(TTL), uri=URI))


def test_rule_from_the_test_zctrls():
    rt, _ = instance()
    m = marks_of(rt)
    assert m["drive"] == [(0.5, "Unity")]                   # a single point on a continuous port
    assert m["level"] == [(0.0, "Off")]                     # at the end of the travel
    assert m["top"] == [(1.0, "Max")]
    assert m["mix"] == []                                   # two points: zynthian's selector
    assert m["mode"] == []                                  # an enumeration
    assert m["far"] == []                                   # outside the range


def test_log_position_is_the_binding_fraction():
    rt, _ = instance()
    (f, label), = marks_of(rt)["decay"]
    assert label == "1 s" and f == pytest.approx(math.log10(1 + 9 * (1.0 - 0.01) / (10 - 0.01)))
    z = rt.zctrls["decay"]
    assert B.from_fraction(z, f) == pytest.approx(1.0)      # the fader's own mapping: back to the value
    z.set_value(1.0)
    assert B.fraction(z) == pytest.approx(f)                # the cap sits on the mark


def test_explicit_marks_and_false():
    class Explicit(Marks):
        explicit = [(2.5, "LOW"), (7.5, "HIGH"), (20, "NO")]

    class Off(Marks):
        explicit = False

    rt, _ = instance(Explicit)
    assert marks_of(rt)["drive"] == [(0.25, "LOW"), (0.75, "HIGH")]
    rt, _ = instance(Off)
    assert marks_of(rt)["drive"] == []
    with pytest.raises(ValueError):
        zw.Fader("drive", marks=[1, 2])


def test_stepped_faders_and_toggles_get_none():
    class Stepped(zw.Widget):
        def build(self):
            return zw.Row(zw.Fader("drive", steps=[0, 5, 10]), zw.auto("mix"))
    rt, _ = instance(Stepped)
    assert all(not rt.marks(n) for n in rt.nodes)


class ZynthianZctrl:
    """As zynthian's zynthian_controller for a port: no scale points (the jalv engine drops a single one)"""
    def __init__(self, port):
        self.symbol = port["symbol"]
        self.value_min, self.value_max = port["min"], port["max"]
        self.value = port["default"]
        self.is_toggle, self.is_integer = port["toggled"], port["integer"]
        self.is_logarithmic = port["log"]
        n = len(port["points"])
        self.labels = [lb for _, lb in port["points"]] if n > 1 else None
        self.ticks = [v for v, _ in port["points"]] if n > 1 else None

    def set_value(self, v, send=True):
        self.value = v


def test_zynthian_engine_port_info(monkeypatch):
    ports = T.ttl_ports(TTL)
    # zynthian_lv2.get_plugin_ports' shape
    desc = [{"symbol": p["symbol"], "scale_points": [{"label": lb, "value": v} for v, lb in p["points"]],
             "is_toggled": p["toggled"], "is_integer": p["integer"], "is_enumeration": p["enum"],
             "is_logarithmic": p["log"], "range": {"min": p["min"], "max": p["max"], "default": p["default"]}}
            for p in ports]
    lv2 = types.ModuleType("zyngine.zynthian_lv2")
    lv2.plugin_ports_cache = {}
    lv2.get_plugin_ports = lambda url: [dict(d) for d in desc] if url == URI else []
    monkeypatch.setitem(sys.modules, "zyngine.zynthian_lv2", lv2)
    proc = T.processor_from_ports("marks", [], uri=URI)
    proc.controllers_dict = {p["symbol"]: ZynthianZctrl(p) for p in ports}
    rt, _ = instance(proc=proc)
    m = marks_of(rt)
    assert m["drive"] == [(0.5, "Unity")] and m["level"] == [(0.0, "Off")]
    assert m["mix"] == m["mode"] == m["far"] == []
    assert m["decay"][0][0] == pytest.approx(math.log10(1 + 9 * 0.99 / 9.99))
    # the cache zynthian filled when it built the zctrls is read first
    lv2.plugin_ports_cache[URI] = [d for d in desc if d["symbol"] != "drive"]
    rt, _ = instance(proc=proc)
    assert marks_of(rt)["drive"] == [] and marks_of(rt)["level"] == [(0.0, "Off")]


def test_standalone_param_zctrls():
    from zynwidgets import standalone as zs
    m = zs.BaseParamModel(URI, "marks", zs.ports_from_ttl(TTL))
    p = zs.ParamProcessor(m)
    assert p.controllers_dict["mode"].is_enumeration
    rt, _ = instance(proc=p)
    got = marks_of(rt)
    assert got["drive"] == [(0.5, "Unity")] and got["mix"] == [] and got["mode"] == []


def test_bazz_voice_marks():
    from test_declarations import load
    decl, mod, _ = load("bazz_voice-zyngui.lv2", "bazz_voice")
    p = T.processor_from_ports("bazz_voice", T.ttl_ports(DATA / "amyx" / "bazz_voice.ttl"))
    rt, _ = T.instance(decl, p)
    rt.w.page = 2
    rt.tick()
    m = marks_of(rt)
    assert m["vca_env"] == [(0.0, "Gate")] and m["level"] == [(0.0, "Off")]
    assert sum(1 for v in m.values() if v) == 2
    z = rt.zctrls["vca_env"]
    z.set_value(z.value_min)
    rt.tick()
    n = next(n for n in rt.nodes if n.props.get("sym") == "vca_env")
    assert rt.states[n.id]["text"] == "GATE"


def test_zw_check_warns_outside_range(tmp_path):
    from zynwidgets import check
    b = tmp_path / "marks-zyngui.lv2"
    b.mkdir()
    (b / "manifest.ttl").write_text(
        "@prefix ui: <http://lv2plug.in/ns/extensions/ui#> .\n"
        "@prefix zyngui: <http://zynthian.org/ns/lv2/zyngui#> .\n"
        f"<{URI}> ui:ui <urn:zynwidgets:test:marks#zw> .\n"
        "<urn:zynwidgets:test:marks#zw> a zyngui:widget ; ui:binary <zynthian_widget_marks.py> ;\n"
        "    zyngui:help <zynthian_widget_marks.html> .\n")
    (b / "zynthian_widget_marks.html").write_text("<p>marks</p>\n")
    (b / "zynthian_widget_marks.py").write_text(
        "import zynwidgets as zw\nAPI = (0, 5)\n\n"
        "class M(zw.Widget):\n    left_out = ('*',)\n\n    def build(self):\n"
        "        return zw.Section('S', zw.Fader('drive', marks=[(5, 'MID'), (11, 'TOO HIGH')]))\n\n"
        "zynthian_widget_marks = zw.export(M)\n")
    rep = check.run(b, ttl=str(TTL), quiet=True)
    assert not rep.errors, rep.errors
    assert any("TOO HIGH" in w for w in rep.warnings) and not any("'MID'" in w for w in rep.warnings)


# offscreen renders

def test_qt_render():
    pytest.importorskip("PySide6")
    from zynwidgets.qt import render
    from zynwidgets.qt.model import DeclModel
    from zynwidgets.shim import adapter
    render.app()
    proc = T.processor_from_ports("marks", T.ttl_ports(TTL), uri=URI)
    m = DeclModel(Marks, adapter.ControlAdapter(T.Backend(proc)))
    v = render.view(m, (800, 480))
    m.set_processor(proc)
    m.refresh()
    shots = os.environ.get("ZW_SHOTS")
    render.grab(v, os.path.join(shots, "marks-qt.png") if shots else None)
    texts = _texts(v.rootObject())
    assert {"Unity", "1 s", "Off"} <= texts and not {"Dry", "Wet", "Out"} & texts
    v.close()


def _texts(item):
    out = set()
    for c in item.childItems():
        t = c.property("text")
        if isinstance(t, str) and t and c.isVisible():
            out.add(t)
        out |= _texts(c)
    return out


def test_tk_render(tmp_path):
    path = tmp_path / "zynthian_widget_marks.py"
    path.write_text("import zynwidgets as zw\nfrom test_marks import Marks\nzynthian_widget_marks = zw.export(Marks)\n")
    with T.tk_standin():
        p = T.processor_from_ports("marks", T.ttl_ports(TTL), uri=URI)
        h, _ = T.make_host(p, (800, 480))
        assert h.show_widget(p, str(path)), h.error
        h.update()
        store = h.current.widget_canvas._tks_store
        texts = {it.opts.get("text") for it in store.items() if it.type == "text"}
        assert {"Unity", "1 s", "Off", "Max"} <= texts and not {"Dry", "Wet", "Out"} & texts
        if os.environ.get("ZW_SHOTS") and _has_pyside():
            T.paint_shim(h, os.path.join(os.environ["ZW_SHOTS"], "marks-tk.png"))


def _has_pyside():
    try:
        import PySide6  # noqa: F401
        return True
    except ImportError:
        return False
