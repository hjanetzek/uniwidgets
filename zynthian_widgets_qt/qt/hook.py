"""The entry points zynthian-ui's zynqt/widget_shim.py calls (when ZYNTHIAN_QT_WIDGET_SHIM points
to this package): register the QML type before the QML engine loads, and a TkWidgetView per
ChainControl."""

API_VERSION = 1


def register_qml():
    from PySide6.QtQml import qmlRegisterType
    from zynthian_widgets_qt.qt.view import TkCanvas
    qmlRegisterType(TkCanvas, "ZynthianWidgetsQt", 1, 0, "TkCanvas")


def create_view(chain_control):
    from zynthian_widgets_qt.qt.view import TkWidgetView
    return TkWidgetView(chain_control)
