// A light (zw.Led): a = 0..1 of its colour over the off colour, a glow when lit. GPL-3.0-or-later.
import QtQuick

Item {
    id: l
    property var th
    property color lightColor: th.active
    property string shape: "round"
    property real a: 0
    property bool glow: false
    property string label: ""
    readonly property real side: Math.min(width, label ? height * 0.6 : height)
    Rectangle {
        visible: l.glow
        anchors.centerIn: dot
        width: dot.width * 1.8; height: width; radius: width / 2
        color: l.lightColor; opacity: 0.35
    }
    Rectangle {
        id: dot
        width: l.side * 0.8; height: width
        x: (l.width - width) / 2; y: l.label ? (l.height * 0.6 - height) / 2 : (l.height - height) / 2
        radius: l.shape === "round" ? width / 2 : 2
        color: Qt.tint(Qt.darker(l.th.button, 1.6), Qt.rgba(l.lightColor.r, l.lightColor.g, l.lightColor.b, l.a))
        border.color: l.th.panelLine; border.width: 1
    }
    Text {
        visible: l.label !== ""
        y: l.height * 0.6; width: l.width; height: l.height * 0.4
        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
        fontSizeMode: Text.Fit; minimumPixelSize: Math.max(6, l.th.minLabelPx)
        font.pixelSize: Math.max(l.th.minLabelPx, height * 0.8); font.family: l.th.textFamily
        color: l.th.label
        text: l.label
    }
}
