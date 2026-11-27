// A horizontal touch slider: a filled bar (0..1, from the left, or from the centre when
// bipolar) with its text; drag sets it (moved(fraction)). GPL-3.0-or-later.
import QtQuick

Rectangle {
    id: v
    property var th
    property real value: 0
    property bool bipolar: false
    property color accent: th.line
    property string text: ""
    property real fontSize: Math.max(10, height * 0.42)
    signal moved(real fraction)
    signal released()

    color: th.panel
    border.color: th.panelLine
    radius: Math.min(th.radius, 6)
    Rectangle {
        readonly property real x0: v.bipolar ? Math.min(0.5, v.value) : 0
        readonly property real x1: v.bipolar ? Math.max(0.5, v.value) : v.value
        x: 1 + (v.width - 2) * x0
        y: 1
        width: Math.max(0, (v.width - 2) * (x1 - x0))
        height: v.height - 2
        radius: v.radius
        color: Qt.rgba(v.accent.r, v.accent.g, v.accent.b, 0.35)
    }
    Rectangle {
        x: 1 + (v.width - 2) * v.value - 1
        y: 2; width: 2; height: v.height - 4
        color: v.accent
    }
    Text {
        anchors.centerIn: parent
        font.pixelSize: v.fontSize
        font.family: v.th.textFamily
        font.bold: true
        color: v.th.text
        text: v.text
    }
    MouseArea {
        anchors.fill: parent
        preventStealing: true
        function f(mx) { return Math.max(0, Math.min(1, mx / width)) }
        onPressed: (m) => v.moved(f(m.x))
        onPositionChanged: (m) => v.moved(f(m.x))
        onReleased: v.released()
    }
}
