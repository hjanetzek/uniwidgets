# SPDX-License-Identifier: GPL-3.0-or-later
"""The Qt side of zynwidgets.standalone: WidgetController (one per plugin instance: the adapters, the
runtime's DeclModel, the tick) and register_qml (the QML types and the ZynWidgets.Standalone module)."""

from pathlib import Path

from PySide6.QtCore import QObject, Property, Signal, Slot

from zynwidgets.standalone.params import ParamProcessor, StandaloneControl

QML_IMPORT_DIR = Path(__file__).resolve().parent / "qml"     # holds ZynWidgets/Standalone/qmldir
WIDGET_PAGE = QML_IMPORT_DIR / "ZynWidgets" / "Standalone" / "WidgetPage.qml"

_registered = False


def register_qml(engine=None):
    """The QML types zynwidgets needs (once per process), and with a QQmlEngine the import path of
    `import ZynWidgets.Standalone 1.0` (per engine). Call before loading QML that uses them"""
    global _registered
    if not _registered:
        from zynwidgets import qt as zwqt
        zwqt.register_qml()
        _registered = True
    if engine is not None and str(QML_IMPORT_DIR) not in engine.importPathList():
        engine.addImportPath(str(QML_IMPORT_DIR))


class WidgetController(QObject):
    """A declaration on a ParamModel: the ParamProcessor and StandaloneControl adapters and the
    DeclModel for WidgetPage / DeclView. GUI thread only (the backend talks to processor.notify)"""

    closed = Signal()

    def __init__(self, decl, model, parent=None, host_tools=False, page_size=4):
        super().__init__(parent)
        from zynwidgets.qt.model import DeclModel
        self.decl = decl
        self.model = model
        self.processor = ParamProcessor(model, page_size=page_size)
        self.control = StandaloneControl(self.processor)
        self._decl = DeclModel(decl, self.control, self, host_tools=host_tools)
        self._decl.set_processor(self.processor)

    @Property(QObject, constant=True)
    def declModel(self):
        return self._decl

    @Property(str, constant=True)
    def title(self):
        return str(getattr(self.decl, "title", "") or self.model.name)

    @property
    def runtime(self):
        return self._decl.rt

    @Slot()
    def refresh(self):
        """One tick: the backend's notified values, then the runtime (values, monitors, drawings)"""
        self.processor.sync()
        self._decl.refresh()

    @Slot(int, int, result=bool)
    def zynpot(self, i, d):
        """Encoder knob i (0..3) by d steps: the selected group's control i"""
        return bool(self._decl.zynpot(i, d))

    @Slot()
    def close(self):
        self._decl.hide()
        f = getattr(self.model, "close", None)
        if callable(f):
            f()
        self.closed.emit()
