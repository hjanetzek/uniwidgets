// A round, draggable-looking node with a label (EQ bands, delay taps); centred on (cx, cy).
// GPL-3.0-or-later.
import QtQuick

Rectangle {
    id: h
    property var th
    property real cx: 0
    property real cy: 0
    property real r: 10
    property color accent: th.line
    property bool filled: true
    property bool selected: false
    property string text: ""
    property color ring: "transparent"     // an outer ring (solo)

    x: cx - r
    y: cy - r
    width: 2 * r
    height: 2 * r
    radius: r
    color: filled ? accent : th.panel
    border.color: selected ? th.text : accent
    border.width: selected ? 2.2 : 1.4
    Rectangle {
        visible: h.ring.a > 0
        anchors.centerIn: parent
        width: parent.width + 8; height: width; radius: width / 2
        color: "transparent"
        border.color: h.ring
        border.width: 2
    }
    Text {
        anchors.centerIn: parent
        font.pixelSize: Math.max(8, h.r * 0.95)
        font.bold: true
        font.family: h.th.textFamily
        color: h.filled ? h.th.onText : h.accent
        text: h.text
    }
}
