"""The declarations in declarations/ (KR-106, eDrumSynth, Eka Q-4) on fake processors from their
plugins' TTLs: the core's behaviour, and both backends rendering them (UW_SHOTS=DIR: PNGs)."""

import os
from pathlib import Path

import pytest

from uniwidgets import testing as T

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(__file__).resolve().parent / "data"
SHOTS = os.environ.get("UW_SHOTS")


def load(bundle, name):
    from uniwidgets.core.widget import declaration
    import importlib.util
    path = ROOT / "declarations" / bundle / f"zynthian_widget_{name}.py"
    if not path.exists():
        path = ROOT / "examples" / bundle / f"zynthian_widget_{name}.py"
    spec = importlib.util.spec_from_file_location(f"decl_{name}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return declaration(mod), mod, path


def kr_proc():
    p = T.processor_from_ports("KR-106", T.ttl_ports(DATA / "kr106_dsp.ttl"), uri="https://kayrock.org/kr106")
    return p


def ed_proc():
    p = T.processor_from_ports("eDrumSynth", T.ttl_ports(DATA / "edrumsynth.ttl"),
                               uri="https://github.com/hjanetzek/mdt-lv2/edrumsynth")
    p.midi_chan = 3
    return p


def test_kr106_groups_pages_chorus():
    decl, mod, _ = load("kr106-zyngui.lv2", "kr106")
    p = kr_proc()
    rt, host = T.instance(decl, p, size=(590, 440))
    present = len(rt.zctrls)
    assert present >= 54
    for page, groups in enumerate(mod.PAGE_ENCODER_GROUPS):
        rt.w.tab = page
        rt.tick()
        assert rt.groups == [[f"p{i}" for i in g] for g in groups]
    rt.cuia("arrow_up")
    assert rt.w.tab == 2 and rt.group == 0
    rt.w.tab = 1
    rt.tick()
    z = rt.zctrls
    z["p27"].set_value(0)
    z["p26"].set_value(1)
    one = next(n for n in rt.nodes if n.props.get("sym") == "p27")
    rt.press(one.id)
    rt.release()
    assert z["p27"].value == 1 and z["p26"].value == 0
    rt.press(one.id)
    rt.release()
    assert z["p27"].value == 0 and z["p26"].value == 1
    rt.press(one.id)
    rt.release()
    off = next(n for n in rt.nodes if n.props.get("sym") == "p26")
    rt.press(off.id)
    rt.release()
    assert z["p26"].value == 1 and z["p27"].value == 0 and z["p28"].value == 0
    assert host.control.knobs[0] is z["p26"]


def test_edrumsynth_voices_engines_pads():
    decl, mod, _ = load("edrumsynth-zyngui.lv2", "edrumsynth")
    p = ed_proc()
    rt, host = T.instance(decl, p)
    titles = [n.props["title"] for n in rt.nodes if n.kind == "section"]
    assert titles == ["MIX", "OSC", "AMP EG", "FILTER"]
    rt.w.tab = 1
    rt.tick()
    assert [n.props["title"] for n in rt.nodes if n.kind == "section"] == ["TRANSIENT", "MOD EG", "FM", "LFO"]
    p.controllers_dict["bd_mix_engine"].set_value(3)        # BD runs the hi-hat engine: MOD follows
    rt.tick()
    assert [n.props["title"] for n in rt.nodes if n.kind == "section"] == ["TRANSIENT", "MOD OSC", "MOD WAVE", "LFO"]
    vb = [n for n in rt.nodes if n.kind == "button"]
    assert "HIHAT" in vb[0].props["label"]
    rt.cuia("arrow_down")
    assert rt.w.voice == 1
    rt.w.tab = 2
    rt.tick()
    rt.press(vb[3].id)                      # a voice while on FX: back to SOUND
    rt.release()
    assert rt.w.voice == 3 and rt.w.tab == 0
    pad = next(n for n in rt.nodes if n.kind == "pad")
    rt.press(pad.id)
    rt.release()
    assert host.notes == [(3, 36, 100), (3, 36, 0)]
    mm = next(n for n in rt.nodes if n.props.get("sym") == "master_midi_mode")
    rt.choose(mm.id, 1)
    rt.press(pad.id)
    assert host.notes[-1] == (9, 36, 100)


def _render_both(bundle, name, proc, prepare=None):
    pytest.importorskip("PySide6")
    from uniwidgets.qt import render
    from uniwidgets.qt.model import DeclModel
    from uniwidgets.shim import adapter
    decl, mod, path = load(bundle, name)
    render.app()
    out = {}
    for size in ((590, 440), (800, 410)):
        p = proc()
        p.engine.custom_gui_fpath = str(path)
        if prepare:
            prepare(p)
        backend = T.Backend(p)
        m = DeclModel(decl, adapter.ControlAdapter(backend))
        v = render.view(m, size)
        m.set_processor(p)
        m.refresh()
        tag = f"{name}-{size[0]}x{size[1]}"
        img = render.grab(v, os.path.join(SHOTS, tag + "-qt.png") if SHOTS else None)
        assert img.width() == size[0]
        out["qt", size] = m.rt
        with T.tk_standin():
            p2 = proc()
            if prepare:
                prepare(p2)
            h, b2 = T.make_host(p2, size)
            assert h.show_widget(p2, str(path)), h.error
            h.update()
            T.paint_shim(h, os.path.join(SHOTS, tag + "-tk.png") if SHOTS else None)
            w = h.current
            out["tk", size] = w.rt
            # the same layout in both backends
            assert [n.rect for n in w.rt.nodes] == [n.rect for n in m.rt.nodes]
            creates = w.view.creates
            p2.controllers_dict[next(iter(w.rt.zctrls))]
            for s in list(w.rt.zctrls)[:5]:
                z = p2.controllers_dict.get(s) or w.rt.zctrls[s]
                z.set_value(z.value_max)
            h.update()
            assert w.view.creates == creates
        v.close()
    return out


def test_kr106_both_backends():
    _render_both("kr106-zyngui.lv2", "kr106", kr_proc)


def test_edrumsynth_both_backends():
    _render_both("edrumsynth-zyngui.lv2", "edrumsynth", ed_proc)


EKA_TTL = ROOT / "widgets/eka/plugins/q4/lv2/eka_q4.ttl"


def q4_proc():
    if not EKA_TTL.exists():
        pytest.skip("Eka submodule not checked out")
    mon = {"in_peak": -6.0, "out_peak": -9.0}
    mon.update({f"spec_{i}": -50.0 + i for i in range(24)})
    return T.processor_from_ports("Eka Q-4", T.ttl_ports(EKA_TTL), monitors=mon,
                                  uri="http://dmtry3.github.io/zynthian-eka/q4")


def test_eka_q4_hatch():
    from uniwidgets.core.gestures import Pointer
    decl, mod, _ = load("eka_q4-zyngui.lv2", "eka_q4")
    p = q4_proc()
    rt, host = T.instance(decl, p)
    plot = next(n for n in rt.nodes if n.kind == "plot")
    ops = [op for op, *_ in rt.drawings[plot.id]]
    assert ops.count("polygon") == 2 and "line" in ops
    h = rt.states[plot.id]["handles"][1]          # band 2 at 400 Hz, 0 dB
    ptr = Pointer(rt)
    x0, y0 = plot.rect[:2]
    ptr.down(x0 + h["x"], y0 + h["y"])
    ptr.move(x0 + h["x"], y0 + plot.rect[3] * 0.25)
    ptr.up()
    assert rt.w.band == 1 and abs(p.controllers_dict["b2_gain"].value - 9.0) < 0.5
    host.clock.advance(1)
    host.draws.clear()
    rt.tick()
    assert host.draws == [[next(n for n in rt.nodes if n.kind == "plot").id]]
    host.clock.advance(0.5)
    rt.press(plot.id, 1)
    rt.release()
    host.clock.advance(0.1)
    rt.press(plot.id, 1)                          # double tap: the band's defaults
    rt.release()
    assert p.controllers_dict["b2_gain"].value == 0.0


def test_eka_q4_both_backends():
    _render_both("eka_q4-zyngui.lv2", "eka_q4", q4_proc)


@pytest.mark.parametrize("bundle,ttl", [("declarations/kr106-zyngui.lv2", DATA / "kr106_dsp.ttl"),
                                        ("declarations/edrumsynth-zyngui.lv2", DATA / "edrumsynth.ttl")])
def test_uw_check(bundle, ttl):
    from uniwidgets import check
    rep = check.run(ROOT / bundle, str(ttl), quiet=True)
    assert rep.errors == [] and rep.warnings == []


def test_uw_check_finds_problems(tmp_path):
    pytest.importorskip("tkinter", reason="the Tk backend's check needs tkinter (Tk)")
    from uniwidgets import check
    b = tmp_path / "bad-zyngui.lv2"
    b.mkdir()
    (b / "manifest.ttl").write_text("<urn:x> ui:ui <urn:w> .\n<urn:w> a zyngui:widget ; ui:binary <zynthian_widget_bad.py> .\n")
    (b / "zynthian_widget_bad.py").write_text(
        "import tkinter\nimport uniwidgets as zw\n\nclass Bad(zw.Widget):\n"
        "    def build(self):\n        return zw.Section('S', *(zw.Fader(f's{i}', group=0) for i in range(5)),"
        " accent='#123456')\n\nzynthian_widget_bad = zw.export(Bad)\n")
    rep = check.run(b, quiet=True)
    text = "\n".join(rep.errors)
    assert "imports tkinter" in text and "'#123456'" in text and "at most 4" in text


def test_check_allows_the_standard_library(tmp_path):
    """A bundle's loader of a private runtime copy imports sys / importlib: no warning; a GUI toolkit is still an error"""
    from uniwidgets.check import check_source, Report
    ok = tmp_path / "ok.py"
    ok.write_text("import sys\nimport importlib.util\nimport uniwidgets as zw\n")
    rep = Report(quiet=True)
    check_source(ok, rep)
    assert rep.warnings == [] and rep.errors == []
    bad = tmp_path / "bad.py"
    bad.write_text("import tkinter\nimport numpy\n")
    rep = Report(quiet=True)
    check_source(bad, rep)
    assert len(rep.errors) == 1 and len(rep.warnings) == 1
