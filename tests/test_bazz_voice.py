"""The AMYX bazz_voice declaration on a fake processor from the plugin's TTL: the filter envelope
view against the plugin's control-rate recurrence, the pages and encoder groups, the oscillator
mode's controls, the modulator's rate following mod_sync, the formatters, the cutoff handle."""

import math
from pathlib import Path

import pytest

from uniwidgets import testing as T
from uniwidgets.core.gestures import Pointer

from test_declarations import load

DATA = Path(__file__).resolve().parent / "data" / "amyx"
URI = "https://github.com/hjanetzek/amyx-bazzline/dsp/bazz_voice"


@pytest.fixture(scope="module")
def bz():
    decl, mod, _ = load("bazz_voice-zyngui.lv2", "bazz_voice")
    return decl, mod


def proc(ttl="bazz_voice.ttl"):
    """bazz_voice.ttl: 0.3 (level dB, env_cv semitones, the mon_* outputs); bazz_voice_0.2.ttl: 0.2"""
    return T.processor_from_ports("bazz_voice", T.ttl_ports(DATA / ttl), uri=URI)


def rebuild(rt, host):
    host.clock.advance(1)
    rt.tick()


def syms(rt):
    return [n.props.get("sym") for n in rt.nodes if n.props.get("sym") and n.kind != "meter"]


# the envelope view

def recurrence(t_end, cutoff, env, atk, dec, acc=0.0, sweep_k=0.0, accent=False, sr=48000.0, cr=8):
    """The plugin's control-rate envelope steps (bazz_dsp.c), as a reference: [(t, Hz)]"""
    coef = 1 - math.exp(-1 / (atk * sr / cr))
    dk = math.exp(-1 / ((min(dec, 0.2) if accent else dec) * sr / cr))
    sdec = math.exp(-1 / (0.6 * sr / cr))
    a = acc * 0.01
    fenv, stage, sweep = 0.0, 1, (0.25 + 0.5 * sweep_k * 0.01) if accent else 0.0
    out, t, dt = [], 0.0, cr / sr
    while t <= t_end:
        t += dt                     # the value after a step
        if stage == 1:
            fenv += coef * (1.25 - fenv)
            if fenv >= 1:
                fenv, stage = 1.0, 2
        else:
            fenv *= dk
        sweep *= sdec
        o = math.log2(cutoff) + env * fenv * (1 + a * accent) + (a * (0.8 + 1.2 * sweep) if accent else 0)
        out.append((t, min(max(2 ** o, 2 ** 4.3), 16000.0)))
    return out


@pytest.mark.parametrize("cutoff,env,atk,dec", [(279.5, 3.0, 0.0005, 0.098), (120, 4.5, 0.01, 0.4),
                                                (1000, 6.0, 0.2, 2.0), (30, 0.0, 0.0005, 0.01)])
@pytest.mark.parametrize("accent", [False, True])
def test_envelope_matches_the_plugin(bz, cutoff, env, atk, dec, accent):
    _, mod = bz
    for t, hz in recurrence(3 * atk + 3 * dec, cutoff, env, atk, dec, 70, 50, accent)[::7]:
        got = mod.cutoff_at(t, cutoff, env, atk, dec, 70, 50, accent=accent)
        assert math.log2(got) == pytest.approx(math.log2(hz), abs=0.12)      # within 1/8 octave


def test_envelope_landmarks(bz):
    _, mod = bz
    assert mod.cutoff_at(0, 279.5, 3, 0.0005, 0.1) == pytest.approx(279.5)
    assert mod.fenv(0.01 * math.log(5), 0.01, 0.3) == pytest.approx(1.0)     # attack ends at 1
    assert mod.cutoff_at(10, 279.5, 3, 0.0005, 0.1) == pytest.approx(279.5, rel=1e-6)
    assert mod.peak(279.5, 3) == pytest.approx(279.5 * 8) and mod.peak(5000, 6) == 16000
    plain = mod.cutoff_at(0.05, 200, 3, 0.0005, 1.0)
    assert mod.cutoff_at(0.05, 200, 3, 0.0005, 1.0, 50, 35, accent=True) > plain
    assert mod.span(0.0005, 0.098) == 0.5 and mod.span(1.0, 3.0) == 16.0


# pages, groups, conditional controls

def test_pages_and_groups(bz):
    decl, mod = bz
    p = proc()
    rt, host = T.instance(decl, p, size=(800, 480))
    titles = lambda: [n.props["title"] for n in rt.nodes if n.kind == "section"]
    assert titles() == ["FILTER", "FILTER ENV", "ACCENT"]
    assert rt.groups[0] == ["cutoff", "resonance", "fmodel", "fmode"]
    assert any(n.kind == "plot" for n in rt.nodes)
    seen = set(syms(rt))
    rt.w.page = 1
    rt.tick()
    assert titles() == ["OSC", "MIX", "SWARM", "DRIVE"]
    # the knobs follow the columns, left to right: FM LEVEL | MODE | WAVE | FM RATIO (VCO: the wave)
    assert rt.groups[0] == ["fm_lvl", "osc_mode", "wave", "fm_ratio"]
    seen |= set(syms(rt))
    for mode, extra in ((1, None), (2, "wave_pos")):
        p.controllers_dict["osc_mode"].set_value(mode)
        rebuild(rt, host)
        assert rt.groups[0] == ["fm_lvl", "osc_mode"] + ([extra] if extra else []) + ["fm_ratio"]
        seen |= set(syms(rt))
    rt.w.page = 2
    rt.tick()
    assert titles() == ["AMP", "PITCH ENV", "MOD", "MOD RATE"]
    dest = next(n for n in rt.nodes if n.props.get("sym") == "mod_dest")
    assert dest.props["options"][-1] == "WAVE"                              # osc_mode Wave
    assert "lfo_rate" in syms(rt) and "lfo_div" not in syms(rt)
    seen |= set(syms(rt))
    p.controllers_dict["mod_sync"].set_value(1)
    p.controllers_dict["osc_mode"].set_value(0)
    rebuild(rt, host)
    assert "lfo_div" in syms(rt) and "lfo_rate" not in syms(rt)
    assert next(n for n in rt.nodes if n.props.get("sym") == "mod_dest").props["options"][-1] == "FM"
    seen |= set(syms(rt))
    assert all(len(g) <= 4 for g in rt.groups)
    inputs = {q["symbol"] for q in T.ttl_ports(DATA / "bazz_voice.ttl") if not q["out"]}
    assert inputs == seen                                                   # every input on some page


def test_formatters(bz):
    _, mod = bz
    assert mod.fmt_vca_env(0.015) == "GATE" and mod.fmt_vca_env(0.0168446) == "GATE"
    assert mod.fmt_vca_env(0.0169) == "17 ms" and mod.fmt_vca_env(2.5) == "2.50 s"
    new, old = proc().controllers_dict, proc("bazz_voice_0.2.ttl").controllers_dict
    # 0.3: the plugin's own units
    assert mod.fmt_level(-1.9382, new["level"]) == "-1.9 dB" and mod.fmt_level(-60, new["level"]) == "OFF"
    assert mod.fmt_level(0, new["level"]) == "+0.0 dB"
    assert mod.fmt_env_cv(12, new["env_cv"]) == "12.0 st" and mod.fmt_env_cv(48, new["env_cv"]) == "48.0 st"
    # 0.2: % converted as the plugin did
    assert mod.fmt_level(80, old["level"]) == "-1.9 dB" and mod.fmt_level(0, old["level"]) == "-inf"
    assert mod.fmt_env_cv(100, old["env_cv"]) == "48.0 st" and mod.fmt_env_cv(50, old["env_cv"]) == "12.0 st"
    assert mod.fmt_pan(0.2) == "C" and mod.fmt_pan(-40) == "L40" and mod.fmt_pan(100) == "R100"
    assert mod.fmt_hz(279.5) == "280" and mod.fmt_hz(17644) == "17.64k" and mod.fmt_hz(0.21) == "0.21"
    assert mod.fmt_s(0.0005) == "0.5 ms" and mod.fmt_s(0.098) == "98 ms"


def test_cutoff_handle_and_curve(bz):
    decl, mod = bz
    p = proc()
    rt, host = T.instance(decl, p, size=(800, 480))
    plot = next(n for n in rt.nodes if n.kind == "plot")
    before = rt.drawings[plot.id]
    h = rt.states[plot.id]["handles"][0]
    ptr = Pointer(rt)
    ptr.down(plot.rect[0] + h["x"], plot.rect[1] + h["y"])
    ptr.move(plot.rect[0] + h["x"], plot.rect[1] + plot.px(0, 1000)[1])
    ptr.up()
    assert p.controllers_dict["cutoff"].value == pytest.approx(1000, rel=0.05)
    assert rt.group == 0
    rebuild(rt, host)
    assert rt.drawings[plot.id] != before
    texts = [dict(st).get("text") for op, _, st in rt.drawings[plot.id] if op == "text"]
    assert any(t and t.startswith("PEAK 8.") for t in texts)               # 1 kHz + 3 oct


def test_live_outputs(bz):
    """0.3: the lamps, the amp env meter and the live cutoff follow the plugin's outputs"""
    decl, mod = bz
    p = proc()
    rt, host = T.instance(decl, p, size=(800, 480))
    meters = [n.props["monitor"] for n in rt.nodes if n.kind == "meter"]
    assert meters == ["mon_out_l", "mon_out_r", "mon_amp_env"]
    lamps = next(n for n in rt.nodes if n.kind == "canvas")
    plot = next(n for n in rt.nodes if n.kind == "plot")

    def texts(n):
        return [dict(st).get("text") for op, _, st in rt.drawings[n.id] if op == "text"]

    def roles(n):
        return [dict(st).get("color") for op, _, st in rt.drawings[n.id] if op == "rect"]

    assert texts(lamps) == ["ACCENT", "SLIDE", "GATE"] and roles(lamps) == ["panel"] * 3
    mons = p.engine.monitors
    mons.update(mon_accent_on=1, mon_gate_on=1, mon_slide_on=0, mon_amp_env=0.7, mon_cutoff_now=2500.0)
    rebuild(rt, host)
    assert roles(lamps) == ["warning", "panel", "active"]
    assert any(t == "NOW 2.50k" for t in texts(plot))
    mons.update(mon_accent_on=0, mon_gate_on=0, mon_slide_on=1, mon_cutoff_now=300.0)
    rebuild(rt, host)
    assert roles(lamps) == ["panel", "play", "panel"] and "NOW 300" in texts(plot)


def test_bazz_voice_0_2(bz):
    """A 0.2 build: no lamps, no amp env meter, no live cutoff (and its % units formatted)"""
    decl, mod = bz
    rt, host = T.instance(decl, proc("bazz_voice_0.2.ttl"), size=(800, 480))
    assert [n.props["monitor"] for n in rt.nodes if n.kind == "meter"] == ["mon_out_l", "mon_out_r"]
    assert not any(n.kind == "canvas" for n in rt.nodes)
    plot = next(n for n in rt.nodes if n.kind == "plot")
    assert not any(str(dict(st).get("text", "")).startswith("NOW") for op, _, st in rt.drawings[plot.id])


@pytest.mark.parametrize("ttl", ["bazz_voice.ttl", "bazz_voice_0.2.ttl"])
def test_uw_check(ttl):
    from uniwidgets import check
    rep = check.run(Path(__file__).resolve().parent.parent / "declarations" / "bazz_voice-zyngui.lv2",
                    str(DATA / ttl), quiet=True)
    assert rep.errors == [] and rep.warnings == []
