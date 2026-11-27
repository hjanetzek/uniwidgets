// A vertical level bar with a peak-hold line, in a track; value and hold are 0..1 of the height;
// down: grows from the top (gain reduction, ducking). GPL-3.0-or-later.
import QtQuick

Item {
    id: m
    property var th
    property real value: 0
    property real hold: -1          // < 0: none
    property bool down: false
    property color color: th.meterLow
    property color holdColor: th.text
    property string label: ""
    property color labelColor: th.label
    readonly property real labelHeight: label !== "" ? Math.max(12, width * 0.5) : 0

    Text {
        id: lbl
        visible: m.label !== ""
        width: parent.width
        height: m.labelHeight
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        fontSizeMode: Text.HorizontalFit
        minimumPixelSize: 7
        font.pixelSize: Math.min(14, height * 0.8)
        font.family: m.th.textFamily
        color: m.labelColor
        text: m.label
    }
    Rectangle {
        id: track
        y: m.labelHeight
        width: parent.width
        height: parent.height - m.labelHeight
        color: m.th.track
        Rectangle {
            visible: m.value > 0.005
            x: 1
            width: parent.width - 2
            height: Math.round(parent.height * Math.min(1, m.value))
            y: m.down ? 0 : parent.height - height
            color: m.color
        }
        Rectangle {
            visible: m.hold >= 0
            width: parent.width
            height: 2
            y: Math.round(m.down ? parent.height * Math.min(1, m.hold) : parent.height * (1 - Math.min(1, m.hold))) - 1
            color: m.holdColor
        }
    }
}
