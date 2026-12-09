// A framed plot area. GPL-3.0-or-later.
import QtQuick

Rectangle {
    property var th
    color: th.panel
    border.color: th.panelLine
    border.width: 1
    radius: Math.min(th.radius, 6)
}
