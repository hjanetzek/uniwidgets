# SPDX-License-Identifier: GPL-3.0-or-later
"""zynwidgets outside zynthian: any declaration against a ParamModel (an LV2 plugin through jalv,
a board over SysEx, fakes), shown by WidgetPage.qml in any PySide6 QML app. See docs/standalone.md.

The parameter model and adapters need no Qt; WidgetController and register_qml load PySide6 when
first used. The LV2 backend is zynwidgets.standalone.lv2, the runner `python -m zynwidgets.standalone`."""

from zynwidgets.standalone.params import (  # noqa: F401
    PortInfo, ParamModel, BaseParamModel, ParamProcessor, ParamZctrl, StandaloneControl, Zctrl,
    ports_from_ttl, ports_from_lilv, bundle_info)
from zynwidgets.standalone.declarations import find_declaration, load_declaration, widget_dirs  # noqa: F401
from zynwidgets.standalone.demo import DemoModel  # noqa: F401

_QT = ("WidgetController", "register_qml", "QML_IMPORT_DIR", "WIDGET_PAGE")


def __getattr__(name):
    if name in _QT:
        from zynwidgets.standalone import qt
        return getattr(qt, name)
    if name == "lv2":
        import importlib
        return importlib.import_module("zynwidgets.standalone.lv2")
    raise AttributeError(name)
