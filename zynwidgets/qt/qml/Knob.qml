// A rotary control (0..1, 270 degrees): a vertical drag turns it, locally while dragging;
// moved(fraction) at most every moveMs and on release. GPL-3.0-or-later.
import QtQuick
import QtQuick.Shapes

Item {
    id: k
    property var th
    property real value: 0
    property string label: ""
    property string text: ""
    property color accent: th.select
    property bool selected: false
    property bool available: true
    property int moveMs: 40
    property real fontSize: Math.max(9, Math.min(width * 0.2, height * 0.06, 16))
    signal moved(real fraction)
    signal pressedDown()
    signal releasedUp()

    readonly property real shown: ma.pressed ? ma.dragValue : value
    readonly property real lh: fontSize * 1.4
    readonly property real r: Math.max(6, Math.min(width, height - 2 * lh - 4) / 2 - 3)
    readonly property real cy: 2 + lh + (height - 4 - 2 * lh) / 2
    readonly property real lw: Math.max(3, r * 0.18)

    Rectangle {
        anchors.fill: parent; color: "transparent"; radius: k.th.radius
        border.color: k.selected ? k.th.frameActive : "transparent"; border.width: 2
    }
    Text {
        y: 2; width: parent.width; height: k.lh
        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
        fontSizeMode: Text.HorizontalFit; minimumPixelSize: 7
        font.pixelSize: k.fontSize; font.bold: true; font.family: k.th.textFamily
        color: k.available ? k.th.text : k.th.label
        text: k.label
    }
    Shape {
        anchors.fill: parent
        ShapePath {
            fillColor: "transparent"; strokeColor: k.th.track; strokeWidth: k.lw; capStyle: ShapePath.FlatCap
            PathAngleArc { centerX: k.width / 2; centerY: k.cy; radiusX: k.r; radiusY: k.r; startAngle: 135; sweepAngle: 270 }
        }
        ShapePath {
            fillColor: "transparent"; strokeColor: k.available ? k.accent : k.th.label; strokeWidth: k.lw
            capStyle: ShapePath.FlatCap
            PathAngleArc { centerX: k.width / 2; centerY: k.cy; radiusX: k.r; radiusY: k.r; startAngle: 135; sweepAngle: 270 * Math.max(0.004, k.shown) }
        }
    }
    Text {
        anchors.bottom: parent.bottom; anchors.bottomMargin: 2
        width: parent.width; height: k.lh
        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
        fontSizeMode: Text.HorizontalFit; minimumPixelSize: 7
        font.pixelSize: k.fontSize * 0.9; font.family: k.th.textFamily
        color: k.th.textOff
        text: k.text
    }
    MouseArea {
        id: ma
        anchors.fill: parent
        enabled: k.available
        preventStealing: true
        property real dragValue: 0
        property real sent: -1
        property real y0: 0
        property real f0: 0
        function send() { if (dragValue !== sent) { sent = dragValue; k.moved(dragValue) } }
        onPressed: (m) => { y0 = m.y; f0 = k.value; dragValue = k.value; sent = k.value; k.pressedDown() }
        onPositionChanged: (m) => {
            dragValue = Math.max(0, Math.min(1, f0 + (y0 - m.y) / (150 * Math.max(0.5, k.height / 200))))
            if (!throttle.running) { send(); throttle.start() }
        }
        onReleased: { throttle.stop(); send(); k.releasedUp() }
        onCanceled: { throttle.stop(); send(); k.releasedUp() }
        Timer { id: throttle; interval: k.moveMs; onTriggered: if (ma.pressed && ma.dragValue !== ma.sent) { ma.send(); restart() } }
    }
}
