// Page tabs: the current one lit (tapped(index), on press). GPL-3.0-or-later.
import QtQuick

Row {
    id: tb
    property var th
    property var tabs: []
    property int current: 0
    property color accent: th.select
    signal tapped(int index)
    spacing: 4
    Repeater {
        model: tb.tabs
        TouchButton {
            required property int index
            required property string modelData
            th: tb.th
            width: (tb.width - (tb.tabs.length - 1) * tb.spacing) / tb.tabs.length
            height: tb.height
            text: modelData
            accent: tb.accent
            on: index === tb.current
            onPressedDown: tb.tapped(index)
        }
    }
}
