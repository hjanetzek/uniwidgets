// A touch button: lit (accent fill) when on, outlined in its accent otherwise, dimmed when not
// available. tapped() on a short press, longPressed() after longMs (0: no long press: the tap
// fires on press, as Tk's ButtonPress handlers do); releasedUp() on release (pads: note off).
// flat: no fill or outline of its own (a segment of a joined shape: lit or pressed only);
// joinLeft / joinRight / joinTop / joinBottom: square corners on that side (it joins the next
// segment); cornerRadius: the round corners' radius (default the theme's; pill: half the height). offColor: its
// outline and text while off (default the accent; state roles: neutral). GPL-3.0-or-later.
import QtQuick

Rectangle {
    id: b
    property var th
    property string text: ""
    property color accent: th.text
    property color offColor: accent
    property bool on: false
    property bool dimmed: false
    property int longMs: 0
    property real fontSize: Math.max(10, Math.min(height * 0.34, 22))
    signal tapped()
    signal longPressed()
    signal pressedDown()
    signal releasedUp()

    property bool flat: false
    property bool joinLeft: false
    property bool joinRight: false
    property bool joinTop: false
    property bool joinBottom: false
    property real cornerRadius: th.pill ? height / 2 : th.radius

    radius: cornerRadius
    topLeftRadius: joinLeft || joinTop ? 0 : cornerRadius
    bottomLeftRadius: joinLeft || joinBottom ? 0 : cornerRadius
    topRightRadius: joinRight || joinTop ? 0 : cornerRadius
    bottomRightRadius: joinRight || joinBottom ? 0 : cornerRadius
    color: on ? accent : (ma.held ? Qt.darker(th.button, 1.3) : (flat ? "transparent" : th.button))
    border.color: on ? accent : (!dimmed ? offColor : th.panelLine)
    border.width: flat && !on ? 0 : (on ? 2 : 1)

    Text {
        anchors.fill: parent
        anchors.margins: 2
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        fontSizeMode: Text.HorizontalFit
        minimumPixelSize: Math.max(8, b.th.minLabelPx)
        font.pixelSize: b.fontSize
        font.family: b.th.fontFamily
        font.capitalization: b.th.caps ? Font.AllUppercase : Font.MixedCase
        color: b.on ? b.th.onText : (b.dimmed ? b.th.label : b.offColor)
        text: b.text
    }
    Touch {
        id: ma
        anchors.fill: parent
        property bool fired: false
        onDown: { fired = false; b.pressedDown(); if (b.longMs <= 0) b.tapped(); else timer.restart() }
        onUp: (inside) => { timer.stop(); b.releasedUp(); if (b.longMs > 0 && !fired && inside) b.tapped() }
        onCancel: { timer.stop(); b.releasedUp() }
        Timer { id: timer; interval: b.longMs; onTriggered: { ma.fired = true; b.longPressed() } }
    }
}
