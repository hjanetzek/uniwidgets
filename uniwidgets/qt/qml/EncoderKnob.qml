// An endless knob (zw.Encoder): a cap with a pointer at angle (degrees), its label above and a
// caption below. A vertical drag turns it a detent every detentPx (turned(n), + = up =
// clockwise); the pointer moves locally while dragging. GPL-3.0-or-later.
import QtQuick

Item {
    id: e
    property var th
    property real angle: 0
    property string label: ""
    property string caption: ""
    property color accent: th.select
    property color face: th.button
    property bool selected: false
    property bool available: true
    property real detentPx: 8
    property real degPerDetent: 15
    signal turned(int detents)
    signal pressedDown()
    signal releasedUp()

    readonly property real lh: Math.max(8, Math.min(height * 0.16, 18))
    readonly property real topH: label ? lh : 0
    readonly property real botH: caption !== "" ? lh : 0
    readonly property real r: Math.max(4, Math.min(width, height - topH - botH) / 2 - 2)
    readonly property real cy: topH + (height - topH - botH) / 2
    property real local: 0      // detents given during this drag, not yet in angle

    Rectangle {
        anchors.fill: parent; color: "transparent"; radius: e.th.frameRadius
        border.color: e.selected ? e.th.frameActive : "transparent"; border.width: 2
    }
    Text {
        visible: e.label !== ""
        width: parent.width; height: e.lh
        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
        fontSizeMode: Text.Fit; minimumPixelSize: Math.max(6, e.th.minLabelPx)
        font.pixelSize: Math.max(e.th.minLabelPx, e.lh * 0.8); font.bold: true; font.family: e.th.fontFamily
        color: e.available ? e.th.text : e.th.label
        text: e.label
    }
    Rectangle {
        id: cap
        width: 2 * e.r; height: width; radius: e.r
        x: e.width / 2 - e.r; y: e.cy - e.r
        color: touch.held ? Qt.lighter(e.face, 1.25) : e.face
        border.color: touch.held || e.selected ? e.accent : e.th.panelLine
        border.width: Math.max(1, e.r * 0.06)
        Rectangle {
            width: Math.max(2, e.r * 0.12); height: e.r - cap.border.width
            radius: width / 2
            color: e.th.text
            x: (cap.width - width) / 2; y: cap.height / 2 - height
            transformOrigin: Item.Bottom
            rotation: e.angle + e.local * e.degPerDetent
        }
    }
    Text {
        visible: e.caption !== ""
        y: e.height - e.lh; width: parent.width; height: e.lh
        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
        fontSizeMode: Text.Fit; minimumPixelSize: Math.max(6, e.th.minLabelPx)
        font.pixelSize: Math.max(e.th.minLabelPx, e.lh * 0.75); font.family: e.th.textFamily
        color: e.th.value
        text: e.caption
    }
    onAngleChanged: local = 0
    Touch {
        id: touch
        anchors.fill: parent
        enabled: e.available
        property real y0: 0
        onDown: (x, y) => { y0 = y; e.local = 0; e.pressedDown() }
        onMove: (x, y) => {
            var n = Math.trunc((y0 - y) / Math.max(1, e.detentPx))
            if (n !== 0) { y0 -= n * e.detentPx; e.local += n; e.turned(n) }
        }
        onUp: e.releasedUp()
        onCancel: e.releasedUp()
    }
}
