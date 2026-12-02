"""The AMYX declarations (biquad_eq, macro_osc, modal_res, am_reverb) on fake processors from the plugins'
TTLs: the EQ response against a direct RBJ computation, handles, the model browser (models.json
found on the LV2 path, relabelling, the switching state), the reverb's decay, zw.plugin_file."""

import cmath
import math
import sys
import types
from pathlib import Path

import pytest

import zynwidgets as zw
from zynwidgets import testing as T
from zynwidgets.core.gestures import Pointer

from test_declarations import load

DATA = Path(__file__).resolve().parent / "data" / "amyx"
URI = "https://github.com/hjanetzek/amyx/dsp/"


def proc(name):
    return T.processor_from_ports(name, T.ttl_ports(DATA / f"{name}.ttl"), uri=URI + name)


# biquad_eq: the response

def rbj(kind, f0, gain, q, fs):
    """b, a straight from the biquad_eq.c header (not normalized)"""
    f0 = min(f0, 0.45 * fs)
    w0 = 2 * math.pi * f0 / fs
    A = 10 ** (gain / 40)
    al = math.sin(w0) / (2 * q)
    cw = math.cos(w0)
    if kind == 0:
        return [1 + al * A, -2 * cw, 1 - al * A], [1 + al / A, -2 * cw, 1 - al / A]
    if kind == 1:
        return ([A * ((A + 1) - (A - 1) * cw + 2 * math.sqrt(A) * al), 2 * A * ((A - 1) - (A + 1) * cw),
                 A * ((A + 1) - (A - 1) * cw - 2 * math.sqrt(A) * al)],
                [(A + 1) + (A - 1) * cw + 2 * math.sqrt(A) * al, -2 * ((A - 1) + (A + 1) * cw),
                 (A + 1) + (A - 1) * cw - 2 * math.sqrt(A) * al])
    if kind == 2:
        return ([A * ((A + 1) + (A - 1) * cw + 2 * math.sqrt(A) * al), -2 * A * ((A - 1) + (A + 1) * cw),
                 A * ((A + 1) + (A - 1) * cw - 2 * math.sqrt(A) * al)],
                [(A + 1) - (A - 1) * cw + 2 * math.sqrt(A) * al, 2 * ((A - 1) - (A + 1) * cw),
                 (A + 1) - (A - 1) * cw - 2 * math.sqrt(A) * al])
    if kind == 3:
        return [(1 - cw) / 2, 1 - cw, (1 - cw) / 2], [1 + al, -2 * cw, 1 - al]
    return [(1 + cw) / 2, -(1 + cw), (1 + cw) / 2], [1 + al, -2 * cw, 1 - al]


def direct_db(kind, f0, gain, q, f, fs=48000.0):
    b, a = rbj(kind, f0, gain, q, fs)
    z = cmath.exp(-1j * 2 * math.pi * f / fs)
    return 20 * math.log10(abs((b[0] + b[1] * z + b[2] * z * z) / (a[0] + a[1] * z + a[2] * z * z)))


@pytest.fixture(scope="module")
def eq():
    return load("biquad_eq-zyngui.lv2", "biquad_eq")[1]


@pytest.mark.parametrize("kind", range(5))
@pytest.mark.parametrize("f0,gain,q", [(100, 6, 0.7071), (1000, -12, 2.0), (8000, 18, 0.1), (30000, 3, 10.0)])
def test_eq_response_matches_rbj(eq, kind, f0, gain, q):
    for fs in (48000.0, 44100.0):
        for f in (20, 63, 250, 1000, 4000, 12000, 19000):
            got = eq.mag_db(eq.coeffs(kind, f0, gain, q, rate=fs), f, rate=fs)
            assert got == pytest.approx(direct_db(kind, f0, gain, q, f, fs), abs=1e-6)


def test_eq_response_landmarks(eq):
    c = eq.coeffs(eq.PEAK, 1000, 9, 1.0)
    assert eq.mag_db(c, 1000) == pytest.approx(9, abs=1e-6)
    assert eq.mag_db(eq.coeffs(eq.LOW_PASS, 1000, 12, 2.0), 1000) == pytest.approx(20 * math.log10(2), abs=1e-6)
    assert eq.mag_db(eq.coeffs(eq.LOW_SHELF, 200, -10, 0.7071), 20) == pytest.approx(-10, abs=0.1)
    # f clamped to 0.45 x rate: 30 kHz is 21.6 kHz at 48 kHz
    assert eq.coeffs(eq.PEAK, 30000, 6, 1) == eq.coeffs(eq.PEAK, 21600, 6, 1)
    per, total = eq.response([(eq.PEAK, 1000, 6, 1), (eq.PEAK, 1000, 3, 1)], -2.0, [1000])
    assert total[0] == pytest.approx(7.0, abs=1e-6) and len(per) == 2


def test_eq_handles_and_bands(eq):
    decl, mod, _ = load("biquad_eq-zyngui.lv2", "biquad_eq")
    p = proc("biquad_eq")
    rt, host = T.instance(decl, p, size=(800, 480))
    assert [n.props["title"] for n in rt.nodes if n.kind == "section"] == ["BAND 1", "BAND 2", "BAND 3", "BAND 4", "OUT"]
    assert rt.groups[2] == ["band3_freq", "band3_gain", "band3_q", "band3_type"]
    plot = next(n for n in rt.nodes if n.kind == "plot")
    assert {"line", "polygon"} <= {op for op, *_ in rt.drawings[plot.id]}
    # drag handle 2: freq and gain; the tap selected band 2's group
    h = rt.states[plot.id]["handles"][1]
    ptr = Pointer(rt)
    ptr.down(plot.rect[0] + h["x"], plot.rect[1] + h["y"])
    tx, ty = plot.px(2000, 6)
    ptr.move(plot.rect[0] + tx, plot.rect[1] + ty)
    ptr.up()
    z = p.controllers_dict
    assert rt.group == 1
    assert z["band2_freq"].value == pytest.approx(2000, rel=0.02) and z["band2_gain"].value == pytest.approx(6, abs=0.3)
    # low pass: the handle moves on freq only, the band has no gain knob
    z["band2_type"].set_value(mod.LOW_PASS)
    rt.tick()
    plot = next(n for n in rt.nodes if n.kind == "plot")
    assert plot.handles[1].y is None
    assert rt.groups[1] == ["band2_freq", "band2_q", "band2_type"]
    # the curve follows the params
    before = rt.drawings[plot.id]
    z["band3_gain"].set_value(-12)
    host.clock.advance(1)
    rt.tick()
    assert rt.drawings[plot.id] != before


# macro_osc

@pytest.fixture
def mo(monkeypatch):
    decl, mod, _ = load("macro_osc-zyngui.lv2", "macro_osc")
    monkeypatch.setenv("LV2_PATH", str(DATA / "lv2"))
    monkeypatch.setattr(zw.core.bundle, "LV2_DIRS", ())
    zw.core.models._cache.clear()
    return decl, mod


def texts(rt, kind="canvas"):
    n = next(n for n in rt.nodes if n.kind == kind)
    return [dict(st).get("text") for op, _, st in rt.drawings[n.id] if op == "text"]


def test_macro_osc_browser_relabel_switching(mo):
    decl, mod = mo
    p = proc("macro_osc")
    p.controllers_dict["model"].set_value(3)
    rt, host = T.instance(decl, p, size=(800, 480))
    assert rt.w.bank == 0                                   # opens on the bank of the model in use
    labels = [n.props.get("label") for n in rt.nodes if n.kind == "fader"][:3]
    assert labels == ["PATCH", "MOD LEVEL", "ENV STRETCH"]        # the macros' "short"
    tab = next(n for n in rt.nodes if n.kind == "tabbar" and n.props.get("bind") == "bank")
    assert [t for t in tab.props["tabs"]] == ["EXTENDED", "CLASSIC", "NOISE & DRUMS"]   # models.json banks
    assert texts(rt)[0] == "Six-op FM, bank B" and "ACTIVE" in texts(rt)
    # tap "Additive" in the CLASSIC bank
    rt.press(tab.id, 1)
    rt.release()
    btn = next(n for n in rt.nodes if n.kind == "button" and n.props["label"] == "Additive")
    rt.press(btn.id)
    rt.release()
    assert p.controllers_dict["model"].value == 12
    p.engine.monitors["mon_model_active"] = 3                # the plugin hasn't switched yet
    host.clock.advance(1)
    rt.tick()
    assert [n.props.get("label") for n in rt.nodes if n.kind == "fader"][:3] == ["BUMPS", "HARMONIC", "BUMP SHAPE"]
    assert "Most prominent harmonic" in texts(rt)                # the macro's "text" in the info panel
    assert any(t and t.startswith("SWITCHING") for t in texts(rt))
    p.engine.monitors["mon_model_active"] = 12
    host.clock.advance(1)
    rt.tick()
    assert "ACTIVE" in texts(rt)
    # a model change from elsewhere (MIDI, a preset) shows its bank
    p.controllers_dict["model"].set_value(20)
    host.clock.advance(1)
    rt.tick()
    assert rt.w.bank == 2
    rt.w.page = 1
    rt.tick()
    assert {n.props.get("sym") for n in rt.nodes if n.props.get("sym")} == {"fm_amount", "timbre_mod", "morph_mod",
                                                                           "env_mode", "bend_range",
                                                                           "cv1_dest", "cv2_dest"}   # (a CV build)


def test_macro_osc_old_models_json(mo, monkeypatch):
    """models.json before banks / {"short", "text"}: plain strings, Plaits' banks of eight"""
    decl, mod = mo
    monkeypatch.setenv("LV2_PATH", str(DATA / "lv2-old"))
    p = proc("macro_osc")
    p.controllers_dict["model"].set_value(3)
    rt, host = T.instance(decl, p, size=(800, 480))
    assert [n.props.get("label") for n in rt.nodes if n.kind == "fader"][:3] == ["PATCH", "MODULATOR LEVEL",
                                                                                 "ENVELOPE TIME"]
    tab = next(n for n in rt.nodes if n.kind == "tabbar" and n.props.get("bind") == "bank")
    assert tab.props["tabs"] == [b for b, _ in mod.BANKS] and rt.w.bank == 0
    assert "Modulator level" in texts(rt)


def test_macro_osc_without_models_json(mo, monkeypatch):
    decl, mod = mo
    monkeypatch.setenv("LV2_PATH", str(DATA / "nowhere"))
    rt, host = T.instance(decl, proc("macro_osc"), size=(800, 480))
    assert [n.props.get("label") for n in rt.nodes if n.kind == "fader"][:3] == ["HARMONICS", "TIMBRE", "MORPH"]
    assert texts(rt)[0] == "VA"                              # the scale point label


def test_plugin_file_lilv_first(monkeypatch, tmp_path):
    (tmp_path / "x.lv2").mkdir()
    (tmp_path / "x.lv2" / "models.json").write_text("{}")

    class Plugins:
        def get_by_uri(self, uri):
            return types.SimpleNamespace(get_bundle_uri=lambda: f"file://{tmp_path}/x.lv2/") if uri == "u:x" else None

    world = types.SimpleNamespace(get_all_plugins=Plugins, new_uri=lambda s: s)
    monkeypatch.setitem(sys.modules, "zyngine.zynthian_lv2", types.SimpleNamespace(_world=world))
    assert zw.plugin_file("u:x", "models.json") == str(tmp_path / "x.lv2" / "models.json")
    monkeypatch.setenv("LV2_PATH", str(tmp_path))
    monkeypatch.setitem(sys.modules, "zyngine.zynthian_lv2", types.SimpleNamespace())
    assert zw.plugin_file("https://h/dsp/x", "models.json") == str(tmp_path / "x.lv2" / "models.json")
    assert zw.plugin_file("https://h/dsp/y", "models.json") is None


# modal_res

@pytest.fixture
def mr(monkeypatch):
    decl, mod, _ = load("modal_res-zyngui.lv2", "modal_res")
    monkeypatch.setenv("LV2_PATH", str(DATA / "lv2"))
    monkeypatch.setattr(zw.core.bundle, "LV2_DIRS", ())
    zw.core.models._cache.clear()
    return decl, mod


def test_modal_res_browser_relabel_switching(mr):
    decl, mod = mr
    p = proc("modal_res")
    rt, host = T.instance(decl, p, size=(800, 480))
    z = p.controllers_dict
    # both banks at once, no bank tabs
    assert not any(n.kind == "tabbar" and n.props.get("bind") == "bank" for n in rt.nodes)
    assert [n.props["label"] for n in rt.nodes if n.kind == "button"] == ["Modal", "Sympathet.", "String",
                                                                         "FM Voice", "Symp. Q", "Str+Verb"]
    assert {"BASIC", "EXTENDED"} <= {n.text for n in rt.nodes if n.kind == "label"}
    assert [n.props.get("label") for n in rt.nodes if n.kind == "fader"] == ["MATERIAL", "BRIGHTNESS", "DAMPING",
                                                                           "POSITION"]
    assert [n.props["monitor"] for n in rt.nodes if n.kind == "meter"] == ["mon_in_l", "mon_in_r", "mon_out_l",
                                                                       "mon_out_r"]
    t = texts(rt)
    assert t[0] == "Modal" and "ACTIVE" in t and "material and inharmonicity" in t     # "Structure: " dropped
    assert any(s and s.startswith("STRUM NOTES") for s in t)          # notes only via MIDI tools
    # tap FM Voice; the plugin lags
    btn = next(n for n in rt.nodes if n.kind == "button" and n.props["label"] == "FM Voice")
    rt.press(btn.id)
    rt.release()
    assert z["model"].value == 3
    p.engine.monitors["mon_model_active"] = 0
    host.clock.advance(1)
    rt.tick()
    assert [n.props.get("label") for n in rt.nodes if n.kind == "fader"] == ["RATIO", "MOD INDEX", "DECAY",
                                                                           "FEEDBACK"]
    assert any(s and s.startswith("SWITCHING") for s in texts(rt))
    p.engine.monitors["mon_model_active"] = 3
    host.clock.advance(1)
    rt.tick()
    assert "ACTIVE" in texts(rt)
    # the vertical stepper: + to Symp. Q (its chord shown), - back, and it wraps
    st = next(n for n in rt.nodes if n.kind == "stepper")
    rt.press(st.id, 1)
    rt.release()
    assert z["model"].value == 4
    z["chord"].set_value(4)
    z["strum"].set_value(1)
    z["coarse"].set_value(-5)
    host.clock.advance(1)
    rt.tick()
    t = texts(rt)
    assert "CHORD m7" in t and "ONSETS strike at G3" in t
    z["polyphony"].set_value(2)                                   # 4 voices: the entries are intervals
    host.clock.advance(1)
    rt.tick()
    assert "INTERVAL 4th" in texts(rt)
    z["polyphony"].set_value(0)
    for _ in range(2):
        rt.press(st.id, 1)
        rt.release()
    assert z["model"].value == 0


def test_modal_res_page2(mr):
    decl, mod = mr
    p = proc("modal_res")
    rt, host = T.instance(decl, p, size=(800, 480))
    rt.w.page = 1
    rt.tick()
    assert {n.props.get("sym") for n in rt.nodes if n.props.get("sym") and n.kind != "meter"} == {
        "polyphony", "note_mode", "stereo", "chord", "coarse", "bend_range", "input_gain", "level", "exciter", "strum"}
    chord = next(n for n in rt.nodes if n.props.get("sym") == "chord")
    assert chord.props["options"] == ["Oct", "5th", "sus4", "min", "min7", "min9", "min11", "6/9", "maj9", "maj7",
                                      "maj"]          # the TTL's labels, apart when upper-cased
    assert len(rt.groups) == 4
    p.controllers_dict["polyphony"].set_value(2)
    host.clock.advance(1)
    rt.tick()
    chord = next(n for n in rt.nodes if n.props.get("sym") == "chord")
    assert chord.props["options"] == ["-Oct", "maj2", "min3", "maj3", "4th", "5th", "maj6", "min7", "maj7", "Oct",
                                      "+-Oct"]


def test_modal_res_without_models_json(mr, monkeypatch):
    decl, mod = mr
    monkeypatch.setenv("LV2_PATH", str(DATA / "nowhere"))
    rt, host = T.instance(decl, proc("modal_res"), size=(800, 480))
    assert [n.props.get("label") for n in rt.nodes if n.kind == "fader"] == ["STRUCTURE", "BRIGHTNESS", "DAMPING",
                                                                           "POSITION"]
    assert [n.props["label"] for n in rt.nodes if n.kind == "button"][3] == "FM Voice"   # scale point labels


# am_reverb

def test_reverb_decay():
    decl, mod, _ = load("am_reverb-zyngui.lv2", "am_reverb")
    # krt twice per loop: at 0.7 the tail falls 2 x 3.1 dB per 0.483 s loop -> RT60 ~4.7 s
    assert mod.rt60(0.7) == pytest.approx(60 * mod.LOOP_S / (-40 * math.log10(0.7)), rel=1e-9)
    assert 4.5 < mod.rt60(0.7) < 4.9
    assert mod.rt60(0.7, 0.7, 8000) < mod.rt60(0.7, 0.7, 2000) < mod.rt60(0.7)
    assert mod.rt60(0.7, 1.0, 8000) == pytest.approx(mod.rt60(0.7))     # lowpass 1: open
    assert mod.AmReverb.fmt_lp(1.0) == "OPEN"
    p = proc("am_reverb")
    rt, host = T.instance(decl, p, size=(800, 480))
    assert any(t and t.startswith("LOW  4.") for t in texts(rt, "plot"))
    p.controllers_dict["time"].set_value(0.9)
    host.clock.advance(1)
    rt.tick()
    assert any(t and t.startswith("LOW  1") for t in texts(rt, "plot"))


def test_modal_res_strum_hint_follows_the_midi_routing(mr):
    """The Notes hint warns only when the chain routes no MIDI to the effect (Widget.midi_fed)"""
    decl, mod = mr
    p = proc("modal_res")
    p.engine.jackname = "AMYX_Modal_Resonator-01"
    rt, host = T.instance(decl, p, size=(800, 480))
    z = p.controllers_dict

    def step(strum):
        z["strum"].set_value(strum)
        host.clock.advance(1)
        rt.tick()

    def hint():
        step(1)         # the panel redraws when a value it read changes
        step(0)
        return next(s for s in texts(rt) if s and s.startswith("STRUM NOTES"))

    assert "need MIDI routed" in hint()                       # no chain: unknown
    p.chain = types.SimpleNamespace(midi_routes={p.engine.jackname: []})
    assert "no MIDI reaches" in hint()                        # routed nothing
    p.chain.midi_routes[p.engine.jackname] = ["ZynMidiRouter:ch1_out"]
    assert "played by the chain's notes" in hint()            # routed: no warning
