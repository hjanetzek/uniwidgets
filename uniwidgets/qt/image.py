# SPDX-License-Identifier: GPL-3.0-or-later
"""zw.Image on Qt: one QQuickPaintedItem per image node, holding a QImage of the node's newest
frame (DeclModel.image). Only this item repaints when a frame arrives, not the panel. Scaled by
Qt: nearest at an integer scale (pixel art stays sharp), smooth otherwise (layout.image_geom)."""

from PySide6.QtCore import QObject, QRectF, Property, Signal, Slot
from PySide6.QtGui import QImage, QPainter
from PySide6.QtQuick import QQuickPaintedItem

from uniwidgets.core import layout as L


def to_qimage(data, w, h):
    """RGB888 bytes -> a QImage that owns its pixels"""
    return QImage(bytes(data), int(w), int(h), 3 * int(w), QImage.Format_RGB888).copy()


class ZwImage(QQuickPaintedItem):
    """QML: ZwImage { model: ...; nid: ...; smoothMode: null / true / false; snap: 0.08 }"""
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._model = None
        self._nid = -1
        self._smooth = None
        self._snap = 0.08
        self._img = None
        self._seq = None

    @Slot(int)
    def _on_imaged(self, i):
        if i == self._nid:
            self._take()
            self.update()

    def _take(self):
        m = self._model
        fr = m.image(self._nid) if m is not None and self._nid >= 0 else None
        if fr is None:
            return
        data, w, h, seq = fr
        if seq != self._seq or self._img is None or (self._img.width(), self._img.height()) != (w, h):
            self._seq = seq
            self._img = to_qimage(data, w, h)

    def getModel(self):
        return self._model

    def setModel(self, m):
        if m is self._model:
            return
        if self._model is not None:
            try:
                self._model.imaged.disconnect(self._on_imaged)
            except (RuntimeError, TypeError):
                pass
        self._model = m
        if m is not None:
            m.imaged.connect(self._on_imaged)
        self._take()
        self.changed.emit()
        self.update()

    def getNid(self):
        return self._nid

    def setNid(self, i):
        if i != self._nid:
            self._nid = int(i)
            self._img, self._seq = None, None
            self._take()
            self.changed.emit()
            self.update()

    def getSmooth(self):
        return self._smooth

    def setSmooth(self, v):
        v = None if v is None or v == "" else bool(v)
        if v != self._smooth:
            self._smooth = v
            self.changed.emit()
            self.update()

    def getSnap(self):
        return self._snap

    def setSnap(self, v):
        if float(v) != self._snap:
            self._snap = float(v)
            self.update()

    model = Property(QObject, getModel, setModel, notify=changed)
    nid = Property(int, getNid, setNid, notify=changed)
    smoothMode = Property("QVariant", getSmooth, setSmooth, notify=changed)
    snap = Property(float, getSnap, setSnap, notify=changed)

    def geometry_for(self, w, h):
        img = self._img
        if img is None:
            return None
        return L.image_geom((0.0, 0.0, float(w), float(h)), img.width(), img.height(), self._smooth, self._snap)

    def paint(self, p):
        g = self.geometry_for(self.width(), self.height())
        if g is None:
            return
        x, y, w, h, smooth = g
        p.setRenderHint(QPainter.SmoothPixmapTransform, bool(smooth))
        p.drawImage(QRectF(x, y, w, h), self._img)
