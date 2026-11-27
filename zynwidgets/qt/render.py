# SPDX-License-Identifier: GPL-3.0-or-later
"""Offscreen rendering of a declaration with the Qt backend (zw-check, tests): DeclView.qml in a
QQuickView on the software renderer, grabbed to an image."""

import os


def app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQuick import QQuickWindow, QSGRendererInterface
    a = QGuiApplication.instance()
    if a is None:
        QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.Software)
        a = QGuiApplication([])
        from zynwidgets import qt as zwqt
        zwqt.register_qml()
    return a


def view(model, size=(590, 440), theme=None):
    """A QQuickView showing the model (call app() first)"""
    from PySide6.QtCore import QUrl
    from PySide6.QtQuick import QQuickView
    from zynwidgets import qt as zwqt
    v = QQuickView()
    v.setResizeMode(QQuickView.SizeRootObjectToView)
    v.resize(*size)
    v.setSource(QUrl.fromLocalFile(str(zwqt.DECL_QML)))
    errs = [e.toString() for e in v.errors()]
    if errs:
        raise RuntimeError("DeclView.qml: " + "; ".join(errs))
    root = v.rootObject()
    root.setProperty("theme", theme)
    root.setProperty("model", model)
    v.show()
    settle()
    return v


def settle(n=5):
    from PySide6.QtCore import QCoreApplication, QEventLoop
    for _ in range(n):
        QCoreApplication.processEvents(QEventLoop.AllEvents, 20)


def grab(v, path=None):
    settle()
    img = v.grabWindow()
    if path:
        img.save(str(path))
    return img
