# SPDX-License-Identifier: GPL-3.0-or-later
"""The Qt backend: declarations drawn natively in the Qt UI (DeclView.qml over a DeclModel), found
by the shim's view before it would load a widget module on the tkinter stand-in."""

import importlib.util
import logging
import os
from pathlib import Path

from uniwidgets.core.bundle import uses_library

QML_DIR = Path(__file__).resolve().parent / "qml"
DECL_QML = QML_DIR / "DeclView.qml"
# the QML module of the C++-side types (ZwCanvas, ZwImage, the shim's TkCanvas)
QML_URI = "UniWidgets"

_decls = {}     # module path -> ((mtime_ns, size), declaration class or None)


def register_qml():
    from PySide6.QtQml import qmlRegisterType
    from uniwidgets.qt.canvas import ZwCanvas
    from uniwidgets.qt.image import ZwImage
    qmlRegisterType(ZwCanvas, QML_URI, 1, 0, "ZwCanvas")
    qmlRegisterType(ZwImage, QML_URI, 1, 0, "ZwImage")


def _stamp(path):
    st = os.stat(path)
    return st.st_mtime_ns, st.st_size


def find_declaration(path):
    """The zw.Widget class a widget module declares, None if it is a plain Tk widget (cheap: a
    module that doesn't import uniwidgets isn't imported here). Reloaded when the file changes."""
    if not path:
        return None
    try:
        stamp = _stamp(path)
    except OSError:
        return None
    hit = _decls.get(path)
    if hit is not None and hit[0] == stamp:
        return hit[1]
    decl = None
    try:
        text = Path(path).read_text(errors="replace")
    except OSError:
        text = ""
    if uses_library(text):
        try:
            from uniwidgets.core.widget import declaration
            name = Path(path).stem
            spec = importlib.util.spec_from_file_location(f"uniwidgets_decl.{name}", path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            decl = declaration(getattr(mod, name, None)) or declaration(mod)
        except Exception as e:
            logging.exception(f"uniwidgets: can't load the declaration {path}: {e}")
            decl = None
    _decls[path] = (stamp, decl)
    return decl


def create_model(decl, control, parent=None):
    from uniwidgets.qt.model import DeclModel
    try:
        return DeclModel(decl, control, parent)
    except Exception as e:
        logging.exception(f"uniwidgets {decl.__name__}: {e}")
        return None
