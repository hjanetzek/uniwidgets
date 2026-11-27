"""Manual Qt/QML ports of third-party widgets, chosen over the Tk shim by plugin URI.

A port is a package here with a model (a QObject: ports.base.PortModel) and a QML file; the
reusable QML pieces are in components/. The view (qt/view.py) asks find(processor) before it
loads the Tk widget: a port registered for the processor's plugin URI wins.

ZYNTHIAN_QT_WIDGET_PORTS chooses (for comparisons with the shim):
  unset or "1": every port; "0": none (the shim shows the Tk widgets);
  a list ("eka_q4,eka_echo"): only those; "-eka_press": all but those.

Ports of dmtry3's Eka widgets (dmtry3/zynthian-eka, GPL-3.0-or-later, "Eka by dmtry3"):
reimplementations of their function in QML; the DSP-mirroring math (transfer curve, biquads)
follows the Eka widgets and plugin sources. The KR-106 port follows Nicola Sulas' (Nicolaz71)
Ultramaster KR-106 UI (GPL-3.0-or-later): its tables are copied, its drawing is replaced by the
generic components. GPL-3.0-or-later as the rest of this package, except the eDrumSynth port
(edrumsynth/: GPL-3.0-only, as mdt-lv2's eDrumSynth, the LXR drum engine it shows)."""

import importlib
import logging
import os
from pathlib import Path

EKA = "http://dmtry3.github.io/zynthian-eka/"

# plugin URI -> port name (a package here, with model.Model and the QML file QML)
REGISTRY = {
    EKA + "press": "eka_press",
    EKA + "q4": "eka_q4",
    EKA + "echo": "eka_echo",
    "https://kayrock.org/kr106": "kr106",
    "https://github.com/hjanetzek/mdt-lv2/edrumsynth": "edrumsynth",
}

_modules = {}


def enabled(name):
    v = os.environ.get("ZYNTHIAN_QT_WIDGET_PORTS", "").strip()
    if v in ("", "1"):
        return True
    if v == "0":
        return False
    names = [n.strip() for n in v.split(",") if n.strip()]
    if all(n.startswith("-") for n in names):
        return ("-" + name) not in names
    return name in names


def plugin_uri(processor):
    engine = getattr(processor, "engine", None)
    return getattr(engine, "plugin_url", None) or (getattr(engine, "eng_info", None) or {}).get("URL")


def find(processor):
    """The port name for the processor's plugin, None if there is none (or it is disabled)"""
    name = REGISTRY.get(plugin_uri(processor) or "")
    return name if name and enabled(name) else None


def module(name):
    """The port's model module (imported once)"""
    if name not in _modules:
        _modules[name] = importlib.import_module(f"{__name__}.{name}.model")
    return _modules[name]


def qml_path(name):
    return str(Path(__file__).resolve().parent / name / module(name).QML)


def create(name, control, parent=None):
    try:
        return module(name).Model(control, parent)
    except Exception as e:
        logging.exception(f"Widget port {name}: {e}")
        return None
