// A selector for an enumeration: all options as segments (columns x rows), the current one lit;
// a tap picks that option (chosen(index)). Label above. GPL-3.0-or-later.
import QtQuick

Item {
    id: s
    property var th
    property var options: []
    property int current: -1
    property string label: ""
    property color accent: th.select
    property bool selected: false
    property bool available: true
    property int columns: options.length > 4 ? Math.ceil(options.length / Math.ceil(options.length / 3)) : 1
    property real fontSize: Math.max(9, Math.min(16, height * 0.12))
    signal chosen(int index)

    readonly property int rows: Math.max(1, Math.ceil(options.length / columns))
    Rectangle {
        anchors.fill: parent
        color: "transparent"; radius: s.th.frameRadius
        border.color: s.selected ? s.th.frameActive : "transparent"; border.width: 2
    }
    Text {
        id: lbl
        y: 2; width: parent.width; height: s.label !== "" ? s.fontSize * 1.4 : 0
        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
        fontSizeMode: Text.HorizontalFit; minimumPixelSize: 7
        font.pixelSize: s.fontSize; font.bold: true; font.family: s.th.textFamily
        font.capitalization: s.th.caps ? Font.AllUppercase : Font.MixedCase
        color: s.available ? s.th.text : s.th.label
        text: s.label
    }
    Grid {
        id: grid
        x: 4; y: lbl.y + lbl.height + 2
        width: parent.width - 8; height: parent.height - y - 4
        columns: s.columns
        spacing: 3
        Repeater {
            model: s.options
            TouchButton {
                required property int index
                required property string modelData
                th: s.th
                width: (grid.width - (s.columns - 1) * grid.spacing) / s.columns
                height: Math.min(56, (grid.height - (s.rows - 1) * grid.spacing) / s.rows)
                fontSize: Math.min(s.fontSize, height * 0.42)
                text: modelData
                accent: s.available ? s.accent : s.th.label
                on: index === s.current
                dimmed: !s.available
                onTapped: if (s.available) s.chosen(index)
            }
        }
    }
}
