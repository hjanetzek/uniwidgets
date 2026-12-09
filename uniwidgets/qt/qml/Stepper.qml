// A value for fine tuning: - and + buttons around its text, the label above (the rectangles from
// the core's stepper_geom, in geom: label, dec, value, inc). pressedPart(0: -, 1: +, 2: the
// value) on press, releasedPart(part) on release; stepping and the repeat while held are the core's
// (a press steps once, the runtime's tick repeats). A button is dimmed at its end of the range
// (canDec / canInc: false). Drawn as one shape, [- | value | +], with the theme's corners (pill
// themes: round ends) and thin dividers; the buttons are its flat end segments. Pill themes
// (LCARS) fill the ends in the theme's active colour with dark glyphs, the value in the value
// colour on the dark middle; an end at its limit dimmed to 35 %. vertical: [+ / value / -] in a
// column (pill themes: round at the top and bottom), the dividers horizontal. GPL-3.0-or-later.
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
    property bool vertical: false
    signal pressedPart(int part)
    signal releasedPart(int part)

    function r(k) { return geom && geom[k] ? geom[k] : [0, 0, 0, 0] }

    Rectangle {
        anchors.fill: parent
        color: "transparent"; radius: s.th.frameRadius
        border.color: s.selected ? s.th.frameActive : "transparent"; border.width: 2
    }
    Text {
        readonly property var rc: s.r("label")
        x: rc[0]; y: rc[1]; width: rc[2]; height: rc[3]
        visible: s.label !== ""
        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
        fontSizeMode: Text.HorizontalFit; minimumPixelSize: s.th.minLabelPx
        font.pixelSize: Math.max(s.th.minLabelPx, s.geom ? s.geom.fs : 12); font.bold: true; font.family: s.th.textFamily
        font.capitalization: s.th.caps ? Font.AllUppercase : Font.MixedCase
        color: s.available ? s.th.text : s.th.label
        text: s.label
    }
    // The shape: from the - button's left edge to the + button's right edge (vertical: the + button's
    // top to the - button's bottom)
    Rectangle {
        id: shape
        readonly property var d: s.r("dec")
        readonly property var i: s.r("inc")
        x: s.vertical ? i[0] : d[0]; y: s.vertical ? i[1] : d[1]
        width: s.vertical ? i[2] : i[0] + i[2] - d[0]; height: s.vertical ? d[1] + d[3] - i[1] : d[3]
        radius: s.th.pill ? Math.min(width, height) / 2 : s.th.radius
        color: s.th.track
        border.color: s.available ? s.accent : s.th.panelLine; border.width: 1
    }
    Repeater {      // the dividers, at the value's edges
        model: 2
        Rectangle {
            required property int index
            readonly property var rc: s.r("value")
            x: s.vertical ? shape.x + 1 : (index === 0 ? rc[0] - 2 : rc[0] + rc[2] + 1)
            y: s.vertical ? (index === 0 ? rc[1] - 2 : rc[1] + rc[3] + 1) : shape.y + 1
            width: s.vertical ? shape.width - 2 : 1; height: s.vertical ? 1 : shape.height - 2
            color: s.available ? s.accent : s.th.panelLine
            opacity: 0.6
        }
    }
    Item {
        readonly property var rc: s.r("value")
        x: rc[0]; y: rc[1]; width: rc[2]; height: rc[3]
        Text {
            anchors.fill: parent; anchors.margins: 2
            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
            fontSizeMode: Text.HorizontalFit; minimumPixelSize: s.th.minLabelPx
            font.pixelSize: Math.max(8, s.th.minLabelPx, Math.min(parent.height * 0.45, 20)); font.bold: true
            font.family: s.th.fontFamily
            color: s.available ? (s.th.pill ? s.th.value : s.th.text) : s.th.label
            text: s.text
        }
    }
    Repeater {      // pill themes: the ends filled (under the buttons), their outer corners round
        model: s.th.pill ? 2 : 0
        Rectangle {
            required property int index
            readonly property var rc: s.r(index === 0 ? "dec" : "inc")
            readonly property bool can: s.available && (index === 0 ? s.canDec : s.canInc)
            x: rc[0]; y: rc[1]; width: rc[2]; height: rc[3]
            readonly property real rr: s.vertical ? width / 2 : height / 2
            // (the round side: horizontal - left, + right; vertical + top, - bottom)
            readonly property bool first: s.vertical ? index === 1 : index === 0
            topLeftRadius: first ? rr : 0
            bottomLeftRadius: (s.vertical !== first) ? rr : 0
            topRightRadius: (s.vertical === first) ? rr : 0
            bottomRightRadius: !first ? rr : 0
            color: s.down === index ? Qt.lighter(s.th.active, 1.25) : s.th.active
            opacity: can ? 1 : 0.35
        }
    }
    Repeater {
        model: 2
        TouchButton {
            required property int index
            readonly property var rc: s.r(index === 0 ? "dec" : "inc")
            readonly property bool can: s.available && (index === 0 ? s.canDec : s.canInc)
            offColor: s.th.pill ? s.th.onText : accent
            th: s.th
            x: rc[0]; y: rc[1]; width: rc[2]; height: rc[3]
            fontSize: Math.max(10, Math.min(height * 0.6, 26))
            text: index === 0 ? "−" : "+"
            accent: can ? s.accent : s.th.label
            dimmed: !can
            on: s.down === index
            flat: true
            joinLeft: !s.vertical && index === 1
            joinRight: !s.vertical && index === 0
            joinTop: s.vertical && index === 0
            joinBottom: s.vertical && index === 1
            cornerRadius: s.th.pill ? (s.vertical ? width / 2 : height / 2) : s.th.radius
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
