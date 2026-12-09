"""uniwidgets.standalone: the ParamModel adapters (set / get round trips, notify from threads, echo
suppression, monitors to the runtime, notes), the per-instance sample rate and files and their
process-wide fallbacks, the host buttons dropped, the TTL reader on bundles, the declaration
lookup, jalv's console dialects, and (with PySide6) WidgetPage offscreen in each theme."""

import json
import threading
import time
from pathlib import Path

import pytest

import uniwidgets as zw
from uniwidgets import standalone as zs
from uniwidgets import testing as T
from uniwidgets.standalone import lv2

DATA = Path(__file__).resolve().parent / "data" / "amyx"
URI = "https://github.com/hjanetzek/amyx/dsp/"


def model(name="macro_osc", cls=zs.BaseParamModel, **kw):
    return cls(URI + name, name, zs.ports_from_ttl(DATA / f"{name}.ttl"), **kw)


class Recording(zs.BaseParamModel):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.sent, self.notes = [], []

    def set(self, symbol, value):
        super().set(symbol, value)
        self.sent.append((symbol, value))

    def note(self, on, note, vel, chan):
        self.notes.append((on, note, vel, chan))


def test_ports_and_zctrls():
    m = model()
    p = zs.ParamProcessor(m)
    assert isinstance(m, zs.ParamModel)
    outs = {q.symbol for q in m.ports() if q.output}
    assert "mon_model_active" in outs and "mon_model_active" not in p.controllers_dict
    z = p.controllers_dict["model"]
    assert z.is_integer and z.labels and len(z.labels) == len(z.ticks)
    assert z.value == m.get("model") and z.group_symbol == z.group_name
    assert p.engine.plugin_url == URI + "macro_osc" and p.get_ctrl_screens()


def test_set_get_round_trip_and_notify():
    m = model(cls=Recording)
    p = zs.ParamProcessor(m)
    z = p.controllers_dict["level"]
    z.set_value(0.25)                       # a user change: sent, cached
    assert m.sent == [("level", 0.25)] and m.get("level") == 0.25
    z.set_value(0.25)                       # unchanged: not sent again
    z.set_value(5.0)                        # clamped to the port's range
    assert m.sent[-1] == ("level", z.value_max)
    # the backend's change from another thread: applied on sync, not sent back
    z.user_t = 0.0
    t = threading.Thread(target=m.changed, args=("level", 0.5))
    t.start()
    t.join()
    assert z.value == z.value_max
    p.sync()
    assert z.value == 0.5 and m.sent[-1] == ("level", z.value_max)
    # an echo right after a user change is ignored
    z.set_value(0.7)
    p.notify("level", 0.1)
    p.sync()
    assert z.value == 0.7
    time.sleep(0.31)
    p.notify("level", 0.1)
    p.sync()
    assert z.value == 0.1


MON_DECL = '''
import uniwidgets as zw
class W(zw.Widget):
    monitor_hz = 100
    seen = []
    def build(self):
        return zw.Row(zw.Fader("level"), zw.Meter("mon_out_l"), zw.Pad("A", note=60, vel=90))
    @zw.on_monitor("mon_model_active")
    def act(self, sym, v):
        self.seen.append(v)
'''


def decl_from(src):
    ns = {}
    exec(src, ns)
    return ns["W"]


def test_monitors_and_notes_through_the_runtime():
    W = decl_from(MON_DECL)
    m = model(cls=Recording, midi_chan=3)
    p = zs.ParamProcessor(m)
    rt, host = T.instance(W, p)
    host.control = zs.StandaloneControl(p)
    host.send_note = host.control.zw_send_note
    m.mons["mon_model_active"] = 4.0
    host.clock.advance(1)
    rt.tick()
    assert rt.w.seen[-1] == 4.0
    p.notify_monitors({"mon_model_active": 6.0})    # pushed values win over the polled ones
    host.clock.advance(1)
    rt.tick()
    assert rt.w.seen[-1] == 6.0
    pad = next(n for n in rt.nodes if n.kind == "pad")
    rt.press(pad.id)
    rt.release(pad.id)
    assert m.notes == [(True, 60, 90, 3), (False, 60, 0, 3)]


def test_demo_model_follows_and_moves():
    m = model(cls=zs.DemoModel)
    m.follow_sec = 0.0
    m.set("model", 5)
    mons = m.monitors()
    assert mons["mon_model_active"] == 5
    assert m.follow == {"mon_model_active": "model"}


def test_sample_rate_per_instance_and_fallbacks(monkeypatch):
    W = decl_from(MON_DECL)
    a = zs.ParamProcessor(model(rate=44100.0))
    b = zs.ParamProcessor(model())
    ra, _ = T.instance(W, a)
    rb, _ = T.instance(W, b)
    assert ra.w.sample_rate() == 44100.0
    assert rb.w.sample_rate() == 48000.0 and zw.sample_rate() == 48000.0
    try:
        zw.set_sample_rate(96000)
        assert rb.w.sample_rate() == 96000.0 and ra.w.sample_rate() == 44100.0
        assert zw.sample_rate() == 96000.0
    finally:
        zw.set_sample_rate(None)
    assert zw.sample_rate(22050.0) == 22050.0


def test_plugin_file_per_instance_and_resolver(tmp_path, monkeypatch):
    monkeypatch.setenv("LV2_PATH", str(tmp_path / "none"))
    monkeypatch.setattr(zw.core.bundle, "LV2_DIRS", ())
    da, db = tmp_path / "a", tmp_path / "b"
    for d, name in ((da, "HOST"), (db, "BOARD")):
        d.mkdir()
        (d / "models.json").write_text(json.dumps({"port": "model", "models": [
            {"value": 0, "name": name, "short": name, "bank": 0}], "banks": [{"name": name, "first": 0, "count": 1}]}))
    W = decl_from(MON_DECL)
    a = zs.ParamProcessor(model(bundle_dir=da))
    b = zs.ParamProcessor(model(bundle_dir=db))
    ra, _ = T.instance(W, a)
    rb, _ = T.instance(W, b)
    assert ra.w.plugin_file("models.json") == str(da / "models.json")
    assert rb.w.plugin_file("models.json") == str(db / "models.json")
    # the models cache is per file: a host and a board instance keep their own catalogues
    from uniwidgets.core.models import load_models
    assert load_models(URI + "macro_osc", path=ra.w.plugin_file("models.json"))[0][0]["name"] == "HOST"
    assert load_models(URI + "macro_osc", path=rb.w.plugin_file("models.json"))[0][0]["name"] == "BOARD"
    # no instance file: the process-wide resolver, then nothing
    c = zs.ParamProcessor(model())
    rc, _ = T.instance(W, c)
    assert rc.w.plugin_file("models.json") is None and zw.plugin_file(URI + "macro_osc", "models.json") is None
    try:
        zw.set_file_resolver(lambda uri, name: str(db / name) if uri.endswith("macro_osc") else None)
        assert rc.w.plugin_file("models.json") == str(db / "models.json")
        assert zw.plugin_file(URI + "macro_osc", "models.json") == str(db / "models.json")
    finally:
        zw.set_file_resolver(None)


def test_host_tools_dropped():
    from test_declarations import load
    decl, _, _ = load("macro_osc-zyngui.lv2", "macro_osc")
    p = zs.ParamProcessor(model())
    rt, _ = T.instance(decl, p)
    assert {"native", "learn", "options"} <= {n.kind for n in rt.nodes}
    tabs_with = next(n for n in rt.nodes if n.kind == "tabbar").rect[2]
    from uniwidgets.core.runtime import Instance
    rt2 = Instance(decl, T.RecordingHost(zs.StandaloneControl(p)), host_tools=False)
    rt2.resize(590, 440)
    rt2.set_processor(p)
    rt2.show()
    kinds = [n.kind for n in rt2.nodes]
    assert not {"native", "learn", "options"} & set(kinds)
    assert next(n for n in rt2.nodes if n.kind == "tabbar").rect[2] > tabs_with


def test_bundle_info_prefixed_and_multi(tmp_path):
    b = tmp_path / "two.lv2"
    b.mkdir()
    (b / "manifest.ttl").write_text('''@prefix lv2: <http://lv2plug.in/ns/lv2core#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix ex: <http://example.org/two#> .
ex:mono a lv2:Plugin ; lv2:binary <two.so> ; rdfs:seeAlso <two.ttl> .
ex:stereo a lv2:Plugin ; lv2:binary <two.so> ; rdfs:seeAlso <two.ttl> .
''')
    port = '''lv2:port [ a lv2:InputPort, lv2:ControlPort ; lv2:index 0 ; lv2:symbol "{s}" ; lv2:name "{s}" ;
        lv2:default 0.5 ; lv2:minimum 0 ; lv2:maximum 1 ]'''
    (b / "two.ttl").write_text(f'''@prefix lv2: <http://lv2plug.in/ns/lv2core#> .
@prefix doap: <http://usefulinc.com/ns/doap#> .
@prefix ex: <http://example.org/two#> .
ex:mono a lv2:Plugin ; doap:name "Two Mono" ; {port.format(s="gain")} .
ex:stereo a lv2:Plugin ; doap:name "Two Stereo" ; {port.format(s="width")} , [ a lv2:OutputPort, lv2:ControlPort ;
        lv2:index 1 ; lv2:symbol "level" ; lv2:name "Level" ; lv2:minimum -60 ; lv2:maximum 0 ] .
''')
    uri, name, ports = zs.bundle_info(b)
    assert uri == "http://example.org/two#mono" and name == "Two Mono" and [p.symbol for p in ports] == ["gain"]
    uri, name, ports = zs.bundle_info(b, "http://example.org/two#stereo")
    assert name == "Two Stereo" and [(p.symbol, p.output) for p in ports] == [("width", False), ("level", True)]
    assert lv2.find_bundle("http://example.org/two#stereo", [tmp_path]) == str(b)


def test_find_declaration():
    path = zs.find_declaration(URI + "macro_osc")
    assert path and path.endswith("zynthian_widget_macro_osc.py")
    assert zs.load_declaration(path).__name__
    assert zs.find_declaration("http://example.org/none") is None


def test_lv2_console_dialects():
    m = lv2.Lv2Model(URI + "macro_osc", "macro_osc", zs.ports_from_ttl(DATA / "macro_osc.ttl"))
    p = zs.ParamProcessor(m)
    m._parse("#CTR> 0#model=7.000000")
    m._parse("#MON> 13#mon_model_active=7.000000")
    assert m.dialect == "zynthian" and m.get("model") == 7.0 and m.monitors()["mon_model_active"] == 7.0
    p.sync()
    assert p.controllers_dict["model"].value == 7.0
    s = lv2.Lv2Model(URI + "macro_osc", "macro_osc", zs.ports_from_ttl(DATA / "macro_osc.ttl"))
    s._parse("> > mon_model_active = 3.000000")
    s._parse("level = 0.300000")
    assert s.dialect == "stock" and s.monitors()["mon_model_active"] == 3.0 and s.get("level") == 0.3
    s._parse("error: invalid command")
    assert s.set("level", 0.5) is None      # no process: nothing written, no error


def test_generic_page():
    from uniwidgets.standalone.generic import generic_widget
    m = model()
    syms = [q.symbol for q in m.ports() if not q.output]
    W = generic_widget("Macro Osc", syms)
    rt, _ = T.instance(W, zs.ParamProcessor(m))
    assert any(n.kind == "tabbar" for n in rt.nodes)
    assert {n.props.get("sym") for n in rt.nodes} >= set(syms[:8])


# Qt

def _page(app, ctl, theme, size=(590, 440)):
    from PySide6.QtCore import QUrl
    from PySide6.QtQuick import QQuickView
    from uniwidgets.qt import render
    v = QQuickView()
    zs.register_qml(v.engine())
    v.setResizeMode(QQuickView.SizeRootObjectToView)
    v.resize(*size)
    v.setInitialProperties({"controller": ctl, "theme": theme})
    v.setSource(QUrl.fromLocalFile(str(zs.WIDGET_PAGE)))
    assert not v.errors(), [e.toString() for e in v.errors()]
    v.show()
    for _ in range(3):
        render.settle()
        ctl.refresh()
    return v


@pytest.mark.parametrize("theme,bg", [("tk", "#000000"), ("classic", "#101418"), ("enterprise", "#0d0c10")])
def test_widget_page_themes(theme, bg, tmp_path):
    pytest.importorskip("PySide6")
    import os
    from uniwidgets.qt import render
    app = render.app()
    from test_declarations import load
    decl, _, _ = load("biquad_eq-zyngui.lv2", "biquad_eq")
    m = model("biquad_eq", cls=Recording)
    ctl = zs.WidgetController(decl, m)
    v = _page(app, ctl, theme)
    img = render.grab(v, os.path.join(os.environ["UW_SHOTS"], f"standalone-{theme}.png") if os.environ.get("UW_SHOTS") else None)
    assert img.width() == 590
    # the plot's background is the theme's widgetBackground
    plot = next(n for n in ctl.runtime.nodes if n.kind == "plot")
    x, y, w, h = plot.rect
    colors = {img.pixelColor(int(x + w * f), int(y + h * 0.95)).name() for f in (0.13, 0.37, 0.63, 0.87)}
    assert bg in colors
    # a user change through the slots QML calls reaches the model
    nid = ctl.runtime.by_sym["out_gain"][0]
    ctl.declModel.setFraction(nid, 0.75)
    assert m.sent and m.sent[-1][0] == "out_gain"
    ctl.close()


def test_two_pages_one_scene():
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QUrl
    from PySide6.QtQuick import QQuickView
    from uniwidgets.qt import render
    render.app()
    from test_declarations import load
    decl, _, _ = load("biquad_eq-zyngui.lv2", "biquad_eq")
    a, b = model("biquad_eq", cls=Recording), model("biquad_eq", cls=Recording, rate=44100.0)
    ca, cb = zs.WidgetController(decl, a), zs.WidgetController(decl, b)
    qml = '''import QtQuick
import UniWidgets.Standalone 1.0
Row {
    width: 1180; height: 440
    WidgetPage { objectName: "a"; width: 590; height: 440; controller: ca; theme: "enterprise" }
    WidgetPage { objectName: "b"; width: 590; height: 440; controller: cb; theme: ThemeClassic {} }
}'''
    v = QQuickView()
    zs.register_qml(v.engine())
    v.rootContext().setContextProperty("ca", ca)
    v.rootContext().setContextProperty("cb", cb)
    from PySide6.QtQml import QQmlComponent
    comp = QQmlComponent(v.engine())
    comp.setData(qml.encode(), QUrl.fromLocalFile("/standalone_test.qml"))
    root = comp.create(v.rootContext())
    assert root is not None, [e.toString() for e in comp.errors()]
    render.settle()
    ca.refresh()
    cb.refresh()
    ca.declModel.setFraction(ca.runtime.by_sym["out_gain"][0], 0.9)
    assert a.sent and not b.sent
    assert ca.runtime.w.sample_rate() == 48000.0 and cb.runtime.w.sample_rate() == 44100.0
    root.deleteLater()


def test_midi_sources_default_and_patterns():
    from uniwidgets.standalone.lv2 import midi_sources
    outs = ["Midi-Bridge:Midi Through: Port-0 (capture)",
            "Midi-Bridge:Virtual Raw MIDI 5-1:VirMIDI 5-1 (capture)",
            "Midi-Bridge:VMPK Output:out (capture)",
            "Midi-Bridge:My Kontrol M32: My Kontrol Keys (capture)",
            "Midi-Bridge:My Kontrol M32: My Kontrol Keys (playback)",
            "zw_other:midi_out",
            "zw_me:midi_out",
            "Firefox:output_FL",
            "bluez_midi.server:out"]
    assert midi_sources(outs, "", exclude="zw_me") == [
        "Midi-Bridge:VMPK Output:out (capture)", "Midi-Bridge:My Kontrol M32: My Kontrol Keys (capture)"]
    assert midi_sources(outs, "kontrol", exclude="zw_me") == ["Midi-Bridge:My Kontrol M32: My Kontrol Keys (capture)"]
    # a pattern may pick what the default leaves out
    assert midi_sources(outs, "virmidi 5-1, vmpk", exclude="zw_me") == [
        "Midi-Bridge:Virtual Raw MIDI 5-1:VirMIDI 5-1 (capture)", "Midi-Bridge:VMPK Output:out (capture)"]


def test_midi_report_marks_and_values():
    from uniwidgets.standalone.lv2 import midi_report
    outs = ["Midi-Bridge:Midi Through: Port-0 (capture)", "Midi-Bridge:VMPK Output:out (capture)",
            "Midi-Bridge:My Kontrol M32: My Kontrol Keys (capture)"]
    lines = midi_report(outs, linked=["Midi-Bridge:VMPK Output:out (capture)"], exclude="zw_me")
    assert lines[0].lstrip().startswith("- Midi Through: Port-0") and "--midi 'Midi Through: Port-0'" in lines[0]
    assert lines[1].lstrip().startswith("* VMPK Output:out") and "--midi 'VMPK Output:out'" in lines[1]
    assert lines[2].split()[0] == "My" and "--midi 'My Kontrol M32: My Kontrol Keys'" in lines[2]


def test_free_jack_name():
    from uniwidgets.standalone.lv2 import free_name
    assert free_name("zw_eq", {"system"}) == "zw_eq"
    assert free_name("zw_eq", {"zw_eq"}) == "zw_eq_2"
    assert free_name("zw_eq", {"zw_eq", "zw_eq_2"}) == "zw_eq_3"


def test_old_qml_module_name():
    """ZynWidgets.Standalone, the module's old name, still imports (the alias period)"""
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QUrl
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from uniwidgets.qt import render
    render.app()
    engine = QQmlEngine()
    zs.register_qml(engine)
    comp = QQmlComponent(engine)
    comp.setData(b"import QtQuick\nimport ZynWidgets.Standalone 1.0\nThemeClassic {}\n",
                 QUrl.fromLocalFile("/standalone_old_name.qml"))
    root = comp.create()
    assert root is not None, [e.toString() for e in comp.errors()]
    root.deleteLater()
