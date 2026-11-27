"""The eDrumSynth port: sections per engine (pure), and the model with a fake processor from
the plugin's TTL (mdt-lv2's edrumsynth.lv2: EDRUMSYNTH_TTL or ~/bastel/cynthian/lv2; skipped
without it or PySide6)."""

import os
import types

import pytest

from zynthian_widgets_qt import ports
from zynthian_widgets_qt.ports.edrumsynth import logic as L

TTL = os.environ.get("EDRUMSYNTH_TTL", os.path.expanduser(
    "~/bastel/cynthian/lv2/lxrdrums/edrumsynth.lv2/edrumsynth.ttl"))


def test_sections_follow_the_engine():
    titles = lambda page, slot, eng: [t for t, _ in L.sections(page, slot, eng)]
    assert titles(1, 0, L.DRUM) == ["TRANSIENT", "MOD EG", "FM", "LFO"]
    assert titles(1, 3, L.SNARE) == ["TRANSIENT", "MOD EG", "NOISE", "LFO"]
    assert titles(1, 5, L.HAT) == ["TRANSIENT", "MOD OSC", "MOD WAVE", "LFO"]
    assert all(len(items) <= 4 for p in range(3) for s in range(6) for e in range(4)
               for _, items in L.sections(p, s, e))
    hh = dict(L.sections(0, 5, L.HAT, present={"hh_ampeg_attack", "hh_ampeg_decay_closed",
                                                "hh_ampeg_decay_open", "hh_ampeg_slope"}))
    assert [s for s, _ in hh["AMP EG"]] == ["hh_ampeg_attack", "hh_ampeg_decay_closed",
                                             "hh_ampeg_decay_open", "hh_ampeg_slope"]


def test_audition_channel():
    assert L.audition_chan(0, 3) == 3
    assert L.audition_chan(0, None) == 9 and L.audition_chan(0, 0xFFFF) == 9
    assert L.audition_chan(1, 3) == 9


def test_registry():
    proc = types.SimpleNamespace(engine=types.SimpleNamespace(plugin_url=L.PLUGIN_URI))
    assert ports.find(proc) == "edrumsynth"


@pytest.fixture
def model():
    pytest.importorskip("PySide6")
    if not os.path.isfile(TTL):
        pytest.skip("edrumsynth.ttl not found")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QCoreApplication
    import fakes
    from zynthian_widgets_qt import adapter
    QCoreApplication.instance() or QCoreApplication([])
    proc = fakes.Processor("eDrumSynth", TTL)
    proc.engine = fakes.Engine("eDrumSynth", {})
    m = ports.create("edrumsynth", adapter.ControlAdapter(fakes.Backend(proc)))
    m.set_processor(proc)
    return m, proc


def test_model_pages_voices_and_touch(model):
    m, proc = model
    cd = proc.controllers_dict
    assert [s["title"] for s in m.layout] == ["MIX", "OSC", "AMP EG", "FILTER"]
    assert m.state["engines"] == ["DRUM", "DRUM", "DRUM", "SNARE", "CYMBAL", "HIHAT"]
    m.setFraction("bd_mix_volume", 0.5)
    assert cd["bd_mix_volume"].value == 64 and m.state["values"]["bd_mix_volume"]["f"] > 0.49
    m.setFraction("bd_filter_cutoff", 0.0)
    assert m.state["group"] == 3
    m.cuia("arrow_down")
    assert m.state["voice"] == 1 and m.layout[0]["controls"][1]["sym"] == "t1_mix_volume"
    m.setPage(1)
    assert [s["title"] for s in m.layout][2] == "FM"
    m.choose("t1_mix_engine", 1)          # the slot's engine -> the MOD page follows
    assert [s["title"] for s in m.layout][2] == "NOISE"
    m.setPage(2)
    m.setMidiMode(1)
    m.toggleLxrCc()
    assert m.state["midiMode"] == 1 and m.state["lxrCc"] is True
    assert m.zynpot(0, 1) is True


def test_kind():
    z = lambda **kw: types.SimpleNamespace(**kw)
    assert L.kind(z(is_toggle=True, labels=["off", "on"])) == "toggle"
    assert L.kind(z(is_toggle=True, labels=["Mix", "Replace"])) == "select"
    assert L.kind(z(is_toggle=False, labels=list("abcdef"))) == "step"
    assert L.kind(z(is_toggle=False, labels=None)) == "slider"
