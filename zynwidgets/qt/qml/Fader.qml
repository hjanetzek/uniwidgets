// A vertical fader for a controller (0..1): the cap follows the finger at once (a local value
// while dragging, the model's value otherwise); moved(fraction) on press, then at most every
// moveMs while dragging and on release (no Python call per pointer move). Label above, value
// text below; a frame when selected (e.g. the encoder group). marks: [[fraction, label]] scale
// points (the core's fader_mark: a tick across the slot, the label centred on it below the tick,
// above where it would reach the value text; over the fill, under the cap). GPL-3.0-or-later.
import QtQuick

Item {
    id: f
    property var th
    property real value: 0
    property string label: ""
    property string text: ""
    property color accent: th.text
    property bool selected: false
    property bool available: true
    property var marks: []
    property color markBg: th.panel
    property real uiScale: 1      // the layout scale (WidgetModel.layoutScale)
    property real fontSize: Math.max(9, th.minLabelPx, Math.min(width * 0.22, height * 0.045))
    property int moveMs: 40
    signal moved(real fraction)
    signal pressedDown()
    signal releasedUp()

    readonly property real shown: ma.held ? ma.dragValue : value

    Rectangle {
        anchors.fill: parent
        color: "transparent"
        radius: f.th.frameRadius
        border.color: f.selected ? f.th.frameActive : "transparent"
        border.width: 2
    }
    Text {
        id: lbl
        y: 2; width: parent.width; height: f.fontSize * 1.4
        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
        fontSizeMode: Text.HorizontalFit; minimumPixelSize: f.th.minLabelPx
        font.pixelSize: f.fontSize; font.bold: true; font.family: f.th.textFamily
        font.capitalization: f.th.caps ? Font.AllUppercase : Font.MixedCase
        color: f.available ? f.th.text : f.th.label
        text: f.label
    }
    Text {
        id: val
        anchors.bottom: parent.bottom; anchors.bottomMargin: 2
        width: parent.width; height: f.fontSize * 1.4
        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
        fontSizeMode: Text.HorizontalFit; minimumPixelSize: f.th.minLabelPx
        font.pixelSize: Math.max(f.th.minLabelPx, f.fontSize * 0.9); font.family: f.th.textFamily
        color: f.th.pill ? f.th.value : f.th.textOff   // pill themes (LCARS): the value colour
        text: f.text
    }
    Item {
        id: travel
        // (the core's fader_cap: one size for every fader, scaled with the area)
        readonly property real capH: 20 * f.uiScale
        readonly property real capW: Math.min(44 * f.uiScale, f.width * 0.9)
        x: 0; y: lbl.y + lbl.height + capH / 2 + 2
        width: parent.width; height: val.y - y - capH / 2 - 6
        Rectangle {   // slot
            anchors.horizontalCenter: parent.horizontalCenter
            width: Math.max(4, f.width * 0.1); height: parent.height
            radius: width / 2
            color: f.th.track
        }
        Repeater {    // scale ticks
            model: 9
            Rectangle {
                required property int index
                x: f.width * 0.18; width: f.width * 0.64; height: 1
                y: index * travel.height / 8
                color: f.th.divider; opacity: 0.5
            }
        }
        Rectangle {   // the filled part, in the accent
            anchors.horizontalCenter: parent.horizontalCenter
            width: Math.max(4, f.width * 0.1); radius: width / 2
            y: parent.height * (1 - f.shown); height: parent.height * f.shown
            color: f.available ? f.accent : f.th.label
            opacity: 0.8
        }
        Repeater {    // scale-point marks
            model: f.marks
            Item {
                id: mk
                required property var modelData
                readonly property real my: travel.height * (1 - Math.max(0, Math.min(1, modelData[0])))
                // (the core's fader_mark_px)
                readonly property real px: Math.max(f.th.minLabelPx, Math.min(f.fontSize * 0.8,
                                                                            (val.y - travel.y - travel.height - 1) / 1.3))
                readonly property real lh: px * 1.3
                readonly property bool below: travel.y + my + 1 + lh <= val.y
                Rectangle {
                    readonly property real half: Math.max(4, f.width * 0.1) * 1.6
                    x: f.width / 2 - half; width: 2 * half; height: 2
                    y: mk.my - 1
                    color: f.th.textOff
                }
                Rectangle {
                    visible: mk.modelData[1] !== ""
                    width: Math.min(f.width - 4, mtxt.implicitWidth + 6); height: mk.lh
                    x: (f.width - width) / 2
                    y: mk.below ? mk.my + 1 : mk.my - 1 - mk.lh
                    color: f.markBg
                    Text {
                        id: mtxt
                        anchors.fill: parent
                        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                        fontSizeMode: Text.HorizontalFit; minimumPixelSize: f.th.minLabelPx
                        font.pixelSize: mk.px; font.family: f.th.textFamily
                        font.capitalization: f.th.caps ? Font.AllUppercase : Font.MixedCase
                        color: f.th.textOff
                        text: mk.modelData[1]
                    }
                }
            }
        }
        Rectangle {   // the cap: outlined; pill themes: filled in the accent, rounded, a black line
            anchors.horizontalCenter: parent.horizontalCenter
            width: travel.capW; height: travel.capH
            y: parent.height * (1 - f.shown) - height / 2
            radius: f.th.pill ? height / 2 : Math.min(f.th.radius, height / 3)
            color: f.th.pill ? (f.available ? f.accent : f.th.track) : (f.available ? f.th.button : f.th.track)
            border.color: f.available ? f.accent : f.th.label
            border.width: f.th.pill ? 0 : 2
            Rectangle {
                anchors.centerIn: parent; width: parent.width * 0.7; height: 2
                color: f.th.pill ? f.th.onText : (f.available ? f.accent : f.th.label)
            }
        }
    }
    Touch {
        id: ma
        anchors.fill: parent
        enabled: f.available
        property real dragValue: 0
        property real sent: -1
        function frac(my) { return Math.max(0, Math.min(1, 1 - (my - travel.y) / travel.height)) }
        function send() { if (dragValue !== sent) { sent = dragValue; f.moved(dragValue) } }
        onDown: (x, y) => { dragValue = frac(y); sent = -1; f.pressedDown(); send() }
        onMove: (x, y) => { dragValue = frac(y); if (!throttle.running) { send(); throttle.start() } }
        onUp: { throttle.stop(); send(); f.releasedUp() }
        onCancel: { throttle.stop(); send(); f.releasedUp() }
        Timer { id: throttle; interval: f.moveMs; onTriggered: if (ma.held && ma.dragValue !== ma.sent) { ma.send(); restart() } }
    }
}
