# SPDX-License-Identifier: GPL-3.0-or-later
"""The escape hatch on Qt: a node's display list is diffed onto a recording canvas of the shim
(the tkinter stand-in) and painted by the shim's Painter into one QQuickPaintedItem."""

from PySide6.QtCore import QObject, Property, Signal, Slot
from PySide6.QtGui import QPainter
from PySide6.QtQuick import QQuickPaintedItem

from uniwidgets.shim import fonts
from uniwidgets.shim import tk as _tk
from uniwidgets.shim.qt.painter import Painter

_painter = None


def new_store():
    if not isinstance(fonts.backend(), fonts.QtMetrics):
        fonts.set_backend(fonts.QtMetrics())
    return _tk.Canvas(None)


class ZwCanvas(QQuickPaintedItem):
    """Paints node `nid` of a DeclModel (QML: ZwCanvas { model: ...; nid: ... })"""
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._model = None
        self._nid = -1
        self.setAntialiasing(True)

    @Slot(int)
    def _on_drawn(self, i):
        # (a Slot: a Qt connection to the item itself; a plain method's connection went away with
        # the item's Python wrapper, and a canvas didn't repaint on monitor changes)
        if i == self._nid:
            self.update()

    def getModel(self):
        return self._model

    def setModel(self, m):
        if m is self._model:
            return
        if self._model is not None:
            try:
                self._model.drawn.disconnect(self._on_drawn)
            except (RuntimeError, TypeError):
                pass
        self._model = m
        if m is not None:
            m.drawn.connect(self._on_drawn)
        self.changed.emit()
        self.update()

    def getNid(self):
        return self._nid

    def setNid(self, i):
        if i != self._nid:
            self._nid = int(i)
            self.changed.emit()
            self.update()

    model = Property(QObject, getModel, setModel, notify=changed)
    nid = Property(int, getNid, setNid, notify=changed)

    def paint(self, p):
        global _painter
        m = self._model
        cv = m.stores.get(self._nid) if m is not None else None
        if cv is None:
            return
        if _painter is None:
            _painter = Painter()
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        _painter.paint_items(p, cv._tks_store)
