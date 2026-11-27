"""The declarations in declarations/ (KR-106, eDrumSynth, Eka Q-4) on fake processors from their
plugins' TTLs: the core's behaviour, and both backends rendering them (ZW_SHOTS=DIR: PNGs)."""

import os
from pathlib import Path

import pytest

from zynwidgets import testing as T

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(__file__).resolve().parent / "data"
SHOTS = os.environ.get("ZW_SHOTS")


def load(bundle, name):
    from zynwidgets.core.widget import declaration
    import importlib.util
    path = ROOT / "declarations" / bundle / f"zynthian_widget_{name}.py"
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
    rt.press(vb[3].id)                      # a voice while on FX / MASTER: back to SOUND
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
    from zynwidgets.qt import render
    from zynwidgets.qt.model import DeclModel
    from zynwidgets.shim import adapter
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
