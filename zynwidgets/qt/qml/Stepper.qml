// A value for fine tuning: - and + buttons around its text, the label above (the rectangles from
// the core's stepper_geom, in geom: label, dec, value, inc). pressedPart(0: -, 1: +, 2: the
// value) on press, releasedPart(part) on release; stepping and the repeat while held are the core's
// (a press steps once, the runtime's tick repeats). A button is dimmed at its end of the range
// (canDec / canInc: false). GPL-3.0-or-later.
import QtQuick

Item {
    id: s
    property var th
    property var geom: null
    property string label: ""
    property string text: ""
    property color accent: th.select
    property bool selected: false
    property bool available: true
    property bool canDec: true
    property bool canInc: true
    property int down: -1
    signal pressedPart(int part)
    signal releasedPart(int part)

    function r(k) { return geom && geom[k] ? geom[k] : [0, 0, 0, 0] }

    Rectangle {
        anchors.fill: parent
        color: "transparent"; radius: s.th.radius
        border.color: s.selected ? s.th.frameActive : "transparent"; border.width: 2
    }
    Text {
        readonly property var rc: s.r("label")
        x: rc[0]; y: rc[1]; width: rc[2]; height: rc[3]
        visible: s.label !== ""
        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
        fontSizeMode: Text.HorizontalFit; minimumPixelSize: 7
        font.pixelSize: s.geom ? s.geom.fs : 12; font.bold: true; font.family: s.th.textFamily
        font.capitalization: s.th.caps ? Font.AllUppercase : Font.MixedCase
        color: s.available ? s.th.text : s.th.label
        text: s.label
    }
    Rectangle {
        readonly property var rc: s.r("value")
        x: rc[0]; y: rc[1]; width: rc[2]; height: rc[3]
        radius: Math.min(s.th.radius, height / 3)
        color: s.th.track
        Text {
            anchors.fill: parent; anchors.margins: 2
            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
            fontSizeMode: Text.HorizontalFit; minimumPixelSize: 7
            font.pixelSize: Math.max(8, Math.min(parent.height * 0.45, 20)); font.bold: true
            font.family: s.th.fontFamily
            color: s.available ? s.th.text : s.th.label
            text: s.text
        }
    }
    Repeater {
        model: 2
        TouchButton {
            required property int index
            readonly property var rc: s.r(index === 0 ? "dec" : "inc")
            readonly property bool can: s.available && (index === 0 ? s.canDec : s.canInc)
            th: s.th
            x: rc[0]; y: rc[1]; width: rc[2]; height: rc[3]
            fontSize: Math.max(10, Math.min(height * 0.6, 26))
            text: index === 0 ? "−" : "+"
            accent: can ? s.accent : s.th.label
            dimmed: !can
            on: s.down === index
            onPressedDown: s.pressedPart(index)
            onReleasedUp: s.releasedPart(index)
        }
    }
    Touch {         // the value and the label: select the group (pressedPart(2))
        z: -1
        anchors.fill: parent
        onDown: s.pressedPart(2)
        onUp: s.releasedPart(2)
        onCancel: s.releasedPart(2)
    }
}
