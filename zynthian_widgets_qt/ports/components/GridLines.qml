// Plot grid: vertical lines at xs and horizontal ones at ys (pixels in this item), optional
// labels (xLabels at the bottom, yLabels at the left edge, outside when yLabelWidth > 0); the
// zero line (zeroY >= 0) stronger. GPL-3.0-or-later.
import QtQuick

Item {
    id: g
    property var th
    property var xs: []
    property var xLabels: []
    property var ys: []
    property var yLabels: []
    property real zeroY: -1
    property real fontSize: 10
    property color labelColor: th.label

    Repeater {
        model: g.xs
        Item {
            required property real modelData
            required property int index
            Rectangle { x: Math.round(modelData); width: 1; height: g.height; color: g.th.grid }
            Text {
                visible: g.xLabels.length > index
                x: Math.round(modelData) - width / 2; y: g.height - height - 2
                font.pixelSize: g.fontSize; font.family: g.th.textFamily
                color: g.labelColor; text: g.xLabels[index] || ""
            }
        }
    }
    Repeater {
        model: g.ys
        Item {
            required property real modelData
            required property int index
            Rectangle { y: Math.round(modelData); width: g.width; height: 1; color: g.th.grid }
            Text {
                visible: g.yLabels.length > index
                x: -width - 4; y: Math.round(modelData) - height / 2
                font.pixelSize: g.fontSize; font.family: g.th.textFamily
                color: g.labelColor; text: g.yLabels[index] || ""
            }
        }
    }
    Rectangle { visible: g.zeroY >= 0; y: Math.round(g.zeroY); width: g.width; height: 2; color: g.th.zero; opacity: 0.6 }
}
