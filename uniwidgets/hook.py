"""The entry points zynthian-ui's zynqt/widget_shim.py calls (when ZYNTHIAN_QT_WIDGET_SHIM names
the directory that holds the uniwidgets package): register the QML types before the QML engine
loads, and a view per ChainControl (the shim's TkWidgetView: declarations, manual ports, the Tk
widgets on the shim)."""

API_VERSION = 1


def register_qml():
    from PySide6.QtQml import qmlRegisterType
    from uniwidgets.shim.qt.view import TkCanvas
    from uniwidgets.qt import QML_URIS, register_qml as decl_qml
    for uri in QML_URIS:
        qmlRegisterType(TkCanvas, uri, 1, 0, "TkCanvas")
    decl_qml()


def create_view(chain_control):
    from uniwidgets.shim.qt.view import TkWidgetView
    return TkWidgetView(chain_control)
